import React, { useState, useEffect, useRef, useCallback } from 'react'
import Draw from 'ol/interaction/Draw'
import { Vector as VectorLayer } from 'ol/layer'
import { Vector as VectorSource } from 'ol/source'
import { getLength, getArea } from 'ol/sphere'
import { toLonLat } from 'ol/proj'
import { Style, Stroke, Fill, Circle as CircleStyle, RegularShape } from 'ol/style'
import Feature from 'ol/Feature'
import Point from 'ol/geom/Point'
import './MapToolbar.css'

const MEASURE_STYLE = new Style({
  stroke: new Stroke({ color: '#00d4ff', width: 2, lineDash: [8, 4] }),
  fill:   new Fill({ color: 'rgba(0, 212, 255, 0.07)' }),
  image:  new CircleStyle({ radius: 4, fill: new Fill({ color: '#00d4ff' }), stroke: new Stroke({ color: '#040d18', width: 2 }) }),
})
const MARKER_STYLE = new Style({
  image: new RegularShape({ points: 4, radius: 9, angle: Math.PI / 4, fill: new Fill({ color: '#00ff88' }), stroke: new Stroke({ color: '#040d18', width: 2 }) }),
})
const POINT_STYLE = new Style({
  image: new CircleStyle({ radius: 6, fill: new Fill({ color: '#ff6b35' }), stroke: new Stroke({ color: '#040d18', width: 2 }) }),
})

const fmtDist = (m) => m < 1000 ? `${m.toFixed(1)} m` : `${(m / 1000).toFixed(3)} km`
const fmtArea = (m2) =>
  m2 < 10000       ? `${m2.toFixed(1)} m²`
  : m2 < 1_000_000 ? `${(m2 / 10000).toFixed(4)} ha`
  : `${(m2 / 1_000_000).toFixed(4)} km²`

const LAYER_LIST = [
  { id: 'MBSN',   label: '중권역도',       color: '#00d4ff', sub: ['ST'] },
  { id: 'BBSN',   label: '표준유역도',      color: '#00ff88' },
  { id: 'ST',     label: '하천도',          color: '#0000ff' },  // ← #29b6f6 → #0000ff
  { id: 'dongri', label: '행정구역도 동리', color: '#ce93d8' },
]

const TOOLBAR_BTNS = [
  { id: 'reset',  icon: '⟳', label: '위치 초기화', tooltip: '경안천 중심으로 초기화' },
  { id: 'marker', icon: '◆', label: '마커',         tooltip: '마커 레이어 추가' },
  { id: 'kakao',  icon: 'K', label: '카카오',        tooltip: '카카오맵으로 열기' },
  { id: 'gis',    icon: '⊹', label: 'GIS',           tooltip: 'GIS 계산 도구' },
]

const GIS_TOOLS = [
  { id: 'distance',   icon: '↔', label: '직선거리', desc: '두 지점을 클릭하여 직선 거리 계산\n(반복 측정 가능)',     drawType: 'LineString' },
  { id: 'coordinate', icon: '⊕', label: '좌표',     desc: '지점을 클릭하여 WGS84 좌표 표시\n(다중 선택 가능)',      drawType: 'Point'      },
  { id: 'area',       icon: '▱', label: '면적',     desc: '다각형을 그려 면적 계산\n더블클릭으로 완료 / 반복 가능', drawType: 'Polygon'    },
]

export default function MapToolbar({ mapObj, activeLayer, visibleLayers, onLayerChange, onToggleLayer }) {
  const [activeTool, setActiveTool] = useState(null)
  const [gisMode,    setGisMode]    = useState(null)
  const [results,    setResults]    = useState([])
  const [markerList, setMarkerList] = useState([])
  const [layerPopup, setLayerPopup] = useState(true)

  const drawRef      = useRef(null)
  const measureLayer = useRef(null)
  const markerLayer  = useRef(null)
  const clickRef     = useRef(null)

  useEffect(() => {
    if (!mapObj.current) return
    measureLayer.current = new VectorLayer({ source: new VectorSource(), style: MEASURE_STYLE, zIndex: 10 })
    markerLayer.current  = new VectorLayer({ source: new VectorSource(), style: MARKER_STYLE,  zIndex: 11 })
    mapObj.current.addLayer(measureLayer.current)
    mapObj.current.addLayer(markerLayer.current)
    return () => {
      mapObj.current?.removeLayer(measureLayer.current)
      mapObj.current?.removeLayer(markerLayer.current)
    }
  }, [mapObj])

  const stopDraw = useCallback(() => {
    if (!mapObj.current) return
    if (drawRef.current)  { mapObj.current.removeInteraction(drawRef.current); drawRef.current = null }
    if (clickRef.current) { mapObj.current.un('click', clickRef.current);      clickRef.current = null }
  }, [mapObj])

  const startGisMode = useCallback((modeId) => {
    stopDraw()
    if (!mapObj.current || !measureLayer.current) return
    const src = measureLayer.current.getSource()

    if (modeId === 'coordinate') {
      const pts = []
      const handler = (e) => {
        const lonLat = toLonLat(e.coordinate)
        const feat   = new Feature(new Point(e.coordinate))
        feat.setStyle(POINT_STYLE)
        src.addFeature(feat)
        pts.push(lonLat)
        setResults(prev => {
          const filtered = prev.filter(r => r.type !== 'coordinate')
          return [...filtered, { type: 'coordinate', points: [...pts] }]
        })
      }
      clickRef.current = handler
      mapObj.current.on('click', handler)
      return
    }

    const tool = GIS_TOOLS.find(t => t.id === modeId)
    const draw = new Draw({
      source: src, type: tool.drawType, style: MEASURE_STYLE,
      ...(modeId === 'distance' ? { maxPoints: 2 } : {}),
    })
    draw.on('drawend', (e) => {
      const geom = e.feature.getGeometry()
      if (modeId === 'distance') {
        const length = getLength(geom, { projection: 'EPSG:3857' })
        const coords = geom.getCoordinates()
        const p1 = toLonLat(coords[0])
        const p2 = toLonLat(coords[coords.length - 1])
        setResults(prev => [...prev, { id: Date.now(), type: 'distance', length, p1, p2 }])
      }
      if (modeId === 'area') {
        const area      = getArea(geom, { projection: 'EPSG:3857' })
        const ring      = geom.getLinearRing(0)
        const perimeter = getLength(ring, { projection: 'EPSG:3857' })
        const vCount    = ring.getCoordinates().length - 1
        setResults(prev => [...prev, { id: Date.now(), type: 'area', area, perimeter, vertexCount: vCount }])
      }
    })
    mapObj.current.addInteraction(draw)
    drawRef.current = draw
  }, [mapObj, stopDraw])

  useEffect(() => { if (gisMode) startGisMode(gisMode); else stopDraw() }, [gisMode])
  useEffect(() => {
    stopDraw()
    if (activeTool !== 'marker' || !mapObj.current) return
    const draw = new Draw({ source: markerLayer.current.getSource(), type: 'Point', style: MARKER_STYLE })
    draw.on('drawend', (e) => {
      const ll = toLonLat(e.feature.getGeometry().getCoordinates())
      setMarkerList(prev => [...prev, { id: Date.now(), lon: ll[0].toFixed(5), lat: ll[1].toFixed(5) }])
    })
    mapObj.current.addInteraction(draw)
    drawRef.current = draw
  }, [activeTool])

  const handleReset = () =>
    mapObj.current?.getView().animate({ center: [14241000, 4537000], zoom: 9, duration: 600 })

  const handleKakao = () => {
    const view   = mapObj.current?.getView()
    const center = toLonLat(view.getCenter())
    const zoom   = Math.round(view.getZoom())
    window.open(`https://map.kakao.com/?urlLevel=${zoom}&urlX=${center[0].toFixed(5)}&urlY=${center[1].toFixed(5)}`, '_blank')
  }

  const handleBtn = (id) => {
    if (id === 'reset') { handleReset(); return }
    if (id === 'kakao') { handleKakao(); return }
    const next = activeTool === id ? null : id
    if (next !== 'gis')    { setGisMode(null); stopDraw() }
    if (next !== 'marker') stopDraw()
    setActiveTool(next)
  }

  const handleLayerClick = (lyr) => {
    const currentlyOn = visibleLayers?.includes(lyr.id)
    if (currentlyOn) {
      const toOff = [lyr.id, ...(lyr.sub || [])]
      onToggleLayer(toOff, false)
    } else {
      onLayerChange(lyr.id)
    }
  }

  const clearAll     = () => { measureLayer.current?.getSource().clear(); setResults([]) }
  const clearMarkers = () => { markerLayer.current?.getSource().clear(); setMarkerList([]) }
  const removeResult = (id) => setResults(prev => prev.filter(r => r.id !== id))

  const distResults = results.filter(r => r.type === 'distance')
  const areaResults = results.filter(r => r.type === 'area')
  const coordResult = results.find(r => r.type === 'coordinate')

  return (
    <>
      <div className="layer-btn-wrap">
        <button
          className={`layer-top-btn ${layerPopup ? 'layer-top-btn--on' : ''}`}
          onClick={() => setLayerPopup(p => !p)}
          title={layerPopup ? '레이어 패널 닫기' : '레이어 패널 열기'}
        >
          <span className="layer-top-btn__icon">⊞</span>
          <span className="layer-top-btn__label">{layerPopup ? '레이어 ▲' : '레이어 ▼'}</span>
        </button>

        {layerPopup && (
          <div className="layer-popup-top">
            <div className="layer-popup__hd">
              <span className="layer-popup__title">⊞ 기본 레이어</span>
            </div>
            <div className="layer-popup__list">
              {LAYER_LIST.map(lyr => {
                const isOn = visibleLayers?.includes(lyr.id) ?? (activeLayer === lyr.id)
                return (
                  <button
                    key={lyr.id}
                    className={`layer-popup__item ${isOn ? 'layer-popup__item--active' : ''}`}
                    onClick={() => handleLayerClick(lyr)}
                    title={isOn ? '클릭하여 끄기' : '클릭하여 켜기'}
                  >
                    <span className="layer-popup__dot" style={{ background: lyr.color, boxShadow: `0 0 6px ${lyr.color}` }} />
                    <span className="layer-popup__label">{lyr.label}</span>
                    {lyr.sub && <span className="layer-popup__sub-badge">+{lyr.sub.length}</span>}
                    {isOn
                      ? <span className="layer-popup__check">✓</span>
                      : <span className="layer-popup__off">○</span>
                    }
                  </button>
                )
              })}
            </div>
          </div>
        )}
      </div>

      {activeTool === 'gis' && (
        <div className="gis-panel">
          <div className="gis-panel__hd">
            <span className="gis-panel__hd-title"><span className="gis-panel__hd-icon">⊹</span>GIS 계산</span>
            <button className="gis-panel__hd-clear" onClick={clearAll}><span>↺</span></button>
          </div>
          <div className="gis-panel__tools">
            {GIS_TOOLS.map(t => (
              <button key={t.id} className={`gis-tool-btn ${gisMode === t.id ? 'gis-tool-btn--on' : ''}`}
                onClick={() => setGisMode(p => p === t.id ? null : t.id)} title={t.label}>
                <span className="gis-tool-btn__icon">{t.icon}</span>
                <span className="gis-tool-btn__txt">{t.label}</span>
                {gisMode === t.id && <span className="gis-tool-btn__pulse" />}
              </button>
            ))}
          </div>
          {gisMode && results.filter(r => r.type === gisMode).length === 0 && !coordResult && (
            <div className="gis-hint">
              {GIS_TOOLS.find(t => t.id === gisMode)?.desc.split('\n').map((l, i) => <p key={i}>{l}</p>)}
            </div>
          )}
          {distResults.length > 0 && (
            <div className="gis-section">
              <div className="gis-section__label">↔ 직선거리</div>
              {distResults.map((r, i) => (
                <div key={r.id} className="gis-card">
                  <div className="gis-card__top">
                    <span className="gis-card__idx">#{i + 1}</span>
                    <span className="gis-card__main">{fmtDist(r.length)}</span>
                    <button className="gis-card__del" onClick={() => removeResult(r.id)}>×</button>
                  </div>
                  <div className="gis-card__coords">
                    <div className="gis-card__coord-row"><span className="gis-card__coord-tag">S</span><span>{r.p1[0].toFixed(5)}°, {r.p1[1].toFixed(5)}°</span></div>
                    <div className="gis-card__coord-row"><span className="gis-card__coord-tag gis-card__coord-tag--e">E</span><span>{r.p2[0].toFixed(5)}°, {r.p2[1].toFixed(5)}°</span></div>
                  </div>
                </div>
              ))}
            </div>
          )}
          {coordResult && coordResult.points.length > 0 && (
            <div className="gis-section">
              <div className="gis-section__label">⊕ 선택 좌표 ({coordResult.points.length})</div>
              <div className="gis-coord-scroll">
                {coordResult.points.map((p, i) => (
                  <div key={i} className="gis-coord-row">
                    <span className="gis-coord-idx">P{i + 1}</span>
                    <span className="gis-coord-val">{p[0].toFixed(5)}°</span>
                    <span className="gis-coord-sep">/</span>
                    <span className="gis-coord-val">{p[1].toFixed(5)}°</span>
                  </div>
                ))}
              </div>
            </div>
          )}
          {areaResults.length > 0 && (
            <div className="gis-section">
              <div className="gis-section__label">▱ 면적</div>
              {areaResults.map((r, i) => (
                <div key={r.id} className="gis-card">
                  <div className="gis-card__top">
                    <span className="gis-card__idx">#{i + 1}</span>
                    <span className="gis-card__main">{fmtArea(r.area)}</span>
                    <button className="gis-card__del" onClick={() => removeResult(r.id)}>×</button>
                  </div>
                  <div className="gis-card__sub-row">
                    <span className="gis-card__sub-label">둘레</span>
                    <span className="gis-card__sub-val">{fmtDist(r.perimeter)}</span>
                    <span className="gis-card__sub-label">꼭짓점</span>
                    <span className="gis-card__sub-val">{r.vertexCount}개</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTool === 'marker' && markerList.length > 0 && (
        <div className="gis-panel gis-panel--sm">
          <div className="gis-panel__hd">
            <span className="gis-panel__hd-title"><span className="gis-panel__hd-icon">◆</span>마커 ({markerList.length})</span>
            <button className="gis-panel__hd-clear" onClick={clearMarkers}>↺</button>
          </div>
          <div className="gis-coord-scroll gis-coord-scroll--mk">
            {markerList.map((m, i) => (
              <div key={m.id} className="gis-coord-row">
                <span className="gis-coord-idx" style={{ color: 'var(--accent-green)' }}>M{i + 1}</span>
                <span className="gis-coord-val">{m.lon}°</span>
                <span className="gis-coord-sep">/</span>
                <span className="gis-coord-val">{m.lat}°</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="map-toolbar">
        <div className="map-toolbar__glow" />
        {TOOLBAR_BTNS.map((btn, idx) => (
          <React.Fragment key={btn.id}>
            {idx === 3 && <div className="map-toolbar__sep" />}
            <button
              className={`tb-btn ${activeTool === btn.id ? 'tb-btn--on' : ''} ${btn.id === 'reset' || btn.id === 'kakao' ? 'tb-btn--action' : ''}`}
              onClick={() => handleBtn(btn.id)}
              title={btn.tooltip}
            >
              <span className="tb-btn__icon">{btn.icon}</span>
              <span className="tb-btn__label">{btn.label}</span>
              {activeTool === btn.id && <span className="tb-btn__active-dot" />}
            </button>
          </React.Fragment>
        ))}
        <div className="map-toolbar__glow map-toolbar__glow--b" />
      </div>
    </>
  )
}
