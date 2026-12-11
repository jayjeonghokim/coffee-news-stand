"""API 키 없이 구글 무료 번역으로 한국어판을 만든다.

공식 API 가 아니라 막힐 수 있으므로, 실패하면 None 을 돌려 영문판으로 넘어간다.
요약은 하지 않고 기사 앞부분 몇 문장을 번역한다.
"""
from __future__ import annotations

import logging
import re
import time

import requests

log = logging.getLogger(__name__)

URL = "https://translate.googleapis.com/translate_a/single"
SUMMARY_CHARS = 350  # 카드에 보여줄 본문 앞부분 길이(영문 기준)

# 영문 키워드로 대략 분류 (먼저 맞는 것 우선)
CATEGORY_RULES = [
    ("시장·가격", r"price|futures|market|tariff|export|import|stock|inventor|cost|\bICE\b|arabica|robusta|trade"),
    ("생산·산지", r"harvest|crop|farm|grower|producer|origin|brazil|colombia|vietnam|ethiopia|kenya|honduras|rust|drought|frost|weather"),
    ("지속가능성", r"sustainab|climate|EUDR|deforest|carbon|fair ?trade|recycl|compost|regenerativ"),
    ("기술·장비", r"machine|grinder|espresso maker|equipment|technolog|roaster model|brewer|\bapp\b|\bAI\b|robot"),
    ("카페·스페셜티", r"cafe|café|barista|specialty|shop|championship|competition|menu|drink|latte"),
    ("산업·비즈니스", r"acqui|merger|invest|funding|revenue|sales|company|brand|chain|starbucks|nestl|JDE|franchise|CEO|layoff|\bopens?\b"),
]


def _translate(text: str, session: requests.Session) -> str:
    text = text.strip()
    if not text:
        return ""
    for attempt in range(3):
        try:
            r = session.post(
                URL,
                params={"client": "gtx", "sl": "en", "tl": "ko", "dt": "t"},
                data={"q": text},
                timeout=20,
            )
            r.raise_for_status()
            return "".join(seg[0] for seg in r.json()[0] if seg and seg[0]).strip()
        except Exception as e:  # noqa: BLE001
            log.warning("번역 실패(%d/3): %s", attempt + 1, e)
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("구글 번역에 연결하지 못했습니다.")


def _lead(text: str) -> str:
    """본문 앞부분을 문장 단위로 잘라 낸다."""
    if len(text) <= SUMMARY_CHARS:
        return text
    sentences = re.split(r"(?<=[.!?])\s+", text)
    out = ""
    for s in sentences:
        if out and len(out) + len(s) > SUMMARY_CHARS:
            break
        out = f"{out} {s}".strip()
    return out if len(out) <= SUMMARY_CHARS + 150 else text[:SUMMARY_CHARS] + "…"


def _category(article: dict) -> str:
    hay = f"{article['title']} {article['text'][:600]}"
    for name, pattern in CATEGORY_RULES:
        if re.search(pattern, hay, re.IGNORECASE):
            return name
    return "기타"


def _spoken(text: str) -> str:
    """음성으로 읽기 좋게 기호를 정리한다."""
    text = re.sub(r"https?://\S+", "", text)
    text = text.replace("%", "퍼센트").replace("&", " 그리고 ")
    text = re.sub(r"[\"“”‘’'()\[\]{}<>#*_|~…]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def translate_edition(articles: list[dict], date_spoken: str, max_articles: int) -> dict | None:
    articles = articles[:max_articles]
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    items = []
    try:
        for a in articles:
            lead = _lead(a["text"])
            title_ko = _translate(a["title"], session)
            summary_ko = _translate(lead, session) if lead else ""
            items.append({
                **{k: a[k] for k in ("id", "url", "title", "source", "published")},
                "title_ko": title_ko or a["title"],
                "summary_ko": summary_ko,
                "key_points": [],
                "category": _category(a),
                "importance": 3,
            })
            time.sleep(0.3)
    except RuntimeError as e:
        log.warning("%s 영문판으로 만듭니다.", e)
        return None

    parts = [f"좋은 아침입니다. {date_spoken} 커피 뉴스 브리핑입니다. 오늘은 {len(items)}건의 소식을 전해 드립니다."]
    for i, it in enumerate(items):
        lead_in = "첫 번째 소식입니다." if i == 0 else ("마지막 소식입니다." if i == len(items) - 1 else "다음 소식입니다.")
        body = it["summary_ko"]
        # 브리핑에서는 요약의 앞 두 문장만 읽는다
        body = " ".join(re.split(r"(?<=[.!?다])\s+", body)[:2]) if body else ""
        title = _spoken(it["title_ko"]).rstrip(".!? ")
        parts.append(f"{lead_in} {it['source']} 보도입니다. {title}. {_spoken(body)}".strip())
    parts.append("이상 오늘의 커피 뉴스였습니다. 안전 운전하세요.")

    log.info("구글 무료 번역 완료: 기사 %d건", len(items))
    return {
        "translated": True,
        "model": "google-translate",
        "headline": items[0]["title_ko"] if items else "오늘의 커피 뉴스",
        "briefing_script": "\n\n".join(parts),
        "articles": items,
    }
