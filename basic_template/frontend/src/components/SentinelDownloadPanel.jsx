import React, { useState, useRef, useEffect } from 'react'
import './SentinelDownloadPanel.css'

const SEASONS = [
  { id: 'spring', label: '봄',   months: [3,4,5],   color: '#66bb6a' },
  { id: 'summer', label: '여름', months: [6,7,8],   color: '#ff7043' },
  { id: 'autumn', label: '가을', months: [9,10,11], color: '#ffa726' },
  { id: 'winter', label: '겨울', months: [12,1,2],  color: '#42a5f5' },
  { id: 'all',    label: '전체', months: null,      color: '#78909c' },
]

const TODAY         = new Date()
const FMT           = (d) => d.toISOString().split('T')[0]
const DEFAULT_START = FMT(new Date(2018, 0, 1))
const DEFAULT_END   = FMT(TODAY)

function DatePicker({ value, onChange, disabled, min, max }) {
  const [open, setOpen]           = useState(false)
  const [viewYear, setViewYear]   = useState(() => new Date(value).getFullYear())
  const [viewMonth, setViewMonth] = useState(() => new Date(value).getMonth())
  const ref = useRef(null)

  useEffect(() => {
    if (!open) return
    const handler = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [open])

  const selected    = new Date(value)
  const minDate     = min ? new Date(min) : new Date('2015-01-01')
  const maxDate     = max ? new Date(max) : new Date()
  const firstDay    = new Date(viewYear, viewMonth, 1).getDay()
  const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate()
  const cells = []
  for (let i = 0; i < firstDay; i++) cells.push(null)
  for (let d = 1; d <= daysInMonth; d++) cells.push(d)

  const MONTHS_KO = ['1월','2월','3월','4월','5월','6월','7월','8월','9월','10월','11월','12월']
  const DAYS_KO   = ['일','월','화','수','목','금','토']

  const prevMonth = () => { if (viewMonth===0){setViewMonth(11);setViewYear(y=>y-1)}else setViewMonth(m=>m-1) }
  const nextMonth = () => { if (viewMonth===11){setViewMonth(0);setViewYear(y=>y+1)}else setViewMonth(m=>m+1) }
  const selectDay = (day) => {
    if (!day) return
    const d = new Date(viewYear, viewMonth, day)
    if (d < minDate || d > maxDate) return
    onChange(FMT(d)); setOpen(false)
  }
  const isSelected = (day) => { if(!day)return false; return new Date(viewYear,viewMonth,day).toDateString()===selected.toDateString() }
  const isDisabled = (day) => { if(!day)return true; const d=new Date(viewYear,viewMonth,day); return d<minDate||d>maxDate }
  const isToday    = (day) => { if(!day)return false; return new Date(viewYear,viewMonth,day).toDateString()===TODAY.toDateString() }

  return (
    <div className="dp-wrap" ref={ref}>
      <div className={`dp-input ${disabled?'dp-input--disabled':''}`}>
        <input type="text" value={value} readOnly disabled={disabled}
          onClick={()=>!disabled&&setOpen(o=>!o)} className="dp-input__text" />
        <button className="dp-input__icon" onClick={()=>!disabled&&setOpen(o=>!o)}
          disabled={disabled} type="button">📅</button>
      </div>
      {open && (
        <div className="dp-calendar">
          <div className="dp-cal__header">
            <button className="dp-cal__nav" onClick={prevMonth} type="button">‹</button>
            <div className="dp-cal__title">
              <select className="dp-cal__year-select" value={viewYear} onChange={e=>setViewYear(+e.target.value)}>
                {Array.from({length:maxDate.getFullYear()-2014},(_,i)=>2015+i).map(y=>(
                  <option key={y} value={y}>{y}년</option>
                ))}
              </select>
              <select className="dp-cal__month-select" value={viewMonth} onChange={e=>setViewMonth(+e.target.value)}>
                {MONTHS_KO.map((m,i)=>(<option key={i} value={i}>{m}</option>))}
              </select>
            </div>
            <button className="dp-cal__nav" onClick={nextMonth} type="button">›</button>
          </div>
          <div className="dp-cal__days-header">
            {DAYS_KO.map((d,i)=>(
              <span key={d} className={`dp-cal__day-label ${i===0?'dp-cal__day-label--sun':i===6?'dp-cal__day-label--sat':''}`}>{d}</span>
            ))}
          </div>
          <div className="dp-cal__grid">
            {cells.map((day,i)=>(
              <button key={i} type="button"
                className={['dp-cal__cell',
                  !day?'dp-cal__cell--empty':'',
                  isSelected(day)?'dp-cal__cell--selected':'',
                  isToday(day)?'dp-cal__cell--today':'',
                  isDisabled(day)?'dp-cal__cell--disabled':'',
                  day&&(i%7===0)?'dp-cal__cell--sun':'',
                  day&&(i%7===6)?'dp-cal__cell--sat':'',
                ].join(' ')}
                onClick={()=>selectDay(day)} disabled={isDisabled(day)}>
                {day||''}
              </button>
            ))}
          </div>
          <div className="dp-cal__footer">
            <button type="button" className="dp-cal__today-btn"
              onClick={()=>{onChange(FMT(TODAY));setOpen(false)}}>오늘</button>
          </div>
        </div>
      )}
    </div>
  )
}

export default function SentinelDownloadPanel({ visible, onClose }) {
  const [startDate, setStartDate] = useState(DEFAULT_START)
  const [endDate,   setEndDate]   = useState(DEFAULT_END)
  const [season,    setSeason]    = useState('spring')
  const [cloudMax,  setCloudMax]  = useState(100)  // ← 기본값 100%
  const [status,    setStatus]    = useState('idle')
  const [progress,  setProgress]  = useState(0)
  const [logs,      setLogs]      = useState([])

  const [totalCount,    setTotalCount]    = useState(null)
  const [existingCount, setExistingCount] = useState(0)
  const [newCount,      setNewCount]      = useState(0)
  const [searchDone,    setSearchDone]    = useState(false)

  const [preprocessDone,  setPreprocessDone]  = useState(false)
  const [preprocessCount, setPreprocessCount] = useState(0)

  const pollRef   = useRef(null)
  const logEndRef = useRef(null)

  useEffect(() => { logEndRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [logs])
  useEffect(() => { if (!visible) stopPolling() }, [visible])

  const addLog = (msg, type = 'info') => {
    const time = new Date().toLocaleTimeString('ko-KR', { hour:'2-digit', minute:'2-digit', second:'2-digit' })
    setLogs(prev => [...prev.slice(-299), { time, msg, type }])
  }

  const stopPolling = () => {
    if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null }
  }

  const getYearFromDate = (d) => parseInt(d.split('-')[0])

  // ── 검색 ────────────────────────────────────────────────
  const handleSearch = async () => {
    if (new Date(startDate) > new Date(endDate)) { addLog('시작 날짜가 종료 날짜보다 클 수 없습니다.','error'); return }
    setStatus('searching'); setSearchDone(false); setTotalCount(null); setLogs([])
    addLog(`검색: ${startDate} ~ ${endDate}, ${SEASONS.find(s=>s.id===season)?.label}, 구름 ≤ ${cloudMax}%`)
    addLog('CDSE 서버 연결 중...')
    try {
      const res = await fetch('/api/sentinel/search', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
        body: JSON.stringify({ startYear: getYearFromDate(startDate), endYear: getYearFromDate(endDate),
          startDate, endDate, months: SEASONS.find(s=>s.id===season)?.months, cloudMax }),
      })
      if (!res.ok) { let d=''; try{const e=await res.json();d=e.detail||e.error||''}catch(_){} throw new Error(`서버 오류 (${res.status})${d?': '+d.slice(0,100):''}`) }
      const data = await res.json()
      const nc = data.newCount ?? Math.max(0, data.total-(data.existing||0))
      setTotalCount(data.total); setExistingCount(data.existing||0); setNewCount(nc); setSearchDone(true)
      if (data.total===0) addLog('검색 결과 없음. 조건 변경 후 재검색하세요.','warn')
      else {
        addLog(`✅ 검색 완료: 총 ${data.total}개 / 보유 ${data.existing||0}개 / 신규 ${nc}개`, 'success')
        if (nc===0) addLog('신규 영상 없음 — 모두 보유 중','warn')
      }
      setStatus('idle')
    } catch (err) {
      addLog(`❌ 검색 실패: ${err.message}`, 'error')
      setSearchDone(true); setTotalCount(0); setNewCount(0); setStatus('idle')
    }
  }

  // ── 다운로드 ─────────────────────────────────────────────
  const handleDownload = async () => {
    setStatus('downloading'); setProgress(0)
    addLog('🚀 다운로드 시작...')
    try {
      const res = await fetch('/api/sentinel/download', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'include',
        body: JSON.stringify({ startYear: getYearFromDate(startDate), endYear: getYearFromDate(endDate),
          startDate, endDate, months: SEASONS.find(s=>s.id===season)?.months, cloudMax }),
      })
      if (!res.ok) throw new Error(`서버 오류 (${res.status})`)
      addLog('백그라운드 다운로드 시작됨')
      startPolling('downloading')
    } catch (err) { addLog(`❌ 실패: ${err.message}`, 'error'); setStatus('idle') }
  }

  // ── 전처리 ───────────────────────────────────────────────
  const handlePreprocess = async () => {
    setStatus('preprocessing'); setProgress(0)
    addLog('⚙ 전처리 시작...')
    addLog('sentinel_data/raw 폴더의 SAFE 파일들을 처리합니다.')
    addLog('① 밴드 추출  ② B05 리샘플링(20m→10m)  ③ 경안천 클리핑  ④ GeoTIFF 저장')
    try {
      const res = await fetch('/api/sentinel/preprocess', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({}),
      })
      if (!res.ok) {
        let errMsg = `서버 오류 (${res.status})`
        try { const e = await res.json(); errMsg = e.error || errMsg } catch (_) {}
        throw new Error(errMsg)
      }
      const data = await res.json()
      addLog(`총 ${data.total}개 SAFE 파일 처리 시작...`, 'info')
      startPolling('preprocessing')
    } catch (err) {
      addLog(`❌ 전처리 실패: ${err.message}`, 'error')
      setStatus('idle')
    }
  }

  // ── 폴링 ─────────────────────────────────────────────────
  const startPolling = (taskType) => {
    stopPolling()
    pollRef.current = setInterval(async () => {
      try {
        const res  = await fetch('/api/sentinel/status', { credentials: 'include' })
        const data = await res.json()
        setProgress(data.progress || 0)
        if (data.log) addLog(data.log, data.logType || 'info')

        if (data.status === 'done') {
          stopPolling(); setStatus('idle'); setProgress(100)
          if (taskType === 'downloading') {
            addLog(`🎉 다운로드 완료! 성공 ${data.success}개, 실패 ${data.fail}개`, 'success')
            addLog(`📁 ${data.savePath}`, 'info')
          } else if (taskType === 'preprocessing') {
            setPreprocessDone(true)
            setPreprocessCount(data.success || 0)
            addLog(`🎉 전처리 완료! 성공 ${data.success}개, 실패 ${data.fail}개`, 'success')
            addLog(`📁 sentinel_data/processed/`, 'info')
          }
        } else if (data.status === 'stopped') {
          stopPolling(); setStatus('idle')
          addLog('⏹ 작업이 중지되었습니다.', 'warn')
        } else if (data.status === 'error') {
          stopPolling(); setStatus('idle')
          addLog(`❌ 오류: ${data.message}`, 'error')
        }
      } catch (_) {}
    }, 2000)
  }

  const handleStop = async () => {
    try { await fetch('/api/sentinel/stop', { method:'POST', credentials:'include' }) } catch (_) {}
    stopPolling(); setStatus('idle')
    addLog('중지 요청 전송됨', 'warn')
  }

  const isRunning   = status === 'searching' || status === 'downloading' || status === 'preprocessing'
  const canDownload = !isRunning && searchDone && newCount > 0

  if (!visible) return null

  return (
    <div className="sdp-overlay">
      <div className="sdp">
        <div className="sdp__header">
          <div className="sdp__header-left">
            <span className="sdp__icon">🛰</span>
            <span className="sdp__title">Sentinel-2 영상 다운로드</span>
          </div>
          <button className="sdp__close" onClick={onClose}>✕</button>
        </div>

        <div className="sdp__body">
          <div className="sdp__info-box">
            <span className="sdp__info-icon">📍</span>
            <span>유역: 경안천 (MBSN.shp) · 저장: sentinel_data/raw</span>
          </div>

          {/* ── 다운로드 섹션 ── */}
          <div className="sdp__section-header">⬇ 다운로드</div>

          <div className="sdp__section">
            <div className="sdp__section-title">📅 기간 설정</div>
            <div className="sdp__row">
              <div className="sdp__field">
                <label>시작 날짜</label>
                <DatePicker value={startDate} onChange={setStartDate} disabled={isRunning} max={endDate} />
              </div>
              <span className="sdp__dash">~</span>
              <div className="sdp__field">
                <label>종료 날짜</label>
                <DatePicker value={endDate} onChange={setEndDate} disabled={isRunning} min={startDate} />
              </div>
            </div>
          </div>

          <div className="sdp__section">
            <div className="sdp__section-title">🌿 계절 선택</div>
            <div className="sdp__seasons">
              {SEASONS.map(s => (
                <button key={s.id}
                  className={`sdp__season-btn ${season===s.id?'sdp__season-btn--active':''}`}
                  style={season===s.id?{borderColor:s.color,color:s.color,background:s.color+'22'}:{}}
                  onClick={()=>!isRunning&&setSeason(s.id)} disabled={isRunning}>
                  {s.label}
                  {s.months&&<span className="sdp__season-months">({s.months[0]}~{s.months[s.months.length-1]}월)</span>}
                </button>
              ))}
            </div>
          </div>

          <div className="sdp__section">
            <div className="sdp__section-title">☁ 최대 구름량 <span className="sdp__cloud-val">{cloudMax}%</span></div>
            <input type="range" min={0} max={100} value={cloudMax}
              onChange={e=>setCloudMax(+e.target.value)} disabled={isRunning} className="sdp__slider" />
            <div className="sdp__slider-labels"><span>0%</span><span>50%</span><span>100%</span></div>
          </div>

          {searchDone && totalCount !== null && (
            <div className="sdp__result-box">
              <div className="sdp__result-row"><span>🔍 검색된 영상</span><strong>{totalCount}개</strong></div>
              <div className="sdp__result-row"><span>✅ 이미 보유</span><strong>{existingCount}개</strong></div>
              <div className="sdp__result-row">
                <span>⬇ 신규 다운로드</span>
                <strong className={newCount>0?'sdp__result-new':''}>{newCount}개</strong>
              </div>
            </div>
          )}

          {status === 'downloading' && (
            <div className="sdp__progress-wrap">
              <div className="sdp__progress-bar">
                <div className="sdp__progress-fill" style={{width:`${progress}%`}} />
              </div>
              <span className="sdp__progress-text">{progress}%</span>
            </div>
          )}

          <div className="sdp__btns">
            <button className="sdp__btn sdp__btn--search" onClick={handleSearch} disabled={isRunning}>
              {status==='searching'?'🔄 검색 중...':'🔍 검색'}
            </button>
            <button className="sdp__btn sdp__btn--download" onClick={handleDownload} disabled={!canDownload}>
              {status==='downloading'?'⬇ 다운로드 중...':'⬇ 다운로드'}
            </button>
            {isRunning && status !== 'preprocessing' && (
              <button className="sdp__btn sdp__btn--stop" onClick={handleStop}>⏹ 중지</button>
            )}
          </div>

          {!isRunning && !canDownload && (
            <div className="sdp__hint">
              {!searchDone && '🔍 먼저 검색 버튼을 눌러주세요'}
              {searchDone && newCount === 0 && '✅ 신규 다운로드할 영상이 없습니다'}
            </div>
          )}

          <div className="sdp__divider" />

          {/* ── 전처리 섹션 ── */}
          <div className="sdp__section-header">⚙ 전처리</div>

          <div className="sdp__preprocess-info">
            <div className="sdp__preprocess-step">① 밴드 추출 (B02·B03·B04·B05·B08)</div>
            <div className="sdp__preprocess-step">② B05 리샘플링 (20m → 10m)</div>
            <div className="sdp__preprocess-step">③ 경안천 유역 클리핑 (MBSN.shp)</div>
            <div className="sdp__preprocess-step">④ GeoTIFF 저장 → sentinel_data/processed/</div>
          </div>

          {preprocessDone && (
            <div className="sdp__result-box">
              <div className="sdp__result-row">
                <span>✅ 전처리 완료</span>
                <strong className="sdp__result-new">{preprocessCount}개</strong>
              </div>
              <div className="sdp__result-row">
                <span>📁 저장 위치</span>
                <span style={{fontSize:'11px',color:'#58a6ff'}}>sentinel_data/processed/</span>
              </div>
            </div>
          )}

          {status === 'preprocessing' && (
            <div className="sdp__progress-wrap">
              <div className="sdp__progress-bar">
                <div className="sdp__progress-fill sdp__progress-fill--green" style={{width:`${progress}%`}} />
              </div>
              <span className="sdp__progress-text">{progress}%</span>
            </div>
          )}

          <div className="sdp__btns">
            <button className="sdp__btn sdp__btn--preprocess" onClick={handlePreprocess} disabled={isRunning}>
              {status==='preprocessing'?'⚙ 전처리 중...':'⚙ 전처리 시작'}
            </button>
            {status === 'preprocessing' && (
              <button className="sdp__btn sdp__btn--stop" onClick={handleStop}>⏹ 중지</button>
            )}
          </div>

          <div className="sdp__divider" />

          {logs.length > 0 && (
            <div className="sdp__log">
              <div className="sdp__log-title">📋 로그</div>
              <div className="sdp__log-body">
                {logs.map((l,i)=>(
                  <div key={i} className={`sdp__log-line sdp__log-line--${l.type}`}>
                    <span className="sdp__log-time">{l.time}</span>
                    <span>{l.msg}</span>
                  </div>
                ))}
                <div ref={logEndRef} />
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
