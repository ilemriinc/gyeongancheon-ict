import React, { useEffect, useState, useRef } from 'react'
import { fetchWeather, REGIONS, SKY_CODE, PTY_CODE } from '@utils/weatherService'
import './WeatherWidget.css'

export default function WeatherWidget() {
  const [region,    setRegion]    = useState('seoul')
  const [weather,   setWeather]   = useState(null)
  const [loading,   setLoading]   = useState(true)
  const [showPanel, setShowPanel] = useState(false)
  const panelRef = useRef(null)

  // 날씨 조회
  const load = async (rid) => {
    setLoading(true)
    try {
      const data = await fetchWeather(rid)
      setWeather(data)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load(region) }, [region])

  // 3분마다 자동 갱신
  useEffect(() => {
    const id = setInterval(() => load(region), 3 * 60 * 1000)
    return () => clearInterval(id)
  }, [region])

  // 패널 외부 클릭 시 닫기
  useEffect(() => {
    const handler = (e) => {
      if (panelRef.current && !panelRef.current.contains(e.target)) {
        setShowPanel(false)
      }
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  const regionName = REGIONS.find(r => r.id === region)?.name ?? '서울'

  // 날씨 아이콘 결정 (강수 우선)
  const getWeatherDisplay = (w) => {
    if (!w) return { icon: '--', label: '--', color: 'var(--text-muted)' }
    if (w.pty > 0) return { ...PTY_CODE[w.pty], color: PTY_CODE[w.pty]?.color ?? '#4fc3f7' }
    return { ...SKY_CODE[w.sky] }
  }

  const wx = getWeatherDisplay(weather)

  // 강수량 표시
  const pcpLabel = weather?.pcp === '0mm' ? '없음' : weather?.pcp ?? '-'

  // 기온 색상
  const tmpColor = (t) => {
    if (t >= 33) return '#ff3355'
    if (t >= 28) return '#ff6b35'
    if (t >= 20) return '#00d4ff'
    if (t >= 10) return '#7db8cc'
    return '#90caf9'
  }

  return (
    <div className="weather-wrap" ref={panelRef}>

      {/* ── 날씨 바 (항상 전체 표시) ── */}
      <div className="weather-pill">
        {loading ? (
          <span className="weather-pill__loading">LOADING</span>
        ) : (
          <>
            {/* 권역명 (클릭 시 드롭다운) */}
            <span className="weather-pill__region" onClick={() => setShowPanel(p => !p)}>
              <span className="weather-pill__region-dot" />
              {regionName}
              <span className="weather-pill__region-arrow">▾</span>
            </span>

            <span className="weather-pill__sep" />

            {/* 날씨 아이콘 */}
            <span className="weather-pill__icon" style={{ color: wx.color }}>
              {wx.icon}
            </span>

            {/* 기온 */}
            <span className="weather-pill__tmp" style={{ color: tmpColor(weather?.tmp) }}>
              {weather?.tmp ?? '--'}°
            </span>

            {/* 상세 항목 — 항상 표시 */}
            {weather && (
              <>
                <span className="weather-pill__sep" />
                <span className="weather-pill__detail">
                  <span className="weather-pill__detail-label">강수</span>
                  <span className="weather-pill__detail-val">{pcpLabel}</span>
                </span>
                <span className="weather-pill__sep" />
                <span className="weather-pill__detail">
                  <span className="weather-pill__detail-label">습도</span>
                  <span className="weather-pill__detail-val">{weather.reh}%</span>
                </span>
                <span className="weather-pill__sep" />
                <span className="weather-pill__detail">
                  <span className="weather-pill__detail-label">풍속</span>
                  <span className="weather-pill__detail-val">{weather.wsd}m/s</span>
                </span>
                <span className="weather-pill__sep" />
                <span className="weather-pill__detail">
                  <span className="weather-pill__detail-label">강수확률</span>
                  <span className="weather-pill__detail-val pop" style={{
                    color: weather.pop >= 70 ? '#ff3355' : weather.pop >= 40 ? '#ff6b35' : 'var(--accent-cyan)'
                  }}>{weather.pop}%</span>
                </span>
              </>
            )}
          </>
        )}
      </div>

      {/* ── 권역 선택 드롭다운 ── */}
      {showPanel && (
        <div className="weather-region-panel">
          <div className="weather-region-panel__header">
            <span>◈</span> 권역 선택
          </div>
          <div className="weather-region-panel__grid">
            {REGIONS.map(r => (
              <button
                key={r.id}
                className={`weather-region-btn ${region === r.id ? 'weather-region-btn--active' : ''}`}
                onClick={() => { setRegion(r.id); setShowPanel(false) }}
              >
                {r.name}
              </button>
            ))}
          </div>
          <div className="weather-region-panel__footer">
            <span className="weather-region-panel__src">※ 기상청 단기예보 API</span>
            <button className="weather-region-panel__refresh" onClick={() => load(region)}>
              ↻ 새로고침
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
