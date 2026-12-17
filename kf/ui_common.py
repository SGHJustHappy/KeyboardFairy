"""共用 UI：CustomTkinter 主題、表格樣式、視窗工具。"""
from __future__ import annotations

import ctypes
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import ttk

import customtkinter as ctk

FONT_FAMILY = "Microsoft JhengHei UI"
MONO_FAMILY = "Consolas"
FONT = (FONT_FAMILY, 10)
MONO = (MONO_FAMILY, 10)

ACCENT = ("#7C5CE0", "#6A4BD0")        # (light, dark)
ACCENT_HOVER = ("#6847C7", "#563AB0")
MUTED = ("gray45", "gray62")
ERROR = ("#C62828", "#FF6B6B")
OK = ("#1E7B34", "#5BD17A")
CARD = ("#FFFFFF", "#2A2A2E")
ROW_HOVER = ("#EEE9FC", "#36334A")
ROW_SELECTED = ("#E2D9FB", "#463C78")

_COLOR_MAP = {"#3B8ED0": ACCENT[0], "#1F6AA5": ACCENT[1], "#36719F": ACCENT_HOVER[0],
              "#144870": ACCENT_HOVER[1], "#27577D": "#4C3796", "#203A4F": "#33285A"}

ICON_PATH = Path(__file__).resolve().parent / "icon.ico"


def pick(pair):
    """依目前深淺模式取 (light, dark) 其中之一（給一般 tk 元件用）。"""
    if isinstance(pair, (tuple, list)):
        return pair[1] if ctk.get_appearance_mode() == "Dark" else pair[0]
    return pair


def _recolor(node):
    if isinstance(node, dict):
        return {k: _recolor(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_recolor(v) for v in node]
    if isinstance(node, str):
        return _COLOR_MAP.get(node.upper(), node)
    return node


def setup_theme(appearance: str = "system") -> None:
    """在建立任何視窗前呼叫。"""
    ctk.set_appearance_mode(appearance)
    ctk.set_default_color_theme("blue")
    tm = ctk.ThemeManager
    tm.theme = _recolor(tm.theme)
    tm.theme["CTkFont"]["family"] = FONT_FAMILY
    tm.theme["CTkFont"]["size"] = 14


def font(size: int = 14, weight: str = "normal", mono: bool = False) -> ctk.CTkFont:
    return ctk.CTkFont(family=MONO_FAMILY if mono else FONT_FAMILY, size=size, weight=weight)


# --------------------------------------------------------------------------- ttk table

def style_tables(root: tk.Misc) -> None:
    """ttk.Treeview 配色跟著深淺模式（切換模式後要再呼叫一次）。"""
    dark = ctk.get_appearance_mode() == "Dark"
    bg = "#26262A" if dark else "#FFFFFF"
    fg = "#E4E4E8" if dark else "#1F1F23"
    head = "#303036" if dark else "#F1EFF8"
    head_fg = "#B9B6C8" if dark else "#5A5670"
    sel = ACCENT[1] if dark else ACCENT[0]
    style = ttk.Style(root)
    style.theme_use("clam")
    line = tkfont.Font(root=root, font=FONT).metrics("linespace")
    style.configure("KF.Treeview", background=bg, fieldbackground=bg, foreground=fg, borderwidth=0,
                    bordercolor=bg, lightcolor=bg, darkcolor=bg, rowheight=int(line * 1.9), font=FONT)
    style.map("KF.Treeview", background=[("selected", sel)], foreground=[("selected", "#FFFFFF")])
    style.configure("KF.Treeview.Heading", background=head, foreground=head_fg, relief="flat",
                    borderwidth=0, padding=(10, 7), font=(FONT_FAMILY, 10, "bold"))
    style.map("KF.Treeview.Heading", background=[("active", head)])
    style.layout("KF.Treeview", [("KF.Treeview.treearea", {"sticky": "nswe"})])
    root.event_generate("<<KFTableStyle>>")


def make_table(parent, columns: list[tuple[str, str, int, bool]], height: int = 10,
               selectmode: str = "browse") -> tuple[ctk.CTkFrame, ttk.Treeview]:
    """回傳 (外框, Treeview)。columns: (key, 標題, 寬度, 是否延展)。"""
    frame = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=10)
    frame.grid_columnconfigure(0, weight=1)
    frame.grid_rowconfigure(0, weight=1)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", height=height,
                        selectmode=selectmode, style="KF.Treeview")
    for key, title, width, stretch in columns:
        tree.heading(key, text=title, anchor="w")
        tree.column(key, width=width, stretch=stretch, anchor="w")
    sb = ctk.CTkScrollbar(frame, command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
    sb.grid(row=0, column=1, sticky="ns", padx=(0, 4), pady=6)
    restripe(tree)
    return frame, tree


def restripe(tree: ttk.Treeview) -> None:
    dark = ctk.get_appearance_mode() == "Dark"
    tree.tag_configure("odd", background="#2D2D32" if dark else "#F8F6FD")
    tree.tag_configure("even", background="#26262A" if dark else "#FFFFFF")
    for i, iid in enumerate(tree.get_children()):
        tree.item(iid, tags=("odd" if i % 2 else "even",))


def popup_menu(parent) -> tk.Menu:
    return tk.Menu(parent, tearoff=False, font=FONT, bg=pick(CARD), fg=pick(("#1F1F23", "#E4E4E8")),
                   activebackground=pick(ACCENT), activeforeground="#FFFFFF", bd=0, relief="flat")


# --------------------------------------------------------------------------- buttons

def primary_button(parent, text, command, width=96, **kw) -> ctk.CTkButton:
    return ctk.CTkButton(parent, text=text, command=command, width=width, height=34,
                         corner_radius=8, font=font(14, "bold"), **kw)


def secondary_button(parent, text, command, width=96, **kw) -> ctk.CTkButton:
    return ctk.CTkButton(parent, text=text, command=command, width=width, height=34, corner_radius=8,
                         fg_color="transparent", border_width=1, border_color=("gray75", "gray35"),
                         text_color=("gray15", "gray88"), hover_color=ROW_HOVER, font=font(14), **kw)


def danger_button(parent, text, command, width=96, **kw) -> ctk.CTkButton:
    return ctk.CTkButton(parent, text=text, command=command, width=width, height=34, corner_radius=8,
                         fg_color="transparent", border_width=1, border_color=ERROR,
                         text_color=ERROR, hover_color=("#FDECEC", "#4A2A2A"), font=font(14), **kw)


def hint_label(parent, text, **kw) -> ctk.CTkLabel:
    return ctk.CTkLabel(parent, text=text, text_color=MUTED, font=font(12), anchor="w",
                        justify="left", **kw)


def section_label(parent, text) -> ctk.CTkLabel:
    return ctk.CTkLabel(parent, text=text, font=font(15, "bold"), anchor="w")


# --------------------------------------------------------------------------- windows

def prepare_window(win: tk.Misc, title: str | None = None) -> None:
    if title:
        win.title(title)
    if ICON_PATH.exists():
        try:
            win.iconbitmap(str(ICON_PATH))
        except tk.TclError:
            pass


def round_corners(win: tk.Misc) -> None:
    """Windows 11：讓無邊框視窗也有圓角（Win10 會忽略）。"""
    try:
        hwnd = int(win.wm_frame(), 16)
        pref = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
    except Exception:
        pass


def grab_when_ready(win: tk.Misc) -> None:
    def _grab():
        try:
            win.grab_set()
        except tk.TclError:
            win.after(50, _grab)
    win.after(120, _grab)


def center_on(win: tk.Misc, parent: tk.Misc | None = None,
              rect: tuple[int, int, int, int] | None = None) -> None:
    """把視窗置中於 parent 視窗（或指定矩形 / 螢幕）。"""
    win.update_idletasks()
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    if win.winfo_width() > 1:
        w, h = max(w, win.winfo_width()), max(h, win.winfo_height())
    if rect is None and parent is not None and parent.winfo_viewable():
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        rect = (px, py, px + parent.winfo_width(), py + parent.winfo_height())
    if rect is None:
        rect = (0, 0, win.winfo_screenwidth(), win.winfo_screenheight())
    x = rect[0] + (rect[2] - rect[0] - w) // 2
    y = rect[1] + (rect[3] - rect[1] - h) // 3
    win.geometry(f"+{max(x, rect[0])}+{max(y, rect[1])}")
