"""設定檔讀寫與預設值。"""
from __future__ import annotations

import copy
import json
import os
import re
import uuid
from pathlib import Path

APP_NAME = "KeyboardFairy"
APP_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = APP_DIR / "config.json"
STORAGE_PATH = APP_DIR / "storage.json"
LOG_PATH = APP_DIR / "keyboard_fairy.log"

COMMAND_TYPES = {
    "paste_text": "貼上文字",
    "open_folder": "開啟資料夾/檔案",
    "open_url": "開啟網址",
    "login": "輸入帳密",
    "selection_to_url": "反白文字→網址",
}

TYPE_DEFAULTS = {
    "paste_text": {"text": "", "mode": "paste", "delay_ms": 10},
    "open_folder": {"path": ""},
    "open_url": {"url": "https://"},
    "login": {"username": "", "between": "tab", "submit": True, "delay_ms": 30,
              "start_delay_ms": 150, "mode": "unicode"},
    "selection_to_url": {"url": "https://www.google.com/search?q={selection}"},
}

TARGET_TYPES = {"url": "開啟網址", "folder": "開啟資料夾/檔案"}

DEFAULT_GENERAL = {
    "hotkey_launcher": "ctrl+alt+c",
    "hotkey_capture": "ctrl+alt+a",
    "hotkey_storage": "ctrl+alt+q",
    "show_notifications": False,
    "launcher_auto_run": True,
    "restore_clipboard": True,
    "paste_restore_delay_ms": 400,
    "open_storage_on_capture": False,
    "storage_max_items": 300,
    "appearance": "system",
}


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def normalize_code(code: str) -> str:
    """'R -> A -> 13' / 'r a 13' / 'RA13' 都視為 'RA13'。"""
    return re.sub(r"[\s\-–>→_]+", "", code or "").upper()


def default_config() -> dict:
    return {
        "general": dict(DEFAULT_GENERAL),
        "commands": [
            {"id": new_id(), "code": "RA13", "name": "範例：貼上一段文字", "type": "paste_text",
             "text": "這是 RA13 的範例文字，今天是 {date}。\n請到「設定」修改。", "mode": "paste", "delay_ms": 10},
            {"id": new_id(), "code": "F1", "name": "下載資料夾", "type": "open_folder",
             "path": r"%USERPROFILE%\Downloads"},
            {"id": new_id(), "code": "G", "name": "用 Google 搜尋反白文字", "type": "selection_to_url",
             "url": "https://www.google.com/search?q={selection}"},
            {"id": new_id(), "code": "L1", "name": "範例：輸入帳密", "type": "login",
             **TYPE_DEFAULTS["login"], "username": "my_account"},
        ],
        "capture_rules": [
            {"name": "料號", "pattern": r"\b(?P<code>[A-Za-z0-9]{6,12})\.(?P<ext>[A-Za-z0-9]{2})\b",
             "targets": [
                 {"name": "搜尋", "type": "url", "template": "https://www.google.com/search?q={code}.{ext}"},
                 {"name": "資料夾", "type": "folder", "template": r"%USERPROFILE%\Documents\{code}"},
             ]},
        ],
    }


def _merge(cfg: dict) -> dict:
    base = default_config()
    cfg.setdefault("general", {})
    for k, v in base["general"].items():
        cfg["general"].setdefault(k, v)
    cfg.setdefault("commands", [])
    cfg.setdefault("capture_rules", [])
    for c in cfg["commands"]:
        c.setdefault("id", new_id())
        c.setdefault("code", "")
        c.setdefault("name", "")
        c.setdefault("type", "paste_text")
        for k, v in TYPE_DEFAULTS.get(c["type"], {}).items():
            c.setdefault(k, v)
    for r in cfg["capture_rules"]:
        r.setdefault("name", "規則")
        r.setdefault("pattern", "")
        r.setdefault("targets", [])
    return cfg


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        cfg = default_config()
        save_config(cfg)
        return cfg
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return _merge(json.load(f))


def save_config(cfg: dict) -> None:
    write_json(CONFIG_PATH, cfg)


def write_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def clone(cfg: dict) -> dict:
    return copy.deepcopy(cfg)
