"""Probe and normalize official Donghang Lottery winning-retailer results.

The endpoint is a public website endpoint, not a partner API. This script is
intentionally read-only and does not alter production store data.
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request

BASE_URL = "https://www.dhlottery.co.kr/wnprchsplcsrch/selectLtWnShp.do"
REFERER = "https://www.dhlottery.co.kr/wnprchsplcsrch/home"
UA = "Mozilla/5.0 (compatible; KkiKkiPick/1.0; official results probe)"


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
                raise RuntimeError(f"{round_no}회 {rank}등 응답에 data.list가 없습니다: {obj!r}")
            rows = data["list"]
            total = int(data.get("total", len(rows)) or 0)
            if total != len(rows):
                raise RuntimeError(f"{round_no}회 {rank}등 결과 일부 누락: total={total}, list={len(rows)}")
            normalized = []
            for row in rows:
                if not isinstance(row, dict):
                    raise RuntimeError("당첨 판매점 응답에 객체가 아닌 항목이 있습니다.")
                shop_name = str(row.get("shpNm") or "").strip()
                address = str(row.get("shpAddr") or "").strip()
                actual_rank = int(row.get("wnShpRnk") or rank)
                if not shop_name or not address or actual_rank != rank:
                    raise RuntimeError(f"판매점 필수값 또는 등수 불일치: {row!r}")
                mode = str(row.get("atmtPsvYnTxt") or "").strip()
                if not mode:
                    mode = {"Q": "자동", "M": "수동", "B": "반자동"}.get(str(row.get("atmtPsvYn") or ""), "정보 없음")
                item = {
                    "round": round_no,
                    "rank": rank,
                    "name": shop_name,
                    "address": address,
                    "sido": str(row.get("region") or address.split()[0]),
                    "mode": mode,
                    "storeId": str(row.get("ltShpId") or ""),
                    "winCount": 1,
                    "online": False,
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--round", type=int, action="append", dest="rounds")
    args = parser.parse_args()
    rounds = args.rounds or [1227, 1212]
    for round_no in rounds:
        for rank in (1, 2):
            rows = fetch_round_rank(round_no, rank)
            print(f"공식 조회 성공: {round_no}회 {rank}등 {len(rows)}건")
            if rows:
                sample = rows[0]
                print("샘플: " + json.dumps(sample, ensure_ascii=False))


if __name__ == "__main__":
    main()
