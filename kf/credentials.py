"""密碼存放在 Windows 認證管理員（keyring），不寫進 config.json。"""
from __future__ import annotations

import logging

from .config import APP_NAME

log = logging.getLogger(__name__)

try:
    import keyring
except ImportError:  # pragma: no cover
    keyring = None


def available() -> bool:
    return keyring is not None


def get_password(cmd_id: str) -> str | None:
    if keyring is None:
        return None
    try:
        return keyring.get_password(APP_NAME, cmd_id)
    except Exception:
        log.exception("讀取密碼失敗")
        return None


def set_password(cmd_id: str, password: str) -> None:
    if keyring is None:
        raise RuntimeError("沒有安裝 keyring，無法儲存密碼")
    keyring.set_password(APP_NAME, cmd_id, password)


def delete_password(cmd_id: str) -> None:
    if keyring is None:
        return
    try:
        keyring.delete_password(APP_NAME, cmd_id)
    except Exception:
        pass  # 本來就沒有
