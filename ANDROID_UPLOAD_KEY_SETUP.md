# Google Play 업로드 키 설정 — 끼끼의 픽

이 절차는 Google Play App Signing을 사용하는 업로드 키를 GitHub Actions에 등록하기 위한 것이다. 키 파일과 비밀번호를 Git 저장소, 채팅, 이슈, 공개 파일에 올리지 않는다.

## 1. 업로드 키 생성 (본인 PC에서 1회)

Java가 설치된 PC의 터미널에서 실행한다. kikki-upload.jks와 비밀번호는 안전한 암호 관리자와 오프라인 백업에 보관한다.

    keytool -genkeypair -v -keystore kikki-upload.jks -alias kikki-upload -keyalg RSA -keysize 2048 -validity 10000

비밀번호를 입력하라는 메시지가 나오면 충분히 강한 고유 비밀번호를 사용한다. 별도로 기록한다.

## 2. GitHub Actions secrets 등록

저장소의 Settings → Secrets and variables → Actions → New repository secret에서 아래 4개를 만든다.

| Secret 이름 | 값 |
|---|---|
| ANDROID_UPLOAD_KEYSTORE_BASE64 | 업로드 키 파일 전체를 Base64 인코딩한 한 줄 |
| ANDROID_UPLOAD_STORE_PASSWORD | 키 저장소 비밀번호 |
| ANDROID_UPLOAD_KEY_ALIAS | kikki-upload |
| ANDROID_UPLOAD_KEY_PASSWORD | 키 별칭 비밀번호 |

Base64 값은 본인 PC에서 만든다.

- macOS/Linux: base64 -w 0 kikki-upload.jks (macOS에서는 base64 kikki-upload.jks 출력의 줄바꿈을 제거)
- Windows PowerShell: [Convert]::ToBase64String([IO.File]::ReadAllBytes("kikki-upload.jks"))

출력값을 GitHub secret 입력란에 붙여 넣는다. Base64는 암호화가 아니므로 secret으로만 보관한다.

## 3. AAB 빌드

Actions → Android Play release bundle → Run workflow에서 실행한다. 버전 이름 기본값은 1.0.0이다. 성공하면 kikki-pick-play-aab 아티팩트에 AAB가 생성된다.

이 워크플로는 android-prep 브랜치에서 수동 실행하는 것을 전제로 한다. 디버그 키와 Play 업로드 키는 서로 다르다.

## 4. Play Console 최초 업로드

AAB를 내부 테스트 트랙에 먼저 업로드하고 Play App Signing 등록 화면의 안내를 따른다. 업로드 키 분실 시 업데이트가 복잡해질 수 있으므로 원본 JKS와 비밀번호를 안전하게 백업한다.

## 주의

- 이 저장소에는 업로드 키나 비밀번호를 커밋하지 않는다.
- AAB 빌드 성공은 Play 정책 심사 통과를 의미하지 않는다.
- Play Console의 앱 서명 등록, 앱 콘텐츠/데이터 보안 설문, 대상 API 요구사항 및 복권 관련 정책 적합성을 별도로 확인해야 한다.
