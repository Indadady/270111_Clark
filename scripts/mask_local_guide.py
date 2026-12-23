#!/usr/bin/env python3
"""귀국일 다음 날부터 현지 가이드 이름·연락처를 HTML 소스에서 제거한다."""
from __future__ import annotations

import datetime as dt
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "index.html"
PROTECTED = {
    "01038411361",
    "01094437881",
    "01042494026",
    "0335622551",
}
TAG_RE = re.compile(
    r"<([a-zA-Z0-9]+)([^>]*\sdata-tm-local-guide(?:=\"[^\"]*\")?[^>]*)>(.*?)</\1>",
    re.S,
)


def seoul_today() -> str:
    return dt.datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat()


def event_end(html: str) -> str:
    match = re.search(r"""EVENT_END\s*=\s*['"](\d{4}-\d{2}-\d{2})['"]""", html)
    if not match:
        raise SystemExit("EVENT_END not found")
    return match.group(1)


def digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def variants(secret: str) -> set[str]:
    raw = secret.strip()
    only = digits(raw)
    found = {raw}
    if len(only) >= 8 and only not in PROTECTED:
        found.add(only)
        if only.startswith("0") and len(only) == 11:
            found.add(f"{only[:3]}-{only[3:7]}-{only[7:]}")
        if only.startswith("0") and len(only) == 10:
            found.add(f"{only[:3]}-{only[3:6]}-{only[6:]}")
    return {item for item in found if item}


def placeholder(text: str) -> bool:
    plain = re.sub(r"<[^>]+>", " ", text)
    plain = re.sub(r"\s+", " ", plain).strip()
    if not plain:
        return True
    if re.search(r"\d{2,}", plain):
        return False
    return bool(re.search(r"미정|추후|별도 안내|해당 없음", plain))


def mask_html(html: str) -> tuple[str, bool]:
    changed = False
    secrets: list[str] = []

    def repl(match: re.Match[str]) -> str:
        nonlocal changed
        tag, attrs, inner = match.group(1), match.group(2), match.group(3)
        phone_m = re.search(r'data-tm-local-phone="([^"]*)"', attrs)
        name_m = re.search(r'data-tm-local-name="([^"]*)"', attrs)
        phone = phone_m.group(1) if phone_m else ""
        person = name_m.group(1) if name_m else ""
        href_m = re.search(r'href="((?:tel|sms):[^"]*)"', attrs, re.I)
        href = href_m.group(1) if href_m else ""
        text = re.sub(r"<[^>]+>", " ", inner)
        has_secret = bool(phone or person or href or re.search(r"\d{3,}", text + " " + href))
        if not has_secret and placeholder(text):
            return match.group(0)
        if phone:
            secrets.append(phone)
        if person:
            secrets.append(person)
        if href:
            secrets.append(re.sub(r"^(?:tel|sms):", "", href, flags=re.I))
        changed = True
        attrs = re.sub(
            r'\s(?:href|onclick|title|aria-label|data-tm-local-phone|data-tm-local-name)="[^"]*"',
            "",
            attrs,
        )
        return f"<{tag}{attrs}>****</{tag}>"

    html = TAG_RE.sub(repl, html)
    for secret in secrets:
        for item in variants(secret):
            if digits(item) in PROTECTED:
                continue
            if item and item in html:
                html = html.replace(item, "****")
                changed = True
    return html, changed


def main() -> int:
    html = INDEX.read_text(encoding="utf-8")
    end = event_end(html)
    if seoul_today() <= end:
        print(f"keep contacts until day after {end}")
        return 0
    updated, changed = mask_html(html)
    if not changed:
        print("no local guide contact to mask")
        return 0
    INDEX.write_text(updated, encoding="utf-8")
    print("masked local guide contacts in index.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
