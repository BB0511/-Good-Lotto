"""Enrich KkiKki Pick's 1st-prize store records with coordinates from Visionary153 Lotto API.

The provider is unofficial and its store endpoint covers currently operating shops only.
This script keeps the existing Pyony store source as the base and adds coordinates only
when round, normalized shop name, and normalized address match exactly.
"""
from __future__ import annotations
import argparse
import os
import json
import re
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = "https://visionary153.github.io/lotto-api"
SNAPSHOT = ROOT / "stores_snapshot.json"
DETAIL = ROOT / "stores_detail.json"
OUT = ROOT / "stores_geo.json"
USER_AGENT = "KkiKkiPick-StoreGeo/1.0 (weekly data enrichment)"


def norm(value: object) -> str:
    return re.sub(r"\s+", "", str(value or "")).casefold()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n"); f.flush()
        Path(tmp).replace(path)
    except Exception:
        Path(tmp).unlink(missing_ok=True)
        raise


def fetch_round(round_no: int, opener=None) -> dict:
    url = f"{BASE}/stores/{round_no}.json"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    open_url = opener or urllib.request.urlopen
    with open_url(req, timeout=25) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict) or int(payload.get("round", -1)) != round_no:
        raise ValueError(f"{round_no}회 좌표 API 응답 회차 불일치")
    rows = payload.get("stores")
    if not isinstance(rows, list):
        raise ValueError(f"{round_no}회 stores 배열 누락")
    clean = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        name, address = str(row.get("name") or "").strip(), str(row.get("address") or "").strip()
        if not name or not address:
            continue
        try:
            lat, lng = float(row.get("lat")), float(row.get("lng"))
        except (TypeError, ValueError):
            continue
        if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (lat == 0 and lng == 0):
            continue
        clean.append({"id": str(row.get("id") or ""), "name": name, "address": address,
                      "region": str(row.get("region") or ""), "method": str(row.get("method") or ""),
                      "lat": lat, "lng": lng})
    return {"round": round_no, "stores": clean}


def load_json(path: Path, default):
    if not path.exists(): return default
    return json.loads(path.read_text(encoding="utf-8"))


def run(max_rounds=1000, delay=0.35, fetcher=fetch_round):
    snapshot = load_json(SNAPSHOT, {})
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("aggregate"), dict):
        raise RuntimeError("stores_snapshot.json의 aggregate가 없어 좌표 수집을 중단합니다.")
    rounds = sorted(int(x) for x in snapshot["aggregate"] if int(x) >= 262)
    if not rounds:
        raise RuntimeError("좌표를 보강할 262회 이후 판매점 회차가 없습니다.")
    geo = load_json(OUT, {"schemaVersion": 1, "source": BASE, "rounds": {}})
    cache = geo.get("rounds") if isinstance(geo.get("rounds"), dict) else {}
    latest = max(rounds)
    # Refresh all published rounds so the first-prize shop directory and coordinates are complete.
    # Newest rounds are fetched first; any existing cache is retained if a request fails.
    priority = list(range(max(262, latest - 3), latest + 1))
    missing = [r for r in rounds if str(r) not in cache and r not in priority]
    stale = [r for r in rounds if str(r) in cache and r not in priority]
    targets = list(dict.fromkeys(priority + missing + stale))[:max_rounds]
    fetched, errors = 0, []
    for i, r in enumerate(targets):
        try:
            item = fetcher(r)
            if int(item.get("round", -1)) != r or not isinstance(item.get("stores"), list):
                raise ValueError("검증되지 않은 응답")
            cache[str(r)] = item
            fetched += 1
        except Exception as exc:
            errors.append(f"{r}: {exc}")
        if i < len(targets) - 1 and delay:
            time.sleep(delay)
    geo = {"schemaVersion": 1, "source": BASE + "/stores/{round}.json",
           "updatedAt": datetime.now(timezone.utc).isoformat(),
           "coverageStartRound": min(rounds), "coverageEndRound": latest,
           "completedRounds": sorted(int(k) for k in cache if k.isdigit()), "rounds": cache,
           "lastRun": {"requested": len(targets), "fetched": fetched, "errors": errors}}
    atomic_json(OUT, geo)

    # Enrich only exact round + name + address matches; never guess coordinates from a shop name.
    coords = {}
    for round_text, item in cache.items():
        for shop in item.get("stores", []):
            coords[(int(round_text), norm(shop.get("name")), norm(shop.get("address")))] = (shop["lat"], shop["lng"])
    details = snapshot.get("details") if isinstance(snapshot.get("details"), list) else load_json(DETAIL, [])
    enriched = 0
    for shop in details:
        key = (int(shop.get("round", 0)), norm(shop.get("name")), norm(shop.get("address")))
        point = coords.get(key)
        if point:
            shop["lat"], shop["lng"], shop["coordinateSource"] = point[0], point[1], "visionary153"
            enriched += 1
    snapshot["details"] = details
    snapshot["detailRecordCount"] = len(details)
    snapshot["coordinateRecordCount"] = sum(1 for x in details if isinstance(x.get("lat"), (int, float)) and isinstance(x.get("lng"), (int, float)))
    snapshot["coordinateSource"] = BASE
    atomic_json(SNAPSHOT, snapshot)
    if DETAIL.exists(): atomic_json(DETAIL, details)
    print(f"좌표 API: {fetched}/{len(targets)}회 수집, 캐시 {len(cache)}회, 판매점 좌표 매칭 {enriched}건, 오류 {len(errors)}건")
    if errors: print("일부 회차 오류(다음 실행에서 재시도): " + " | ".join(errors[:10]))
    return geo


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-rounds", type=int, default=1000)
    parser.add_argument("--delay", type=float, default=0.35)
    args = parser.parse_args()
    run(max_rounds=max(1, args.max_rounds), delay=max(0, args.delay))
