"""텔레그램으로 오늘의 뉴스와 음성 브리핑을 보낸다."""
from __future__ import annotations

import html
import logging
from pathlib import Path

import requests

log = logging.getLogger(__name__)
API = "https://api.telegram.org/bot{token}/{method}"
LIMIT = 4000  # 텔레그램 메시지 최대 4096자


def _call(token: str, method: str, **kwargs) -> dict:
    resp = requests.post(API.format(token=token, method=method), timeout=60, **kwargs)
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"텔레그램 {method} 실패: {data.get('description')}")
    return data["result"]


def build_message(edition: dict, page_url: str | None) -> str:
    e = html.escape
    lines = [f"☕ <b>{e(edition['date_label'])} 커피 뉴스</b>", "", f"<i>{e(edition['headline'])}</i>", ""]
    market = edition.get("market") or {}
    for m in market.values():
        arrow = "▲" if m["change"] > 0 else ("▼" if m["change"] < 0 else "–")
        lines.append(f"📈 {e(m['name'])} <b>{m['last']:,.{m['decimals']}f}</b>{e(m['unit'])} {arrow}{abs(m['change_pct']):.2f}%")
    if market:
        lines.append("")
    for i, a in enumerate(edition["articles"], 1):
        star = "🔥 " if a["importance"] >= 4 else ""
        lines.append(f"{i}. {star}<a href=\"{e(a['url'], quote=True)}\">{e(a['title_ko'])}</a>")
        lines.append(f"   <code>{e(a['category'])}</code> · {e(a['source'])}")
    if not edition["articles"]:
        lines.append("오늘은 새로 올라온 커피 뉴스가 없습니다.")
    if page_url:
        lines += ["", f"📰 <a href=\"{e(page_url, quote=True)}\">뉴스 스탠드에서 요약 보기</a>"]

    text = "\n".join(lines)
    if len(text) > LIMIT:  # 넘치면 기사 목록을 줄인다
        text = text[: LIMIT - 20].rsplit("\n", 1)[0] + "\n…"
    return text


def send(token: str, chat_id: str, edition: dict, audio: Path | None, page_url: str | None) -> None:
    _call(token, "sendMessage", data={
        "chat_id": chat_id,
        "text": build_message(edition, page_url),
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    })
    if audio and audio.exists():
        with audio.open("rb") as f:
            _call(token, "sendAudio", data={
                "chat_id": chat_id,
                "title": f"{edition['date_label']} 커피 뉴스 브리핑",
                "performer": "커피 뉴스 스탠드",
            }, files={"audio": (audio.name, f, "audio/mpeg")})
    log.info("텔레그램 발송 완료")


def find_chat_id(token: str) -> list[tuple[str, str]]:
    """봇에게 메시지를 보낸 대화의 chat_id 목록."""
    found = {}
    for update in _call(token, "getUpdates"):
        msg = update.get("message") or update.get("channel_post") or {}
        chat = msg.get("chat")
        if chat:
            name = chat.get("title") or " ".join(filter(None, [chat.get("first_name"), chat.get("last_name")]))
            found[str(chat["id"])] = name or chat.get("username", "")
    return list(found.items())
