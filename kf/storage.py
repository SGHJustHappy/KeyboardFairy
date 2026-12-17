"""儲存區（Ctrl+Alt+A 擷取的項目）。"""
from __future__ import annotations

import datetime as _dt
import json
import logging
import threading
from pathlib import Path

from .config import write_json
from .rules import find_matches

log = logging.getLogger(__name__)


class Storage:
    def __init__(self, path: Path, max_items: int = 300):
        self.path = Path(path)
        self.max_items = max_items
        self.lock = threading.RLock()
        self.items: list[dict] = []
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            self.items = [d for d in data if isinstance(d, dict) and d.get("text")]
        except Exception:
            log.exception("讀取儲存區失敗")

    def save(self) -> None:
        with self.lock:
            write_json(self.path, self.items)

    def snapshot(self) -> list[dict]:
        with self.lock:
            return [dict(i) for i in self.items]

    def add(self, text: str, rule: str = "") -> None:
        with self.lock:
            old = next((i for i in self.items if i["text"] == text), {})
            self.items = [i for i in self.items if i["text"] != text]
            self.items.insert(0, {"text": text, "rule": rule, "memo": old.get("memo", ""),
                                  "time": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
            del self.items[self.max_items:]
            self.save()

    def add_from_text(self, text: str, rules: list[dict]) -> list[str]:
        found = find_matches(text, rules)
        with self.lock:
            for t, rule in reversed(found):  # 讓第一個符合的排在最上面
                self.add(t, rule)
        return [t for t, _ in found]

    def set_memo(self, text: str, memo: str) -> None:
        with self.lock:
            for i in self.items:
                if i["text"] == text:
                    i["memo"] = memo
                    self.save()
                    return

    def remove(self, texts: list[str]) -> None:
        with self.lock:
            drop = set(texts)
            self.items = [i for i in self.items if i["text"] not in drop]
            self.save()

    def clear(self) -> None:
        with self.lock:
            self.items = []
            self.save()
