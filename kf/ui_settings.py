"""設定視窗：指令、儲存區規則、一般設定。"""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

from . import credentials, startup, winapi
from .config import (COMMAND_TYPES, CONFIG_PATH, TARGET_TYPES, TYPE_DEFAULTS, clone, new_id,
                     normalize_code)
from .rules import builtin_values, expand, match_vars
from .ui_common import (ACCENT, CARD, ERROR, MUTED, OK, center_on, danger_button, font,
                        grab_when_ready, hint_label, make_table, prepare_window, primary_button,
                        restripe, secondary_button, section_label)

# (key, label, kind, options)
FIELDS = {
    "paste_text": [
        ("text", "內容", "text", {}),
        ("mode", "方式", "combo", {"choices": [("paste", "貼上"),
                                               ("type", "逐字輸入")]}),
        ("delay_ms", "逐字間隔 ms", "int", {}),
    ],
    "open_folder": [("path", "路徑", "path", {})],
    "open_url": [("url", "網址", "entry", {})],
    "login": [
        ("username", "帳號", "entry", {}),
        ("password", "密碼", "password", {}),
        ("between", "帳號後按", "combo", {"choices": [("tab", "Tab"), ("enter", "Enter"), ("none", "不按")]}),
        ("submit", "密碼後按 Enter", "check", {}),
        ("delay_ms", "每字間隔 ms", "int", {}),
        ("start_delay_ms", "開始前等待 ms", "int", {}),
        ("mode", "輸入方式", "combo", {"choices": [
            ("unicode", "Unicode"),
            ("vk", "模擬實體按鍵")]}),
    ],
    "selection_to_url": [("url", "網址範本", "entry", {})],
}

HELP = {
    "paste_text": "可用變數：{date} {time} {datetime} {yyyymmdd} {clipboard} {selection}",
    "open_folder": "",
    "open_url": "可用變數：{date} {clipboard} {selection}",
    "login": "",
    "selection_to_url": "{selection} = 反白文字",
}

APPEARANCE = [("system", "跟隨系統"), ("light", "淺色"), ("dark", "深色")]


def command_detail(c: dict) -> str:
    t = c.get("type")
    if t == "paste_text":
        return (c.get("text", "").splitlines() or [""])[0][:50]
    if t == "open_folder":
        return c.get("path", "")
    if t in ("open_url", "selection_to_url"):
        return c.get("url", "")
    if t == "login":
        return f"帳號：{c.get('username', '')}"
    return ""


def _fill(tree, rows: list[tuple], select: int | None = None) -> None:
    tree.delete(*tree.get_children())
    for i, values in enumerate(rows):
        tree.insert("", "end", iid=str(i), values=values)
    restripe(tree)
    if select is not None and tree.exists(str(select)):
        tree.selection_set(str(select))
        tree.see(str(select))


def _index(tree) -> int | None:
    sel = tree.selection()
    return int(sel[0]) if sel else None


def _button_column(parent, specs) -> ctk.CTkFrame:
    col = ctk.CTkFrame(parent, fg_color="transparent")
    for i, (text, fn, kind) in enumerate(specs):
        maker = {"primary": primary_button, "danger": danger_button}.get(kind, secondary_button)
        maker(col, text, fn, width=88).pack(pady=(0 if i == 0 else 6, 0))
    return col


class _Dialog:
    """模態對話框基底。"""

    def __init__(self, parent: tk.Misc, title: str):
        self.result = None
        self.parent = parent
        top = self.top = ctk.CTkToplevel(parent)
        prepare_window(top, title)
        top.transient(parent)
        top.resizable(True, False)
        self.body = ctk.CTkFrame(top, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=20, pady=(18, 8))
        self.body.grid_columnconfigure(1, weight=1)

    def finish(self) -> None:
        bar = ctk.CTkFrame(self.top, fg_color="transparent")
        bar.pack(fill="x", padx=20, pady=(4, 18))
        primary_button(bar, "確定", self._ok).pack(side="right")
        secondary_button(bar, "取消", self.top.destroy).pack(side="right", padx=8)
        self.top.bind("<Escape>", lambda e: self.top.destroy())
        center_on(self.top, self.parent)
        grab_when_ready(self.top)
        self.top.wait_window()

    def label(self, row: int, text: str) -> None:
        ctk.CTkLabel(self.body, text=text, anchor="w").grid(row=row, column=0, sticky="nw",
                                                             pady=6, padx=(0, 14))

    def _ok(self) -> None:  # override
        raise NotImplementedError

    def error(self, msg: str) -> None:
        messagebox.showerror("輸入錯誤", msg, parent=self.top)


class CommandDialog(_Dialog):
    def __init__(self, parent, cmd: dict | None, other_codes: set[str], has_password: bool):
        super().__init__(parent, "編輯指令" if cmd else "新增指令")
        self.cmd = clone(cmd) if cmd else {"id": new_id(), "type": "paste_text", "code": "", "name": ""}
        self.other_codes = other_codes
        self.has_password = has_password
        b = self.body

        self.label(0, "代碼")
        self.code = ctk.CTkEntry(b, font=font(16, mono=True), height=36,
                                 textvariable=ctk.StringVar(value=self.cmd.get("code", "")))
        self.code.grid(row=0, column=1, sticky="ew", pady=6)
        self.label(2, "名稱")
        self.name = ctk.StringVar(value=self.cmd.get("name", ""))
        ctk.CTkEntry(b, textvariable=self.name, height=34).grid(row=2, column=1, sticky="ew", pady=6)
        self.label(3, "類型")
        self.type_label = ctk.StringVar(value=COMMAND_TYPES[self.cmd.get("type", "paste_text")])
        ctk.CTkSegmentedButton(b, values=list(COMMAND_TYPES.values()), variable=self.type_label,
                               command=lambda v: self._show_type(), font=font(13)
                               ).grid(row=3, column=1, sticky="w", pady=6)

        holder = ctk.CTkFrame(b, fg_color=CARD, corner_radius=12)
        holder.grid(row=4, column=0, columnspan=2, sticky="nsew", pady=(12, 0))
        holder.grid_columnconfigure(0, weight=1)
        self.frames: dict[str, ctk.CTkFrame] = {}
        self.getters: dict[str, dict] = {}
        for t, fields in FIELDS.items():
            frame = ctk.CTkFrame(holder, fg_color="transparent")
            frame.grid_columnconfigure(1, weight=1)
            init = dict(TYPE_DEFAULTS[t])
            if self.cmd.get("type") == t:
                init.update({k: v for k, v in self.cmd.items() if k in init})
            self.getters[t] = self._build_fields(frame, fields, init)
            if HELP[t]:
                hint_label(frame, HELP[t], wraplength=560).grid(row=len(fields), column=0, columnspan=3,
                                                                 sticky="w", pady=(8, 0))
            self.frames[t] = frame
        self._show_type()
        self.code.focus_set()
        self.top.minsize(720, 0)
        self.finish()

    def _current_type(self) -> str:
        label = self.type_label.get()
        return next(k for k, v in COMMAND_TYPES.items() if v == label)

    def _show_type(self) -> None:
        cur = self._current_type()
        for t, f in self.frames.items():
            if t == cur:
                f.grid(row=0, column=0, sticky="nsew", padx=16, pady=14)
            else:
                f.grid_forget()

    def _build_fields(self, frame, fields, init) -> dict:
        getters = {}
        for row, (key, label, kind, opts) in enumerate(fields):
            ctk.CTkLabel(frame, text=label, anchor="w").grid(row=row, column=0, sticky="nw",
                                                              pady=6, padx=(0, 14))
            val = init.get(key)
            if kind == "text":
                txt = ctk.CTkTextbox(frame, height=160, font=font(14, mono=True), corner_radius=8,
                                     border_width=1, wrap="word")
                txt.insert("1.0", val or "")
                txt.grid(row=row, column=1, columnspan=2, sticky="ew", pady=6)
                getters[key] = lambda txt=txt: txt.get("1.0", "end-1c")
            elif kind == "int":
                var = ctk.StringVar(value=str(val if val is not None else 0))
                ctk.CTkEntry(frame, textvariable=var, width=100, height=32).grid(row=row, column=1, sticky="w", pady=6)
                getters[key] = lambda var=var, label=label: self._int(var.get(), label)
            elif kind == "check":
                var = ctk.BooleanVar(value=bool(val))
                ctk.CTkSwitch(frame, text="", variable=var).grid(row=row, column=1, sticky="w", pady=6)
                getters[key] = var.get
            elif kind == "combo":
                choices = opts["choices"]
                labels = [lbl for _, lbl in choices]
                var = ctk.StringVar(value=next((lbl for v, lbl in choices if v == val), labels[0]))
                ctk.CTkOptionMenu(frame, variable=var, values=labels, width=340, height=32,
                                  dynamic_resizing=False).grid(row=row, column=1, sticky="w", pady=6)
                getters[key] = lambda var=var, choices=choices: next(
                    v for v, lbl in choices if lbl == var.get())
            elif kind == "path":
                var = ctk.StringVar(value=val or "")
                ctk.CTkEntry(frame, textvariable=var, height=32).grid(row=row, column=1, sticky="ew", pady=6)
                btns = ctk.CTkFrame(frame, fg_color="transparent")
                btns.grid(row=row, column=2, sticky="w", padx=(8, 0))
                secondary_button(btns, "資料夾…", lambda var=var: self._browse(var, True), width=76
                                 ).pack(side="left")
                secondary_button(btns, "檔案…", lambda var=var: self._browse(var, False), width=64
                                 ).pack(side="left", padx=(6, 0))
                getters[key] = var.get
            elif kind == "password":
                var = ctk.StringVar()
                ctk.CTkEntry(frame, textvariable=var, show="•", height=32,
                             placeholder_text="留空 = 不變更" if self.has_password else "輸入密碼"
                             ).grid(row=row, column=1, sticky="ew", pady=6)
                ctk.CTkLabel(frame, text="✓ 已儲存" if self.has_password else "尚未儲存", font=font(12),
                             text_color=OK if self.has_password else MUTED
                             ).grid(row=row, column=2, sticky="w", padx=(8, 0))
                getters[key] = var.get
            else:
                var = ctk.StringVar(value=val or "")
                ctk.CTkEntry(frame, textvariable=var, height=32, font=font(14, mono=(key == "url"))
                             ).grid(row=row, column=1, columnspan=2, sticky="ew", pady=6)
                getters[key] = var.get
        return getters

    def _browse(self, var, folder: bool) -> None:
        path = (filedialog.askdirectory(parent=self.top) if folder
                else filedialog.askopenfilename(parent=self.top))
        if path:
            var.set(path.replace("/", "\\"))

    @staticmethod
    def _int(text: str, label: str) -> int:
        try:
            n = int(text)
        except ValueError:
            raise ValueError(f"「{label}」必須是整數") from None
        if n < 0:
            raise ValueError(f"「{label}」不能是負數")
        return n

    def _ok(self) -> None:
        code = self.code.get().strip()
        norm = normalize_code(code)
        if not norm:
            return self.error("請輸入代碼")
        if norm in self.other_codes:
            return self.error(f"代碼 {code} 已經被其他指令使用")
        t = self._current_type()
        try:
            values = {k: g() for k, g in self.getters[t].items()}
        except ValueError as e:
            return self.error(str(e))
        password = values.pop("password", None)
        if t == "login" and not password and not self.has_password:
            if not messagebox.askyesno("尚未輸入密碼", "還沒有輸入密碼，仍要儲存嗎？", parent=self.top):
                return
        cmd = {"id": self.cmd["id"], "code": code, "name": self.name.get().strip(), "type": t, **values}
        self.result = (cmd, password or None)
        self.top.destroy()


class TargetDialog(_Dialog):
    def __init__(self, parent, target: dict | None):
        super().__init__(parent, "開啟目標")
        t = target or {"name": "", "type": "url", "template": "https://"}
        self.name = ctk.StringVar(value=t.get("name", ""))
        self.type_label = ctk.StringVar(value=TARGET_TYPES.get(t.get("type"), TARGET_TYPES["url"]))
        self.template = ctk.StringVar(value=t.get("template", ""))
        b = self.body
        self.label(0, "按鈕名稱")
        ctk.CTkEntry(b, textvariable=self.name, height=34).grid(row=0, column=1, sticky="ew", pady=6)
        self.label(1, "類型")
        ctk.CTkSegmentedButton(b, values=list(TARGET_TYPES.values()), variable=self.type_label
                               ).grid(row=1, column=1, sticky="w", pady=6)
        self.label(2, "範本")
        ctk.CTkEntry(b, textvariable=self.template, width=560, height=34, font=font(14, mono=True)
                     ).grid(row=2, column=1, sticky="ew", pady=6)
        hint_label(b, "例：https://erp.example.com/item?no={code}&ver={ext}\n"
                      "　　\\\\server\\share\\{code}\\{text}").grid(row=3, column=1, sticky="w")
        self.finish()

    def _ok(self) -> None:
        if not self.template.get().strip():
            return self.error("請輸入範本")
        typ = next(k for k, v in TARGET_TYPES.items() if v == self.type_label.get())
        self.result = {"name": self.name.get().strip() or TARGET_TYPES[typ], "type": typ,
                       "template": self.template.get().strip()}
        self.top.destroy()


class SettingsWindow:
    TAB_CMD, TAB_RULE, TAB_GEN = "指令", "儲存區規則", "一般"

    def __init__(self, app):
        self.app = app
        self.cfg = clone(app.config)
        self.pw_ops: dict[str, str | None] = {}  # id -> 新密碼；None = 刪除
        win = self.win = ctk.CTkToplevel(app.root)
        prepare_window(win, "KeyboardFairy 設定")
        win.geometry("980x660")
        win.minsize(820, 560)
        win.protocol("WM_DELETE_WINDOW", self.close)

        head = ctk.CTkFrame(win, fg_color="transparent")
        head.pack(fill="x", padx=22, pady=(16, 0))
        ctk.CTkLabel(head, text="✦ KeyboardFairy 設定", font=font(22, "bold")).pack(side="left")

        self.tabs = ctk.CTkTabview(win, corner_radius=12, anchor="nw")
        self.tabs._segmented_button.configure(font=font(14, "bold"), height=34)
        self.tabs.pack(fill="both", expand=True, padx=16, pady=(4, 0))
        self._build_commands(self.tabs.add(self.TAB_CMD))
        self._build_rules(self.tabs.add(self.TAB_RULE))
        self._build_general(self.tabs.add(self.TAB_GEN))

        bar = ctk.CTkFrame(win, fg_color="transparent")
        bar.pack(fill="x", padx=22, pady=(10, 16))
        danger_button(bar, "✕ 結束程式", self._quit_app, width=110).pack(side="left")
        hint_label(bar, f"設定檔：{CONFIG_PATH}").pack(side="left", padx=(14, 0))
        primary_button(bar, "儲存", self._save).pack(side="right")
        secondary_button(bar, "取消", self.close).pack(side="right", padx=8)
        center_on(win)

    def show(self) -> None:
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def close(self) -> None:
        self.win.destroy()
        self.app.settings_win = None

    def _quit_app(self) -> None:
        if messagebox.askyesno("結束 KeyboardFairy", "確定結束？",
                               parent=self.win):
            self.close()
            self.app.quit()

    # ================================================================== commands
    def _build_commands(self, tab) -> None:
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)
        table, self.cmd_tree = make_table(tab, [("code", "代碼", 100, False), ("name", "名稱", 220, False),
                                                ("type", "類型", 140, False), ("detail", "內容", 320, True)])
        table.grid(row=1, column=0, sticky="nsew")
        _button_column(tab, [("＋ 新增", self._cmd_add, "primary"), ("編輯", self._cmd_edit, ""),
                             ("複製", self._cmd_dup, ""), ("上移", lambda: self._cmd_move(-1), ""),
                             ("下移", lambda: self._cmd_move(1), ""), ("刪除", self._cmd_del, "danger")]
                       ).grid(row=1, column=1, sticky="n", padx=(14, 0))
        self.cmd_tree.bind("<Double-1>", lambda e: self._cmd_edit())
        self._cmd_refresh()

    def _cmd_refresh(self, select: int | None = None) -> None:
        _fill(self.cmd_tree, [(c.get("code", ""), c.get("name", ""),
                               COMMAND_TYPES.get(c.get("type"), c.get("type")), command_detail(c))
                              for c in self.cfg["commands"]], select)

    def _codes_except(self, idx: int | None) -> set[str]:
        return {normalize_code(c.get("code", "")) for i, c in enumerate(self.cfg["commands"]) if i != idx}

    def _has_password(self, cmd_id: str) -> bool:
        if cmd_id in self.pw_ops:
            return self.pw_ops[cmd_id] is not None
        return credentials.get_password(cmd_id) is not None

    def _cmd_add(self) -> None:
        dlg = CommandDialog(self.win, None, self._codes_except(None), False)
        if dlg.result:
            cmd, pw = dlg.result
            self.cfg["commands"].append(cmd)
            if pw:
                self.pw_ops[cmd["id"]] = pw
            self._cmd_refresh(len(self.cfg["commands"]) - 1)

    def _cmd_edit(self) -> None:
        i = _index(self.cmd_tree)
        if i is None:
            return
        old = self.cfg["commands"][i]
        dlg = CommandDialog(self.win, old, self._codes_except(i), self._has_password(old["id"]))
        if dlg.result:
            cmd, pw = dlg.result
            self.cfg["commands"][i] = cmd
            if pw:
                self.pw_ops[cmd["id"]] = pw
            elif cmd["type"] != "login" and old.get("type") == "login":
                self.pw_ops[cmd["id"]] = None
            self._cmd_refresh(i)

    def _cmd_dup(self) -> None:
        i = _index(self.cmd_tree)
        if i is None:
            return
        cmd = clone(self.cfg["commands"][i])
        cmd["id"] = new_id()
        codes = self._codes_except(None)
        base, n = cmd["code"], 2
        while normalize_code(f"{base}{n}") in codes:
            n += 1
        cmd["code"] = f"{base}{n}"
        self.cfg["commands"].insert(i + 1, cmd)
        self._cmd_refresh(i + 1)

    def _cmd_del(self) -> None:
        i = _index(self.cmd_tree)
        if i is None:
            return
        c = self.cfg["commands"][i]
        if messagebox.askyesno("刪除指令", f"刪除「{c.get('code')} {c.get('name', '')}」？", parent=self.win):
            self.cfg["commands"].pop(i)
            if c.get("type") == "login":
                self.pw_ops[c["id"]] = None
            self._cmd_refresh(min(i, len(self.cfg["commands"]) - 1))

    def _cmd_move(self, d: int) -> None:
        i, cmds = _index(self.cmd_tree), self.cfg["commands"]
        if i is None or not 0 <= i + d < len(cmds):
            return
        cmds[i], cmds[i + d] = cmds[i + d], cmds[i]
        self._cmd_refresh(i + d)

    # ================================================================== rules
    def _build_rules(self, tab) -> None:
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(tab, fg_color="transparent")
        left.grid(row=0, column=0, sticky="ns", padx=(0, 16), pady=(4, 0))
        left.grid_rowconfigure(0, weight=1)
        rtable, self.rule_tree = make_table(left, [("name", "規則", 150, True)], height=8)
        rtable.grid(row=0, column=0, sticky="ns")
        rb = ctk.CTkFrame(left, fg_color="transparent")
        rb.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        primary_button(rb, "＋", self._rule_add, width=40).pack(side="left")
        secondary_button(rb, "↑", lambda: self._rule_move(-1), width=40).pack(side="left", padx=4)
        secondary_button(rb, "↓", lambda: self._rule_move(1), width=40).pack(side="left")
        danger_button(rb, "刪除", self._rule_del, width=56).pack(side="right")
        self.rule_tree.bind("<<TreeviewSelect>>", lambda e: self._rule_load())

        right = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(1, weight=1)
        self.rule_name = ctk.StringVar()
        self.rule_pattern = ctk.StringVar()
        self._loading = False
        ctk.CTkLabel(right, text="名稱", anchor="w").grid(row=0, column=0, sticky="w", pady=6, padx=(0, 12))
        ctk.CTkEntry(right, textvariable=self.rule_name, height=34).grid(row=0, column=1, sticky="ew", pady=6)
        ctk.CTkLabel(right, text="正規表示式", anchor="w").grid(row=1, column=0, sticky="w", pady=6, padx=(0, 12))
        ctk.CTkEntry(right, textvariable=self.rule_pattern, height=34, font=font(14, mono=True)
                     ).grid(row=1, column=1, sticky="ew", pady=6)
        self.pattern_status = ctk.CTkLabel(right, text="", font=font(12), anchor="w")
        self.pattern_status.grid(row=2, column=1, sticky="w")
        self.rule_name.trace_add("write", lambda *_: self._rule_write("name"))
        self.rule_pattern.trace_add("write", lambda *_: self._rule_write("pattern"))

        section_label(right, "開啟目標").grid(row=3, column=0, columnspan=2, sticky="w", pady=(14, 0))
        tf = ctk.CTkFrame(right, fg_color="transparent")
        tf.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        tf.grid_columnconfigure(0, weight=1)
        ttable, self.target_tree = make_table(tf, [("name", "名稱", 110, False), ("type", "類型", 130, False),
                                                   ("template", "範本", 320, True)], height=4)
        ttable.grid(row=0, column=0, sticky="nsew")
        self.target_tree.bind("<Double-1>", lambda e: self._target_edit())
        _button_column(tf, [("＋ 新增", self._target_add, "primary"), ("編輯", self._target_edit, ""),
                            ("上移", lambda: self._target_move(-1), ""), ("下移", lambda: self._target_move(1), ""),
                            ("刪除", self._target_del, "danger")]).grid(row=0, column=1, sticky="n", padx=(12, 0))

        hint_label(right, "變數：{text} = 整段符合文字　{g1} {g2}… = 第 1、2… 個括號\n"
                          "(?P<名稱>…) 具名群組 → {名稱}　另有 {date} {time} {yyyymmdd}"
                   ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(10, 0))

        section_label(right, "測試").grid(row=7, column=0, columnspan=2, sticky="w", pady=(14, 4))
        test = ctk.CTkFrame(right, fg_color="transparent")
        test.grid(row=8, column=0, columnspan=2, sticky="ew")
        test.grid_columnconfigure(0, weight=1)
        self.test_text = ctk.StringVar(value="123456.SA ABCD1234.01")
        ctk.CTkEntry(test, textvariable=self.test_text, height=34).grid(row=0, column=0, sticky="ew")
        primary_button(test, "測試", self._rule_test, width=72).grid(row=0, column=1, padx=(8, 0))
        self.test_out = ctk.CTkTextbox(test, height=130, font=font(13, mono=True), corner_radius=8,
                                       wrap="none", state="disabled")
        self.test_out.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 4))

        self.cur_rule: int | None = None
        self._rule_refresh(0)

    def _rule_refresh(self, select: int | None = None) -> None:
        rules = self.cfg["capture_rules"]
        sel = None if not rules else min(max(select or 0, 0), len(rules) - 1)
        _fill(self.rule_tree, [(r.get("name") or "(未命名)",) for r in rules], sel)
        self._rule_load()

    def _rule_load(self) -> None:
        self.cur_rule = _index(self.rule_tree)
        rule = self.cfg["capture_rules"][self.cur_rule] if self.cur_rule is not None else {}
        self._loading = True
        self.rule_name.set(rule.get("name", ""))
        self.rule_pattern.set(rule.get("pattern", ""))
        self._loading = False
        self._check_pattern()
        self._target_refresh()

    def _rule_write(self, key: str) -> None:
        if self._loading or self.cur_rule is None:
            return
        rule = self.cfg["capture_rules"][self.cur_rule]
        rule[key] = (self.rule_name if key == "name" else self.rule_pattern).get()
        if key == "name":
            self.rule_tree.item(str(self.cur_rule), values=(rule["name"] or "(未命名)",))
        else:
            self._check_pattern()

    def _check_pattern(self) -> None:
        if self.cur_rule is None:
            self.pattern_status.configure(text="← 先新增一條規則", text_color=MUTED)
            return
        try:
            rx = re.compile(self.rule_pattern.get())
            names = list(rx.groupindex)
            extra = f"　具名變數：{'  '.join('{' + n + '}' for n in names)}" if names else ""
            self.pattern_status.configure(text=f"✓ 正確，{rx.groups} 個群組{extra}", text_color=OK)
        except re.error as e:
            self.pattern_status.configure(text=f"✗ {e}", text_color=ERROR)

    def _rule_add(self) -> None:
        names = {r.get("name") for r in self.cfg["capture_rules"]}
        n = 1
        while f"規則{n}" in names:
            n += 1
        self.cfg["capture_rules"].append({"name": f"規則{n}", "pattern": r"\b(?P<code>[A-Za-z0-9]{6,12})\.(?P<ext>[A-Za-z0-9]{2})\b",
                                          "targets": []})
        self._rule_refresh(len(self.cfg["capture_rules"]) - 1)

    def _rule_del(self) -> None:
        i = self.cur_rule
        if i is None:
            return
        r = self.cfg["capture_rules"][i]
        if messagebox.askyesno("刪除規則", f"刪除規則「{r.get('name')}」？", parent=self.win):
            self.cfg["capture_rules"].pop(i)
            self._rule_refresh(i)

    def _rule_move(self, d: int) -> None:
        i, rules = self.cur_rule, self.cfg["capture_rules"]
        if i is None or not 0 <= i + d < len(rules):
            return
        rules[i], rules[i + d] = rules[i + d], rules[i]
        self._rule_refresh(i + d)

    def _targets(self) -> list[dict] | None:
        return None if self.cur_rule is None else self.cfg["capture_rules"][self.cur_rule]["targets"]

    def _target_refresh(self, select: int | None = None) -> None:
        _fill(self.target_tree, [(t.get("name", ""), TARGET_TYPES.get(t.get("type"), ""), t.get("template", ""))
                                 for t in self._targets() or []], select)

    def _target_add(self) -> None:
        targets = self._targets()
        if targets is None:
            return
        dlg = TargetDialog(self.win, None)
        if dlg.result:
            targets.append(dlg.result)
            self._target_refresh(len(targets) - 1)

    def _target_edit(self) -> None:
        targets, i = self._targets(), _index(self.target_tree)
        if targets is None or i is None:
            return
        dlg = TargetDialog(self.win, targets[i])
        if dlg.result:
            targets[i] = dlg.result
            self._target_refresh(i)

    def _target_del(self) -> None:
        targets, i = self._targets(), _index(self.target_tree)
        if targets is not None and i is not None:
            targets.pop(i)
            self._target_refresh(min(i, len(targets) - 1))

    def _target_move(self, d: int) -> None:
        targets, i = self._targets(), _index(self.target_tree)
        if targets is None or i is None or not 0 <= i + d < len(targets):
            return
        targets[i], targets[i + d] = targets[i + d], targets[i]
        self._target_refresh(i + d)

    def _rule_test(self) -> None:
        lines = []
        if self.cur_rule is None:
            lines.append("沒有規則")
        else:
            rule = self.cfg["capture_rules"][self.cur_rule]
            try:
                matches = list(re.finditer(rule["pattern"], self.test_text.get()))
            except re.error as e:
                matches, lines = [], [f"正規表示式錯誤：{e}"]
            if not matches and not lines:
                lines.append("沒有符合的文字")
            for m in matches:
                values = builtin_values()
                values.update(match_vars(m))
                lines.append(f"● {m.group(0)}　" +
                             "  ".join(f"{{{k}}}={v}" for k, v in match_vars(m).items()))
                for tg in rule["targets"]:
                    out = expand(tg["template"], values, url_encode=(tg.get("type") == "url"))
                    lines.append(f"    {tg.get('name', '')} → {out}")
        self.test_out.configure(state="normal")
        self.test_out.delete("1.0", "end")
        self.test_out.insert("1.0", "\n".join(lines))
        self.test_out.configure(state="disabled")

    # ================================================================== general
    def _build_general(self, tab) -> None:
        g = self.cfg["general"]
        page = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        page.pack(fill="both", expand=True)
        page.grid_columnconfigure(1, weight=1)
        row = 0

        def card(title: str, hint: str = ""):
            nonlocal row
            section_label(page, title).grid(row=row, column=0, columnspan=2, sticky="w", pady=(10 if row else 4, 2))
            row += 1
            if hint:
                hint_label(page, hint).grid(row=row, column=0, columnspan=2, sticky="w")
                row += 1
            box = ctk.CTkFrame(page, fg_color=CARD, corner_radius=12)
            box.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(6, 4))
            box.grid_columnconfigure(1, weight=1)
            row += 1
            return box

        box = card("快捷鍵", "格式：ctrl+alt+c、ctrl+shift+f1；留空 = 停用")
        self.hk_vars = {}
        for r, (key, label) in enumerate((("hotkey_launcher", "指令面板"),
                                          ("hotkey_capture", "擷取反白文字到儲存區"),
                                          ("hotkey_storage", "開啟儲存區"))):
            ctk.CTkLabel(box, text=label, anchor="w", width=200).grid(row=r, column=0, sticky="w", padx=16, pady=8)
            var = self.hk_vars[key] = ctk.StringVar(value=g.get(key, ""))
            ctk.CTkEntry(box, textvariable=var, width=220, height=34, font=font(14, mono=True)
                         ).grid(row=r, column=1, sticky="w", pady=8)

        box = card("行為")
        self.bool_vars = {}
        for r, (key, label) in enumerate((
                ("launcher_auto_run", "代碼唯一相符時自動執行"),
                ("restore_clipboard", "使用剪貼簿後還原原本內容"),
                ("open_storage_on_capture", "擷取後自動開啟儲存區視窗"),
                ("show_notifications", "顯示右下角通知"))):
            var = self.bool_vars[key] = ctk.BooleanVar(value=bool(g.get(key)))
            ctk.CTkSwitch(box, text=label, variable=var).grid(row=r, column=0, columnspan=2, sticky="w",
                                                               padx=16, pady=8)
        self.int_vars = {}
        for r, (key, label) in enumerate((("paste_restore_delay_ms", "貼上後多久還原剪貼簿 (ms)"),
                                          ("storage_max_items", "儲存區最多保留筆數")), start=4):
            ctk.CTkLabel(box, text=label, anchor="w", width=200).grid(row=r, column=0, sticky="w", padx=16, pady=8)
            var = self.int_vars[key] = ctk.StringVar(value=str(g.get(key)))
            ctk.CTkEntry(box, textvariable=var, width=100, height=32).grid(row=r, column=1, sticky="w", pady=8)

        box = card("外觀與啟動")
        ctk.CTkLabel(box, text="外觀", anchor="w", width=200).grid(row=0, column=0, sticky="w", padx=16, pady=8)
        self.appearance = ctk.StringVar(value=dict(APPEARANCE).get(g.get("appearance", "system"), "跟隨系統"))
        ctk.CTkSegmentedButton(box, values=[lbl for _, lbl in APPEARANCE], variable=self.appearance
                               ).grid(row=0, column=1, sticky="w", pady=8)
        self.startup_var = ctk.BooleanVar(value=startup.is_enabled())
        ctk.CTkSwitch(box, text="Windows 登入時自動啟動", variable=self.startup_var
                      ).grid(row=1, column=0, columnspan=2, sticky="w", padx=16, pady=8)
        if not credentials.available():
            ctk.CTkLabel(page, text="⚠ 沒有安裝 keyring，無法儲存帳密指令的密碼", text_color=ERROR
                         ).grid(row=row, column=0, columnspan=2, sticky="w", pady=(10, 0))

    # ================================================================== save
    def _save(self) -> None:
        g = self.cfg["general"]
        seen = {}
        for key, var in self.hk_vars.items():
            text = var.get().strip().lower()
            if text:
                try:
                    parsed = winapi.parse_hotkey(text)
                except ValueError as e:
                    self.tabs.set(self.TAB_GEN)
                    return messagebox.showerror("快捷鍵錯誤", str(e), parent=self.win)
                if parsed in seen:
                    self.tabs.set(self.TAB_GEN)
                    return messagebox.showerror("快捷鍵錯誤", f"快捷鍵重複：{text}", parent=self.win)
                seen[parsed] = key
            g[key] = text
        for key, var in self.int_vars.items():
            try:
                g[key] = max(0, int(var.get()))
            except ValueError:
                self.tabs.set(self.TAB_GEN)
                return messagebox.showerror("輸入錯誤", "請輸入整數", parent=self.win)
        g["storage_max_items"] = max(1, g["storage_max_items"])
        for key, var in self.bool_vars.items():
            g[key] = var.get()
        g["appearance"] = next(v for v, lbl in APPEARANCE if lbl == self.appearance.get())
        for i, r in enumerate(self.cfg["capture_rules"]):
            try:
                re.compile(r.get("pattern", ""))
            except re.error as e:
                self.tabs.set(self.TAB_RULE)
                self.rule_tree.selection_set(str(i))
                return messagebox.showerror("正規表示式錯誤", f"規則「{r.get('name')}」：{e}", parent=self.win)

        try:
            for cmd_id, pw in self.pw_ops.items():
                if pw is None:
                    credentials.delete_password(cmd_id)
                else:
                    credentials.set_password(cmd_id, pw)
        except Exception as e:
            return messagebox.showerror("儲存密碼失敗", str(e), parent=self.win)
        self.pw_ops.clear()

        try:
            startup.set_enabled(self.startup_var.get())
        except OSError as e:
            messagebox.showwarning("開機啟動", f"無法設定開機啟動：{e}", parent=self.win)

        self.app.apply_config(self.cfg, parent=self.win)
        self.close()
