"""Fetch per-round rank 1/2 winning stores from the TodayLotto partner API.

The API key is read only from the environment (GitHub Actions Secret).
Published data is validated and atomically replaced; incomplete rounds are
never marked as fetched. Cumulative history is a point-in-time snapshot and
must be selected by newest round, not by max(count).
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API = "https://todaylotto.kr/api/partner/v1"
OUT = ROOT / "stores_12_detail.json"
META = ROOT / "stores_12_meta.json"
SNAPSHOT = ROOT / "stores_12_snapshot.json"
KEY = os.environ.get("TODAYLOTTO_API_KEY", "").strip()
SCHEMA_VERSION = 2
FIRST_COVERAGE_ROUND = 262


class AuthenticationError(RuntimeError):
    """The API key is missing, invalid, or lacks permission."""


def load(path: Path, default):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value
    except FileNotFoundError:
        return default
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"기존 데이터 파일을 읽지 못했습니다: {path.name}: {exc}") from exc


def atomic_json(path: Path, value) -> None:
    """Write a complete JSON document and atomically replace the old file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def publish(rows, meta):
    """Publish one atomic snapshot for the app, then update compatibility files."""
    snapshot = {
        "schemaVersion": SCHEMA_VERSION,
        "dataVersion": meta.get("lastAttemptAt"),
        "meta": meta,
        "rows": rows,
    }
    atomic_json(SNAPSHOT, snapshot)
    # Keep legacy paths available for older deployed app versions.
    atomic_json(OUT, rows)
    atomic_json(META, meta)


def request(path: str):
    if not KEY:
        raise AuthenticationError("TODAYLOTTO_API_KEY가 설정되지 않았습니다.")
    req = urllib.request.Request(
        API + path,
        headers={"X-API-Key": KEY, "User-Agent": "KkiKkiPick/2.0", "Accept": "application/json"},
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=25) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not isinstance(payload, dict) or payload.get("ok") is not True or not isinstance(payload.get("data"), dict):
                message = payload.get("message") or payload.get("error") if isinstance(payload, dict) else "응답 형식 오류"
                raise RuntimeError(message or "유효하지 않은 API 응답입니다.")
            return payload["data"]
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise AuthenticationError("API 키가 유효하지 않거나 권한이 없습니다. TODAYLOTTO_API_KEY Secret을 확인하세요.") from exc
            if exc.code == 429 and attempt < 3:
                retry_after = int(exc.headers.get("Retry-After", 0) or 0)
                time.sleep(max(retry_after, 3 * (attempt + 1)))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if attempt >= 3:
                raise
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("API 요청 재시도 횟수를 초과했습니다.")


def region(address: str | None):
    if not address:
        return None
    first = str(address).strip().split()[0] if str(address).strip() else ""
    for key, val in [
        ("서울", "서울"), ("부산", "부산"), ("대구", "대구"), ("인천", "인천"),
        ("광주", "광주"), ("대전", "대전"), ("울산", "울산"), ("세종", "세종"),
        ("경기", "경기"), ("강원", "강원"), ("충북", "충북"), ("충청북", "충북"),
        ("충남", "충남"), ("충청남", "충남"), ("전북", "전북"), ("전라북", "전북"),
        ("전남", "전남"), ("전라남", "전남"), ("경북", "경북"), ("경상북", "경북"),
        ("경남", "경남"), ("경상남", "경남"), ("제주", "제주"),
    ]:
        if first.startswith(key):
            return val
    return None


def nonnegative_int(value, field: str, *, required=False):
    if value is None:
        if required:
            raise ValueError(f"{field} 값이 없습니다.")
        return None
    if isinstance(value, bool):
        raise ValueError(f"{field} 값이 정수가 아닙니다.")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} 값이 정수가 아닙니다.") from exc
    if number < 0 or str(number) != str(value).strip():
        raise ValueError(f"{field} 값이 음수이거나 정수 형식이 아닙니다.")
    return number


def store_id_from_url(url):
    if not url:
        return None
    match = re.search(r"/store/([A-Za-z0-9_-]+)(?:[/?#]|$)", str(url))
    return match.group(1) if match else None


def normalize_shop(shop: dict, round_no: int, rank_no: int, row_index: int = 0):
    if not isinstance(shop, dict):
        raise ValueError("판매점 항목이 객체가 아닙니다.")
    online = shop.get("online") is True
    name = str(shop.get("name") or ("인터넷 구매" if online else "")).strip()
    address = str(shop.get("address") or "").strip()
    if not name:
        raise ValueError(f"{round_no}회 {rank_no}등 판매점 상호가 비어 있습니다.")
    if not online and not address:
        raise ValueError(f"{round_no}회 {rank_no}등 오프라인 판매점 주소가 비어 있습니다.")

    win_count = nonnegative_int(shop.get("winCount"), "winCount", required=True)
    if win_count == 0:
        raise ValueError("winCount가 0인 판매점 행은 허용하지 않습니다.")

    history_raw = shop.get("history")
    history = None
    if history_raw is not None:
        if not isinstance(history_raw, dict):
            raise ValueError("history 형식이 객체가 아닙니다.")
        history = {
            "rank1": nonnegative_int(history_raw.get("rank1"), "history.rank1"),
            "rank2": nonnegative_int(history_raw.get("rank2"), "history.rank2"),
        }
        own_history = history[f"rank{rank_no}"]
        if own_history is not None and own_history < (win_count or 1):
            raise ValueError(f"history.rank{rank_no}가 이번 회차 winCount보다 작습니다.")

    national = shop.get("nationalRank")
    national_rank = None
    national_tied = None
    if national is not None:
        if not isinstance(national, dict):
            raise ValueError("nationalRank 형식이 객체가 아닙니다.")
        national_rank = nonnegative_int(national.get("rank"), "nationalRank.rank")
        if national_rank == 0:
            raise ValueError("nationalRank.rank는 1 이상의 순위여야 합니다.")
        national_tied = national.get("tied") if isinstance(national.get("tied"), bool) else None

    method = shop.get("method")
    if method not in (None, "자동", "수동", "반자동"):
        method = str(method).strip() or None
    return {
        "round": round_no,
        "rank": rank_no,
        "name": name,
        "address": address,
        "mode": method or "정보 없음",
        "method": method,
        "winCount": win_count,
        "sido": region(address),
        "source": "todaylotto_partner_api",
        "online": online,
        "storeId": store_id_from_url(shop.get("url")),
        "sourceId": f"online-{rank_no}-{row_index}" if online else None,
        "url": shop.get("url") if isinstance(shop.get("url"), str) else None,
        "history": history,
        "nationalRank": national_rank,
        "nationalRankTied": national_tied,
        "title": shop.get("title") if isinstance(shop.get("title"), str) else None,
    }


def round_records(data: dict, expected_round: int):
    actual_round = nonnegative_int(data.get("round"), "round", required=True)
    if actual_round < 1 or actual_round != expected_round:
        raise ValueError(f"회차 불일치 또는 범위 오류: 요청 {expected_round}, 응답 {actual_round}")
    status = data.get("status") or {}
    if not isinstance(status, dict):
        raise ValueError("status 형식이 객체가 아닙니다.")
    if status.get("stores") is not True:
        return None  # 아직 공개되지 않음: fetchedRounds에 기록하지 않음
    stores = data.get("stores")
    if not isinstance(stores, dict):
        raise ValueError("status.stores=true 이지만 stores 객체가 없습니다.")

    normalized = []
    for key, rank_no in (("rank1", 1), ("rank2", 2)):
        items = stores.get(key)
        if not isinstance(items, list):
            raise ValueError(f"stores.{key} 배열이 없습니다.")
        for row_index, shop in enumerate(items):
            normalized.append(normalize_shop(shop, expected_round, rank_no, row_index))
    if not normalized:
        raise ValueError(f"{expected_round}회 판매점 공개 상태지만 1·2등 판매점 행이 비어 있습니다.")
    return normalized


def main():
    if not KEY:
        raise AuthenticationError("TODAYLOTTO_API_KEY Secret이 없습니다. 판매점 수집을 성공 처리하지 않습니다.")

    latest = request("/latest")
    latest_round = nonnegative_int(latest.get("round"), "latest.round", required=True)
    if latest_round < FIRST_COVERAGE_ROUND:
        raise RuntimeError(f"최신 회차({latest_round})가 수집 시작 회차보다 과거입니다.")

    rows = load(OUT, [])
    meta = load(META, {"fetchedRounds": []})
    if not isinstance(rows, list) or not isinstance(meta, dict):
        raise RuntimeError("기존 판매점 데이터 또는 메타데이터의 최상위 형식이 올바르지 않습니다.")
    fetched = {int(x) for x in meta.get("fetchedRounds", []) if str(x).isdigit()}
    targets = [r for r in range(FIRST_COVERAGE_ROUND, latest_round + 1) if r not in fetched or r > latest_round - 4]

    # Keep historical records and replace only a successfully re-fetched round.
    by_key = {}
    for item in rows:
        if not isinstance(item, dict):
            raise RuntimeError("기존 판매점 데이터에 객체가 아닌 행이 있습니다.")
        key = (int(item.get("round", 0)), int(item.get("rank", 0)), item.get("storeId") or item.get("sourceId") or "", item.get("name", ""), item.get("address", ""))
        by_key[key] = item

    round_status = dict(meta.get("roundStatus") or {})
    done = 0
    unpublished = 0
    failures = []
    for round_no in targets:
        try:
            data = request(f"/rounds/{round_no}")
            normalized = round_records(data, round_no)
            if normalized is None:
                round_status[str(round_no)] = {"status": "unpublished", "checkedAt": datetime.now(timezone.utc).isoformat()}
                unpublished += 1
                print(f"{round_no}: 판매점 자료 미공개 — 다음 실행에서 재확인")
            else:
                # Replace only this round after the complete response has passed validation.
                for key in [k for k in by_key if k[0] == round_no]:
                    del by_key[key]
                for item in normalized:
                    key = (round_no, item["rank"], item.get("storeId") or item.get("sourceId") or "", item["name"], item["address"])
                    by_key[key] = item
                fetched.add(round_no)
                round_status[str(round_no)] = {
                    "status": "published",
                    "recordCount": len(normalized),
                    "checkedAt": datetime.now(timezone.utc).isoformat(),
                }
                done += 1
            if done and done % 20 == 0:
                current_rows = sorted(by_key.values(), key=lambda x: (x["round"], x["rank"], x["name"], x["address"]))
                missing_coverage = [r for r in range(FIRST_COVERAGE_ROUND, latest_round + 1) if r not in fetched]
                current_meta = {
                    "schemaVersion": SCHEMA_VERSION,
                    "coverageStartRound": FIRST_COVERAGE_ROUND,
                    "fetchedRounds": sorted(fetched),
                    "latestRound": latest_round,
                    "coverageComplete": not missing_coverage,
                    "coverageMissingCount": len(missing_coverage),
                    "lastAttemptAt": datetime.now(timezone.utc).isoformat(),
                    "roundStatus": round_status,
                }
                publish(current_rows, current_meta)
                print(f"진행: 성공 {done}회 / 미공개 {unpublished}회 / 전체 대상 {len(targets)}회")
            time.sleep(1.1)  # 60 requests/minute limit: stay below the quota.
        except AuthenticationError:
            raise
        except Exception as exc:
            failures.append((round_no, str(exc)))
            round_status[str(round_no)] = {"status": "failed", "error": str(exc), "checkedAt": datetime.now(timezone.utc).isoformat()}
            print(f"{round_no}회 수집 실패 — 기존 데이터 보존, 다음 실행에서 재시도: {exc}")
            time.sleep(2)

    final_rows = sorted(by_key.values(), key=lambda x: (x["round"], x["rank"], x["name"], x["address"]))
    missing_coverage = [r for r in range(FIRST_COVERAGE_ROUND, latest_round + 1) if r not in fetched]
    final_meta = {
        "schemaVersion": SCHEMA_VERSION,
        "coverageStartRound": FIRST_COVERAGE_ROUND,
        "fetchedRounds": sorted(fetched),
        "latestRound": latest_round,
        "coverageComplete": not missing_coverage,
        "coverageMissingCount": len(missing_coverage),
        "lastAttemptAt": datetime.now(timezone.utc).isoformat(),
        "lastSuccessAt": datetime.now(timezone.utc).isoformat() if done else meta.get("lastSuccessAt"),
        "roundStatus": round_status,
        "lastRun": {"publishedRounds": done, "unpublishedRounds": unpublished, "failedRounds": len(failures)},
    }
    publish(final_rows, final_meta)
    print(f"판매점 수집 종료: 총 {len(final_rows)}행 / 성공 {done}회 / 미공개 {unpublished}회 / 실패 {len(failures)}회 / 최신 {latest_round}회")
    if failures:
        raise RuntimeError(f"일부 회차 수집 실패: {len(failures)}회. 기존 데이터는 보존했고 다음 실행에서 재시도합니다.")
    if not done and targets:
        print("이번 실행에서 새로 확정된 판매점 회차는 없습니다. 미공개 또는 기존 수집분입니다.")


if __name__ == "__main__":
    main()
