import React, { useState, useRef, useEffect } from 'react'
import { fromLonLat } from 'ol/proj'
import './AddressSearchBox.css'

/**
 * 주소 검색창 (Nominatim API - 무료, 키 불필요)
 * 팜맵(CLSF) 활성화 시 우측 상단에 표시
 */
export default function AddressSearchBox({ mapObj, visible }) {
  const [query,       setQuery]       = useState('')
  const [results,     setResults]     = useState([])
  const [loading,     setLoading]     = useState(false)
  const [showResults, setShowResults] = useState(false)
  const [searched,    setSearched]    = useState(false)
  const inputRef  = useRef(null)
  const timerRef  = useRef(null)

  // 팜맵 켜질 때 포커스
  useEffect(() => {
    if (visible) {
      setTimeout(() => inputRef.current?.focus(), 200)
    } else {
      setQuery(''); setResults([]); setShowResults(false); setSearched(false)
    }
  }, [visible])

  const search = async (q) => {
    if (!q.trim()) { setResults([]); setShowResults(false); return }
    setLoading(true)
    setSearched(true)
    try {
      const url = `https://nominatim.openstreetmap.org/search?q=${encodeURIComponent(q)}&format=json&addressdetails=1&limit=6&countrycodes=kr&accept-language=ko`
      const res  = await fetch(url, { headers: { 'Accept-Language': 'ko' } })
      const data = await res.json()
      setResults(data)
      setShowResults(true)
    } catch (e) {
      console.error('주소 검색 실패:', e)
      setResults([])
    }
    setLoading(false)
  }

  const handleInput = (e) => {
    const val = e.target.value
    setQuery(val)
    clearTimeout(timerRef.current)
    if (!val.trim()) { setResults([]); setShowResults(false); setSearched(false); return }
    // 500ms 디바운스
    timerRef.current = setTimeout(() => search(val), 500)
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter') { clearTimeout(timerRef.current); search(query) }
    if (e.key === 'Escape') { setShowResults(false) }
  }

  const handleSelect = (item) => {
    if (!mapObj?.current) return
    const lon = parseFloat(item.lon)
    const lat = parseFloat(item.lat)
    mapObj.current.getView().animate({
      center:   fromLonLat([lon, lat]),
      zoom:     16,
      duration: 700,
    })
    setQuery(item.display_name.split(',')[0])
    setShowResults(false)
  }

  const handleClear = () => {
    setQuery(''); setResults([]); setShowResults(false); setSearched(false)
    inputRef.current?.focus()
  }

  if (!visible) return null

  return (
    <div className="addr-search">
      {/* 검색 입력창 */}
      <div className="addr-search__bar">
        <span className="addr-search__icon">🔍</span>
        <input
          ref={inputRef}
          className="addr-search__input"
          type="text"
          placeholder="주소 또는 지명 검색..."
          value={query}
          onChange={handleInput}
          onKeyDown={handleKeyDown}
          onFocus={() => results.length > 0 && setShowResults(true)}
        />
        {loading && <span className="addr-search__spin">⟳</span>}
        {query && !loading && (
          <button className="addr-search__clear" onClick={handleClear}>✕</button>
        )}
      </div>

      {/* 검색 결과 드롭다운 */}
      {showResults && (
        <div className="addr-search__dropdown">
          {results.length === 0 && searched && !loading ? (
            <div className="addr-search__empty">검색 결과가 없습니다</div>
          ) : (
            results.map((item, i) => {
              const parts  = item.display_name.split(', ')
              const main   = parts[0]
              const sub    = parts.slice(1, 4).join(', ')
              return (
                <button
                  key={i}
                  className="addr-search__item"
                  onClick={() => handleSelect(item)}
                >
                  <span className="addr-search__item-icon">📍</span>
                  <span className="addr-search__item-body">
                    <span className="addr-search__item-main">{main}</span>
                    {sub && <span className="addr-search__item-sub">{sub}</span>}
                  </span>
                </button>
              )
            })
          )}
          <div className="addr-search__footer">
            OpenStreetMap Nominatim
          </div>
        </div>
      )}
    </div>
  )
}
