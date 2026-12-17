"""主程式：系統匣、快捷鍵、UI 與背景 worker 的協調。"""
from __future__ import annotations

import ctypes
import logging
import os
import queue
import sys
import threading
import tkinter as tk
from logging.handlers import RotatingFileHandler
from tkinter import messagebox

import customtkinter as ctk

from . import __version__, startup, winapi
from .actions import ActionRunner
from .config import APP_DIR, APP_NAME, LOG_PATH, STORAGE_PATH, load_config, save_config
from .storage import Storage
from .ui_common import ICON_PATH, setup_theme, style_tables
from .ui_launcher import Launcher

log = logging.getLogger("kf")

HOTKEY_LABELS = {"launcher": "指令面板", "capture": "擷取反白", "storage": "開啟儲存區"}


class App:
    def __init__(self):
        self.config = load_config()
        self.storage = Storage(STORAGE_PATH, self.config["general"]["storage_max_items"])
        _ensure_ico()
        setup_theme(self.config["general"].get("appearance", "system"))
        self.root = ctk.CTk()
        self.root.withdraw()
        self.root.title(APP_NAME)
        self.root.report_callback_exception = self._tk_error
        style_tables(self.root)

        self.ui_queue: queue.Queue = queue.Queue()
        self.work_queue: queue.Queue = queue.Queue()
        self.runner = ActionRunner(self)
        self.launcher = Launcher(self)
        self.storage_win = None
        self.settings_win = None
        self.hotkeys: winapi.HotkeyListener | None = None
        self.icon = None

        threading.Thread(target=self._worker, daemon=True, name="worker").start()
        self._start_tray()
        self._start_hotkeys()
        self.root.after(30, self._pump)

    # ------------------------------------------------------------------ threading
    def call_ui(self, fn) -> None:
        """從任何執行緒排程到 Tk 主執行緒執行。"""
        self.ui_queue.put(fn)

    def submit(self, fn) -> None:
        """排到背景 worker 執行（可 sleep、送按鍵）。"""
        self.work_queue.put(fn)

    def _pump(self) -> None:
        while True:
            try:
                fn = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception:
                log.exception("UI 工作失敗")
        self.root.after(30, self._pump)

    def _worker(self) -> None:
        while True:
            fn = self.work_queue.get()
            if fn is None:
                return
            try:
                fn()
            except Exception as e:
                log.exception("背景工作失敗")
                self.notify(f"執行失敗：{e}")

    def _tk_error(self, exc, val, tb) -> None:
        log.error("Tk 例外", exc_info=(exc, val, tb))

    # ------------------------------------------------------------------ hotkeys
    def _start_hotkeys(self, parent=None) -> None:
        if self.hotkeys:
            self.hotkeys.stop()
        g = self.config["general"]
        self.hotkeys = winapi.HotkeyListener({"launcher": g["hotkey_launcher"],
                                              "capture": g["hotkey_capture"],
                                              "storage": g["hotkey_storage"]}, self.on_hotkey)
        self.hotkeys.start()
        self.hotkeys.ready.wait(3)
        if self.hotkeys.failed:
            msg = "\n".join(f"{HOTKEY_LABELS.get(n, n)}（{hk}）：{why}" for n, hk, why in self.hotkeys.failed)
            log.warning("快捷鍵註冊失敗：%s", msg)
            messagebox.showwarning(APP_NAME, f"以下快捷鍵無法使用，請到設定更換：\n\n{msg}",
                                   parent=parent or self.root)

    def on_hotkey(self, name: str) -> None:  # hotkey thread
        if name == "launcher":
            hwnd = winapi.get_foreground()
            self.call_ui(lambda: self.launcher.show(hwnd))
        elif name == "capture":
            self.submit(self.runner.capture_selection)
        elif name == "storage":
            self.call_ui(self.show_storage)

    def run_command_in(self, hwnd, cmd: dict) -> None:
        """（Tk 執行緒）把焦點還給原視窗，再於背景執行指令。"""
        winapi.force_foreground(hwnd)
        self.submit(lambda: self.runner.run_command(cmd))

    # ------------------------------------------------------------------ windows
    def show_storage(self) -> None:
        from .ui_storage import StorageWindow
        if self.storage_win is None:
            self.storage_win = StorageWindow(self)
        self.storage_win.show()

    def on_storage_changed(self) -> None:
        if self.storage_win is not None:
            self.storage_win.refresh()

    def show_settings(self) -> None:
        from .ui_settings import SettingsWindow
        if self.settings_win is None:
            self.settings_win = SettingsWindow(self)
        self.settings_win.show()

    def apply_config(self, cfg: dict, parent=None) -> None:
        save_config(cfg)
        self.config = cfg
        ctk.set_appearance_mode(cfg["general"].get("appearance", "system"))
        style_tables(self.root)
        self.storage.max_items = cfg["general"]["storage_max_items"]
        self._start_hotkeys(parent)
        self.on_storage_changed()
        self.notify("設定已儲存")

    # ------------------------------------------------------------------ tray
    def notify(self, message: str, title: str = APP_NAME) -> None:
        log.info("通知：%s", message)
        if not self.config["general"].get("show_notifications", False):
            return
        if self.icon is not None:
            try:
                self.icon.notify(message[:250], title)
            except Exception:
                log.exception("通知失敗")

    def _start_tray(self) -> None:
        try:
            import pystray
        except ImportError:
            log.warning("沒有 pystray，不顯示系統匣圖示")
            return
        ui = self.call_ui
        menu = pystray.Menu(
            pystray.MenuItem("儲存區", lambda i, it: ui(self.show_storage), default=True),
            pystray.MenuItem("設定", lambda i, it: ui(self.show_settings)),
            pystray.MenuItem("開啟程式資料夾", lambda i, it: os.startfile(APP_DIR)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Windows 登入時自動啟動", lambda i, it: self._toggle_startup(),
                             checked=lambda it: startup.is_enabled()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("✕ 結束 KeyboardFairy", lambda i, it: ui(self.quit)),
        )
        tip = f"{APP_NAME} {__version__}"
        self.icon = pystray.Icon(APP_NAME, _make_icon(), tip[:120], menu)
        self.icon.run_detached()

    def _toggle_startup(self) -> None:
        try:
            startup.set_enabled(not startup.is_enabled())
        except OSError as e:
            self.notify(f"無法設定開機啟動：{e}")

    def quit(self) -> None:
        log.info("結束")
        if self.hotkeys:
            self.hotkeys.stop()
        if self.icon is not None:
            self.icon.stop()
        self.work_queue.put(None)
        self.root.quit()

    def run(self) -> None:
        g = self.config["general"]
        self.notify(f"已在背景執行：{g['hotkey_launcher']} 開啟指令面板，{g['hotkey_capture']} 擷取反白")
        self.root.mainloop()
        self.root.destroy()


def _make_icon():
    from PIL import Image, ImageDraw, ImageFont
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, size - 3, size - 3), radius=14, fill=(108, 76, 196))
    try:
        font = ImageFont.truetype("segoeuib.ttf", 40)
    except OSError:
        font = ImageFont.load_default()
    d.text((size / 2, size / 2 + 1), "K", font=font, fill="white", anchor="mm")
    d.polygon([(50, 8), (53, 14), (59, 16), (53, 18), (50, 24), (47, 18), (41, 16), (47, 14)],
              fill=(255, 221, 87))
    return img


def _ensure_ico() -> None:
    if not ICON_PATH.exists():
        try:
            _make_icon().save(ICON_PATH, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64)])
        except Exception:
            log.exception("建立圖示失敗")


def _setup_logging() -> None:
    handler = RotatingFileHandler(LOG_PATH, maxBytes=512_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if sys.stderr is not None:
        root.addHandler(logging.StreamHandler())


def main() -> None:
    _setup_logging()
    mutex = winapi.acquire_single_instance(f"Local\\{APP_NAME}_SingleInstance")
    if mutex is None:
        r = tk.Tk()
        r.withdraw()
        messagebox.showinfo(APP_NAME, "KeyboardFairy 已經在執行中。")
        r.destroy()
        return
    try:
        App().run()
    except Exception:
        log.exception("程式錯誤")
        raise
