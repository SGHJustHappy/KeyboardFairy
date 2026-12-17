"""Ctrl+Alt+C 指令面板：無邊框搜尋列，輸入代碼（例如 R → A → 13）執行指令。"""
from __future__ import annotations

import tkinter as tk

import customtkinter as ctk

from . import winapi
from .config import COMMAND_TYPES, normalize_code
from .ui_common import (ACCENT, CARD, MUTED, ERROR, ROW_HOVER, ROW_SELECTED, center_on, font,
                        prepare_window, round_corners)

MAX_ROWS = 8
CODE_COLOR = ("#6A4BD0", "#B9A6FF")


class _PopupWindow(ctk.CTkToplevel):
    # 不讓 CustomTkinter 為了標題列顏色把視窗藏起再顯示（會搶走焦點）
    _deactivate_windows_window_header_manipulation = True


class _Row:
    def __init__(self, parent, on_click, on_hover):
        self.frame = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=8, height=40)
        self.frame.grid_columnconfigure(1, weight=1)
        self.code = ctk.CTkLabel(self.frame, text="", font=font(20, "bold", mono=True),
                                 text_color=CODE_COLOR, anchor="w", width=120)
        self.name = ctk.CTkLabel(self.frame, text="", font=font(16), anchor="w")
        self.kind = ctk.CTkLabel(self.frame, text="", font=font(13), text_color=MUTED, anchor="e")
        self.code.grid(row=0, column=0, padx=(14, 8), pady=8, sticky="w")
        self.name.grid(row=0, column=1, padx=6, pady=8, sticky="ew")
        self.kind.grid(row=0, column=2, padx=(6, 14), pady=8, sticky="e")
        self.index = -1
        for w in (self.frame, self.code, self.name, self.kind):
            w.bind("<Button-1>", lambda e: on_click(self.index))
            w.bind("<Enter>", lambda e: on_hover(self.index, True))
            w.bind("<Leave>", lambda e: on_hover(self.index, False))

    def set(self, index: int, cmd: dict) -> None:
        self.index = index
        self.code.configure(text=cmd.get("code", ""))
        self.name.configure(text=cmd.get("name", "") or "")
        self.kind.configure(text=COMMAND_TYPES.get(cmd.get("type"), cmd.get("type", "")))

    def paint(self, selected: bool, hover: bool) -> None:
        color = ROW_SELECTED if selected else (ROW_HOVER if hover else "transparent")
        self.frame.configure(fg_color=color)


class Launcher:
    def __init__(self, app):
        self.app = app
        self.win = None
        self.prev_hwnd = None
        self.matches: list[dict] = []
        self.selected = 0
        self.hover = -1
        self._last_query = None

    # ------------------------------------------------------------------ open/close
    def show(self, prev_hwnd) -> None:
        self.close()
        self.prev_hwnd = prev_hwnd
        self.selected, self.hover, self._last_query = 0, -1, None

        win = self.win = _PopupWindow(self.app.root)
        prepare_window(win, "KeyboardFairy")
        win.overrideredirect(True)
        win.attributes("-topmost", True)

        card = ctk.CTkFrame(win, fg_color=CARD, corner_radius=0, border_width=1,
                            border_color=("gray80", "gray30"))
        card.pack(fill="both", expand=True)

        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=18, pady=(14, 0))
        ctk.CTkLabel(head, text="✦  KeyboardFairy", font=font(13, "bold"), text_color=ACCENT
                     ).pack(side="left")
        ctk.CTkLabel(head, text="Esc 關閉", font=font(12), text_color=MUTED).pack(side="right")

        self.entry = ctk.CTkEntry(card, placeholder_text="輸入指令代碼…", height=50, width=560,
                                  font=font(22, mono=True), corner_radius=10, border_width=2,
                                  border_color=ACCENT)
        self.entry.pack(fill="x", padx=16, pady=(10, 8))

        self.list_frame = ctk.CTkFrame(card, fg_color="transparent")
        self.list_frame.pack(fill="x", padx=12)
        self.rows = [_Row(self.list_frame, self._click, self._hover) for _ in range(MAX_ROWS)]

        self.status = ctk.CTkLabel(card, text="", font=font(13), text_color=ERROR, anchor="w")
        self.status.pack(fill="x", padx=18)
        foot = ctk.CTkFrame(card, fg_color="transparent")
        foot.pack(fill="x", padx=18, pady=(2, 12))
        self.more = ctk.CTkLabel(foot, text="", font=font(12), text_color=MUTED)
        self.more.pack(side="left")
        ctk.CTkLabel(foot, text="上下鍵 選擇　Enter 執行", font=font(12), text_color=MUTED).pack(side="right")

        self.entry.bind("<KeyRelease>", lambda e: self._refresh(auto=True))
        self.entry.bind("<Return>", self._on_enter)
        self.entry.bind("<KP_Enter>", self._on_enter)
        self.entry.bind("<Escape>", lambda e: self.close())
        self.entry.bind("<Down>", lambda e: self._move(1))
        self.entry.bind("<Up>", lambda e: self._move(-1))
        win.bind("<FocusOut>", lambda e: win.after(200, self._check_focus))

        self._refresh(auto=False)
        center_on(win, rect=winapi.get_window_rect(prev_hwnd))
        round_corners(win)
        win.update_idletasks()
        try:
            winapi.force_foreground(int(win.wm_frame(), 16))
        except (ValueError, tk.TclError):
            pass
        win.after(30, self.entry.focus_force)

    def close(self) -> None:
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
        self.win = None

    def _check_focus(self) -> None:
        if self.win is None:
            return
        try:
            focused = self.win.focus_displayof()
        except (KeyError, tk.TclError):
            focused = None
        if focused is None:
            self.close()

    # ------------------------------------------------------------------ list
    def query(self) -> str:
        return normalize_code(self.entry.get())

    def _refresh(self, auto: bool) -> None:
        if self.win is None:
            return
        q = self.query()
        if q == self._last_query:
            return
        self._last_query = q
        cmds = [c for c in self.app.config["commands"] if normalize_code(c.get("code", ""))]
        self.matches = sorted((c for c in cmds if normalize_code(c["code"]).startswith(q)),
                              key=lambda c: normalize_code(c["code"]))
        self.selected = 0
        self._render()

        if not self.matches:
            self.status.configure(text="沒有符合的指令" if q else "還沒有任何指令，請到設定新增")
        else:
            self.status.configure(text="")
        extra = len(self.matches) - MAX_ROWS
        self.more.configure(text=f"還有 {extra} 個，繼續輸入以縮小範圍" if extra > 0 else
                            f"共 {len(self.matches)} 個指令")

        if auto and q and self.app.config["general"].get("launcher_auto_run", True):
            if len(self.matches) == 1 and normalize_code(self.matches[0]["code"]) == q:
                self._run(self.matches[0])

    def _render(self) -> None:
        for i, row in enumerate(self.rows):
            if i < len(self.matches):
                row.set(i, self.matches[i])
                row.paint(i == self.selected, i == self.hover)
                row.frame.pack(fill="x", pady=1)
            else:
                row.frame.pack_forget()

    def _move(self, d: int) -> str:
        n = min(len(self.matches), MAX_ROWS)
        if n:
            self.selected = (self.selected + d) % n
            for i, row in enumerate(self.rows[:n]):
                row.paint(i == self.selected, i == self.hover)
        return "break"

    def _hover(self, index: int, inside: bool) -> None:
        self.hover = index if inside else -1
        if 0 <= index < len(self.matches):
            self.rows[index].paint(index == self.selected, inside)

    def _click(self, index: int) -> None:
        if 0 <= index < len(self.matches):
            self._run(self.matches[index])

    def _on_enter(self, _event=None) -> str:
        self._refresh(auto=False)
        if 0 <= self.selected < len(self.matches):
            self._run(self.matches[self.selected])
        return "break"

    def _run(self, cmd: dict) -> None:
        prev = self.prev_hwnd
        self.close()
        self.app.root.after(20, lambda: self.app.run_command_in(prev, cmd))
