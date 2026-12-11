"""RSS 피드에서 영문 커피 뉴스를 모은다."""
from __future__ import annotations

import calendar
import hashlib
import html
import logging
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit

import feedparser
import requests

from .config import Config, Feed

log = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
MAX_TEXT_CHARS = 3500  # 기사당 모델에 보내는 본문 최대 길이

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def clean_html(text: str) -> str:
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text or "")
    text = _TAG_RE.sub(" ", text)
    return _WS_RE.sub(" ", html.unescape(text)).strip()


def normalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), "", ""))


def article_id(url: str) -> str:
    return hashlib.sha1(normalize_url(url).encode()).hexdigest()[:12]


def _published(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        value = entry.get(key)
        if value:
            return datetime.fromtimestamp(calendar.timegm(value), tz=timezone.utc)
    return None


def _entry_text(entry) -> str:
    content = entry.get("content") or []
    if content:
        text = " ".join(clean_html(c.get("value", "")) for c in content)
    else:
        text = clean_html(entry.get("summary", ""))
    # 워드프레스 피드의 꼬리말 제거
    text = re.sub(r"The post .* appeared first on .*$", "", text).strip()
    return text[:MAX_TEXT_CHARS]


def fetch_feed(feed: Feed, since: datetime) -> list[dict]:
    try:
        resp = requests.get(
            feed.url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml,application/xml;q=0.9,*/*;q=0.8"},
            timeout=20,
        )
        resp.raise_for_status()
    except requests.RequestException as e:
        log.warning("피드 실패 %s: %s", feed.name, e)
        return []

    parsed = feedparser.parse(resp.content)
    items = []
    for entry in parsed.entries:
        url = entry.get("link")
        title = clean_html(entry.get("title", ""))
        if not url or not title:
            continue
        published = _published(entry)
        if published and published < since:
            continue

        source = feed.name
        text = _entry_text(entry)
        if feed.google_news:
            # Google 뉴스는 "제목 - 매체명" 형식이고 본문이 거의 없다.
            src = entry.get("source", {}).get("title")
            if src:
                source = src
                title = re.sub(rf"\s+-\s+{re.escape(src)}$", "", title)
            text = ""

        items.append({
            "id": article_id(url),
            "url": url,
            "title": title,
            "source": source,
            "feed": feed.name,
            "published": (published or datetime.now(timezone.utc)).isoformat(),
            "text": text,
        })
    log.info("%s: %d건", feed.name, len(items))
    return items


def _title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]", "", title.lower())[:60]


def collect(cfg: Config, seen: dict[str, str], today: str) -> list[dict]:
    """새 기사만 골라 최신순으로 돌려준다. 오늘 이미 본 기사는 재실행을 위해 다시 포함한다."""
    since = datetime.now(timezone.utc) - timedelta(hours=cfg.lookback_hours)
    all_items: list[dict] = []
    for feed in cfg.feeds:
        all_items.extend(fetch_feed(feed, since))

    all_items.sort(key=lambda a: (a["text"] != "", a["published"]), reverse=True)

    picked, titles, per_source = [], set(), {}
    for item in all_items:
        first_seen = seen.get(item["id"])
        if first_seen and first_seen != today:
            continue
        key = _title_key(item["title"])
        if key in titles:
            continue
        if per_source.get(item["feed"], 0) >= cfg.max_per_source:
            continue
        titles.add(key)
        per_source[item["feed"]] = per_source.get(item["feed"], 0) + 1
        picked.append(item)

    # 본문이 있는 매체 기사를 우선하되, 최종 순서는 최신순
    picked = picked[: cfg.max_articles + 4]  # 모델이 관련 없는 기사를 빼도록 약간 여유
    picked.sort(key=lambda a: a["published"], reverse=True)
    return picked
