"""範本變數展開與擷取規則比對。"""
from __future__ import annotations

import datetime as _dt
import logging
import re
from urllib.parse import quote

log = logging.getLogger(__name__)

VAR_RE = re.compile(r"\{(\w+)\}")


class LazyValues(dict):
    """值可以是 callable，第一次取用時才計算（例如 {selection} 要送 Ctrl+C）。"""

    def resolve(self, key):
        v = self[key]
        if callable(v):
            v = v()
            self[key] = v
        return "" if v is None else str(v)


def builtin_values() -> LazyValues:
    now = _dt.datetime.now()
    return LazyValues(date=now.strftime("%Y-%m-%d"), time=now.strftime("%H:%M:%S"),
                      datetime=now.strftime("%Y-%m-%d %H:%M:%S"),
                      yyyymmdd=now.strftime("%Y%m%d"))


def expand(template: str, values: LazyValues, url_encode: bool = False) -> str:
    """把 {name} 換成值；不認得的 {xxx} 原樣保留。"""

    def rep(m: re.Match) -> str:
        key = m.group(1)
        if key not in values:
            return m.group(0)
        v = values.resolve(key)
        return quote(v, safe="") if url_encode else v

    return VAR_RE.sub(rep, template or "")


def match_vars(m: re.Match) -> dict:
    v = {"text": m.group(0)}
    for i, g in enumerate(m.groups(), start=1):
        v[f"g{i}"] = g or ""
    v.update({k: (val or "") for k, val in m.groupdict().items()})
    return v


def compile_rule(rule: dict):
    try:
        return re.compile(rule.get("pattern", ""))
    except re.error as e:
        log.warning("規則「%s」正規表示式錯誤：%s", rule.get("name"), e)
        return None


def find_matches(text: str, rules: list[dict]) -> list[tuple[str, str]]:
    """回傳 [(符合文字, 規則名稱)]，同一段文字只保留一次。"""
    seen, out = set(), []
    for rule in rules:
        rx = compile_rule(rule)
        if not rx or not rule.get("pattern"):
            continue
        for m in rx.finditer(text):
            t = m.group(0).strip()
            if t and t not in seen:
                seen.add(t)
                out.append((t, rule.get("name", "")))
    return out


def resolve_item(text: str, rule_name: str, rules: list[dict]) -> tuple[dict | None, dict]:
    """找出項目使用的規則與變數（依目前設定重新比對）。"""
    ordered = [r for r in rules if r.get("name") == rule_name] + \
              [r for r in rules if r.get("name") != rule_name]
    for r in ordered:
        rx = compile_rule(r)
        if rx and r.get("pattern"):
            m = rx.search(text)
            if m:
                return r, match_vars(m)
    return (ordered[0] if ordered else None), {"text": text}
