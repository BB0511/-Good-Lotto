# 끼끼의 픽 — 카카오 로그인 및 계정 동기화

## 현재 구현 상태

- `index.html`에 카카오 로그인/로그아웃 UI와 Supabase Auth OAuth 호출이 구현되어 있습니다.
- 브라우저에는 Supabase Project URL과 공개용 Publishable key만 사용합니다. 이 키는 브라우저 노출을 전제로 한 공개 키이며, `service_role` 키와 혼동하면 안 됩니다.
- `supabase/schema.sql`은 계정 데이터 테이블 외에 닉네임 프로필, 공식 당첨번호(1202~1252회), 검증된 명예의 전당 RPC를 정의합니다.
- 로그인 후 기기 데이터와 계정 데이터를 병합하고, 로그아웃해도 기기 기록은 즉시 삭제하지 않습니다.
- 같은 브라우저에서 계정을 바꾸면 이전 계정의 로컬 기록을 별도 기기 백업으로 보존한 뒤 새 계정의 클라우드/기기 백업을 복원합니다. 계정 소유자 표식은 일반 앱 백업 파일에 포함하지 않습니다.
- GitHub Actions의 JSX 구문 검사는 OAuth 공급자 설정이나 실제 기기 동기화 성공을 검증하지 않습니다.

## 1. Supabase 데이터베이스

Supabase Dashboard → SQL Editor에서 저장소의 최신 `supabase/schema.sql` 전체를 실행합니다. 기존 계정 동기화 SQL에 명예의 전당 테이블·함수가 추가된 버전입니다. 이 실행은 현재 연결된 GitHub 도구에서 Supabase DB에 직접 적용할 수 없어 사용자 대시보드에서 한 번만 실행해야 합니다.

테이블은 다음 원칙으로 보호됩니다.

- `user_id`는 Supabase Auth 사용자 UUID를 사용합니다.
- SELECT/INSERT/UPDATE는 `auth.uid() = user_id`인 행에만 허용됩니다.
- `user_app_data`와 명예의 전당 원본 테이블은 직접 접근을 차단합니다.
- 명예의 전당은 공개 RPC가 닉네임·등수·당첨 횟수만 반환하며 계정 UUID는 노출하지 않습니다.
- 당첨 등수는 클라이언트가 제출한 값이 아니라 SQL 함수가 저장된 회차별 공식 당첨번호와 직접 대조해 계산합니다.
- 현재 SQL에 내장된 검증용 당첨번호는 1202~1252회입니다. 이후 회차는 공식 데이터 갱신 절차를 통해 확장해야 합니다.
- 브라우저 코드에 `service_role` 키를 넣지 않습니다.

## 2. Kakao Developers 및 Supabase Provider

1. Kakao Developers에서 Kakao Login을 활성화합니다.
2. Supabase Dashboard → Authentication → Providers → Kakao에서 제공하는 Callback URL을 복사합니다.
3. 해당 Callback URL을 Kakao Developers의 Redirect URI에 등록합니다.
4. 카카오 REST API Key와 Client Secret은 Supabase Dashboard의 Kakao Provider 설정에만 입력합니다. 채팅이나 GitHub에 올리지 않습니다.
5. 이메일 제공을 사용하지 않는 구성이라면 Supabase Provider의 이메일 없는 사용자 허용 설정을 확인합니다.
6. 서비스 운영에 필요한 최소 동의항목만 요청합니다.

## 3. Supabase URL Configuration

Authentication → URL Configuration에서 다음 주소를 Site URL 및 Redirect URLs에 등록합니다.

- https://bb0511.github.io/-Good-Lotto/
- https://bb0511.github.io/-Good-Lotto/**

OAuth Callback URL은 Supabase가 제공하는 주소를 사용하며 Kakao Developers에도 동일하게 등록해야 합니다.

## 4. 공개 클라이언트 설정과 비밀값

앱의 공개 클라이언트 설정은 `index.html`에 이미 연결되어 있습니다.

- Supabase Project URL
- Supabase Publishable key

다음 값은 브라우저 코드, GitHub 저장소, 채팅에 올리면 안 됩니다.

- Supabase `service_role` key
- 카카오 Client Secret
- 기타 서버 전용 비밀키

## 데이터 보존 및 계정 전환

- 비회원 데이터는 첫 계정 로그인 때 해당 계정으로 병합합니다.
- 한 기기에서 다른 계정으로 전환하면 이전 계정의 미동기화 로컬 데이터를 기기 내부 별도 백업으로 보존합니다.
- 다시 이전 계정으로 로그인하면 해당 계정의 기기 백업과 클라우드 데이터를 병합합니다.
- 기기 내부 계정 백업은 다른 기기로 자동 이동하지 않습니다. 기기 변경에는 계정 클라우드 동기화가 필요합니다.
- 브라우저 저장 공간이 부족하거나 로컬 백업이 손상된 경우 동기화가 중단될 수 있으므로, 중요한 기록은 앱의 전체 앱 데이터 백업 기능으로 별도 보관합니다.

## 남은 실환경 검증

다음 항목은 소스 코드 구문 검사만으로 완료 처리할 수 없습니다.

- 최신 `supabase/schema.sql` 1회 실행 후 닉네임 저장 및 명예의 전당 RPC 실환경 확인
- Kakao OAuth 실제 로그인/로그아웃 및 Redirect URL
- Supabase RLS가 사용자 A/B 간 데이터 접근을 차단하는지 확인
- 첫 로그인 비회원 기록 병합
- 동일 브라우저에서 계정 A → B → A 전환 및 기록 복원
- 네트워크 중단 중 변경한 데이터의 재동기화
- Android/iOS 실제 기기에서 로그인 세션 유지

## 공식 문서

- Supabase Kakao Auth: https://supabase.com/docs/guides/auth/social-login/auth-kakao
- Kakao Login prerequisites: https://developers.kakao.com/docs/latest/ko/kakaologin/prerequisite
