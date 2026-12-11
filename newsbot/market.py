"""원/달러 환율과 커피 선물 시세를 모아 docs/data/market.json 에 저장한다.

야후 파이낸스(yfinance)의 일별 종가 2년치를 쓴다. 받아오지 못하면 이전 파일을 그대로 둔다.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

LB_PER_KG = 1 / 0.45359237

TICKERS = [
    # key, 야후 심볼, 이름, 단위, 소수 자리
    ("usdkrw", "KRW=X", "원/달러 환율", "원", 1),
    ("arabica", "KC=F", "아라비카 커피 선물", "¢/lb", 2),
]


def _history(symbol: str) -> list[list]:
    import yfinance as yf

    hist = yf.Ticker(symbol).history(period="2y", interval="1d", auto_adjust=False)
    series = []
    for ts, row in hist.iterrows():
        close = row.get("Close")
        if close is None or close != close:  # NaN
            continue
        series.append([ts.strftime("%Y-%m-%d"), round(float(close), 4)])
    # 같은 날짜가 두 번 나오면 마지막 값을 쓴다
    dedup = {d: v for d, v in series}
    return [[d, dedup[d]] for d in sorted(dedup)]


def _krw_per_kg(arabica: list[list], usdkrw: list[list]) -> list[list]:
    """아라비카 선물(¢/lb)을 원/kg 로 환산. 날짜가 어긋나면 직전 환율을 쓴다."""
    fx = dict(usdkrw)
    fx_dates = sorted(fx)
    out, j, last_fx = [], 0, None
    for d, cents in arabica:
        while j < len(fx_dates) and fx_dates[j] <= d:
            last_fx = fx[fx_dates[j]]
            j += 1
        if last_fx:
            out.append([d, round(cents / 100 * LB_PER_KG * last_fx, 1)])
    return out


def _snapshot(item: dict) -> dict:
    s = item["series"]
    last, prev = s[-1][1], (s[-2][1] if len(s) > 1 else s[-1][1])
    return {
        "name": item["name"], "unit": item["unit"], "decimals": item["decimals"],
        "date": s[-1][0], "last": last,
        "change": round(last - prev, 4), "change_pct": round((last / prev - 1) * 100, 2) if prev else 0,
    }


def update_market(path: Path) -> dict | None:
    """시세를 갱신해 저장하고, 오늘 판에 넣을 요약(종목별 현재가·전일대비)을 돌려준다."""
    items = []
    try:
        series = {}
        for key, symbol, name, unit, decimals in TICKERS:
            series[key] = _history(symbol)
            if len(series[key]) < 2:
                raise RuntimeError(f"{symbol} 데이터가 비었습니다.")
            items.append({"key": key, "symbol": symbol, "name": name, "unit": unit, "decimals": decimals,
                          "series": series[key]})
        items.append({
            "key": "arabica_krw", "symbol": "KC=F × KRW=X", "name": "아라비카 원화 환산",
            "unit": "원/kg", "decimals": 0,
            "series": _krw_per_kg(series["arabica"], series["usdkrw"]),
        })
    except Exception as e:  # noqa: BLE001
        log.warning("시세를 가져오지 못해 이전 데이터를 유지합니다: %s", e)
        if path.exists():
            old = json.loads(path.read_text(encoding="utf-8"))
            return {i["key"]: _snapshot(i) for i in old.get("items", []) if len(i.get("series", [])) > 1}
        return None

    data = {"updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "items": items}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    snap = {i["key"]: _snapshot(i) for i in items}
    log.info("시세 갱신: %s", ", ".join(f"{v['name']} {v['last']} ({v['change_pct']:+.2f}%)" for v in snap.values()))
    return snap
