"""儲存區視窗：列出擷取的文字，點擊開啟網址或資料夾。"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from .rules import resolve_item
from .ui_common import (ACCENT, FONT, center_on, danger_button, font, hint_label, make_table, pick,
                        popup_menu, prepare_window, primary_button, restripe, secondary_button)


COLUMNS = {"text": "文字", "rule": "規則", "memo": "備註"}
SCOPE_ALL = "全部欄位"


class StorageWindow:
    def __init__(self, app):
        self.app = app
        self.items: dict[str, dict] = {}
        win = self.win = ctk.CTkToplevel(app.root)
        prepare_window(win, "KeyboardFairy 儲存區")
        win.geometry("720x520")
        win.minsize(520, 360)
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.grid_columnconfigure(0, weight=1)
        win.grid_rowconfigure(3, weight=1)

        head = ctk.CTkFrame(win, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 6))
        ctk.CTkLabel(head, text="儲存區", font=font(22, "bold")).pack(side="left")
        self.count = ctk.CTkLabel(head, text="", font=font(13), text_color=("gray45", "gray62"))
        self.count.pack(side="left", padx=(10, 0), pady=(6, 0))
        self.topmost = ctk.BooleanVar(value=False)
        ctk.CTkSwitch(head, text="置頂", variable=self.topmost, font=font(13),
                      command=lambda: win.attributes("-topmost", self.topmost.get())).pack(side="right")

        add = ctk.CTkFrame(win, fg_color="transparent")
        add.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 10))
        self.manual = ctk.CTkEntry(add, placeholder_text="手動加入…", height=36,
                                   corner_radius=8)
        self.manual.pack(side="left", fill="x", expand=True)
        self.manual.bind("<Return>", lambda e: self._add_manual())
        primary_button(add, "加入", self._add_manual, width=80).pack(side="left", padx=(8, 0))

        flt = ctk.CTkFrame(win, fg_color="transparent")
        flt.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))
        self.filter_entry = ctk.CTkEntry(flt, placeholder_text="篩選…", height=32,
                                         corner_radius=8)
        self.filter_entry.pack(side="left", fill="x", expand=True)
        self.filter_entry.bind("<KeyRelease>", lambda e: self.refresh())
        self.filter_entry.bind("<Escape>", lambda e: self._clear_filter())
        self.filter_scope = ctk.StringVar(value=SCOPE_ALL)
        ctk.CTkOptionMenu(flt, variable=self.filter_scope, values=[SCOPE_ALL] + list(COLUMNS.values()),
                          width=110, height=32, command=lambda v: self.refresh()).pack(side="left", padx=(8, 0))
        secondary_button(flt, "清除", self._clear_filter, width=60).pack(side="left", padx=(8, 0))

        table, self.tree = make_table(win, [("text", COLUMNS["text"], 200, False),
                                            ("rule", COLUMNS["rule"], 90, False),
                                            ("memo", COLUMNS["memo"], 300, True)], selectmode="extended")
        self._editor = None
        self.sort_col: str | None = None
        self.sort_desc = False
        for col in COLUMNS:
            self.tree.heading(col, command=lambda c=col: self._toggle_sort(c))
        table.grid(row=3, column=0, sticky="nsew", padx=20)

        self.target_bar = ctk.CTkFrame(win, fg_color="transparent")
        self.target_bar.grid(row=4, column=0, sticky="ew", padx=20, pady=(12, 0))

        bottom = ctk.CTkFrame(win, fg_color="transparent")
        bottom.grid(row=5, column=0, sticky="ew", padx=20, pady=(10, 18))
        danger_button(bottom, "清空", self._clear, width=72).pack(side="right")
        secondary_button(bottom, "刪除", self._delete, width=72).pack(side="right", padx=6)
        secondary_button(bottom, "複製", self._copy, width=72).pack(side="right")

        self.tree.bind("<Double-1>", self._on_double)
        self.tree.bind("<Return>", lambda e: self._open_default())
        self.tree.bind("<Button-3>", self._on_right)
        self.tree.bind("<Delete>", lambda e: self._delete())
        self.tree.bind("<Control-c>", lambda e: self._copy())
        self.tree.bind("<F2>", lambda e: self._edit_memo())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._rebuild_targets())

        self.refresh()
        center_on(win)

    # ------------------------------------------------------------------ basics
    def show(self) -> None:
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def close(self) -> None:
        self.win.destroy()
        self.app.storage_win = None

    def _clear_filter(self) -> None:
        self.filter_entry.delete(0, "end")
        self.refresh()
        self.tree.focus_set()

    def _toggle_sort(self, col: str) -> None:
        """點標題：升冪 → 降冪 → 原始順序（最新在上）。"""
        if self.sort_col != col:
            self.sort_col, self.sort_desc = col, False
        elif not self.sort_desc:
            self.sort_desc = True
        else:
            self.sort_col = None
        for c, title in COLUMNS.items():
            arrow = (" ▼" if self.sort_desc else " ▲") if c == self.sort_col else ""
            self.tree.heading(c, text=title + arrow)
        self.refresh()

    def _visible_items(self) -> tuple[list[tuple[int, dict]], int]:
        all_items = list(enumerate(self.app.storage.snapshot()))
        q = self.filter_entry.get().strip().casefold()
        if q:
            scope = self.filter_scope.get()
            cols = list(COLUMNS) if scope == SCOPE_ALL else [k for k, v in COLUMNS.items() if v == scope]
            rows = [(n, i) for n, i in all_items if any(q in str(i.get(c, "")).casefold() for c in cols)]
        else:
            rows = all_items
        if self.sort_col:
            rows.sort(key=lambda r: str(r[1].get(self.sort_col, "")).casefold(), reverse=self.sort_desc)
        return rows, len(all_items)

    def refresh(self) -> None:
        self._close_editor()
        keep = {self.items[i]["text"] for i in self.tree.selection() if i in self.items}
        self.tree.delete(*self.tree.get_children())
        self.items.clear()
        rows, total = self._visible_items()
        for n, item in rows:
            iid = f"i{n}"
            self.items[iid] = item
            self.tree.insert("", "end", iid=iid, values=(item["text"], item.get("rule", ""),
                                                         item.get("memo", "")))
            if item["text"] in keep:
                self.tree.selection_add(iid)
        restripe(self.tree)
        children = self.tree.get_children()
        if not self.tree.selection() and children:
            self.tree.selection_set(children[0])
            self.tree.focus(children[0])
        self.count.configure(text=f"{total} 筆" if len(self.items) == total
                             else f"顯示 {len(self.items)} / 共 {total} 筆")
        self._rebuild_targets()

    def _selected(self) -> list[dict]:
        return [self.items[i] for i in self.tree.selection() if i in self.items]

    def _targets(self, item: dict) -> list[dict]:
        rule, _ = resolve_item(item["text"], item.get("rule", ""), self.app.config["capture_rules"])
        return (rule or {}).get("targets", [])

    def _open(self, item: dict, target: dict) -> None:
        self.app.submit(lambda: self.app.runner.open_target(item, target))

    def _open_selected(self, target: dict) -> None:
        for item in self._selected():
            self._open(item, target)

    # ------------------------------------------------------------------ events
    def _rebuild_targets(self) -> None:
        for w in self.target_bar.winfo_children():
            w.destroy()
        sel = self._selected()
        if not sel:
            return
        targets = self._targets(sel[0])
        if not targets:
            hint_label(self.target_bar, "此規則沒有設定開啟目標").pack(side="left")
            return
        ctk.CTkLabel(self.target_bar, text="開啟", font=font(13, "bold")).pack(side="left", padx=(0, 8))
        for i, t in enumerate(targets):
            maker = primary_button if i == 0 else secondary_button
            arrow = "  ↗" if t.get("type") == "url" else "  ›"
            maker(self.target_bar, (t.get("name") or "目標") + arrow, lambda t=t: self._open_selected(t),
                  width=0).pack(side="left", padx=(0, 6))

    def _open_default(self) -> str:
        for item in self._selected()[:1]:
            targets = self._targets(item)
            if targets:
                self._open(item, targets[0])
            else:
                self.app.notify("此規則沒有設定開啟目標")
        return "break"

    def _on_double(self, event) -> str:
        if self.tree.identify_region(event.x, event.y) != "cell":
            return "break"
        if self.tree.identify_column(event.x) == "#3":
            row = self.tree.identify_row(event.y)
            if row:
                self._edit_memo(row)
            return "break"
        return self._open_default()

    # ------------------------------------------------------------------ memo
    def _edit_memo(self, iid: str | None = None) -> None:
        iid = iid or self.tree.focus() or next(iter(self.tree.selection()), None)
        if not iid or iid not in self.items:
            return
        self._close_editor()
        self.tree.see(iid)
        self.tree.update_idletasks()
        bbox = self.tree.bbox(iid, "memo")
        if not bbox:
            return
        x, y, w, h = bbox
        dark = ctk.get_appearance_mode() == "Dark"
        ent = tk.Entry(self.tree, font=FONT, relief="flat", highlightthickness=2,
                       highlightcolor=pick(ACCENT), highlightbackground=pick(ACCENT),
                       bg="#33333A" if dark else "#FFFFFF", fg="#E4E4E8" if dark else "#1F1F23",
                       insertbackground="#E4E4E8" if dark else "#1F1F23")
        ent.insert(0, self.items[iid].get("memo", ""))
        ent.select_range(0, "end")
        ent.place(x=x, y=y, width=w, height=h)
        ent.focus_set()
        self._editor = ent
        text = self.items[iid]["text"]

        def commit(_e=None):
            if self._editor is not ent:
                return
            memo = ent.get().strip()
            self._close_editor()
            self.app.storage.set_memo(text, memo)
            self.refresh()
            self.tree.focus_set()

        def cancel(_e=None):
            self._close_editor()
            self.tree.focus_set()
            return "break"

        ent.bind("<Return>", commit)
        ent.bind("<KP_Enter>", commit)
        ent.bind("<FocusOut>", commit)
        ent.bind("<Escape>", cancel)

    def _close_editor(self) -> None:
        if self._editor is not None:
            ed, self._editor = self._editor, None
            ed.destroy()

    def _on_right(self, event) -> None:
        row = self.tree.identify_row(event.y)
        if not row:
            return
        if row not in self.tree.selection():
            self.tree.selection_set(row)
        menu = popup_menu(self.win)
        for t in self._targets(self.items[row]):
            menu.add_command(label=f"開啟：{t.get('name', '')}", command=lambda t=t: self._open_selected(t))
        if menu.index("end") is not None:
            menu.add_separator()
        menu.add_command(label="編輯備註", command=lambda: self._edit_memo(row))
        menu.add_command(label="複製文字", command=self._copy)
        menu.add_command(label="刪除", command=self._delete)
        menu.tk_popup(event.x_root, event.y_root)

    def _add_manual(self) -> None:
        text = self.manual.get().strip()
        if not text:
            return
        if not self.app.storage.add_from_text(text, self.app.config["capture_rules"]):
            self.app.storage.add(text, "")
        self.manual.delete(0, "end")
        self.refresh()

    def _copy(self) -> None:
        sel = self._selected()
        if sel:
            self.win.clipboard_clear()
            self.win.clipboard_append("\n".join(i["text"] for i in sel))

    def _delete(self) -> None:
        sel = self._selected()
        if sel:
            self.app.storage.remove([i["text"] for i in sel])
            self.refresh()

    def _clear(self) -> None:
        total = len(self.app.storage.snapshot())
        if total and messagebox.askyesno("清空儲存區", f"確定刪除全部 {total} 筆？",
                                         parent=self.win):
            self.app.storage.clear()
            self.refresh()
