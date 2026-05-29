import React, { useEffect, useRef, useState, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { login, getStoredAuth } from '@utils/authService'
import './CoverPage.css'

/* ━━ 캔버스 배경 컴포넌트 ━━━━━━━━━━━━━━━━━━━━━━━━━━ */
function BackgroundCanvas({ canvasRef }) {
  useEffect(() => {
    const canvas = canvasRef.current
    const ctx    = canvas.getContext('2d')
    let animId, t = 0

    const resize = () => {
      canvas.width  = window.innerWidth
      canvas.height = window.innerHeight
    }
    resize()
    window.addEventListener('resize', resize)

    const COLS = 40, ROWS = 25

    const draw = () => {
      ctx.clearRect(0, 0, canvas.width, canvas.height)
      const cw = canvas.width  / COLS
      const ch = canvas.height / ROWS

      // 그리드
      ctx.strokeStyle = 'rgba(0, 212, 255, 0.07)'
      ctx.lineWidth   = 0.5
      for (let i = 0; i <= COLS; i++) {
        ctx.beginPath(); ctx.moveTo(i * cw, 0); ctx.lineTo(i * cw, canvas.height); ctx.stroke()
      }
      for (let j = 0; j <= ROWS; j++) {
        ctx.beginPath(); ctx.moveTo(0, j * ch); ctx.lineTo(canvas.width, j * ch); ctx.stroke()
      }

      // 펄스 원
      const cx = canvas.width / 2, cy = canvas.height / 2
      for (let r = 1; r <= 4; r++) {
        const radius = ((t * 0.8 + r * 80) % 320) + 60
        const alpha  = 1 - radius / 380
        ctx.beginPath(); ctx.arc(cx, cy, radius, 0, Math.PI * 2)
        ctx.strokeStyle = `rgba(0, 212, 255, ${alpha * 0.25})`
        ctx.lineWidth = 1; ctx.stroke()
      }

      // 스캔 라인
      const scanY = (t * 0.6) % canvas.height
      const grad  = ctx.createLinearGradient(0, scanY - 40, 0, scanY + 40)
      grad.addColorStop(0,   'rgba(0,212,255,0)')
      grad.addColorStop(0.5, 'rgba(0,212,255,0.06)')
      grad.addColorStop(1,   'rgba(0,212,255,0)')
      ctx.fillStyle = grad
      ctx.fillRect(0, scanY - 40, canvas.width, 80)

      // 랜덤 노드
      if (t % 3 === 0) {
        for (let n = 0; n < 3; n++) {
          const nx = Math.floor(Math.random() * COLS) * cw
          const ny = Math.floor(Math.random() * ROWS) * ch
          ctx.beginPath(); ctx.arc(nx, ny, 2, 0, Math.PI * 2)
          ctx.fillStyle = 'rgba(0, 255, 136, 0.7)'; ctx.fill()
        }
      }

      t++; animId = requestAnimationFrame(draw)
    }

    draw()
    return () => { cancelAnimationFrame(animId); window.removeEventListener('resize', resize) }
  }, [canvasRef])

  return <canvas ref={canvasRef} className="cover-canvas" />
}

/* ━━ 로그인 모달 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ */
function LoginModal({ onClose, onSuccess }) {
  const [userId,   setUserId]   = useState('admin')
  const [password, setPassword] = useState('')
  const [loading,  setLoading]  = useState(false)
  const [error,    setError]    = useState('')
  const [shake,    setShake]    = useState(false)
  const pwRef = useRef(null)

  // 모달 열릴 때 비밀번호 필드 포커스
  useEffect(() => { pwRef.current?.focus() }, [])

  // ESC 닫기
  useEffect(() => {
    const handler = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [onClose])

  const handleSubmit = useCallback(async (e) => {
    e?.preventDefault()
    if (!userId.trim() || !password.trim()) {
      setError('아이디와 비밀번호를 입력하세요.')
      triggerShake()
      return
    }

    setLoading(true)
    setError('')

    try {
      const data = await login(userId.trim(), password)
      onSuccess(data)
    } catch (err) {
      setError(err.message)
      setPassword('')
      triggerShake()
      pwRef.current?.focus()
    } finally {
      setLoading(false)
    }
  }, [userId, password, onSuccess, onClose])

  const triggerShake = () => {
    setShake(true)
    setTimeout(() => setShake(false), 500)
  }

  return (
    <div className="modal-backdrop" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`login-modal ${shake ? 'login-modal--shake' : ''}`}>

        {/* 코너 데코 */}
        <span className="modal-corner modal-corner--tl" />
        <span className="modal-corner modal-corner--tr" />
        <span className="modal-corner modal-corner--bl" />
        <span className="modal-corner modal-corner--br" />

        {/* 헤더 */}
        <div className="login-modal__hd">
          <div className="login-modal__hd-icon">◈</div>
          <div>
            <div className="login-modal__hd-title">SYSTEM ACCESS</div>
            <div className="login-modal__hd-sub">전자정부 표준프레임워크 인증</div>
          </div>
          <button className="login-modal__close" onClick={onClose}>✕</button>
        </div>

        {/* 구분선 */}
        <div className="login-modal__divider">
          <span /><span className="login-modal__divider-dot" /><span />
        </div>

        {/* 폼 */}
        <form className="login-form" onSubmit={handleSubmit} autoComplete="off">

          <div className="login-field">
            <label className="login-field__label">
              <span className="login-field__label-tag">ID</span>
              사용자 아이디
            </label>
            <div className="login-field__wrap">
              <span className="login-field__icon">◎</span>
              <input
                className="login-field__input"
                type="text"
                value={userId}
                onChange={(e) => setUserId(e.target.value)}
                placeholder="아이디 입력"
                disabled={loading}
                autoComplete="off"
              />
            </div>
          </div>

          <div className="login-field">
            <label className="login-field__label">
              <span className="login-field__label-tag">PW</span>
              비밀번호
            </label>
            <div className="login-field__wrap">
              <span className="login-field__icon">⊙</span>
              <input
                ref={pwRef}
                className="login-field__input"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="비밀번호 입력"
                disabled={loading}
                autoComplete="current-password"
              />
            </div>
          </div>

          {/* 에러 메시지 */}
          {error && (
            <div className="login-error">
              <span className="login-error__icon">⚠</span>
              {error}
            </div>
          )}

          {/* 기본 계정 힌트 */}
          <div className="login-hint">
            <span className="login-hint__dot" />
            기본 계정 : <strong>admin</strong> / <strong>admin1234</strong>
          </div>

          {/* 로그인 버튼 */}
          <button
            className={`login-submit ${loading ? 'login-submit--loading' : ''}`}
            type="submit"
            disabled={loading}
          >
            {loading ? (
              <>
                <span className="login-submit__spinner" />
                AUTHENTICATING...
              </>
            ) : (
              <>
                <span className="login-submit__icon">▶</span>
                시스템 접속
              </>
            )}
          </button>

        </form>

        {/* 하단 보안 레벨 */}
        <div className="login-modal__ft">
          <span className="login-modal__ft-dot" />
          SECURITY LEVEL : RESTRICTED
          <span className="login-modal__ft-sep">|</span>
          eGov Framework 4.2.0
        </div>
      </div>
    </div>
  )
}

/* ━━ 메인 CoverPage ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ */
export default function CoverPage() {
  const navigate   = useNavigate()
  const canvasRef  = useRef(null)
  const [ready,    setReady]    = useState(false)
  const [showModal, setShowModal] = useState(false)

  // 이미 로그인된 경우 바로 이동
  useEffect(() => {
    const auth = getStoredAuth()
    if (auth) navigate('/main', { replace: true })
  }, [navigate])

  useEffect(() => {
    const t = setTimeout(() => setReady(true), 300)
    return () => clearTimeout(t)
  }, [])

  const handleLoginSuccess = useCallback((data) => {
    setShowModal(false)
    navigate('/main', { replace: true })
  }, [navigate])

  return (
    <div className="cover-root">
      <BackgroundCanvas canvasRef={canvasRef} />
      <div className="cover-bg-glow" />

      <div className={`cover-content ${ready ? 'cover-content--in' : ''}`}>

        <div className="cover-tag">GEO INTELLIGENCE PLATFORM v2.1</div>

        <h1 className="cover-title">
          <span className="cover-title__line1">GIS</span>
          <span className="cover-title__line2">DASHBOARD</span>
        </h1>

        <div className="cover-divider">
          <span className="cover-divider__line" />
          <span className="cover-divider__diamond" />
          <span className="cover-divider__line" />
        </div>

        <p className="cover-subtitle">
          공간정보 통합 분석 시스템<br />
          <span className="cover-subtitle__en">Geospatial Intelligence Command Center</span>
        </p>

        <div className="cover-status">
          <span className="cover-status__dot cover-status__dot--green" />
          <span className="cover-status__text">SYSTEM ONLINE</span>
          <span className="cover-status__sep">|</span>
          <span className="cover-status__dot cover-status__dot--cyan" />
          <span className="cover-status__text">ALL MODULES READY</span>
        </div>

        {/* 로그인 버튼 */}
        <button
          className="cover-enter-btn"
          onClick={() => setShowModal(true)}
        >
          <span className="cover-enter-btn__border cover-enter-btn__border--tl" />
          <span className="cover-enter-btn__border cover-enter-btn__border--br" />
          <span className="cover-enter-btn__icon">▶</span>
          <span className="cover-enter-btn__text">ENTER SYSTEM</span>
          <span className="cover-enter-btn__sub">시스템 접속 / 로그인</span>
        </button>

        <div className="cover-footer">
          <span>SECURITY LEVEL : RESTRICTED</span>
          <span className="cover-footer__sep" />
          <span>전자정부 표준프레임워크 4.2.0</span>
          <span className="cover-footer__sep" />
          <span>© 2026 GIS PLATFORM</span>
        </div>
      </div>

      {/* 로그인 모달 */}
      {showModal && (
        <LoginModal
          onClose={() => setShowModal(false)}
          onSuccess={handleLoginSuccess}
        />
      )}
    </div>
  )
}
