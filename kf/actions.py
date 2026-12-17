"""執行指令（在背景 worker 執行緒中跑，可以 sleep）。"""
from __future__ import annotations

import logging
import os
import time
import webbrowser

import pyperclip

from . import credentials, winapi
from .config import COMMAND_TYPES
from .rules import builtin_values, expand, resolve_item

log = logging.getLogger(__name__)


def _retry(fn, *args, tries: int = 5):
    for i in range(tries):
        try:
            return fn(*args)
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(0.05)


class ActionRunner:
    def __init__(self, app):
        self.app = app

    @property
    def general(self) -> dict:
        return self.app.config["general"]

    # ------------------------------------------------------------------ clipboard
    def read_clipboard(self) -> str:
        try:
            return _retry(pyperclip.paste) or ""
        except Exception:
            log.exception("讀取剪貼簿失敗")
            return ""

    def write_clipboard(self, text: str) -> None:
        _retry(pyperclip.copy, text)

    def get_selection(self, timeout: float = 0.8) -> str:
        """送出 Ctrl+C 取得目前反白的文字，之後還原剪貼簿。沒有反白時回傳 ''。"""
        seq = winapi.clipboard_seq()
        old = self.read_clipboard()
        winapi.press_combo("ctrl", "c")
        end = time.time() + timeout
        while winapi.clipboard_seq() == seq:
            if time.time() > end:
                return ""
            time.sleep(0.02)
        time.sleep(0.03)
        text = self.read_clipboard()
        if self.general["restore_clipboard"] and old:
            self.write_clipboard(old)
        return text

    def paste_text(self, text: str) -> None:
        old = self.read_clipboard()
        self.write_clipboard(text)
        time.sleep(0.05)
        winapi.press_combo("ctrl", "v")
        if self.general["restore_clipboard"] and old:
            time.sleep(max(100, int(self.general["paste_restore_delay_ms"])) / 1000)
            self.write_clipboard(old)

    # ------------------------------------------------------------------ helpers
    def _values(self) -> object:
        v = builtin_values()
        v["clipboard"] = self.read_clipboard
        v["selection"] = self.get_selection
        return v

    def _open_path(self, raw: str) -> None:
        path = os.path.expandvars(raw.strip().strip('"'))
        if not path:
            self.app.notify("路徑是空的")
            return
        if not os.path.exists(path):
            self.app.notify(f"找不到路徑：{path}")
            return
        os.startfile(path)

    # ------------------------------------------------------------------ commands
    def run_command(self, cmd: dict) -> None:
        winapi.wait_keys_released()
        time.sleep(0.08)  # 等目標視窗拿回焦點
        t = cmd.get("type")
        label = cmd.get("name") or cmd.get("code")
        log.info("執行指令 %s (%s)", cmd.get("code"), t)

        if t == "paste_text":
            text = expand(cmd.get("text", ""), self._values())
            if cmd.get("mode") == "type":
                winapi.type_text(text, int(cmd.get("delay_ms", 10)), "unicode")
            else:
                self.paste_text(text)

        elif t == "open_folder":
            self._open_path(expand(cmd.get("path", ""), self._values()))

        elif t == "open_url":
            webbrowser.open(expand(cmd.get("url", ""), self._values(), url_encode=True))

        elif t == "selection_to_url":
            values = self._values()
            sel = values.resolve("selection").strip()
            if not sel:
                self.app.notify("沒有偵測到反白文字")
                return
            values["selection"] = sel
            webbrowser.open(expand(cmd.get("url", ""), values, url_encode=True))

        elif t == "login":
            self._login(cmd, label)

        else:
            self.app.notify(f"不支援的指令類型：{COMMAND_TYPES.get(t, t)}")

    def _login(self, cmd: dict, label: str) -> None:
        password = credentials.get_password(cmd["id"])
        if password is None:
            self.app.notify(f"「{label}」尚未設定密碼，請到設定中輸入")
            return
        delay = int(cmd.get("delay_ms", 30))
        mode = cmd.get("mode", "unicode")
        time.sleep(max(0, int(cmd.get("start_delay_ms", 150))) / 1000)
        username = cmd.get("username", "")
        if username:
            winapi.type_text(username, delay, mode)
            between = cmd.get("between", "tab")
            if between in ("tab", "enter"):
                time.sleep(0.05)
                winapi.press_combo(between)
                time.sleep(0.15)
        winapi.type_text(password, delay, mode)
        if cmd.get("submit"):
            time.sleep(0.05)
            winapi.press_combo("enter")

    # ------------------------------------------------------------------ storage
    def capture_selection(self) -> None:
        winapi.wait_keys_released()
        time.sleep(0.05)
        text = self.get_selection()
        if not text.strip():
            self.app.notify("沒有偵測到反白文字")
            return
        added = self.app.storage.add_from_text(text, self.app.config["capture_rules"])
        if not added:
            preview = text.strip().replace("\n", " ")[:40]
            self.app.notify(f"反白內容沒有符合規則的文字：{preview}")
            return
        self.app.notify("已加入儲存區：" + "、".join(added[:5]) + ("…" if len(added) > 5 else ""))
        self.app.call_ui(self.app.on_storage_changed)
        if self.general["open_storage_on_capture"]:
            self.app.call_ui(self.app.show_storage)

    def open_target(self, item: dict, target: dict) -> None:
        _, match = resolve_item(item["text"], item.get("rule", ""), self.app.config["capture_rules"])
        values = builtin_values()
        values.update(match)
        tpl = target.get("template", "")
        if target.get("type") == "folder":
            self._open_path(expand(tpl, values))
        else:
            webbrowser.open(expand(tpl, values, url_encode=True))
