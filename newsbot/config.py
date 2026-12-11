"""설정과 경로."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = ROOT / "docs"            # GitHub Pages 가 서비스하는 폴더
DATA_DIR = SITE_DIR / "data"
AUDIO_DIR = SITE_DIR / "audio"
STATE_FILE = ROOT / "state" / "seen.json"


@dataclass
class Feed:
    name: str
    url: str
    google_news: bool = False
    bing_news: bool = False


@dataclass
class Config:
    timezone: str
    lookback_hours: int
    max_articles: int
    max_per_source: int
    audio_keep_days: int
    model: str
    tts_voice: str
    tts_rate: str
    feeds: list[Feed] = field(default_factory=list)

    # 환경 변수 (GitHub Secrets / Variables)
    anthropic_api_key: str | None = None
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    site_url: str | None = None

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def today(self) -> str:
        return datetime.now(self.tz).strftime("%Y-%m-%d")


def load_config(path: Path | None = None) -> Config:
    raw = yaml.safe_load((path or ROOT / "config.yml").read_text(encoding="utf-8"))
    feeds = [Feed(**f) for f in raw.pop("feeds", [])]
    cfg = Config(feeds=feeds, **raw)

    env = os.environ
    cfg.model = env.get("CLAUDE_MODEL") or cfg.model
    cfg.anthropic_api_key = env.get("ANTHROPIC_API_KEY") or None
    cfg.telegram_bot_token = env.get("TELEGRAM_BOT_TOKEN") or None
    cfg.telegram_chat_id = env.get("TELEGRAM_CHAT_ID") or None
    site_url = env.get("SITE_URL") or ""
    cfg.site_url = (site_url.rstrip("/") + "/") if site_url else None
    return cfg
