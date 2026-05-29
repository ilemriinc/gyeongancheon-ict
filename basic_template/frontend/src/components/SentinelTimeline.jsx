import React, { useState, useEffect, useRef } from 'react'
import './SentinelTimeline.css'

export default function SentinelTimeline({ visible, onDateChange, onClose }) {
  const [entries,    setEntries]    = useState([])
  const [currentIdx, setCurrentIdx] = useState(0)
  const [playing,    setPlaying]    = useState(false)
  const [loading,    setLoading]    = useState(true)
  const [speed,      setSpeed]      = useState(1500)

  const intervalRef = useRef(null)
  const total = entries.length

  useEffect(() => {
    if (!visible) return
    setLoading(true)
    fetch('/api/sentinel/metadata', { credentials: 'include' })
      .then(r => r.json())
      .then(data => {
        if (data.entries?.length > 0) {
          setEntries(data.entries)
          setCurrentIdx(0)
          onDateChange?.(data.entries[0])
        }
        setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [visible])

  useEffect(() => {
    if (entries.length > 0) onDateChange?.(entries[currentIdx])
  }, [currentIdx, entries])

  useEffect(() => {
    if (playing) {
      intervalRef.current = setInterval(() => {
        setCurrentIdx(prev => {
          if (prev >= total - 1) { setPlaying(false); return prev }
          return prev + 1
        })
      }, speed)
    } else {
      clearInterval(intervalRef.current)
    }
    return () => clearInterval(intervalRef.current)
  }, [playing, total, speed])

  useEffect(() => {
    if (!visible) { setPlaying(false); clearInterval(intervalRef.current) }
  }, [visible])

  const goPrev  = () => { setPlaying(false); setCurrentIdx(i => Math.max(0, i-1)) }
  const goNext  = () => { setPlaying(false); setCurrentIdx(i => Math.min(total-1, i+1)) }
  const goFirst = () => { setPlaying(false); setCurrentIdx(0) }
  const goLast  = () => { setPlaying(false); setCurrentIdx(total-1) }

  const current = entries[currentIdx]

  if (!visible) return null

  return (
    <div className="stl">
      {/* 헤더 */}
      <div className="stl__header">
        <div className="stl__title">
          <span className="stl__icon">🛰</span>
          <span>항공촬영 타임라인</span>
          {current && <span className="stl__date-badge">{current.label}</span>}
        </div>
        <div className="stl__header-right">
          <select className="stl__speed" value={speed} onChange={e => setSpeed(+e.target.value)}>
            <option value={3000}>느림</option>
            <option value={1500}>보통</option>
            <option value={800}>빠름</option>
            <option value={300}>매우빠름</option>
          </select>
          <button className="stl__close" onClick={onClose}>✕</button>
        </div>
      </div>

      {loading ? (
        <div className="stl__loading">로딩 중...</div>
      ) : entries.length === 0 ? (
        <div className="stl__empty">전처리된 영상이 없습니다.</div>
      ) : (
        <div className="stl__body">
          {/* 컨트롤 */}
          <div className="stl__controls">
            <button className="stl__btn" onClick={goFirst} title="처음">⏮</button>
            <button className="stl__btn" onClick={goPrev}  title="이전">◀</button>
            <button
              className={`stl__btn stl__btn--play ${playing ? 'stl__btn--playing' : ''}`}
              onClick={() => setPlaying(p => !p)}
            >
              {playing ? '⏸' : '▶'}
            </button>
            <button className="stl__btn" onClick={goNext}  title="다음">▶▶</button>
            <button className="stl__btn" onClick={goLast}  title="마지막">⏭</button>
          </div>

          {/* 슬라이더 + 점 */}
          <div className="stl__slider-area">
            <div className="stl__slider-wrap">
              <span className="stl__year-label">{entries[0]?.year}</span>
              <input
                type="range"
                className="stl__slider"
                min={0} max={total - 1} value={currentIdx}
                onChange={e => { setPlaying(false); setCurrentIdx(+e.target.value) }}
              />
              <span className="stl__year-label">{entries[total-1]?.year}</span>
            </div>

            <div className="stl__dots-wrap">
              <div className="stl__dots">
                {entries.map((e, i) => (
                  <button
                    key={e.date}
                    className={`stl__dot ${i === currentIdx ? 'stl__dot--active' : ''}`}
                    style={{ left: `${(i / (total-1)) * 100}%` }}
                    onClick={() => { setPlaying(false); setCurrentIdx(i) }}
                    title={e.label}
                  />
                ))}
              </div>
            </div>
          </div>

          {/* 날짜 정보 */}
          <div className="stl__info">
            <span className="stl__current-date">{current?.label}</span>
            <span className="stl__progress-text">{currentIdx + 1} / {total}</span>
          </div>
        </div>
      )}
    </div>
  )
}
