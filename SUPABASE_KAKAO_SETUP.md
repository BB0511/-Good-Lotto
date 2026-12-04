# 끼끼의 픽 — 카카오 로그인 및 계정 동기화 준비

## 현재 상태
이 커밋은 안전한 계정 저장소의 기반과 설정 절차를 준비합니다. 아직 로그인 UI/실제 OAuth 연결은 활성화하지 않았습니다. 프로젝트 소유자가 아래 외부 콘솔 설정을 완료하고 공개 클라이언트 설정값을 제공해야 다음 단계에서 실제 앱과 연결할 수 있습니다.

## 구성 선택
- 카카오 OAuth 인증: Kakao Developers
- 계정/세션/DB: Supabase Auth + PostgreSQL
- 웹 호스팅: 기존 GitHub Pages 유지
- 기존 비회원 데이터: 브라우저에 유지하고 로그인 시 사용자 확인 후 병합하는 방식으로 이전
- 데이터 접근: Supabase RLS로 로그인 사용자 본인 행만 접근

## 1. Supabase 프로젝트 만들기
1. https://supabase.com/dashboard 에서 무료 프로젝트 생성
2. Project Settings → API에서 Project URL과 anon/public key 확인
3. service_role key는 절대 웹앱이나 GitHub에 올리지 않기
4. SQL Editor에서 `supabase/schema.sql` 실행

## 2. Kakao Developers 앱 설정
1. https://developers.kakao.com/ 에서 앱 생성
2. Kakao Login 활성화
3. Supabase Auth의 Kakao Provider 설정 화면에 안내된 Callback URL을 복사
4. Kakao Developers의 Kakao Login Redirect URI에 위 Callback URL 등록
5. REST API Key와 Client Secret을 Supabase Dashboard → Authentication → Providers → Kakao에 입력하고 활성화
6. 이메일 제공을 선택하지 않는 구성이라면 Supabase Kakao Provider에서 이메일 없는 사용자 허용 설정 확인
7. 동의항목은 서비스 운영에 필요한 최소 항목만 설정

## 3. Supabase URL 허용 목록
Authentication → URL Configuration에서 다음 주소를 Site URL 및 Redirect URLs에 등록:
- https://bb0511.github.io/-Good-Lotto/
- https://bb0511.github.io/-Good-Lotto/**

실제 OAuth callback URL은 Supabase가 제공하는 주소를 사용하며 Kakao Developers에 등록해야 합니다.

## 4. 다음 단계에 필요한 값
다음 단계에서 앱에 연결할 값은 아래 두 가지 공개값뿐입니다.
- Supabase Project URL
- Supabase anon/public key

카카오 REST API Key/Client Secret은 Supabase Dashboard 안에서 직접 입력하세요. 채팅이나 GitHub에 보내지 마세요. Supabase service_role key도 절대 공유하지 마세요.

## 데이터 보존 원칙
- 비회원 모드와 현재 localStorage 기록을 삭제하지 않습니다.
- 로그인 시 서버 데이터와 기기 데이터를 자동 덮어쓰기하지 않습니다.
- 먼저 백업 후 레코드 ID 기준 병합 및 충돌 검토를 거칩니다.
- 로그아웃 시에도 로컬 기록은 유지합니다.
- 모든 사용자 데이터 테이블에 RLS를 적용합니다.

## 공식 문서
- Supabase Kakao Auth: https://supabase.com/docs/guides/auth/social-login/auth-kakao
- Kakao Login prerequisites: https://developers.kakao.com/docs/latest/ko/kakaologin/prerequisite
