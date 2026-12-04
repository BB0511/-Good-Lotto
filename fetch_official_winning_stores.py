"""Incrementally collect official 1st/2nd-prize retailer results from Donghang Lottery.

The official website exposes a public JSON endpoint used by its winning-retailer
search page. Historical backfill is incremental and checkpointed; incomplete runs
never mark a round complete or discard prior verified data.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

BASE_URL = "https://www.dhlottery.co.kr/wnprchsplcsrch/selectLtWnShp.do"
REFERER = "https://www.dhlottery.co.kr/wnprchsplcsrch/home"
UA = "Mozilla/5.0 (compatible; KkiKkiPick/1.0; official results collector)"
BASE_ROUND = 262
LEGACY_SNAPSHOT = Path("stores_snapshot.json")
OUT = Path("stores_official_snapshot.json")


def fetch_round_rank(round_no: int, rank: int, opener=None) -> list[dict]:
    if round_no < 1 or rank not in (1, 2):
        raise ValueError("회차는 1 이상, 등수는 1 또는 2여야 합니다.")
    query = urllib.parse.urlencode({"srchWnShpRnk": rank, "srchLtEpsd": round_no})
    url = BASE_URL + "?" + query
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Referer": REFERER,
        "X-Requested-With": "XMLHttpRequest",
    })
    open_url = opener or urllib.request.urlopen
    last = None
    for attempt in range(3):
        try:
            with open_url(req, timeout=25) as response:
                payload = response.read()
            obj = json.loads(payload.decode("utf-8-sig"))
            data = obj.get("data") if isinstance(obj, dict) else None
            if not isinstance(data, dict) or not isinstance(data.get("list"), list):
                raise RuntimeError(f"{round_no}회 {rank}등 응답에 data.list가 없습니다.")
            rows = data["list"]
            total = int(data.get("total", len(rows)) or 0)
            if total != len(rows):
                raise RuntimeError(f"{round_no}회 {rank}등 결과 일부 누락: total={total}, list={len(rows)}")
            normalized = []
            for row in rows:
                if not isinstance(row, dict):
                    raise RuntimeError("당첨 판매점 응답에 객체가 아닌 항목이 있습니다.")
                name = str(row.get("shpNm") or "").strip()
                address = str(row.get("shpAddr") or "").strip()
                actual_rank = int(row.get("wnShpRnk") or rank)
                if not name or actual_rank != rank:
                    raise RuntimeError(f"판매점 이름 또는 등수 불일치: {row!r}")
                online = not address or "인터넷" in name or "인터넷" in address
                if not address:
                    address = "온라인 판매"
                mode = str(row.get("atmtPsvYnTxt") or "").strip()
                if not mode:
                    mode = {"Q": "자동", "M": "수동", "B": "반자동"}.get(str(row.get("atmtPsvYn") or ""), "정보 없음")
                region = str(row.get("region") or "").strip()
                item = {
                    "round": round_no,
                    "rank": rank,
                    "name": name,
                    "address": address,
                    "sido": region or ("온라인" if online else (address.split()[0] if address.split() else "기타")),
                    "mode": mode,
                    "storeId": str(row.get("ltShpId") or ""),
                    "winCount": 1,
                    "online": online,
                    "source": "dhlottery_official",
                }
                try:
                    lat, lng = row.get("shpLat"), row.get("shpLot")
                    if lat not in (None, "") and lng not in (None, ""):
                        lat, lng = float(lat), float(lng)
                        if -90 <= lat <= 90 and -180 <= lng <= 180 and (lat or lng):
                            item["lat"], item["lng"] = lat, lng
                except (TypeError, ValueError):
                    pass
                normalized.append(item)
            return normalized
        except Exception as exc:
            last = exc
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"동행복권 공식 당첨 판매점 조회 실패: {round_no}회 {rank}등: {last}")


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_json(path: Path, value: object) -> None:
    fd, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent or Path(".")))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    except Exception:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def complete_rounds(cache: dict) -> set[int]:
    result = set()
    for key, value in cache.items():
        if not str(key).isdigit() or not isinstance(value, dict):
            continue
        if value.get("complete") is True and isinstance(value.get("1"), list) and isinstance(value.get("2"), list):
            result.add(int(key))
    return result


def run(batch_size=250, delay=0.2, fetcher=fetch_round_rank, legacy_path=LEGACY_SNAPSHOT, output_path=OUT):
    legacy = load_json(legacy_path, {})
    aggregate = legacy.get("aggregate") if isinstance(legacy, dict) else None
    if not isinstance(aggregate, dict) or not aggregate:
        raise RuntimeError("기존 회차 목록을 찾지 못했습니다. stores_snapshot.json을 먼저 갱신하세요.")
    known_rounds = sorted(int(x) for x in aggregate if str(x).isdigit() and int(x) >= BASE_ROUND)
    if not known_rounds:
        raise RuntimeError("공식 당첨 판매점 수집 대상 회차가 없습니다.")
    latest = max(known_rounds)

    previous = load_json(output_path, {})
    cache = previous.get("rounds") if isinstance(previous, dict) and isinstance(previous.get("rounds"), dict) else {}
    done = complete_rounds(cache)
    missing = [r for r in range(BASE_ROUND, latest + 1) if r not in done]
    # Once historical coverage is complete, refresh the newest four rounds.
    targets = missing[:max(1, batch_size)] if missing else list(range(max(BASE_ROUND, latest - 3), latest + 1))
    errors, successful = [], 0
    data_changed = False
    fetched = {}
    # Fetch 1st/2nd prize responses concurrently. The previous serial loop could
    # take too long for a 250-round backfill and leave later scheduled runs queued.
    tasks = [(round_no, rank) for round_no in targets for rank in (1, 2)]
    with ThreadPoolExecutor(max_workers=4) as executor:
        pending = {executor.submit(fetcher, round_no, rank): (round_no, rank)
                   for round_no, rank in tasks}
        for future in as_completed(pending):
            round_no, rank = pending[future]
            try:
                rows = future.result()
                if not isinstance(rows, list):
                    raise RuntimeError("판매점 목록이 배열이 아닙니다.")
                fetched[(round_no, rank)] = rows
                print(f"공식 자료 확인: {round_no}회 {rank}등 {len(rows)}건")
            except Exception as exc:
                errors.append(f"{round_no}회 {rank}등: {exc}")
                print(f"수집 오류: {round_no}회 {rank}등: {exc}")

    for round_no in targets:
        item = cache.get(str(round_no)) if isinstance(cache.get(str(round_no)), dict) else {}
        for rank in (1, 2):
            rows = fetched.get((round_no, rank))
            if rows is not None:
                if item.get(str(rank)) != rows:
                    data_changed = True
                item[str(rank)] = rows
        was_complete = item.get("complete") is True
        item["complete"] = isinstance(item.get("1"), list) and isinstance(item.get("2"), list)
        if item["complete"] != was_complete:
            data_changed = True
        if data_changed and item["complete"]:
            item["checkedAt"] = datetime.now(timezone.utc).isoformat()
        cache[str(round_no)] = item
        if item["complete"]:
            successful += 1

    done = complete_rounds(cache)
    details = []
    region_aggregate = {}
    for round_no in sorted(done):
        item = cache[str(round_no)]
        for rank in (1, 2):
            for row in item[str(rank)]:
                if not str(row.get("sido") or "").strip():
                    address_parts = str(row.get("address") or "").split()
                    row["sido"] = "온라인" if row.get("online") else (address_parts[0] if address_parts else "기타")
                details.append(row)
        for row in item["1"]:
            if row.get("online"):
                continue
            region = str(row.get("sido") or "기타").strip() or "기타"
            region_aggregate.setdefault(str(round_no), {})
            region_aggregate[str(round_no)][region] = region_aggregate[str(round_no)].get(region, 0) + 1

    missing_count = max(0, latest - BASE_ROUND + 1 - sum(1 for r in done if BASE_ROUND <= r <= latest))
    payload = {
        "schemaVersion": 1,
        "source": "동행복권 공식 당첨 판매점 조회",
        "sourceUrl": "https://www.dhlottery.co.kr/wnprchsplcsrch/home",
        "baseRound": BASE_ROUND,
        "latestRound": latest,
        "coverageStartRound": min(done) if done else None,
        "coverageEndRound": max(done) if done else None,
        "coverageComplete": missing_count == 0,
        "coverageMissingCount": missing_count,
        "completedRounds": sorted(done),
        "lastAttemptAt": datetime.now(timezone.utc).isoformat() if data_changed or not previous.get("lastAttemptAt") else previous.get("lastAttemptAt"),
        "details": details,
        "aggregate": region_aggregate,
        "rounds": cache,
        "lastRun": {
            "requestedRounds": len(targets),
            "completedRounds": successful,
            "errors": errors,
        },
    }
    atomic_json(output_path, payload)
    print(
        f"공식 당첨 판매점 저장: {len(done):,}/{latest - BASE_ROUND + 1:,}회 완료, "
        f"상세 {len(details):,}건, 미수집 {missing_count:,}회"
    )
    if successful == 0 and errors:
        raise RuntimeError("이번 실행에서 완료된 회차가 없습니다: " + " | ".join(errors[:5]))
    return payload


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--round", type=int, action="append", dest="rounds", help="지정 회차의 공식 1·2등 응답만 시험")
    parser.add_argument("--batch-size", type=int, default=250)
    parser.add_argument("--delay", type=float, default=0.2)
    args = parser.parse_args()
    if args.rounds:
        for round_no in args.rounds:
            for rank in (1, 2):
                rows = fetch_round_rank(round_no, rank)
                print(f"공식 조회 성공: {round_no}회 {rank}등 {len(rows)}건")
                if rows:
                    print("샘플: " + json.dumps(rows[0], ensure_ascii=False))
    else:
        run(batch_size=max(1, args.batch_size), delay=max(0, args.delay))


if __name__ == "__main__":
    main()
