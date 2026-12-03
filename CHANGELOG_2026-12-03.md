# 끼끼의 픽 변경 내역 — 2026-12-03

## 핵심 수정

1. **사용자 데이터 보호**
   - 손상된 localStorage JSON 또는 스키마 오류가 발견되면 해당 값을 기본값으로 덮어쓰지 않고 자동 저장을 차단합니다.
   - 저장 회차 데이터는 기존 브라우저 데이터에 새 배포 기본 회차를 병합합니다.
   - 전체 `kk-` localStorage 키를 원본 문자열 그대로 백업하고, 백업 복원 시 기존 데이터를 삭제하지 않고 병합합니다.
   - 기록 복원은 번호 조합만으로 중복 제거하지 않습니다. ID가 없는 구매 기록도 별도 기록으로 추가합니다.

2. **당첨 데이터 자동 갱신**
   - 최신 4회차를 재조회해 제공자 정정 및 늦게 확정된 당첨금 필드를 반영합니다.
   - 번호 신규 반영, 번호 정정, 당첨금 반영·정정 사유를 `data_updates_log.json`에 기록합니다.
   - `index.html`은 임시 파일 작성 후 원자 교체합니다.

3. **판매점 데이터 파이프라인**
   - pyony 수집 결과를 집계·상세가 함께 들어 있는 `stores_snapshot.json`으로 원자 발행합니다.
   - 페이지 수를 확인할 수 없거나 전체 페이지 수집이 끝나지 않으면 기존 스냅샷을 유지합니다.
   - 1·2등 파트너 자료는 `stores_12_snapshot.json`으로 행과 메타데이터를 함께 발행합니다.
   - API 키 누락은 수집 성공으로 처리하지 않습니다.
   - 회차 불일치, 누락된 배열, 빈 게시 데이터, 누락·오류 `winCount`, `history`, `nationalRank`를 검증합니다.
   - 부분 수집 오류는 상태를 저장하되 Actions 작업 자체는 실패로 남깁니다.

4. **명당 순위 정확성**
   - API가 제공하는 누적 `history`의 최신 회차 스냅샷을 사용하며 단순 `max()`로 정정 감소분을 무시하지 않습니다.
   - 1등/2등 당첨 게임 수와 실제 배출 회차 수를 분리합니다.
   - 알 수 없는 게임 수를 1로 가정하지 않고, 누적값이 확인되지 않은 매장은 순위 계산에서 제외합니다.
   - 온라인 구매는 오프라인 매장 순위에서 제외합니다.
   - 제공 매장 ID를 활용하고, ID가 없는 경우 상호·주소를 보수적으로 사용합니다.
   - TOP 10과 TOP 100은 같은 정렬 배열을 사용합니다.

5. **QR 및 모바일 UI**
   - URL은 `https://qr.dhlottery.co.kr`만 허용합니다.
   - `BarcodeDetector` 미지원 시 고정 버전 jsQR로 대체합니다.
   - HTTPS/카메라 지원·권한·장치 오류를 구분하고, 카메라 종료·탭 이동·화면 숨김 시 트랙과 프레임 루프를 정리합니다.
   - 후면/전면 카메라 전환을 추가합니다.
   - 카메라 미리보기는 페이지 스와이프 대상에서 제외합니다.
   - 작은 화면 메뉴는 줄바꿈되며 주요 버튼의 최소 높이를 44px로 보강합니다.

6. **PWA 및 Firebase 구성**
   - 서비스워커 등록 코드를 실제 script 태그 안으로 이동했습니다.
   - 서비스워커는 자체 캐시와 명시된 구형 앱 캐시만 정리합니다.
   - 404/오류 HTML을 JSON 캐시에 저장하지 않고, 검색 쿼리를 제거한 캐시 키로 데이터 파일을 재사용합니다.
   - `icon-192.png`와 `icon-512.png`를 선언된 실제 픽셀 크기로 리사이즈했습니다.
   - FCM 서비스워커 scope를 `./firebase/`로 분리해 PWA 서비스워커를 덮어쓰지 않게 했습니다.
   - Firebase 설정 예시를 Window/Service Worker 양쪽에서 동작하도록 `self`에 할당합니다.
   - 예약 푸시 문구는 데이터 갱신 성공을 보증하지 않는 정기 확인 알림으로 수정했습니다.

## 변경 파일

- `index.html`
- `update.py`
- `stores.py`
- `fetch_12_stores.py`
- `check_mechanism.py`
- `stores.html`
- `sw.js`
- `.github/workflows/update.yml`
- `.github/workflows/update-stores.yml`
- `notification-setup.html`
- `firebase/firebase-config.example.js`
- `firebase/functions/index.js`
- `icon-192.png`
- `icon-512.png`
- `stores_snapshot.json` (신규)
- `stores_12_snapshot.json` (신규)
- `data_updates_log.json` (신규)
- `tests/test_data_pipeline.py` (신규)
- `AUDIT_REPORT_2026-12-03.md` (신규)
- `CHANGELOG_2026-12-03.md` (신규)
- `MECHANISM_STATUS.txt`

## 보존 파일

- `Data.js`는 기존 패키지의 미참조 레거시 파일로 판단했지만, 참조 여부를 더 넓게 확인할 수 있도록 삭제하지 않았습니다.
- Firebase 후기·푸시 관련 파일은 기존 구조를 보존했습니다. 실제 Firebase 설정·배포는 수행하지 않았습니다.
- 기존 앱 ID/manifest start_url/scope, 사용자 기록 키, 기존 주요 화면과 조합 생성 코드는 유지했습니다.

## 검증 결과

- `python -m py_compile update.py stores.py fetch_12_stores.py check_mechanism.py`: 통과
- `python -m unittest discover -s tests -v`: 13개 통과
- `python check_mechanism.py`: PASS 34 / WARN 4 / FAIL 0
- TypeScript parser로 JSX 스크립트 구문 검사: 통과
- HTML 인라인 JS 및 서비스워커/Cloud Function JS 구문 검사: 통과
- PNG 실제 크기와 manifest 선언 일치: 통과

## 미완료

- 실 API, GitHub Actions, Pages, 실제 Android/iOS 카메라, Firebase/푸시 실환경 검증
- API 키가 없으므로 1·2등 판매점 자료 및 실제 명당 순위 생성
- 판매점 좌표 확보 및 정확한 개별 위치 핀
- 외부 CDN 의존성을 제거한 완전 오프라인 앱 패키징
