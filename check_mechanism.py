"""Offline structural/data checks. Does not call external services or devices."""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
checks = []


def check(name, status, detail):
    checks.append((name, status, detail))


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


# Python syntax for every pipeline script.
for filename in ("update.py", "stores.py", "fetch_12_stores.py", "check_mechanism.py"):
    try:
        ast.parse(read(filename))
        check(f"{filename} 문법", "PASS", "Python AST 파싱")
    except (SyntaxError, OSError) as exc:
        check(f"{filename} 문법", "FAIL", str(exc))

# JSON parsing and content-aware data checks.
json_files = ("stores.json", "stores_detail.json", "stores_12_detail.json", "stores_12_meta.json", "stores_12_snapshot.json", "stores_snapshot.json", "data_updates_log.json", "manifest.webmanifest")
parsed = {}
for filename in json_files:
    try:
        parsed[filename] = json.loads(read(filename))
        check(f"{filename} JSON", "PASS", "파싱 성공")
    except Exception as exc:
        check(f"{filename} JSON", "FAIL", str(exc))

stores = parsed.get("stores.json")
if isinstance(stores, dict) and stores:
    rounds = [int(x) for x in stores if str(x).isdigit()]
    valid = bool(rounds) and all(isinstance(v, dict) and all(isinstance(n, int) and n >= 0 for n in v.values()) for v in stores.values())
    check("지역별 판매점 집계", "PASS" if valid else "FAIL", f"{len(rounds)}회분 / {min(rounds)}~{max(rounds)}회")
else:
    check("지역별 판매점 집계", "FAIL", "데이터가 비어 있거나 객체 형식이 아닙니다.")

for filename, label in (("stores_detail.json", "기존 개별 판매점"), ("stores_12_detail.json", "1·2등 개별 판매점")):
    value = parsed.get(filename)
    if isinstance(value, list) and value:
        check(label, "PASS", f"{len(value)}행 존재")
    elif isinstance(value, list):
        check(label, "WARN", "JSON 형식은 정상이지만 데이터가 비어 있습니다. 실제 순위·상세 목록은 아직 표시할 수 없습니다.")
    else:
        check(label, "FAIL", "최상위 형식이 배열이 아닙니다.")

region_snapshot = parsed.get("stores_snapshot.json")
if isinstance(region_snapshot, dict):
    aggregate = region_snapshot.get("aggregate")
    details = region_snapshot.get("details")
    coherent = isinstance(aggregate, dict) and isinstance(details, list) and region_snapshot.get("roundCount") == len(aggregate) and region_snapshot.get("detailRecordCount") == len(details)
    check("지역 판매점 단일 스냅샷", "PASS" if coherent else "FAIL", "집계·상세 데이터와 개수가 같은 버전으로 묶임")
else:
    check("지역 판매점 단일 스냅샷", "FAIL", "스냅샷 객체가 없습니다.")

meta = parsed.get("stores_12_meta.json")
snapshot = parsed.get("stores_12_snapshot.json")
if isinstance(meta, dict) and isinstance(snapshot, dict):
    fetched = meta.get("fetchedRounds") or []
    snapshot_rows = snapshot.get("rows")
    if fetched and isinstance(snapshot_rows, list) and snapshot_rows:
        check("파트너 API 수집 메타", "PASS", f"{len(fetched)}회 수집 완료 표시 / {len(snapshot_rows)}행")
    else:
        check("파트너 API 수집 메타", "WARN", "수집 완료 회차가 없습니다. API 키 등록 및 실제 수집이 필요합니다.")
    check("단일 스냅샷 구조", "PASS" if isinstance(snapshot_rows, list) and isinstance(snapshot.get("meta"), dict) else "FAIL", "행 데이터와 메타데이터를 하나의 JSON으로 원자 발행")

# Manifest icon declarations must match the actual PNG dimensions.
try:
    manifest = parsed.get("manifest.webmanifest") or {}
    icon_status = True
    icon_notes = []
    import struct
    for icon in manifest.get("icons", []):
        name = icon.get("src")
        raw = (ROOT / name).read_bytes()
        width, height = struct.unpack(">II", raw[16:24])
        expected = icon.get("sizes")
        icon_status &= expected == f"{width}x{height}"
        icon_notes.append(f"{name}={width}x{height} (manifest {expected})")
    check("PWA 아이콘 실제 크기", "PASS" if icon_status else "FAIL", "; ".join(icon_notes))
except Exception as exc:
    check("PWA 아이콘 실제 크기", "FAIL", str(exc))

# Embedded draw data: actual seven-number rows, not merely the presence of a constant.
index = read("index.html")
match = re.search(r"const\s+INITIAL_DATA\s*=\s*\{(.*?)\}\s*;", index, re.S)
rounds = []
valid_draws = bool(match)
if match:
    for round_text, values_text in re.findall(r"(\d+)\s*:\s*\[([0-9,\s]+)\]", match.group(1)):
        values = [int(x.strip()) for x in values_text.split(",") if x.strip()]
        rounds.append(int(round_text))
        valid_draws &= len(values) == 7 and len(set(values)) == 7 and all(1 <= n <= 45 for n in values)
check("앱 내 회차 데이터", "PASS" if valid_draws and rounds == sorted(set(rounds)) else "FAIL", f"{len(rounds)}회분 / 번호 범위·중복 검사")
prize_match = re.search(r"const\s+INITIAL_PRIZE_DATA\s*=\s*(\{.*?\})\s*;", index, re.S)
if prize_match:
    try:
        prize_data = json.loads(prize_match.group(1))
        check("앱 내 당첨금 데이터", "PASS" if prize_data else "WARN", f"{len(prize_data)}회분" if prize_data else "초기 당첨금 자료가 비어 있어 자동 수집 전까지 표시되지 않습니다.")
    except Exception as exc:
        check("앱 내 당첨금 데이터", "FAIL", f"상수 JSON 파싱 실패: {exc}")
else:
    check("앱 내 당첨금 데이터", "FAIL", "INITIAL_PRIZE_DATA 상수를 찾지 못했습니다.")

# UI / data integrity safeguards.
check("기존 브라우저 회차 병합", "PASS" if "...INITIAL_DATA" in index and "kk-repair-data" in index else "FAIL", "기존 localStorage에 최신 배포 회차를 병합")
check("저장 데이터 덮어쓰기 보호", "PASS" if "손상되었거나 읽을 수 없던 원본 값" in index and "if(blocked)return" in index else "FAIL", "손상 데이터 발견 시 자동 저장 중단")
check("전체 앱 백업", "PASS" if "function exportLocalBackup" in index and "backupSchema:1" in index else "FAIL", "kk- 접두어 localStorage 원본 문자열을 백업")
check("모바일 메뉴 줄바꿈", "PASS" if "flex-wrap:wrap!important" in index and "white-space:normal" in index and "flex-wrap:nowrap!important" not in index else "FAIL", "작은 화면에서 메뉴 강제 가로 스크롤 제거")
check("QR 주소 검증", "PASS" if "qr.dhlottery.co.kr" in index and "u.hostname.toLowerCase()" in index else "FAIL", "외부 임의 URL의 v 파라미터 거부")
check("QR 대체 디코더", "PASS" if "jsqr@1.4.0" in index and "window.jsQR" in index else "WARN", "BarcodeDetector 미지원 브라우저용 jsQR 대체 경로")
check("QR 카메라 정리", "PASS" if "getTracks().forEach(track=>track.stop())" in index and "cancelAnimationFrame" in index else "FAIL", "카메라 트랙과 프레임 루프 정리")

sw = read("sw.js")
registration = bool(re.search(r"<script>\s*if\s*\('serviceWorker'\s+in\s+navigator\)", index))
check("서비스워커 등록 실행 위치", "PASS" if registration else "FAIL", "실제 script 태그 안에서 등록")
check("서비스워커 캐시 소유권", "PASS" if "CACHE_PREFIX" in sw and "LEGACY_APP_CACHES" in sw and "key.startsWith(CACHE_PREFIX)" in sw and "LEGACY_APP_CACHES.has(key)" in sw else "FAIL", "다른 앱 캐시 전체 삭제 방지")
check("오류 응답 캐시 방지", "PASS" if "response.ok" in sw and "contentType.includes('json')" in sw else "FAIL", "404/HTML을 JSON 캐시에 저장하지 않음")

# Workflows: schedules and correct output artifacts.
workflow = read(".github/workflows/update.yml")
store_workflow = read(".github/workflows/update-stores.yml")
check("번호 자동화 예약", "PASS" if "0 13 * * 6" in workflow and "python update.py" in workflow else "FAIL", "토요일 22:00 KST cron / update.py")
check("명당 자동화 예약", "PASS" if "30 18 * * *" in store_workflow and "TODAYLOTTO_API_KEY" in store_workflow and "stores_12_snapshot.json" in store_workflow else "FAIL", "매일 03:30 KST / Secret / 스냅샷 커밋")
check("부분 수집 상태 커밋 후 실패", "PASS" if "continue-on-error: true" in store_workflow and "steps.partner_sync.outcome == 'failure'" in store_workflow else "FAIL", "검증된 부분 데이터와 실패 상태를 저장하되 Actions는 실패 표시")
check("정정 이력", "PASS" if "provider_correction" in read("update.py") and "prize_provider_correction" in read("update.py") and "data_updates_log.json" in read("update.py") else "FAIL", "번호·당첨금 제공자 정정 이력")
check("API 키 미설정 처리", "PASS" if "TODAYLOTTO_API_KEY Secret이 없습니다" in read("fetch_12_stores.py") and "raise AuthenticationError" in read("fetch_12_stores.py") else "FAIL", "키가 없을 때 성공으로 오인하지 않음")
check("판매점 수집 범위 표시", "PASS" if "coverageComplete" in read("fetch_12_stores.py") and "coverageMissingCount" in read("fetch_12_stores.py") and "storeMeta.coverageComplete" in index else "FAIL", "전체 회차 수집 완료 여부와 미확정 범위를 UI에 표시")

# Run deterministic fixture tests; no network or device access.
try:
    result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=ROOT, capture_output=True, text=True, timeout=60)
    status = "PASS" if result.returncode == 0 else "FAIL"
    check("오프라인 단위 테스트", status, (result.stdout + result.stderr).strip()[-1800:] or "테스트 출력 없음")
except Exception as exc:
    check("오프라인 단위 테스트", "FAIL", str(exc))

for name, status, detail in checks:
    print(f"{status} | {name} | {detail}")

passed = sum(status == "PASS" for _, status, _ in checks)
warned = sum(status == "WARN" for _, status, _ in checks)
failed = sum(status == "FAIL" for _, status, _ in checks)
print(f"\\n결과: PASS {passed} / WARN {warned} / FAIL {failed} / 전체 {len(checks)}")
print("주의: 외부 API·GitHub Actions·배포 사이트·실제 카메라·실제 푸시는 이 오프라인 검사에서 실행하지 않습니다.")
sys.exit(1 if failed else 0)
