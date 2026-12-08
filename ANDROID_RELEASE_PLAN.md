# 끼끼의 픽 — Android 출시 준비

## 현재 상태

- 기존 서비스: GitHub Pages 기반 단일 HTML React 앱
- 웹앱 매니페스트와 서비스 워커 존재
- 앱 표시 이름: 끼끼의 픽
- 패키지 ID 초안: `com.kikki.pick` (Play Console 등록 전 최종 확정 필요)
- Android 네이티브 프로젝트 및 서명된 AAB: 아직 생성되지 않음
- Android 작업은 `android-prep` 브랜치의 `android-app/` 안에 격리하며 운영 웹앱 `main`은 변경하지 않음
- 기존 저장소 루트의 `package.json`은 Firebase Functions용이므로 수정하지 않음

## 포장 구조

Capacitor 9 기반 Android WebView 앱으로 전환한다. 기존 화면과 데이터 파일을 `android-app/www/`에 복사하고, Capacitor가 해당 로컬 웹 자산을 Android 앱에 포함한다.

- `cd android-app && npm run prepare:web`: 기존 앱 파일과 JSON 데이터 파일을 `www/`로 복사
- `npm run android:add`: Android 플랫폼 생성
- `npm run android:sync`: 웹 자산 및 Capacitor 플러그인 동기화
- Android Studio에서 실기기 실행 및 디버깅

기존 앱은 CDN에서 React, ReactDOM, Babel, Tailwind, Lucide, jsQR 및 Pretendard를 불러온다. 초기 WebView 실행에는 네트워크 연결이 필요할 수 있으므로 오프라인 동작은 별도 개선·검증 대상이다.

## 네이티브 검증 항목

- QR 카메라 권한과 후면 카메라 스캔
- 진동 피드백 및 지원하지 않는 기기의 graceful fallback
- Android 시스템 뒤로 가기와 앱 종료 동작
- 화면 안전 영역, 상태 표시줄, 키보드 및 작은 화면 레이아웃
- Supabase 로그인·세션 유지·계정 삭제 경로
- 기존 사용자 데이터와 로컬 저장 데이터 보존
- 네트워크 단절 및 API 실패 시 오류 처리

## Play 정책 게이트 — 출시 전 필수

앱에는 로또 번호 추천·조합 생성, 개인 기록, QR 티켓 결과 비교, 당첨 정보 조회 기능이 있다. 앱이 복권 구매·참여를 가능하게 하거나 복권 관련 광고를 제공하는 것으로 해석될 위험을 검토해야 한다. 정책 적합성을 확인하기 전에는 공개 출시를 약속하거나 정책을 우회하는 변경을 하지 않는다.

Google Play의 복권·도박 관련 정책, 앱 콘텐츠 등급, 광고 여부, 데이터 보안 및 계정 삭제 요구사항을 제출 시점의 공식 정책으로 재검토한다.

## Play 제출 기술 기준

2026년 8월 31일부터 신규 앱은 Android 16(API 36) 이상을 타깃으로 해야 한다. 실제 빌드 시점에 Play Console의 최신 요구사항을 다시 확인한다.

## 서명 및 비밀정보

- Play App Signing 사용을 전제로 검토
- 업로드 키와 비밀번호는 저장소에 커밋하지 않는다.
- GitHub Actions secrets 또는 로컬 보안 저장소를 사용한다.
- Supabase 공개 anon/publishable 키 외에 service-role 키 등 비밀 자격증명을 앱에 포함하지 않는다.

## 계정 테스트 조건

새 개인 개발자 계정에는 Play Console이 요구하는 비공개 테스트 및 정식 출시 액세스 절차가 적용될 수 있다. 현재 안내 기준은 최소 12명의 테스터가 14일 연속 참여하는 것이다. 실제 계정 화면의 요구사항을 기준으로 진행한다.


## 중요 정책 리스크 — 공개 출시 전 별도 판정 필요

2026-12-08 공식 Google Play 정책을 재확인한 결과, Play 정책은 복권·도박 관련 앱뿐 아니라 복권 참여를 지원하거나 보조하는 companion functionality도 제한한다. 현재 끼끼의 픽에는 번호 추천·조합 생성, QR 티켓 결과 비교, 개인 티켓 기록 및 당첨 정보 기능이 있어 단순 정보 앱이라고 단정할 수 없다. 구매·베팅·결제 기능이 없다는 사실만으로 허용된다고 보장할 수 없다.

따라서 다음 기능을 포함한 상태로 공개 출시 가능하다고 약속하지 않는다. Play Console의 정책 사전 검토 또는 Google의 명시적 판단을 받기 전에는 정식 공개 트랙 제출을 보류한다. 정책 검토 결과에 따라 번호 추천, QR 티켓 확인, 티켓 기록·당첨 비교 등 복권 참여 보조로 해석될 수 있는 기능을 제거하거나 앱 출시 계획 자체를 재검토해야 할 수 있다.

공식 정책: https://support.google.com/googleplay/android-developer/answer/9877032
