"""Claude API 로 기사를 한국어로 번역·요약하고 음성 브리핑 원고를 만든다.

API 키가 없으면 구글 무료 번역(freetrans)으로, 그마저 실패하면 영문 그대로 만든다.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime

import anthropic

from .config import Config
from .freetrans import translate_edition

log = logging.getLogger(__name__)

CATEGORIES = ["시장·가격", "산업·비즈니스", "생산·산지", "카페·스페셜티", "기술·장비", "지속가능성", "기타"]

SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "articles": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "include": {"type": "boolean"},
                    "title_ko": {"type": "string"},
                    "summary_ko": {"type": "string"},
                    "key_points": {"type": "array", "items": {"type": "string"}},
                    "category": {"type": "string", "enum": CATEGORIES},
                    "importance": {"type": "integer"},
                },
                "required": ["id", "include", "title_ko", "summary_ko", "key_points", "category", "importance"],
                "additionalProperties": False,
            },
        },
        "briefing_script": {"type": "string"},
    },
    "required": ["headline", "articles", "briefing_script"],
    "additionalProperties": False,
}

SYSTEM = """당신은 한국의 커피 업계 종사자를 위한 아침 뉴스 편집자입니다.
영문 커피 뉴스를 읽고 정확한 한국어로 번역·요약합니다.

원칙:
- 기사에 없는 내용은 지어내지 않습니다. 본문 없이 제목만 있는 기사는 제목에서 확실히 알 수 있는 내용만 씁니다.
- 고유명사(회사, 브랜드, 인물, 산지)는 한국에서 통용되는 표기를 쓰고, 처음 나올 때 필요하면 괄호에 원어를 붙입니다.
- 가격·수치·날짜는 원문 그대로 정확히 옮깁니다. 통화 단위를 바꾸지 않습니다.
- 커피와 관련 없는 기사(예: 'coffee'가 비유로만 쓰인 기사)나 사실상 같은 내용의 중복 기사는 include=false 로 표시합니다.
- 광고성 보도자료, 제품 리뷰처럼 업계 뉴스 가치가 낮은 기사는 importance 를 낮게 줍니다."""

INSTRUCTIONS = """오늘은 {date_ko}입니다. 아래 기사들을 처리해 주세요.

각 기사마다:
- title_ko: 자연스러운 한국어 제목 (직역보다 뉴스 제목답게)
- summary_ko: 핵심을 담은 3~4문장 요약
- key_points: 꼭 알아야 할 사실 2~3개 (짧은 명사형 문장)
- category: 정해진 분류 중 하나
- importance: 1(낮음)~5(높음), 커피 업계 종사자에게 얼마나 중요한지
- include: 브리핑에 넣을지 여부

headline: 오늘 뉴스 전체를 아우르는 한 문장.

briefing_script: 운전 중에 귀로 듣는 라디오 뉴스 원고입니다.
- "좋은 아침입니다. {date_spoken} 커피 뉴스 브리핑입니다."로 시작합니다.
- include=true 인 기사를 중요한 순서대로 다루고, 기사 사이에는 "다음 소식입니다" 같은 자연스러운 연결어를 씁니다.
- 귀로 듣기 좋게 짧은 문장으로 쓰고, URL·괄호·기호·마크다운·이모지는 넣지 않습니다.
- 숫자와 단위는 읽기 좋게 씁니다. 예: "파운드당 3.85달러", "전년 대비 12퍼센트".
- 영어 약어는 한국어로 풀거나 소리 나는 대로 씁니다.
- 마지막은 "이상 오늘의 커피 뉴스였습니다. 안전 운전하세요."로 끝냅니다.
- 분량은 3~5분 낭독 분량(약 1,500~2,500자)입니다.

기사 목록(JSON):
{articles_json}"""

WEEKDAYS = "월화수목금토일"


def _date_strings(date: str) -> tuple[str, str]:
    d = datetime.strptime(date, "%Y-%m-%d")
    return f"{d.year}년 {d.month}월 {d.day}일 {WEEKDAYS[d.weekday()]}요일", f"{d.month}월 {d.day}일 {WEEKDAYS[d.weekday()]}요일"


def summarize(cfg: Config, articles: list[dict], date: str) -> dict:
    """번역·요약 결과(edition 의 일부)를 돌려준다."""
    if not cfg.anthropic_api_key:
        log.warning("ANTHROPIC_API_KEY 가 없어 구글 무료 번역으로 만듭니다.")
        _, date_spoken = _date_strings(date)
        result = translate_edition(articles, date_spoken, cfg.max_articles)
        return result or _untranslated(articles, date)

    date_ko, date_spoken = _date_strings(date)
    payload = [
        {"id": a["id"], "source": a["source"], "title": a["title"], "published": a["published"], "text": a["text"]}
        for a in articles
    ]
    prompt = INSTRUCTIONS.format(
        date_ko=date_ko, date_spoken=date_spoken, articles_json=json.dumps(payload, ensure_ascii=False, indent=1)
    )

    client = anthropic.Anthropic(api_key=cfg.anthropic_api_key, timeout=600)
    response = client.beta.messages.create(
        model=cfg.model,
        max_tokens=16000,
        system=SYSTEM,
        messages=[{"role": "user", "content": prompt}],
        output_config={
            "effort": "medium",
            "format": {"type": "json_schema", "schema": SCHEMA},
        },
        # 안전 분류기가 드물게 요청을 거절하면 다른 모델로 자동 재시도
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    log.info(
        "Claude 사용량: 입력 %s / 출력 %s 토큰 (model=%s)",
        response.usage.input_tokens, response.usage.output_tokens, response.model,
    )
    if response.stop_reason == "refusal":
        raise RuntimeError(f"모델이 요청을 거절했습니다: {response.stop_details}")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("응답이 max_tokens 에서 잘렸습니다. 기사 수를 줄여 주세요.")

    text = next(b.text for b in response.content if b.type == "text")
    result = json.loads(text)

    by_id = {a["id"]: a for a in articles}
    merged = []
    for item in result["articles"]:
        src = by_id.get(item["id"])
        if not src or not item["include"]:
            continue
        merged.append({
            **{k: src[k] for k in ("id", "url", "title", "source", "published")},
            "title_ko": item["title_ko"],
            "summary_ko": item["summary_ko"],
            "key_points": item["key_points"],
            "category": item["category"],
            "importance": max(1, min(5, int(item["importance"]))),
        })
    merged.sort(key=lambda a: (a["importance"], a["published"]), reverse=True)
    merged = merged[: cfg.max_articles]

    return {
        "translated": True,
        "model": response.model,
        "headline": result["headline"],
        "briefing_script": result["briefing_script"],
        "articles": merged,
    }


def _untranslated(articles: list[dict], date: str) -> dict:
    _, date_spoken = _date_strings(date)
    items = [
        {
            **{k: a[k] for k in ("id", "url", "title", "source", "published")},
            "title_ko": a["title"],
            "summary_ko": (a["text"][:300] + "…") if len(a["text"]) > 300 else a["text"],
            "key_points": [],
            "category": "기타",
            "importance": 3,
        }
        for a in articles
    ]
    script = (
        f"좋은 아침입니다. {date_spoken} 커피 뉴스 브리핑입니다. "
        "오늘은 번역에 실패해 기사 제목만 안내해 드립니다. "
        f"오늘 수집된 기사는 모두 {len(items)}건입니다. "
        "이상 오늘의 커피 뉴스였습니다. 안전 운전하세요."
    )
    return {
        "translated": False,
        "model": None,
        "headline": "번역에 실패해 영문 원문으로 제공합니다.",
        "briefing_script": script,
        "articles": items[:12],
    }
