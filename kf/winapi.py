"""Win32 helpers (ctypes): global hotkeys, keyboard injection, focus, clipboard sequence."""
from __future__ import annotations

import ctypes
import logging
import threading
import time
from ctypes import wintypes

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

ULONG_PTR = ctypes.c_size_t

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
SW_RESTORE = 9
VK_SHIFT, VK_CAPITAL = 0x10, 0x14


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.BringWindowToTop.argtypes = (wintypes.HWND,)
user32.IsWindow.argtypes = (wintypes.HWND,)
user32.IsIconic.argtypes = (wintypes.HWND,)
user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.AttachThreadInput.argtypes = (wintypes.DWORD, wintypes.DWORD, wintypes.BOOL)
user32.AttachThreadInput.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetKeyState.argtypes = (ctypes.c_int,)
user32.GetKeyState.restype = ctypes.c_short
user32.VkKeyScanW.argtypes = (wintypes.WCHAR,)
user32.VkKeyScanW.restype = ctypes.c_short
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
user32.GetMessageW.restype = wintypes.BOOL
user32.PostThreadMessageW.argtypes = (wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
kernel32.GetCurrentThreadId.restype = wintypes.DWORD
kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
kernel32.CreateMutexW.restype = wintypes.HANDLE

# --------------------------------------------------------------------------- keys

VK = {
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B,
    "tab": 0x09, "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B,
    "space": 0x20, "backspace": 0x08, "delete": 0x2E, "insert": 0x2D,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
}
VK.update({f"f{i}": 0x6F + i for i in range(1, 25)})
EXTENDED_VKS = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28}
HOTKEY_MODS = {"ctrl": MOD_CONTROL, "control": MOD_CONTROL, "alt": MOD_ALT,
               "shift": MOD_SHIFT, "win": MOD_WIN}


def vk_from_name(name: str) -> int:
    n = name.strip().lower()
    if n in VK:
        return VK[n]
    if len(n) == 1 and n.isascii() and n.isalnum():
        return ord(n.upper())
    raise ValueError(f"不認得的按鍵：{name}")


def parse_hotkey(text: str) -> tuple[int, int]:
    """'ctrl+alt+c' -> (modifiers, vk)."""
    parts = [p for p in text.lower().replace(" ", "").split("+") if p]
    mods, key = 0, None
    for p in parts:
        if p in HOTKEY_MODS:
            mods |= HOTKEY_MODS[p]
        elif key is None:
            key = vk_from_name(p)
        else:
            raise ValueError(f"快捷鍵只能有一個主按鍵：{text}")
    if key is None:
        raise ValueError(f"快捷鍵缺少主按鍵：{text}")
    if not mods:
        raise ValueError(f"快捷鍵至少要有一個 ctrl / alt / shift / win：{text}")
    return mods, key


def _kbd(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.u.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
    return inp


def _send(inputs: list[INPUT]) -> None:
    if not inputs:
        return
    arr = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        log.warning("SendInput 只送出 %s/%s（目標視窗可能是系統管理員權限）", sent, len(inputs))


def _vk_events(vk: int, up: bool) -> INPUT:
    flags = KEYEVENTF_KEYUP if up else 0
    if vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    return _kbd(vk=vk, flags=flags)


def press_combo(*names: str) -> None:
    """press_combo('ctrl', 'v')"""
    vks = [vk_from_name(n) for n in names]
    _send([_vk_events(v, False) for v in vks] + [_vk_events(v, True) for v in reversed(vks)])


def _type_unicode(ch: str) -> None:
    events = []
    data = ch.encode("utf-16-le")
    for i in range(0, len(data), 2):
        unit = int.from_bytes(data[i:i + 2], "little")
        events.append(_kbd(scan=unit, flags=KEYEVENTF_UNICODE))
        events.append(_kbd(scan=unit, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
    _send(events)


def _type_vk(ch: str) -> bool:
    res = user32.VkKeyScanW(ch)
    if res == -1:
        return False
    vk, state = res & 0xFF, (res >> 8) & 0xFF
    if state & ~1:  # needs ctrl/alt (AltGr) -> let unicode handle it
        return False
    need_shift = bool(state & 1)
    if ch.isalpha() and (user32.GetKeyState(VK_CAPITAL) & 1):
        need_shift = not need_shift
    events = []
    if need_shift:
        events.append(_vk_events(VK_SHIFT, False))
    events += [_vk_events(vk, False), _vk_events(vk, True)]
    if need_shift:
        events.append(_vk_events(VK_SHIFT, True))
    _send(events)
    return True


def type_text(text: str, delay_ms: int = 0, mode: str = "unicode") -> None:
    """逐字輸入。mode='unicode' 不受輸入法 / CapsLock 影響；mode='vk' 模擬實體按鍵。"""
    delay = max(0, delay_ms) / 1000
    for ch in text:
        if ch == "\r":
            continue
        if ch == "\n":
            press_combo("enter")
        elif ch == "\t":
            press_combo("tab")
        elif not (mode == "vk" and ch.isascii() and _type_vk(ch)):
            _type_unicode(ch)
        if delay:
            time.sleep(delay)


def wait_keys_released(timeout: float = 2.0) -> bool:
    """等使用者放開所有鍵盤按鍵（避免 ctrl/alt 還按著就送出按鍵）。"""
    end = time.time() + timeout
    keys = range(0x08, 0xFF)
    while time.time() < end:
        if not any(user32.GetAsyncKeyState(k) & 0x8000 for k in keys):
            return True
        time.sleep(0.02)
    log.info("等待放開按鍵逾時，繼續執行")
    return False


# --------------------------------------------------------------------------- windows

def get_foreground() -> int | None:
    return user32.GetForegroundWindow()


def force_foreground(hwnd: int | None) -> bool:
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    fg = user32.GetForegroundWindow()
    cur_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = False
    if fg_tid and fg_tid != cur_tid:
        attached = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
    try:
        user32.BringWindowToTop(hwnd)
        ok = bool(user32.SetForegroundWindow(hwnd))
    finally:
        if attached:
            user32.AttachThreadInput(cur_tid, fg_tid, False)
    return ok


def get_window_rect(hwnd: int | None) -> tuple[int, int, int, int] | None:
    if not hwnd or not user32.IsWindow(hwnd) or user32.IsIconic(hwnd):
        return None
    r = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return r.left, r.top, r.right, r.bottom


def clipboard_seq() -> int:
    return user32.GetClipboardSequenceNumber()


def acquire_single_instance(name: str):
    """回傳 mutex handle；已有執行中的實例時回傳 None。"""
    handle = kernel32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return handle


# --------------------------------------------------------------------------- hotkeys

class HotkeyListener(threading.Thread):
    """在專屬執行緒用 RegisterHotKey 註冊全域快捷鍵，觸發時呼叫 callback(name)。"""

    def __init__(self, bindings: dict[str, str], callback):
        super().__init__(daemon=True, name="hotkeys")
        self.bindings = bindings
        self.callback = callback
        self.failed: list[tuple[str, str, str]] = []  # (name, hotkey, reason)
        self.ready = threading.Event()
        self._tid = 0

    def run(self) -> None:
        self._tid = kernel32.GetCurrentThreadId()
        ids: dict[int, str] = {}
        for i, (name, hk) in enumerate(self.bindings.items(), start=1):
            if not hk or not hk.strip():
                continue
            try:
                mods, vk = parse_hotkey(hk)
            except ValueError as e:
                self.failed.append((name, hk, str(e)))
                continue
            if user32.RegisterHotKey(None, i, mods | MOD_NOREPEAT, vk):
                ids[i] = name
            else:
                self.failed.append((name, hk, "已被其他程式占用"))
        self.ready.set()

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and msg.wParam in ids:
                try:
                    self.callback(ids[msg.wParam])
                except Exception:
                    log.exception("hotkey callback failed")
        for i in ids:
            user32.UnregisterHotKey(None, i)

    def stop(self) -> None:
        self.ready.wait(2)
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        self.join(2)
