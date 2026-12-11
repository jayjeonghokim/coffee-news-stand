"""브리핑 원고를 MP3 음성으로 만든다 (edge-tts, 무료·API 키 불필요)."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import edge_tts

log = logging.getLogger(__name__)


async def _synthesize(text: str, voice: str, rate: str, out: Path) -> None:
    await edge_tts.Communicate(text, voice=voice, rate=rate).save(str(out))


def make_audio(text: str, voice: str, rate: str, out: Path) -> bool:
    """성공하면 True. 실패해도 웹페이지의 브라우저 음성 읽기로 대신할 수 있으므로 예외를 던지지 않는다."""
    out.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            asyncio.run(_synthesize(text, voice, rate, out))
            if out.exists() and out.stat().st_size > 1000:
                log.info("음성 파일 생성: %s (%.1f MB)", out.name, out.stat().st_size / 1e6)
                return True
        except Exception as e:  # 네트워크 오류 등
            log.warning("음성 생성 실패 (%d/3): %s", attempt + 1, e)
    out.unlink(missing_ok=True)
    return False
