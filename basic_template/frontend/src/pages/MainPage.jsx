import React, { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import WeatherWidget from '@components/WeatherWidget'
import MapToolbar from '@components/MapToolbar'
import AddressSearchBox from '@components/AddressSearchBox'
import SentinelDownloadPanel from '@components/SentinelDownloadPanel'
import SentinelSplitView from '@components/SentinelSplitView'
import YajeokPanel from '@components/YajeokPanel'
import { logout, getStoredAuth } from '@utils/authService'
import Map from 'ol/Map'
import View from 'ol/View'
import TileLayer from 'ol/layer/Tile'
import VectorLayer from 'ol/layer/Vector'
import VectorSource from 'ol/source/Vector'
import GeoJSON from 'ol/format/GeoJSON'
import OSM from 'ol/source/OSM'
import XYZ from 'ol/source/XYZ'
import { fromLonLat, toLonLat } from 'ol/proj'
import { Style, Stroke, Fill, Circle as CircleStyle, Text } from 'ol/style'
import 'ol/ol.css'
import './MainPage.css'

const MENU_ITEMS = [
  { id: 'dashboard',  icon: '⬡', label: '대시보드',  en: 'DASHBOARD', children: [] },
  { id: 'monitoring', icon: '◧', label: '측정망',     en: 'MONITOR',   children: [
    { id: 'wqm',   label: '수질측정망' },
    { id: 'ws',    label: '기상관측소' },
    { id: 'flowm', label: '수위/유량관측소' },
  ]},
  { id: 'pollution',  icon: '◈', label: '오염원',     en: 'POLLUTION', children: [
    { id: 'sewage',          label: '환경기초시설' },
    { id: 'self_composting', label: '자가처리퇴비화' },
    { id: 'livestock',       label: '축산시설' },
    { id: 'yajeok',          label: '야적퇴비' },
  ]},
  { id: 'farmmap',    icon: '◫', label: '농경지 맵',  en: 'FARMMAP',   children: [
    { id: 'clsf',     label: '팜맵' },
    { id: 'soiltype', label: '토양도보기' },
  ]},
  { id: 'sentinel',   icon: '🛰', label: '항공촬영',  en: 'SENTINEL',  children: [
    { id: 'sentinel_download', label: '영상 다운로드' },
    { id: 'sentinel_timeline', label: '영상 타임라인' },
  ]},
  { id: 'admin', icon: '⚙', label: '관리자 페이지', en: 'ADMIN', children: [], isAdmin: true },
]

const MAP_SOURCES = [
  { id: 'osm',       label: 'OSM', src: new OSM() },
  { id: 'satellite', label: 'SAT', src: new XYZ({ url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', attributions: '' }) },
]

const LAYER_STYLES_OSM = {
  MBSN:      new Style({ stroke: new Stroke({ color: '#0077aa', width: 3 }) }),
  BBSN:      new Style({ stroke: new Stroke({ color: '#007700', width: 3 }), fill: new Fill({ color: 'rgba(0,119,0,0.1)' }) }),
  ST:        new Style({ stroke: new Stroke({ color: '#003087', width: 3 }), fill: new Fill({ color: 'rgba(0,48,135,0.5)' }) }),
  dongri:    new Style({ stroke: new Stroke({ color: '#333333', width: 2 }), fill: new Fill({ color: 'rgba(0,0,0,0.06)' }) }),
  WQM:       new Style({ image: new CircleStyle({ radius: 8, fill: new Fill({ color: '#00c853' }), stroke: new Stroke({ color: '#fff', width: 2.5 }) }) }),
  WS:        new Style({ image: new CircleStyle({ radius: 7, fill: new Fill({ color: '#e65100' }), stroke: new Stroke({ color: '#fff', width: 2 }) }) }),
  FlowM:     new Style({ image: new CircleStyle({ radius: 7, fill: new Fill({ color: '#b71c1c' }), stroke: new Stroke({ color: '#fff', width: 2 }) }) }),
  Sewage:    new Style({ image: new CircleStyle({ radius: 7, fill: new Fill({ color: '#c62828' }), stroke: new Stroke({ color: '#fff', width: 2 }) }) }),
  livestock: new Style({ image: new CircleStyle({ radius: 7, fill: new Fill({ color: '#4e342e' }), stroke: new Stroke({ color: '#fff', width: 2 }) }) }),
  CLSF:      new Style({ stroke: new Stroke({ color: '#2e7d32', width: 2 }), fill: new Fill({ color: 'rgba(46,125,50,0.15)' }) }),
  Soiltype:  new Style({ stroke: new Stroke({ color: '#e65100', width: 2 }), fill: new Fill({ color: 'rgba(230,81,0,0.15)' }) }),
  야적퇴비:   new Style({ image: new CircleStyle({ radius: 9, fill: new Fill({ color: '#f57f00' }), stroke: new Stroke({ color: '#fff', width: 2 }) }) }),
  yajeok_ndsm_outlines_tmp: new Style({ stroke: new Stroke({ color: '#ff8f00', width: 2.5 }), fill: new Fill({ color: 'rgba(255,143,0,0.28)' }) }),
}

const LAYER_STYLES_SAT = {
  MBSN:      new Style({ stroke: new Stroke({ color: '#00d4ff', width: 3 }) }),
  BBSN:      new Style({ stroke: new Stroke({ color: '#00ff88', width: 3 }), fill: new Fill({ color: 'rgba(0,255,136,0.15)' }) }),
  ST:        new Style({ stroke: new Stroke({ color: '#1565c0', width: 3 }), fill: new Fill({ color: 'rgba(21,101,192,0.5)' }) }),
  dongri:    new Style({ stroke: new Stroke({ color: '#ffffff', width: 2 }), fill: new Fill({ color: 'rgba(255,255,255,0.06)' }) }),
  WQM:       new Style({ image: new CircleStyle({ radius: 8, fill: new Fill({ color: '#ffeb3b' }), stroke: new Stroke({ color: '#000', width: 2.5 }) }) }),
  WS:        new Style({ image: new CircleStyle({ radius: 7, fill: new Fill({ color: '#ffab40' }), stroke: new Stroke({ color: '#000', width: 2 }) }) }),
  FlowM:     new Style({ image: new CircleStyle({ radius: 7, fill: new Fill({ color: '#ff6e40' }), stroke: new Stroke({ color: '#000', width: 2 }) }) }),
  Sewage:    new Style({ image: new CircleStyle({ radius: 7, fill: new Fill({ color: '#ff5252' }), stroke: new Stroke({ color: '#000', width: 2 }) }) }),
  livestock: new Style({ image: new CircleStyle({ radius: 7, fill: new Fill({ color: '#ffccbc' }), stroke: new Stroke({ color: '#000', width: 2 }) }) }),
  CLSF:      new Style({ stroke: new Stroke({ color: '#69f0ae', width: 2 }), fill: new Fill({ color: 'rgba(105,240,174,0.2)' }) }),
  Soiltype:  new Style({ stroke: new Stroke({ color: '#ffcc02', width: 2 }), fill: new Fill({ color: 'rgba(255,204,2,0.2)' }) }),
  야적퇴비:   new Style({ image: new CircleStyle({ radius: 9, fill: new Fill({ color: '#ffb300' }), stroke: new Stroke({ color: '#000', width: 2 }) }) }),
  yajeok_ndsm_outlines_tmp: new Style({ stroke: new Stroke({ color: '#ffd54f', width: 2.5 }), fill: new Fill({ color: 'rgba(255,213,79,0.3)' }) }),
}

const selfCompostingStyleFn = (mapSrc) => (feature) => {
  const val    = feature.get('자가처리_') || 0
  const dongri = feature.get('법정동리') || ''
  if (val === 0) {
    return new Style({
      stroke: new Stroke({ color: mapSrc === 'osm' ? '#9e6bab' : '#ea80fc', width: 1 }),
      fill:   new Fill({ color: mapSrc === 'osm' ? 'rgba(106,27,154,0.05)' : 'rgba(234,128,252,0.05)' }),
    })
  }
  const MAX_VAL = 12.22
  const ratio   = Math.min(val / MAX_VAL, 1)
  let fillColor, strokeColor, textColor, textStroke
  if (mapSrc === 'osm') {
    const alpha = 0.15 + ratio * 0.55
    fillColor = `rgba(106,27,154,${alpha.toFixed(2)})`; strokeColor = '#6a1b9a'; textColor = '#3a0066'; textStroke = '#ffffff'
  } else {
    const alpha = 0.2 + ratio * 0.55
    fillColor = `rgba(234,128,252,${alpha.toFixed(2)})`; strokeColor = '#ea80fc'; textColor = '#ffffff'; textStroke = '#3a0066'
  }
  const labelText = `${dongri}\n${val.toFixed(val < 0.01 ? 4 : 2)}톤`
  return new Style({
    stroke: new Stroke({ color: strokeColor, width: 2 }),
    fill:   new Fill({ color: fillColor }),
    text:   new Text({
      text: labelText, font: 'bold 11px Noto Sans KR, sans-serif',
      fill: new Fill({ color: textColor }), stroke: new Stroke({ color: textStroke, width: 3 }),
      textAlign: 'center', textBaseline: 'middle', overflow: true,
    }),
  })
}

const LEGEND_INFO_OSM = {
  MBSN:            { label: '중권역도',             color: '#0077aa', type: 'line'    },
  BBSN:            { label: '표준유역도',            color: '#007700', type: 'polygon' },
  ST:              { label: '하천도',                color: '#003087', type: 'line'    },
  dongri:          { label: '행정구역도 동리',       color: '#aaaaaa', type: 'polygon' },
  WQM:             { label: '수질측정망',            color: '#00c853', type: 'circle'  },
  WS:              { label: '기상관측소',            color: '#e65100', type: 'circle'  },
  FlowM:           { label: '수위/유량관측소',       color: '#b71c1c', type: 'circle'  },
  Sewage:          { label: '오염원 환경기초시설',   color: '#c62828', type: 'circle'  },
  self_composting: { label: '자가처리퇴비화',        color: '#6a1b9a', type: 'polygon' },
  livestock:       { label: '오염원 축산시설',       color: '#4e342e', type: 'circle'  },
  야적퇴비:         { label: '야적퇴비',              color: '#f57f00', type: 'circle'  },
  CLSF:            { label: '팜맵',                  color: '#2e7d32', type: 'polygon' },
  Soiltype:        { label: '토양도',                color: '#e65100', type: 'polygon' },
}

const LEGEND_INFO_SAT = {
  MBSN:            { label: '중권역도',             color: '#00d4ff', type: 'line'    },
  BBSN:            { label: '표준유역도',            color: '#00ff88', type: 'polygon' },
  ST:              { label: '하천도',                color: '#1565c0', type: 'line'    },
  dongri:          { label: '행정구역도 동리',       color: '#ffffff', type: 'polygon' },
  WQM:             { label: '수질측정망',            color: '#ffeb3b', type: 'circle'  },
  WS:              { label: '기상관측소',            color: '#ffab40', type: 'circle'  },
  FlowM:           { label: '수위/유량관측소',       color: '#ff6e40', type: 'circle'  },
  Sewage:          { label: '오염원 환경기초시설',   color: '#ff5252', type: 'circle'  },
  self_composting: { label: '자가처리퇴비화',        color: '#ea80fc', type: 'polygon' },
  livestock:       { label: '오염원 축산시설',       color: '#ffccbc', type: 'circle'  },
  야적퇴비:         { label: '야적퇴비',              color: '#ffb300', type: 'circle'  },
  CLSF:            { label: '팜맵',                  color: '#69f0ae', type: 'polygon' },
  Soiltype:        { label: '토양도',                color: '#ffcc02', type: 'polygon' },
}

const SUBMENU_LAYER_MAP = {
  wqm: 'WQM', ws: 'WS', flowm: 'FlowM',
  sewage: 'Sewage', self_composting: 'self_composting', livestock: 'livestock',
  yajeok: '야적퇴비',
  clsf: 'CLSF', soiltype: 'Soiltype',
}
const MENU_GROUP = {
  wqm: 'monitoring', ws: 'monitoring', flowm: 'monitoring',
  sewage: 'pollution', self_composting: 'pollution', livestock: 'pollution',
  yajeok: 'pollution',
  clsf: 'farmmap', soiltype: 'farmmap',
}
const GROUP_LAYERS = {
  monitoring: ['WQM', 'WS', 'FlowM'],
  pollution:  ['Sewage', 'self_composting', 'livestock', '야적퇴비', 'yajeok_ndsm_outlines_tmp'],
  farmmap:    ['CLSF', 'Soiltype'],
}

const COMPANION_LAYERS = {
  야적퇴비: ['yajeok_ndsm_outlines_tmp'],
}

function FeaturePopup({ popup, onClose }) {
  if (!popup) return null
  return (
    <div className="feature-popup" style={{ left: popup.pixel[0], top: popup.pixel[1] }}>
      <div className="feature-popup__header">
        <span className="feature-popup__title">{popup.title}</span>
        <button className="feature-popup__close" onClick={onClose}>✕</button>
      </div>
      <div className="feature-popup__body">
        {popup.rows.map((row, i) => (
          <div key={i} className="feature-popup__row">
            <span className="feature-popup__key">{row.key}</span>
            <span className={`feature-popup__val${row.red ? ' feature-popup__val--red' : ''}`}>{row.val}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

function Clock() {
  const [time, setTime] = useState(new Date())
  useEffect(() => { const id = setInterval(() => setTime(new Date()), 1000); return () => clearInterval(id) }, [])
  const pad = n => String(n).padStart(2, '0')
  return <span className="topbar-clock">{pad(time.getHours())}:{pad(time.getMinutes())}:{pad(time.getSeconds())}</span>
}

function MapLegend({ layerIds, mapSource }) {
  const LEGEND_INFO = mapSource === 'osm' ? LEGEND_INFO_OSM : LEGEND_INFO_SAT
  const visible = layerIds.filter(id => LEGEND_INFO[id])
  if (!visible.length) return null
  return (
    <div className="map-legend">
      <div className="map-legend__title">범례</div>
      {visible.map(id => {
        const info = LEGEND_INFO[id]
        return (
          <div className="map-legend__item" key={id}>
            {info.type === 'circle'  ? <span className="map-legend__circle"  style={{ background: info.color, boxShadow: `0 0 6px ${info.color}` }} /> :
             info.type === 'line'    ? <span className="map-legend__line"    style={{ background: info.color }} /> :
                                       <span className="map-legend__polygon" style={{ borderColor: info.color, background: info.color + '33' }} />}
            <span className="map-legend__label">{info.label}</span>
          </div>
        )
      })}
    </div>
  )
}

function buildPopup(feature, layerId, pixel) {
  const p = feature.getProperties()
  if (layerId === 'self_composting') {
    const addr = [p['시도'], p['시군구'], p['법정동_읍'], p['법정동리']].filter(Boolean).join(' ')
    const val  = p['자가처리_'] || 0
    return {
      pixel, title: '🌿 자가처리퇴비화',
      rows: [
        { key: '지역명', val: p['법정동리'] || '-' },
        { key: '주소',   val: addr || '-' },
        { key: '퇴비량', val: val > 0 ? `${val.toFixed(val < 0.01 ? 4 : 2)} 톤` : '데이터 없음' },
      ],
    }
  }
  return null
}

export default function MainPage() {
  const navigate = useNavigate()
  const mapRef   = useRef(null)
  const mapObj   = useRef(null)
  const tileLayer       = useRef(null)
  const vectorLayers    = useRef({})
  const clickHandlerRef = useRef(null)
  const sharedView      = useRef(null)

  const [collapsed,         setCollapsed]         = useState(false)
  const [openMenu,          setOpenMenu]          = useState(null)
  const [mapSource,         setMapSource]         = useState('satellite')
  const [coords,            setCoords]            = useState({ lon: '127.9', lat: '37.7' })
  const [activeLayer,       setActiveLayer]       = useState('MBSN')
  const [visibleLayers,     setVisibleLayers]     = useState(['MBSN', 'ST'])
  const [activeGroup,       setActiveGroup]       = useState(null)
  const [activeSubMenus,    setActiveSubMenus]    = useState([])
  const [popup,             setPopup]             = useState(null)
  const [showAddrSearch,    setShowAddrSearch]    = useState(false)
  const [showSentinelPanel, setShowSentinelPanel] = useState(false)
  const [showTimeline,      setShowTimeline]      = useState(false)
  const [yajeokData,        setYajeokData]        = useState(null)

  const [tlEntries,    setTlEntries]    = useState([])
  const [tlCurrentIdx, setTlCurrentIdx] = useState(0)
  const [tlPlaying,    setTlPlaying]    = useState(false)
  const [tlSpeed,      setTlSpeed]      = useState(1500)

  const auth   = getStoredAuth()
  const userNm = auth?.userNm ?? auth?.userId ?? 'ADMIN'

  const getStyles     = (src = mapSource) => src === 'osm' ? LAYER_STYLES_OSM : LAYER_STYLES_SAT
  const getLayerStyle = (layerId, src = mapSource) =>
    layerId === 'self_composting' ? selfCompostingStyleFn(src) : getStyles(src)[layerId]
  const getLayerStack = (layerId) => [layerId, ...(COMPANION_LAYERS[layerId] || [])]
  const getLayerZIndex = (layerId) => layerId === 'Soiltype' || layerId === 'yajeok_ndsm_outlines_tmp' ? 4 : 5

  const handleLogout = async () => { await logout(); navigate('/', { replace: true }) }

  useEffect(() => {
    if (!showTimeline) return
    fetch('/api/sentinel/metadata', { credentials: 'include' })
      .then(r => r.json())
      .then(data => {
        if (data.entries?.length > 0) { setTlEntries(data.entries); setTlCurrentIdx(0) }
      })
      .catch(() => {})
  }, [showTimeline])

  const handleTimelineClose = () => {
    setShowTimeline(false); setTlPlaying(false); setTlEntries([]); setTlCurrentIdx(0)
    setTimeout(() => mapObj.current?.updateSize(), 320)
  }

  const handleYajeokClose = () => {
    setYajeokData(null)
    setTimeout(() => mapObj.current?.updateSize(), 320)
  }

  const registerClickHandler = () => {
    if (!mapObj.current) return
    if (clickHandlerRef.current) mapObj.current.un('click', clickHandlerRef.current)
    const handler = (e) => {
      let found = false
      mapObj.current.forEachFeatureAtPixel(e.pixel, (feature, layer) => {
        if (found) return
        const layerId = Object.keys(vectorLayers.current).find(id => vectorLayers.current[id] === layer)
        if (!layerId) return
        if (layerId === '야적퇴비') {
          const p = feature.getProperties()
          setYajeokData({
            id: p['id'],
            주소: p['주소'],
            비고: p['비고'],
            사진: p['사진'],
            분석가능: p['분석가능'],
            분석상태: p['분석상태'],
            최고높이_m: p['최고높이_m'],
            면적_m2: p['면적_m2'],
            부피_m3: p['부피_m3'],
            분석범위: p['분석범위'],
          })
          setPopup(null)
          found = true
          return
        }
        const popupData = buildPopup(feature, layerId, e.pixel)
        if (popupData) { setPopup(popupData); setYajeokData(null); found = true }
      })
      if (!found) { setPopup(null) }
    }
    clickHandlerRef.current = handler
    mapObj.current.on('click', handler)
  }

  const addLayer = async (layerId, src = mapSource) => {
    if (!mapObj.current || vectorLayers.current[layerId]) return
    try {
      const res    = await fetch(`/geojson/${encodeURIComponent(layerId)}.geojson`)
      const data   = await res.json()
      const source = new VectorSource({ features: new GeoJSON().readFeatures(data, { featureProjection: 'EPSG:3857' }) })
      const layer  = new VectorLayer({ source, style: getLayerStyle(layerId, src), zIndex: getLayerZIndex(layerId) })
      mapObj.current.addLayer(layer)
      vectorLayers.current[layerId] = layer
    } catch (err) { console.error(`GeoJSON 로드 실패 (${layerId}):`, err) }
  }

  const removeLayer = (layerId) => {
    if (!mapObj.current || !vectorLayers.current[layerId]) return
    mapObj.current.removeLayer(vectorLayers.current[layerId])
    delete vectorLayers.current[layerId]
  }

  const clearGroup = (group) => GROUP_LAYERS[group]?.forEach(id => removeLayer(id))

  const loadInitial = async (src) => {
    if (!mapObj.current) return
    Object.values(vectorLayers.current).forEach(l => mapObj.current.removeLayer(l))
    vectorLayers.current = {}
    for (const id of ['MBSN', 'ST']) {
      try {
        const res    = await fetch(`/geojson/${id}.geojson`)
        const data   = await res.json()
        const source = new VectorSource({ features: new GeoJSON().readFeatures(data, { featureProjection: 'EPSG:3857' }) })
        const layer  = new VectorLayer({ source, style: getLayerStyle(id, src), zIndex: getLayerZIndex(id) })
        mapObj.current.addLayer(layer)
        vectorLayers.current[id] = layer
        if (id === 'MBSN') {
          const extent = source.getExtent()
          if (extent && extent[0] !== Infinity)
            mapObj.current.getView().fit(extent, { padding: [80,80,80,80], duration: 800, maxZoom: 12 })
        }
      } catch (err) { console.error(`초기 로드 실패 (${id}):`, err) }
    }
  }

  const handleToggleLayer = (layerIds, isOn) => {
    if (!isOn) {
      layerIds.flatMap(getLayerStack).forEach(id => removeLayer(id))
      setVisibleLayers(prev => prev.filter(id => !layerIds.includes(id)))
      if (layerIds.includes(activeLayer)) setActiveLayer(null)
    }
  }

  const handleLayerChange = async (layerId) => {
    if (!layerId) return
    if (activeGroup) clearGroup(activeGroup)
    Object.values(vectorLayers.current).forEach(l => mapObj.current?.removeLayer(l))
    vectorLayers.current = {}
    setActiveGroup(null); setActiveSubMenus([]); setActiveLayer(layerId); setPopup(null)
    setShowAddrSearch(false); setShowSentinelPanel(false)
    const toLoad = layerId === 'MBSN' ? ['MBSN', 'ST'] : getLayerStack(layerId)
    for (const id of toLoad) {
      try {
        const res    = await fetch(`/geojson/${id}.geojson`)
        const data   = await res.json()
        const source = new VectorSource({ features: new GeoJSON().readFeatures(data, { featureProjection: 'EPSG:3857' }) })
        const layer  = new VectorLayer({ source, style: getLayerStyle(id), zIndex: getLayerZIndex(id) })
        mapObj.current.addLayer(layer)
        vectorLayers.current[id] = layer
        if (id === 'MBSN') {
          const extent = source.getExtent()
          if (extent && extent[0] !== Infinity)
            mapObj.current.getView().fit(extent, { padding: [80,80,80,80], duration: 800, maxZoom: 12 })
        }
      } catch (err) { console.error(`레이어 로드 실패 (${id}):`, err) }
    }
    setVisibleLayers(toLoad)
  }

  useEffect(() => {
    sharedView.current = new View({ center: [14241000, 4537000], zoom: 9, minZoom: 3, maxZoom: 19 })
    const satSrc = MAP_SOURCES.find(s => s.id === 'satellite').src
    tileLayer.current = new TileLayer({ source: satSrc })
    mapObj.current = new Map({ target: mapRef.current, layers: [tileLayer.current], view: sharedView.current })
    mapObj.current.on('pointermove', (e) => {
      const [lo, la] = toLonLat(e.coordinate)
      setCoords({ lon: lo.toFixed(4), lat: la.toFixed(4) })
      mapObj.current.getViewport().style.cursor = mapObj.current.hasFeatureAtPixel(e.pixel) ? 'pointer' : ''
    })
    registerClickHandler()
    loadInitial('satellite')
    return () => mapObj.current?.setTarget(null)
  }, [])

  useEffect(() => {
    const found = MAP_SOURCES.find(s => s.id === mapSource)
    if (found && tileLayer.current) {
      tileLayer.current.setSource(found.src)
      Object.entries(vectorLayers.current).forEach(([layerId, layer]) => {
        layer.setStyle(getLayerStyle(layerId, mapSource))
      })
    }
  }, [mapSource])

  useEffect(() => {
    const timer = setTimeout(() => mapObj.current?.updateSize(), 320)
    return () => clearTimeout(timer)
  }, [collapsed, showTimeline, yajeokData])

  const handleSubMenuToggle = async (menuId) => {
    if (menuId === 'sentinel_download') {
      setShowSentinelPanel(prev => !prev); setShowAddrSearch(false); return
    }
    if (menuId === 'sentinel_timeline') {
      const next = !showTimeline; setShowTimeline(next)
      if (!next) handleTimelineClose(); return
    }
    const layerId = SUBMENU_LAYER_MAP[menuId]
    const group   = MENU_GROUP[menuId]
    if (!layerId || !group) return
    if (activeGroup && activeGroup !== group) {
      clearGroup(activeGroup); setActiveSubMenus([]); setVisibleLayers([]); setPopup(null)
      setShowAddrSearch(false)
    }
    setActiveGroup(group)
    if (group === 'farmmap') setShowAddrSearch(true)
    else setShowAddrSearch(false)
    const isOn = !!vectorLayers.current[layerId]
    if (isOn) {
      getLayerStack(layerId).forEach(id => removeLayer(id))
      const newSubs = activeSubMenus.filter(id => id !== menuId)
      setActiveSubMenus(newSubs)
      setVisibleLayers(newSubs.map(id => SUBMENU_LAYER_MAP[id]).filter(Boolean))
      if (group === 'farmmap' && newSubs.filter(id => MENU_GROUP[id] === 'farmmap').length === 0)
        setShowAddrSearch(false)
    } else {
      for (const id of getLayerStack(layerId)) await addLayer(id, mapSource)
      const newSubs = [...activeSubMenus.filter(id => MENU_GROUP[id] === group), menuId]
      setActiveSubMenus(newSubs)
      setVisibleLayers(newSubs.map(id => SUBMENU_LAYER_MAP[id]).filter(Boolean))
    }
  }

  const toggleMenu = (id) => {
    if (id === 'admin') { navigate('/admin'); return }
    const item = MENU_ITEMS.find(m => m.id === id)
    if (item && item.children.length > 0) {
      if (activeGroup && activeGroup !== id) {
        clearGroup(activeGroup); setActiveSubMenus([]); setVisibleLayers([]); setActiveGroup(null)
        setShowAddrSearch(false)
      }
      setOpenMenu(prev => prev === id ? null : id); return
    }
    if (MENU_GROUP[id]) { handleSubMenuToggle(id); return }
    setOpenMenu(null)
  }

  const isSubActive = (menuId) => {
    if (menuId === 'sentinel_timeline') return showTimeline
    return activeSubMenus.includes(menuId)
  }

  const isSplit = showTimeline || !!yajeokData

  return (
    <div className="main-root">
      <header className="topbar">
        <div className="topbar-left">
          <button className="topbar-collapse-btn" onClick={() => setCollapsed(p => !p)}>
            <span className={`topbar-collapse-btn__icon ${collapsed ? 'topbar-collapse-btn__icon--open' : ''}`}>
              {collapsed ? '▶▶' : '◀◀'}
            </span>
          </button>
          <div className="topbar-logo">
            <span className="topbar-logo__mark">◈</span>
            <span className="topbar-logo__text">기후변화 대응을 위한 ICT기반 관리 플랫폼</span>
          </div>
        </div>
        <div className="topbar-center">
          <div className="map-switcher">
            {MAP_SOURCES.map(s => (
              <button key={s.id}
                className={`map-switcher__btn ${mapSource === s.id ? 'map-switcher__btn--active' : ''}`}
                onClick={() => setMapSource(s.id)}
              >{s.label}</button>
            ))}
          </div>
        </div>
        <div className="topbar-right">
          <WeatherWidget />
          <span className="topbar-right__sep" />
          <Clock />
          <div className="topbar-status"><span className="topbar-status__dot" />LIVE</div>
          <div className="topbar-user">
            <span className="topbar-user__icon">◎</span>
            <span className="topbar-user__name">{userNm}</span>
            <button className="topbar-logout-btn" onClick={handleLogout} title="로그아웃">⏻</button>
          </div>
        </div>
      </header>

      <div className="main-body">
        <aside className={`sidebar ${collapsed ? 'sidebar--collapsed' : ''}`}>
          <div className="sidebar-divider"><span>NAVIGATION</span></div>
          <nav className="sidebar-nav">
            {MENU_ITEMS.map(item => (
              <div key={item.id} className="sidebar-item-wrap">
                <button
                  className={`sidebar-item ${openMenu === item.id ? 'sidebar-item--active' : ''} ${item.isAdmin ? 'sidebar-item--admin' : ''}`}
                  onClick={() => toggleMenu(item.id)}
                  title={collapsed ? item.label : ''}
                >
                  <span className="sidebar-item__icon">{item.icon}</span>
                  {!collapsed && (
                    <>
                      <span className="sidebar-item__label">{item.label}</span>
                      {item.children.length > 0 && (
                        <span className={`sidebar-item__arrow ${openMenu === item.id ? 'sidebar-item__arrow--open' : ''}`}>›</span>
                      )}
                    </>
                  )}
                </button>
                {!collapsed && item.children.length > 0 && openMenu === item.id && (
                  <div className="sidebar-sub">
                    {item.children.map(child => (
                      <button key={child.id}
                        className={`sidebar-sub__item ${isSubActive(child.id) ? 'sidebar-sub__item--active' : ''}`}
                        onClick={() => handleSubMenuToggle(child.id)}
                      >
                        <span className={`sidebar-sub__dot ${isSubActive(child.id) ? 'sidebar-sub__dot--on' : ''}`} />
                        {child.label}
                        {isSubActive(child.id) && <span className="sidebar-sub__check">✓</span>}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </nav>
          {!collapsed && (
            <div className="sidebar-footer">
              <div className="sidebar-footer__item">
                <span className="sidebar-footer__dot sidebar-footer__dot--green" /><span>시스템 정상</span>
              </div>
              <div className="sidebar-footer__item">
                <span className="sidebar-footer__dot sidebar-footer__dot--cyan" /><span>DB 연결</span>
              </div>
            </div>
          )}
        </aside>

        <div className={`map-body ${isSplit ? 'map-body--split' : ''}`}>
          <main className="map-area">
            <div ref={mapRef} className="map-container" />
            <MapLegend layerIds={visibleLayers} mapSource={mapSource} />
            <FeaturePopup popup={popup} onClose={() => setPopup(null)} />
            <AddressSearchBox mapObj={mapObj} visible={showAddrSearch} />
            <SentinelDownloadPanel visible={showSentinelPanel} onClose={() => setShowSentinelPanel(false)} />
            <div className="map-coords">
              <span className="map-coords__label">LON</span>
              <span className="map-coords__val">{coords.lon}</span>
              <span className="map-coords__sep" />
              <span className="map-coords__label">LAT</span>
              <span className="map-coords__val">{coords.lat}</span>
            </div>
            <MapToolbar
              mapObj={mapObj}
              activeLayer={activeLayer}
              visibleLayers={visibleLayers}
              onLayerChange={handleLayerChange}
              onToggleLayer={handleToggleLayer}
            />
            <div className="map-corner map-corner--tl" />
            <div className="map-corner map-corner--tr" />
            <div className="map-corner map-corner--bl" />
            <div className="map-corner map-corner--br" />
          </main>

          <SentinelSplitView
            visible={showTimeline}
            mainMapObj={mapObj}
            sharedView={sharedView}
            onClose={handleTimelineClose}
            entries={tlEntries}
            currentIdx={tlCurrentIdx}
            setCurrentIdx={setTlCurrentIdx}
            playing={tlPlaying}
            setPlaying={setTlPlaying}
            speed={tlSpeed}
            setSpeed={setTlSpeed}
          />

          {yajeokData && (
            <YajeokPanel data={yajeokData} onClose={handleYajeokClose} />
          )}
        </div>
      </div>
    </div>
  )
}
