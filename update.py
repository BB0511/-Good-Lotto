"""끼끼의 픽 - 동행복권 회차별 당첨번호·당첨금 자동 반영.

2026년 동행복권 lt645 JSON 응답을 사용합니다.
기존 화면/INITIAL_DATA 형식을 유지하고, 당첨금 정보는 INITIAL_PRIZE_DATA에 저장합니다.
"""
import json
import re
import time
import urllib.parse
import urllib.request
import urllib.error
import socket
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

INDEX = Path("index.html")
BASE = "https://www.dhlottery.co.kr/lt645"
VISIONARY_ALL_URL = "https://visionary153.github.io/lotto-api/results/all.json"
VISIONARY_CACHE = None
LATEST_SOURCE = "dhlottery_lt645"
ROWS_SOURCE = "dhlottery_lt645"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; KkiKkiLottoUpdater/1.1)",
    "Referer": "https://www.dhlottery.co.kr/lt645/result",
    "Accept": "application/json, text/plain, */*",
}


def get_json(url, params=None):
    """동행복권 API를 일시적 통신 장애에 대비해 재시도합니다."""
    if params:
        url += "?" + urllib.parse.urlencode(params)

    last_error = None
    for attempt in range(1, 6):
        request = urllib.request.Request(url, headers=HEADERS)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                raw = response.read().decode("utf-8")
            payload = json.loads(raw)
            rows = payload.get("data", {}).get("list")
            if not isinstance(rows, list):
                raise RuntimeError("동행복권 응답에 data.list 배열이 없습니다.")
            return rows
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError,
                socket.timeout, ConnectionError) as exc:
            last_error = exc
            if attempt == 5:
                break
            wait_seconds = min(5 * attempt, 25)
            print(f"동행복권 접속 실패 ({attempt}/5): {exc}; {wait_seconds}초 후 재시도합니다.", flush=True)
            time.sleep(wait_seconds)
        except json.JSONDecodeError as exc:
            raise RuntimeError("동행복권 응답을 JSON으로 해석하지 못했습니다.") from exc

    raise RuntimeError(f"동행복권 서버에 5회 접속을 시도했지만 실패했습니다: {last_error}") from last_error


def normalize_row(row, expected_round=None):
    round_no = int(row["ltEpsd"])
    if expected_round is not None and round_no != expected_round:
        raise ValueError(f"회차 불일치: 요청 {expected_round}, 응답 {round_no}")
    numbers = [int(row[f"tm{i}WnNo"]) for i in range(1, 7)]
    bonus = int(row["bnsWnNo"])
    if len(set(numbers + [bonus])) != 7 or any(n < 1 or n > 45 for n in numbers + [bonus]):
        raise ValueError(f"{round_no}회 당첨번호 형식 오류")
    return round_no, sorted(numbers) + [bonus]


def prize_record(row):
    """회차별 등수별 1게임당 금액·당첨 게임 수와 1등 구매방식 집계."""
    result = {}
    for rank in range(1, 6):
        amount = row.get(f"rnk{rank}WnAmt")
        winners = row.get(f"rnk{rank}WnNope")
        total = row.get(f"rnk{rank}SumWnAmt")
        if amount is not None or winners is not None or total is not None:
            result[f"rank{rank}"] = {
                "perGame": int(amount) if amount is not None else None,
                "winners": int(winners) if winners is not None else None,
                "total": int(total) if total is not None else None,
            }
    for key, field in (("auto", "winType1"), ("manual", "winType2"), ("semi", "winType3")):
        if row.get(field) is not None:
            result[key] = int(row[field])
    if row.get("ltRflYmd"):
        result["date"] = str(row["ltRflYmd"])
    if row.get("wholEpsdSumNtslAmt") is not None:
        result["sales"] = int(row["wholEpsdSumNtslAmt"])
    return result


def visionary_records():
    """비공식 Visionary153 공개 JSON을 공식 API 장애 시 보조 데이터로 읽습니다."""
    global VISIONARY_CACHE
    if VISIONARY_CACHE is not None:
        return VISIONARY_CACHE
    request = urllib.request.Request(VISIONARY_ALL_URL, headers={"User-Agent": "KkiKkiLottoUpdater/1.2", "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if isinstance(payload, dict):
        payload = payload.get("results", payload.get("rounds", payload.get("data", payload)))
    if not isinstance(payload, list) or not payload:
        raise RuntimeError("Visionary153 전체 회차 응답이 배열이 아니거나 비어 있습니다.")
    clean = {}
    for item in payload:
        if not isinstance(item, dict):
            continue
        r = int(item.get("round", 0))
        nums = item.get("numbers")
        bonus = item.get("bonus")
        if r < 1 or not isinstance(nums, list) or len(nums) != 6:
            continue
        values = [int(n) for n in nums] + [int(bonus)]
        if len(set(values)) != 7 or any(n < 1 or n > 45 for n in values):
            continue
        ranks = item.get("ranks") if isinstance(item.get("ranks"), list) else []
        row = {"ltEpsd": r, **{f"tm{i+1}WnNo": int(nums[i]) for i in range(6)}, "bnsWnNo": int(bonus),
               "ltRflYmd": item.get("date"), "wholEpsdSumNtslAmt": item.get("totalSales")}
        for prize in ranks:
            if not isinstance(prize, dict):
                continue
            rank = int(prize.get("rank", 0))
            if 1 <= rank <= 5:
                amount = prize.get("prize")
                winners = prize.get("winners")
                row[f"rnk{rank}WnAmt"] = amount
                row[f"rnk{rank}WnNope"] = winners
                row[f"rnk{rank}SumWnAmt"] = (int(amount) * int(winners)) if amount is not None and winners is not None else None
        methods = item.get("firstPrizeMethods") or {}
        if isinstance(methods, dict):
            row.update({"winType1": methods.get("auto"), "winType2": methods.get("manual"), "winType3": methods.get("semiAuto")})
        clean[r] = row
    if not clean:
        raise RuntimeError("Visionary153 응답에서 유효한 회차 데이터를 찾지 못했습니다.")
    VISIONARY_CACHE = clean
    return clean


def fetch_latest_row():
    global LATEST_SOURCE
    try:
        rows = get_json(f"{BASE}/selectPstLt645Info.do")
        if rows:
            LATEST_SOURCE = "dhlottery_lt645"
            return max(rows, key=lambda row: int(row["ltEpsd"]))
        raise RuntimeError("동행복권 최신 회차 응답이 비어 있습니다.")
    except Exception as official_error:
        print(f"동행복권 최신 회차 조회 실패: {official_error}; Visionary153 보조 데이터로 재시도합니다.", flush=True)
        records = visionary_records()
        LATEST_SOURCE = "visionary153_fallback"
        return records[max(records)]


def _fetch_rows_dhlottery(start_round, end_round):
    """동행복권 공식 API에서 10회 안팎 묶음으로 조회하고 누락은 개별 재조회."""
    found = {}
    start = start_round
    while start <= end_round:
        end = min(end_round, start + 9)
        center = (start + end) // 2
        rows = get_json(
            f"{BASE}/selectPstLt645InfoNew.do",
            {"srchDir": "center", "srchLtEpsd": center},
        )
        for row in rows:
            try:
                r, nums = normalize_row(row)
                if start <= r <= end:
                    found[r] = (nums, prize_record(row))
            except (KeyError, TypeError, ValueError):
                continue
        start = end + 1
        time.sleep(0.25)
    missing = [r for r in range(start_round, end_round + 1) if r not in found]
    for r in missing:
        rows = get_json(
            f"{BASE}/selectPstLt645InfoNew.do",
            {"srchDir": "center", "srchLtEpsd": r},
        )
        row = next((x for x in rows if int(x.get("ltEpsd", -1)) == r), None)
        if row is None:
            raise RuntimeError(f"동행복권에서 {r}회 데이터를 찾지 못했습니다.")
        nums = normalize_row(row, r)[1]
        found[r] = (nums, prize_record(row))
        time.sleep(0.25)
    return found


def fetch_rows(start_round, end_round):
    """공식 API 우선, 장애 시 Visionary153 전체 JSON을 1회 읽어 보완합니다."""
    global ROWS_SOURCE
    try:
        result = _fetch_rows_dhlottery(start_round, end_round)
        ROWS_SOURCE = "dhlottery_lt645"
        return result
    except Exception as official_error:
        print(f"동행복권 회차별 조회 실패: {official_error}; Visionary153 보조 데이터로 재시도합니다.", flush=True)
        ROWS_SOURCE = "visionary153_fallback"
        records = visionary_records()
        found = {}
        missing = []
        for r in range(start_round, end_round + 1):
            row = records.get(r)
            if row is None:
                missing.append(r)
                continue
            nums = normalize_row(row, r)[1]
            found[r] = (nums, prize_record(row))
        if missing:
            raise RuntimeError(f"보조 API에서도 회차 데이터를 찾지 못했습니다: {missing[:20]}")
        return found


def locate_object(source, name):
    pattern = rf"(const\s+{re.escape(name)}\s*=\s*)\{{(.*?)\}}(\s*;)"
    match = re.search(pattern, source, re.S)
    if not match:
        raise RuntimeError(f"index.html에서 {name} 영역을 찾지 못했습니다.")
    return match


def read_existing_data(source):
    match = locate_object(source, "INITIAL_DATA")
    data = {}
    for round_text, values_text in re.findall(r"(\d+)\s*:\s*\[([0-9,\s]+)\]", match.group(2)):
        values = [int(value.strip()) for value in values_text.split(",") if value.strip()]
        if len(values) == 7 and len(set(values)) == 7 and all(1 <= n <= 45 for n in values):
            data[int(round_text)] = sorted(values[:6]) + [values[6]]
    if not data:
        raise RuntimeError("기존 회차 데이터가 비어 있거나 형식이 올바르지 않습니다.")
    return match, data


def read_existing_prizes(source):
    try:
        match = locate_object(source, "INITIAL_PRIZE_DATA")
    except RuntimeError:
        return None, {}
    try:
        value = json.loads("{" + match.group(2) + "}")
    except json.JSONDecodeError as exc:
        raise RuntimeError("INITIAL_PRIZE_DATA 형식이 올바르지 않습니다.") from exc
    return match, {int(k): v for k, v in value.items()}


def js_object(data):
    return json.dumps({str(k): data[k] for k in sorted(data)}, ensure_ascii=False, separators=(",", ":"))


def js_number_object(data):
    return "{" + ",".join(f"{k}:[{','.join(map(str, data[k]))}]" for k in sorted(data)) + "}"


def atomic_write(path, content):
    """Replace a file only after the complete new content has been written."""
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def merge_prize_record(old, fresh):
    """Apply only published fields; preserve last-known values while results are pending."""
    merged = dict(old or {})
    for key in ("rank1", "rank2", "rank3", "rank4", "rank5"):
        value = fresh.get(key)
        if isinstance(value, dict) and value.get("perGame") is not None and value.get("winners") is not None:
            merged[key] = value
    for key in ("auto", "manual", "semi", "date", "sales"):
        if fresh.get(key) is not None:
            merged[key] = fresh[key]
    return merged


def main():
    if not INDEX.exists():
        raise FileNotFoundError("index.html 파일을 찾을 수 없습니다.")
    source = INDEX.read_text(encoding="utf-8")
    data_match, old_data = read_existing_data(source)
    prize_match, old_prizes = read_existing_prizes(source)
    old_latest = max(old_data)
    latest_row = fetch_latest_row()
    api_latest, latest_numbers = normalize_row(latest_row)
    print(f"앱 데이터 최신 회차: {old_latest}회 / 동행복권 최신 회차: {api_latest}회")
    if api_latest < old_latest:
        raise RuntimeError("동행복권 최신 회차가 앱보다 과거입니다. 기존 데이터를 변경하지 않습니다.")

    # 최초 1회는 앱에 들어 있는 전체 회차의 당첨금 자료를 채우고, 이후에는 빠진 회차만 조회합니다.
    prize_start = min(old_data)
    prize_missing = [
        r for r in range(prize_start, api_latest + 1)
        if not all(
            isinstance(old_prizes.get(r, {}).get(f"rank{k}"), dict)
            and old_prizes[r][f"rank{k}"].get("perGame") is not None
            and old_prizes[r][f"rank{k}"].get("winners") is not None
            for k in range(1, 6)
        )
    ]
    # Fill historical holes as well as rounds newer than the local baseline.
    number_missing = [r for r in range(prize_start, api_latest + 1) if r not in old_data]
    # Recheck the newest four published rounds for provider corrections and delayed prize fields.
    refresh_rounds = list(range(max(prize_start, api_latest - 3), api_latest + 1))
    needed = sorted(set(prize_missing + number_missing + refresh_rounds))
    fetched = fetch_rows(needed[0], needed[-1]) if needed else {}

    changes = []
    applied_at = datetime.now(timezone.utc).isoformat()
    for r, (fresh_numbers, fresh_prizes) in fetched.items():
        previous_numbers = old_data.get(r)
        if previous_numbers is None:
            old_data[r] = fresh_numbers
            changes.append({"round": r, "kind": "new_draw", "reason": "신규 회차 공식 결과 반영", "source": ROWS_SOURCE, "appliedAt": applied_at, "new": fresh_numbers})
        elif previous_numbers != fresh_numbers:
            old_data[r] = fresh_numbers
            changes.append({"round": r, "kind": "provider_correction", "reason": "동행복권 재조회 값 변경", "source": ROWS_SOURCE, "appliedAt": applied_at, "old": previous_numbers, "new": fresh_numbers})
        previous_prizes = old_prizes.get(r, {})
        merged_prizes = merge_prize_record(previous_prizes, fresh_prizes)
        if merged_prizes != previous_prizes:
            old_prizes[r] = merged_prizes
            changes.append({
                "round": r,
                "kind": "prize_data_added" if not previous_prizes else "prize_provider_correction",
                "reason": "동행복권 등위별 당첨금 공개 자료 반영 또는 재조회 변경",
                "source": ROWS_SOURCE,
                "appliedAt": applied_at,
                "old": previous_prizes,
                "new": merged_prizes,
            })

    # Latest single-round response is an independent confirmation of the newest draw.
    if api_latest not in old_data or old_data[api_latest] != latest_numbers:
        previous = old_data.get(api_latest)
        old_data[api_latest] = latest_numbers
        changes.append({"round": api_latest, "kind": "latest_confirmation" if previous is None else "provider_correction", "reason": "최신 회차 응답 재확인", "source": LATEST_SOURCE, "appliedAt": applied_at, **({"old": previous} if previous is not None else {}), "new": latest_numbers})

    log_path = Path("data_updates_log.json")
    try:
        update_log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else []
        if not isinstance(update_log, list):
            update_log = []
    except (OSError, json.JSONDecodeError):
        update_log = []
    if changes:
        update_log.extend(changes)
        update_log = update_log[-500:]

    new_data = js_number_object(old_data)
    source = source[:data_match.start()] + data_match.group(1) + new_data + data_match.group(3) + source[data_match.end():]
    prize_match, _ = read_existing_prizes(source)
    new_prizes = js_object(old_prizes)
    if prize_match:
        source = source[:prize_match.start()] + prize_match.group(1) + new_prizes + prize_match.group(3) + source[prize_match.end():]
    else:
        # 구버전 앱 파일에 데이터 상수를 추가하는 경우에도 화면 구조는 변경하지 않습니다.
        marker = "const REGIONS={"
        if marker not in source:
            raise RuntimeError("INITIAL_PRIZE_DATA 삽입 위치를 찾지 못했습니다.")
        source = source.replace(marker, "const INITIAL_PRIZE_DATA=" + new_prizes + ";\n" + marker, 1)
    atomic_write(INDEX, source)
    if changes:
        atomic_write(log_path, json.dumps(update_log, ensure_ascii=False, indent=2) + "\n")
    print(f"당첨번호 최신: {api_latest}회 / 당첨금 자료: {len(old_prizes)}회 / 재확인 범위: {len(refresh_rounds)}회 / 변경 이력: {len(changes)}건")


if __name__ == "__main__":
    main()
