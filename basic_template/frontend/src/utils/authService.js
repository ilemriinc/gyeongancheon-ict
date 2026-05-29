/**
 * 전자정부 게이트웨이 인증 서비스
 *
 * ★ 모든 요청은 상대경로 → Vite dev proxy(5173) → Gateway(8080)
 *   직접 localhost:8080 호출 X (CORS 에러 방지)
 *
 * Spring Security formLogin:
 *   POST /login-process  (application/x-www-form-urlencoded)
 *   params: userId, password
 */

/* ━━ 로그인 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ */
export async function login(userId, password) {
  const body = new URLSearchParams()
  body.append('userId',   userId)
  body.append('password', password)

  let res
  try {
    res = await fetch('/login-process', {           // ← 상대경로 (Vite proxy 경유)
      method:      'POST',
      credentials: 'include',
      headers:     { 'Content-Type': 'application/x-www-form-urlencoded' },
      body:        body.toString(),
    })
  } catch (e) {
    throw new Error('게이트웨이 서버에 연결할 수 없습니다. (localhost:8080 확인)')
  }

  let data
  try {
    data = await res.json()
  } catch {
    throw new Error(`서버 응답 오류 (status: ${res.status})`)
  }

  if (!res.ok || data.result === 'fail') {
    throw new Error(data.message || '아이디 또는 비밀번호가 올바르지 않습니다.')
  }

  sessionStorage.setItem('auth', JSON.stringify({
    userId:  data.userId,
    userNm:  data.userNm,
    role:    data.role,
    loginAt: Date.now(),
  }))

  return data
}

/* ━━ 로그아웃 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ */
export async function logout() {
  try {
    await fetch('/logout', {                        // ← 상대경로
      method:      'POST',
      credentials: 'include',
    })
  } catch (_) {
    // 서버 오류여도 로컬 세션 정리
  } finally {
    sessionStorage.removeItem('auth')
  }
}

/* ━━ 세션스토리지에서 사용자 정보 조회 ━━━━━━━━━━━━━ */
export function getStoredAuth() {
  try {
    const raw = sessionStorage.getItem('auth')
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

/* ━━ 게이트웨이 세션 유효성 확인 (선택 사용) ━━━━━━━ */
export async function checkSession() {
  try {
    const res = await fetch('/api/session/me', {   // ← 상대경로
      credentials: 'include',
    })
    if (!res.ok) {
      sessionStorage.removeItem('auth')
      return null
    }
    return await res.json()
  } catch {
    return null
  }
}
