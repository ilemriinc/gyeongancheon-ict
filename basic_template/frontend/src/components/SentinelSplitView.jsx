import React, { useState, useEffect, useRef } from 'react'
import Map from 'ol/Map'
import View from 'ol/View'
import TileLayer from 'ol/layer/Tile'
import ImageLayer from 'ol/layer/Image'
import ImageStatic from 'ol/source/ImageStatic'
import OSM from 'ol/source/OSM'
import XYZ from 'ol/source/XYZ'
import { transformExtent } from 'ol/proj'
import 'ol/ol.css'
import './SentinelSplitView.css'

// ── 배경 소스 정의 ─────────────────────────────────────────
const BG_SOURCES = {
  osm: () => new OSM(),
  sat: () => new XYZ({
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attributions: '',
  }),
}

export default function SentinelSplitView({
  visible, mainMapObj, sharedView, onClose,
  entries, currentIdx, setCurrentIdx, playing, setPlaying, speed, setSpeed,
}) {
  const rightMapRef = useRef(null)
  const rightMapObj = useRef(null)
  const imgLayerRef = useRef(null)
  const tileLayerRef = useRef(null)   // 배경 타일 레이어 ref
  const intervalRef = useRef(null)

  const [imgLoading, setImgLoading] = useState(false)
  const [imgError,   setImgError]   = useState(false)
  const [mapReady,   setMapReady]   = useState(false)
  const [bgMode,     setBgMode]     = useState('osm')  // ← 기본 OSM

  const total   = entries.length
  const current = entries[currentIdx]

  // ── 재생 인터벌 ────────────────────────────────────────────
  useEffect(() => {
    if (playing && total > 0) {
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
    if (!visible) {
      setPlaying(false)
      clearInterval(intervalRef.current)
      setMapReady(false)
      setImgLoading(false)
      setBgMode('osm')   // 닫힐 때 OSM으로 초기화
    }
  }, [visible])

  // ── 오른쪽 맵 초기화 (visible 변경 시) ───────────────────
  useEffect(() => {
    if (!visible || !rightMapRef.current || !sharedView?.current) return

    setMapReady(false)

    // 기본 배경 OSM으로 시작
    const tileSrc = BG_SOURCES.osm()
    const tile = new TileLayer({ source: tileSrc })
    tileLayerRef.current = tile

    rightMapObj.current = new Map({
      target:   rightMapRef.current,
      layers:   [tile],
      view:     sharedView.current,
      controls: [],
    })

    rightMapObj.current.once('rendercomplete', () => setMapReady(true))

    return () => {
      if (imgLayerRef.current && rightMapObj.current) {
        try { rightMapObj.current.removeLayer(imgLayerRef.current) } catch (_) {}
        imgLayerRef.current = null
      }
      rightMapObj.current?.setTarget(null)
      rightMapObj.current = null
      tileLayerRef.current = null
      setMapReady(false)
    }
  }, [visible])

  // ── 배경 전환 (OSM ↔ SAT) ─────────────────────────────────
  const handleBgToggle = (mode) => {
    if (!tileLayerRef.current || mode === bgMode) return
    setBgMode(mode)
    tileLayerRef.current.setSource(BG_SOURCES[mode]())
  }

  // ── 영상 레이어 업데이트 ──────────────────────────────────
  useEffect(() => {
    if (!visible) return
    if (!current?.bbox) return

    setImgLoading(true)
    setImgError(false)

    if (imgLayerRef.current && rightMapObj.current) {
      try { rightMapObj.current.removeLayer(imgLayerRef.current) } catch (_) {}
      imgLayerRef.current = null
    }

    const { west, south, east, north } = current.bbox
    const extent3857 = transformExtent([west, south, east, north], 'EPSG:4326', 'EPSG:3857')
    const imgUrl = `/api/sentinel/preview/${current.date}_preview.png`

    const img = new window.Image()
    img.crossOrigin = 'anonymous'
    img.onload = () => {
      const addLayer = () => {
        if (!rightMapObj.current) return
        const layer = new ImageLayer({
          source: new ImageStatic({
            url: imgUrl, imageExtent: extent3857, projection: 'EPSG:3857',
            imageSize: [img.naturalWidth, img.naturalHeight],
          }),
          opacity: 0.9, zIndex: 10,
        })
        rightMapObj.current.addLayer(layer)
        imgLayerRef.current = layer
        setImgLoading(false)
      }

      if (rightMapObj.current) {
        addLayer()
      } else {
        let attempts = 0
        const poll = setInterval(() => {
          attempts++
          if (rightMapObj.current) { addLayer(); clearInterval(poll) }
          if (attempts > 30) { clearInterval(poll); setImgLoading(false) }
        }, 100)
      }
    }
    img.onerror = () => { setImgLoading(false); setImgError(true) }
    img.src = imgUrl
  }, [current, visible])

  // ── 맵 크기 갱신 ──────────────────────────────────────────
  useEffect(() => {
    if (!visible) return
    const timer = setTimeout(() => {
      mainMapObj?.current?.updateSize()
      rightMapObj.current?.updateSize()
    }, 350)
    return () => clearTimeout(timer)
  }, [visible])

  const goPrev  = () => { setPlaying(false); setCurrentIdx(i => Math.max(0, i - 1)) }
  const goNext  = () => { setPlaying(false); setCurrentIdx(i => Math.min(total - 1, i + 1)) }
  const goFirst = () => { setPlaying(false); setCurrentIdx(0) }
  const goLast  = () => { setPlaying(false); setCurrentIdx(total - 1) }

  const showSpinner = imgLoading || (!mapReady && total > 0)

  if (!visible) return null

  return (
    <div className="split-panel">

      {/* ── 헤더 ── */}
      <div className="split-panel__header">
        <div className="split-panel__title">
          <span>🛰</span>
          <span>항공촬영 영상</span>
          {current && <span className="split-panel__date-badge">{current.label}</span>}
        </div>
        <div className="split-panel__header-right">

          {/* ── OSM / SAT 전환 버튼 ── */}
          <div className="split-panel__bg-switcher">
            <button
              className={`split-panel__bg-btn ${bgMode === 'osm' ? 'split-panel__bg-btn--active' : ''}`}
              onClick={() => handleBgToggle('osm')}
            >OSM</button>
            <button
              className={`split-panel__bg-btn ${bgMode === 'sat' ? 'split-panel__bg-btn--active' : ''}`}
              onClick={() => handleBgToggle('sat')}
            >SAT</button>
          </div>

          {showSpinner && <span className="split-panel__header-spin" title="영상 불러오는 중">⟳</span>}
          <button className="split-panel__close" onClick={onClose} title="닫기">✕</button>
        </div>
      </div>

      {/* ── 영상 지도 영역 ── */}
      <div className="split-panel__map-wrap">
        <div ref={rightMapRef} className="split-panel__map" />

        {!current && !showSpinner && (
          <div className="split-panel__empty">
            <span>🛰</span>
            <p>타임라인에서 날짜를 선택하세요</p>
          </div>
        )}

        {showSpinner && (
          <div className="split-panel__spinner-overlay">
            <div className="split-panel__spinner-card">
              <div className="split-panel__spinner" />
              <p className="split-panel__spinner-text">영상 불러오는 중...</p>
              <p className="split-panel__spinner-sub">잠시만 기다려주세요</p>
            </div>
          </div>
        )}

        {imgError && !showSpinner && (
          <div className="split-panel__error-overlay">
            <span>⚠️</span>
            <p>영상을 불러올 수 없습니다</p>
          </div>
        )}
      </div>

      {/* ── 타임라인 컨트롤 ── */}
      <div className="split-timeline">
        {total === 0 ? (
          <div className="split-timeline__empty">전처리된 영상이 없습니다</div>
        ) : (
          <>
            <div className="split-timeline__top">
              <div className="split-timeline__controls">
                <button className="stl__btn" onClick={goFirst} title="처음">⏮</button>
                <button className="stl__btn" onClick={goPrev}  title="이전">◀</button>
                <button
                  className={`stl__btn stl__btn--play ${playing ? 'stl__btn--playing' : ''}`}
                  onClick={() => setPlaying(p => !p)}
                >
                  {playing ? '⏸' : '▶'}
                </button>
                <button className="stl__btn" onClick={goNext} title="다음">▶▶</button>
                <button className="stl__btn" onClick={goLast} title="마지막">⏭</button>
              </div>
              <div className="split-timeline__right">
                <span className="split-timeline__count">{currentIdx + 1} / {total}</span>
                <select className="stl__speed" value={speed} onChange={e => setSpeed(+e.target.value)}>
                  <option value={3000}>느림</option>
                  <option value={1500}>보통</option>
                  <option value={800}>빠름</option>
                  <option value={300}>매우빠름</option>
                </select>
              </div>
            </div>

            <div className="split-timeline__slider-wrap">
              <span className="stl__year-label">{entries[0]?.year}</span>
              <input type="range" className="stl__slider"
                min={0} max={total - 1} value={currentIdx}
                onChange={e => { setPlaying(false); setCurrentIdx(+e.target.value) }} />
              <span className="stl__year-label">{entries[total - 1]?.year}</span>
            </div>

            <div className="split-timeline__dots-wrap">
              <div className="stl__dots">
                {entries.map((e, i) => (
                  <button key={e.date}
                    className={`stl__dot ${i === currentIdx ? 'stl__dot--active' : ''}`}
                    style={{ left: `${(i / (total - 1)) * 100}%` }}
                    onClick={() => { setPlaying(false); setCurrentIdx(i) }}
                    title={e.label}
                  />
                ))}
              </div>
            </div>

            <div className="split-timeline__sync">
              {showSpinner ? (
                <><span className="split-panel__footer-spin">⟳</span><span>영상 동기화 중...</span></>
              ) : (
                <><span className="split-panel__sync-icon">🔗</span><span>왼쪽 지도와 줌·위치 동기화 중</span></>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
