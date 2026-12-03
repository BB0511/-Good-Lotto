끼끼의 픽 - 메커니즘 통합 패키지

기존 화면과 기능을 유지하면서 다음 구성요소를 추가했습니다.
- 사용자 후기: reviews.html (Firebase Firestore 연동)
- 휴대폰 푸시 등록: notification-setup.html
- Firebase 백그라운드 알림: firebase-messaging-sw.js
- 주간 푸시 서버: firebase/functions/index.js (매주 토요일 23:30 한국시간)
- Firestore 보안 규칙: firebase/firestore.rules
- Firebase 설정 예시: firebase/firebase-config.example.js
- 기존 자동 회차/판매점 업데이트 workflow와 Python 스크립트 유지

반드시 읽을 문서: SETUP_BACKEND_필수.txt

중요한 한계
Firebase 프로젝트 생성, VAPID 키, Firestore/Functions 배포는 계정 소유자의 권한이 필요합니다. 이 항목들은 코드만으로 자동 생성할 수 없으며 현재 ZIP에는 비밀키나 사용자 프로젝트 설정값을 포함하지 않습니다. Firebase 설정 전에는 후기/푸시가 실제 서비스로 작동하지 않습니다.
개인 저장 복권의 자동 당첨 푸시는 아직 서버 동기화/사용자 인증 설계가 구현되지 않았습니다.
동행복권 실 API, pyony.com 판매점 수집, GitHub Actions, 실제 카메라/푸시의 실환경 검증은 별도 수행해야 합니다.

추가: 1·2등 판매점 및 명당 순위
- 홈 화면 전국 명당 TOP 10, 별도 명당 순위 메뉴 TOP 100
- 이름/주소 검색, 시도 필터, 종합·1등·2등 기준 정렬
- 회차별 1·2등 판매점 데이터로 당첨지역 지도 패널 갱신
- 데이터 출처: 투데이로또 파트너 API(제3자 가공 자료). API 키는 GitHub Actions Secret에만 저장
- 초기 누적 수집은 262회부터 최신 회차까지 약 991회 API 요청이 필요하므로 20분 안팎 걸릴 수 있음(호출 제한 준수)

2026-12-03 감사·수정 상태
- 기존 프로젝트를 보존한 상태로 저장 데이터 보호, 전체 앱 백업/병합 복원, 회차 업데이트 정정 이력, 판매점 스냅샷 발행, QR 카메라 정리, 서비스워커 및 모바일 메뉴를 보강했습니다.
- 오프라인 단위 테스트 14개 통과, 구조 검사 PASS 34 / WARN 4 / FAIL 0.
- 단, 원본 ZIP의 stores_detail.json 및 stores_12_detail.json은 비어 있고 TODAYLOTTO_API_KEY가 없어 실제 명당 순위 데이터는 아직 없습니다.
- GitHub Actions/Pages 실배포, 휴대폰 카메라, Firebase/푸시 실환경은 별도 확인이 필요합니다.
- 자세한 내용은 AUDIT_REPORT_2026-12-03.md와 CHANGELOG_2026-12-03.md를 확인하세요.
