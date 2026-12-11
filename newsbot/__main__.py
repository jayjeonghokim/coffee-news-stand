"""사용법:
  python -m newsbot build     뉴스 수집 → 번역·요약 → 음성 생성 → docs/ 에 저장
  python -m newsbot notify    오늘 뉴스를 텔레그램으로 발송
  python -m newsbot chat-id   텔레그램 chat_id 확인 (봇에게 먼저 아무 메시지나 보낸 뒤 실행)
"""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timedelta

from . import telegram
from .config import AUDIO_DIR, DATA_DIR, SITE_DIR, STATE_FILE, load_config
from .fetch import collect
from .freetrans import translate_bodies
from .market import update_market
from .summarize import WEEKDAYS, summarize
from .tts import make_audio

log = logging.getLogger("newsbot")


def _read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _write_json(path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def date_label(date: str) -> str:
    d = datetime.strptime(date, "%Y-%m-%d")
    return f"{d.month}월 {d.day}일 ({WEEKDAYS[d.weekday()]})"


def build() -> None:
    cfg = load_config()
    today = cfg.today()
    seen: dict[str, str] = _read_json(STATE_FILE, {})

    articles = collect(cfg, seen, today)
    log.info("새 기사 %d건", len(articles))

    if articles:
        result = summarize(cfg, articles, today)
    else:
        result = {
            "translated": True, "model": None, "articles": [],
            "headline": "오늘은 새로 올라온 커피 뉴스가 없습니다.",
            "briefing_script": "좋은 아침입니다. 오늘은 새로 올라온 커피 뉴스가 없습니다. 안전 운전하세요.",
        }

    if result.get("model") != "google-translate" and result["translated"]:
        translate_bodies(result["articles"], {a["id"]: a for a in articles})

    market = update_market(DATA_DIR / "market.json")

    audio_name = f"{today}.mp3"
    has_audio = make_audio(result["briefing_script"], cfg.tts_voice, cfg.tts_rate, AUDIO_DIR / audio_name)

    edition = {
        "date": today,
        "date_label": date_label(today),
        "generated_at": datetime.now(cfg.tz).isoformat(timespec="seconds"),
        **result,
        "market": market,
        "audio": f"audio/{audio_name}" if has_audio else None,
    }
    _write_json(DATA_DIR / f"{today}.json", edition)

    # 날짜 목록 갱신
    index = [e for e in _read_json(DATA_DIR / "index.json", []) if e["date"] != today]
    index.append({
        "date": today,
        "date_label": edition["date_label"],
        "headline": edition["headline"],
        "count": len(edition["articles"]),
        "audio": edition["audio"],
    })
    index.sort(key=lambda e: e["date"], reverse=True)

    # 오래된 음성 파일 정리 (JSON 은 작으니 계속 보관)
    cutoff = (datetime.now(cfg.tz) - timedelta(days=cfg.audio_keep_days)).strftime("%Y-%m-%d")
    for mp3 in AUDIO_DIR.glob("*.mp3"):
        if mp3.stem < cutoff:
            mp3.unlink()
            log.info("오래된 음성 삭제: %s", mp3.name)
    for e in index:
        if e["audio"] and not (SITE_DIR / e["audio"]).exists():
            e["audio"] = None
    _write_json(DATA_DIR / "index.json", index)

    # 이미 처리한 기사 기록 (60일 보관). 번역 없이 만든 판은 기록하지 않아
    # API 키를 등록한 뒤 같은 기사를 다시 번역할 수 있게 한다.
    old = (datetime.now(cfg.tz) - timedelta(days=60)).strftime("%Y-%m-%d")
    if result["translated"]:
        for a in articles:
            seen.setdefault(a["id"], today)
    _write_json(STATE_FILE, {k: v for k, v in seen.items() if v >= old})

    log.info("완료: 기사 %d건, 음성 %s", len(edition["articles"]), "있음" if has_audio else "없음")


def notify() -> None:
    cfg = load_config()
    if not (cfg.telegram_bot_token and cfg.telegram_chat_id):
        log.warning("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID 가 없어 발송을 건너뜁니다.")
        return
    today = cfg.today()
    edition = _read_json(DATA_DIR / f"{today}.json", None)
    if not edition:
        raise SystemExit(f"{today} 뉴스가 아직 없습니다. 먼저 build 를 실행하세요.")
    audio = SITE_DIR / edition["audio"] if edition.get("audio") else None
    page_url = f"{cfg.site_url}?date={today}" if cfg.site_url else None
    telegram.send(cfg.telegram_bot_token, cfg.telegram_chat_id, edition, audio, page_url)


def chat_id() -> None:
    cfg = load_config()
    if not cfg.telegram_bot_token:
        raise SystemExit("TELEGRAM_BOT_TOKEN 환경 변수를 먼저 설정하세요.")
    chats = telegram.find_chat_id(cfg.telegram_bot_token)
    if not chats:
        print("메시지를 찾지 못했습니다. 텔레그램에서 봇에게 아무 메시지나 보낸 뒤 다시 실행하세요.")
    for cid, name in chats:
        print(f"chat_id: {cid}  ({name})")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    commands = {"build": build, "notify": notify, "chat-id": chat_id}
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd not in commands:
        print(__doc__)
        sys.exit(1)
    commands[cmd]()


if __name__ == "__main__":
    main()
