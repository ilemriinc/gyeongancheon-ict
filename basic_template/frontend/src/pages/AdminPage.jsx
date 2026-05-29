import React, { useState, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { getStoredAuth, logout } from '@utils/authService'
import './AdminPage.css'

const TABS = [
  { id: 'sewage',    icon: '🏭', label: '오폐수 처리시설',  accept: '.xlsx,.xls,.csv,.shp,.geojson', isImage: false },
  { id: 'compost',   icon: '🌱', label: '퇴비 분포현황 DB', accept: '.xlsx,.xls,.csv,.shp,.geojson', isImage: false },
  { id: 'pollution', icon: '🔍', label: '오염원 조사자료',  accept: '.xlsx,.xls,.csv,.pdf,.shp,.geojson', isImage: false },
  { id: 'aerial',    icon: '🛩️', label: '항공촬영',         accept: '.jpg,.jpeg,.png,.tif,.tiff,.zip', isImage: true },
]

const IMAGE_EXTS = ['.jpg', '.jpeg', '.png', '.tif', '.tiff']

// ════════════════════════════════════════════════════════════
// EXIF GPS 파서 (순수 JS, 외부 라이브러리 없음)
// ════════════════════════════════════════════════════════════

function readRationals(view, ptr, le) {
  const result = []
  for (let i = 0; i < 3; i++) {
    const num = view.getUint32(ptr + i * 8,     le)
    const den = view.getUint32(ptr + i * 8 + 4, le)
    result.push(den === 0 ? 0 : num / den)
  }
  return result
}

function parseGPSFromTIFF(view, tiffStart) {
  try {
    const byteOrder = view.getUint16(tiffStart)
    const le = byteOrder === 0x4949   // little-endian = 'II', big-endian = 'MM'

    const u16 = (o) => view.getUint16(o, le)
    const u32 = (o) => view.getUint32(o, le)

    // IFD0 시작 위치
    const ifd0 = tiffStart + u32(tiffStart + 4)
    const ifd0Count = u16(ifd0)

    let gpsIFDPtr = null
    for (let i = 0; i < ifd0Count; i++) {
      const e = ifd0 + 2 + i * 12
      if (u16(e) === 0x8825) {          // GPS IFD 포인터 태그
        gpsIFDPtr = tiffStart + u32(e + 8)
        break
      }
    }
    if (!gpsIFDPtr) return null

    const gpsCount = u16(gpsIFDPtr)
    let latRef = 'N', lonRef = 'E', lat = null, lon = null

    for (let i = 0; i < gpsCount; i++) {
      const e = gpsIFDPtr + 2 + i * 12
      const tag = u16(e)

      if (tag === 0x0001) {             // GPSLatitudeRef  (N/S)
        latRef = String.fromCharCode(view.getUint8(e + 8))
      } else if (tag === 0x0002) {      // GPSLatitude
        lat = readRationals(view, tiffStart + u32(e + 8), le)
      } else if (tag === 0x0003) {      // GPSLongitudeRef (E/W)
        lonRef = String.fromCharCode(view.getUint8(e + 8))
      } else if (tag === 0x0004) {      // GPSLongitude
        lon = readRationals(view, tiffStart + u32(e + 8), le)
      }
    }

    if (!lat || !lon) return null

    let latDec = lat[0] + lat[1] / 60 + lat[2] / 3600
    let lonDec = lon[0] + lon[1] / 60 + lon[2] / 3600
    if (latRef === 'S') latDec = -latDec
    if (lonRef === 'W') lonDec = -lonDec

    return {
      lat: latDec.toFixed(6),
      lon: lonDec.toFixed(6),
    }
  } catch {
    return null
  }
}

async function extractGPSFromFile(file) {
  return new Promise((resolve) => {
    const reader = new FileReader()
    reader.onload = (e) => {
      try {
        const buf  = e.target.result
        const view = new DataView(buf)

        // JPEG 시그니처 확인 (FF D8)
        if (view.getUint16(0) !== 0xFFD8) { resolve(null); return }

        let offset = 2
        while (offset + 4 <= view.byteLength) {
          const marker = view.getUint16(offset)
          offset += 2

          if (marker === 0xFFE1) {      // APP1 마커
            const segLen = view.getUint16(offset)
            // "Exif\0\0" 헤더 확인
            const header = String.fromCharCode(
              view.getUint8(offset + 2), view.getUint8(offset + 3),
              view.getUint8(offset + 4), view.getUint8(offset + 5),
            )
            if (header === 'Exif') {
              const tiffStart = offset + 8   // "Exif\0\0" 이후 = TIFF 시작
              resolve(parseGPSFromTIFF(view, tiffStart))
              return
            }
            offset += segLen
          } else if (marker === 0xFFDA) { // SOS — 이후는 이미지 데이터
            break
          } else if ((marker & 0xFF00) === 0xFF00) {
            offset += view.getUint16(offset)
          } else {
            break
          }
        }
        resolve(null)
      } catch {
        resolve(null)
      }
    }
    reader.onerror = () => resolve(null)
    // 처음 64KB만 읽어도 EXIF는 충분
    reader.readAsArrayBuffer(file.slice(0, 65536))
  })
}

// ════════════════════════════════════════════════════════════
// 이미지 팝업 모달
// ════════════════════════════════════════════════════════════
function ImageModal({ item, onClose }) {
  if (!item) return null
  return (
    <div className="aerial-modal-overlay" onClick={onClose}>
      <div className="aerial-modal" onClick={e => e.stopPropagation()}>
        <div className="aerial-modal__header">
          <span className="aerial-modal__title">🛩️ {item.name}</span>
          <button className="aerial-modal__close" onClick={onClose}>✕</button>
        </div>
        <div className="aerial-modal__body">
          <img src={item.previewUrl} alt={item.name} className="aerial-modal__img" />
        </div>
        <div className="aerial-modal__info">
          <div className="aerial-modal__info-row">
            <span className="aerial-modal__info-label">📅 업로드 일시</span>
            <span className="aerial-modal__info-value">{item.date}</span>
          </div>
          <div className="aerial-modal__info-row">
            <span className="aerial-modal__info-label">📁 파일 크기</span>
            <span className="aerial-modal__info-value">{item.size}</span>
          </div>
          {item.lat && item.lon ? (
            <>
              <div className="aerial-modal__info-row">
                <span className="aerial-modal__info-label">📍 위도 (Lat)</span>
                <span className="aerial-modal__info-value aerial-modal__info-value--coord">{item.lat}</span>
              </div>
              <div className="aerial-modal__info-row">
                <span className="aerial-modal__info-label">📍 경도 (Lon)</span>
                <span className="aerial-modal__info-value aerial-modal__info-value--coord">{item.lon}</span>
              </div>
            </>
          ) : (
            <div className="aerial-modal__info-row">
              <span className="aerial-modal__info-label">📍 지점 좌표</span>
              <span className="aerial-modal__info-value" style={{ color: '#484f58' }}>
                EXIF GPS 정보 없음
              </span>
            </div>
          )}
          <div className="aerial-modal__info-row">
            <span className="aerial-modal__info-label">📊 상태</span>
            <span className={`admin-badge admin-badge--${item.status}`}>
              {item.status === 'uploading' && '⏳ 업로드중'}
              {item.status === 'success'   && '✅ 완료'}
              {item.status === 'error'     && '❌ 실패'}
            </span>
          </div>
        </div>
      </div>
    </div>
  )
}

// ════════════════════════════════════════════════════════════
// 항공촬영 격자 게시판
// ════════════════════════════════════════════════════════════
function AerialGrid({ items, onDelete, onCardClick }) {
  if (items.length === 0) {
    return (
      <div className="aerial-empty">
        <div className="aerial-empty__icon">🛩️</div>
        <p>업로드된 항공촬영 사진이 없습니다.</p>
        <p className="aerial-empty__sub">Upload 버튼을 눌러 사진을 추가하세요.</p>
      </div>
    )
  }
  return (
    <div className="aerial-grid">
      {items.map(item => (
        <div
          key={item.id}
          className="aerial-card"
          onClick={() => item.previewUrl && onCardClick(item)}
          style={{ cursor: item.previewUrl ? 'pointer' : 'default' }}
        >
          {/* 썸네일 */}
          <div className="aerial-card__thumb">
            {item.previewUrl ? (
              <img src={item.previewUrl} alt={item.name} className="aerial-card__img" />
            ) : (
              <div className="aerial-card__no-preview">📄</div>
            )}
            <span className={`aerial-card__status admin-badge admin-badge--${item.status}`}>
              {item.status === 'uploading' && '⏳'}
              {item.status === 'success'   && '✅'}
              {item.status === 'error'     && '❌'}
            </span>
            {item.previewUrl && (
              <div className="aerial-card__hover-overlay">
                <span className="aerial-card__zoom-icon">🔍 크게 보기</span>
              </div>
            )}
          </div>

          {/* 정보 */}
          <div className="aerial-card__info">
            <p className="aerial-card__name" title={item.name}>{item.name}</p>
            <p className="aerial-card__date">📅 {item.date}</p>
            {item.lat && item.lon ? (
              <p className="aerial-card__coord">
                📍 {item.lat}, {item.lon}
              </p>
            ) : (
              <p className="aerial-card__coord aerial-card__coord--none">📍 GPS 정보 없음</p>
            )}
            <p className="aerial-card__size">{item.size}</p>
          </div>

          {/* 삭제 버튼 */}
          <button
            className="aerial-card__delete"
            onClick={e => { e.stopPropagation(); onDelete(item.id) }}
            disabled={item.status === 'uploading'}
            title="삭제"
          >🗑</button>
        </div>
      ))}
    </div>
  )
}

// ════════════════════════════════════════════════════════════
// 메인 컴포넌트
// ════════════════════════════════════════════════════════════
export default function AdminPage() {
  const navigate = useNavigate()
  const auth   = getStoredAuth()
  const userNm = auth?.userNm ?? auth?.userId ?? 'ADMIN'

  const [activeTab, setActiveTab] = useState(TABS[0].id)
  const [fileList, setFileList]   = useState({ sewage: [], compost: [], pollution: [], aerial: [] })
  const [preview,  setPreview]    = useState(null)
  const [modalItem, setModalItem] = useState(null)

  const fileInputRef = useRef(null)

  const handleLogout = async () => { await logout(); navigate('/', { replace: true }) }

  const currentTab = TABS.find(t => t.id === activeTab)

  const handleUploadClick = () => {
    fileInputRef.current.accept = currentTab.accept
    fileInputRef.current.click()
  }

  const isImageFile = (name) => IMAGE_EXTS.some(ext => name.toLowerCase().endsWith(ext))

  const formatSize = (bytes) => {
    if (bytes < 1024)    return bytes + ' B'
    if (bytes < 1048576) return (bytes / 1024).toFixed(1) + ' KB'
    return (bytes / 1048576).toFixed(1) + ' MB'
  }

  const handleFileChange = async (e) => {
    const file = e.target.files[0]
    if (!file) return
    e.target.value = ''

    const isImg     = isImageFile(file.name)
    const previewUrl = (currentTab.isImage && isImg) ? URL.createObjectURL(file) : null

    // 항공촬영 탭이면 EXIF GPS 자동 추출 시도
    let lat = '', lon = ''
    if (activeTab === 'aerial' && isImg) {
      const gps = await extractGPSFromFile(file)
      if (gps) { lat = gps.lat; lon = gps.lon }
    }

    const newEntry = {
      id:   Date.now(),
      name: file.name,
      size: formatSize(file.size),
      date: new Date().toLocaleString('ko-KR'),
      status: 'uploading',
      previewUrl,
      lat,
      lon,
    }

    setFileList(prev => ({ ...prev, [activeTab]: [newEntry, ...prev[activeTab]] }))

    setTimeout(() => {
      setFileList(prev => ({
        ...prev,
        [activeTab]: prev[activeTab].map(f =>
          f.id === newEntry.id ? { ...f, status: 'success' } : f
        ),
      }))
    }, 1500)
  }

  const handleDelete = (fileId) => {
    const target = fileList[activeTab].find(f => f.id === fileId)
    if (target?.previewUrl) URL.revokeObjectURL(target.previewUrl)
    setFileList(prev => ({ ...prev, [activeTab]: prev[activeTab].filter(f => f.id !== fileId) }))
    if (preview?.id   === fileId) setPreview(null)
    if (modalItem?.id === fileId) setModalItem(null)
  }

  const list = fileList[activeTab]

  return (
    <div className="admin-root">

      {/* 헤더 */}
      <header className="admin-header">
        <div className="admin-header__left">
          <button className="admin-back-btn" onClick={() => navigate('/main')}>◀ 메인으로</button>
          <span className="admin-header__title">⚙ 관리자 페이지</span>
        </div>
        <div className="admin-header__right">
          <span className="admin-header__user">◎ {userNm}</span>
          <button className="admin-logout-btn" onClick={handleLogout}>⏻ 로그아웃</button>
        </div>
      </header>

      <main className="admin-content">

        {/* 탭 */}
        <div className="admin-tabs">
          {TABS.map(tab => (
            <button
              key={tab.id}
              className={`admin-tab ${activeTab === tab.id ? 'admin-tab--active' : ''}`}
              onClick={() => { setActiveTab(tab.id); setPreview(null) }}
            >
              <span>{tab.icon}</span>
              <span>{tab.label}</span>
              {fileList[tab.id].length > 0 && (
                <span className="admin-tab__badge">{fileList[tab.id].length}</span>
              )}
            </button>
          ))}
        </div>

        {/* ── 항공촬영 탭: 격자형 ── */}
        {activeTab === 'aerial' ? (
          <div className="aerial-board">
            <div className="admin-board__header">
              <div className="admin-board__title">
                🛩️ 항공촬영
                <span className="admin-board__count">총 {list.length}건</span>
              </div>
              <button className="admin-upload-btn" onClick={handleUploadClick}>⬆ Upload</button>
              <input type="file" ref={fileInputRef} style={{ display: 'none' }} onChange={handleFileChange} />
            </div>
            <div className="aerial-board__body">
              <AerialGrid items={list} onDelete={handleDelete} onCardClick={setModalItem} />
            </div>
          </div>
        ) : (
          /* ── 일반 탭: 테이블 ── */
          <div className={`admin-board-wrap ${preview ? 'admin-board-wrap--preview' : ''}`}>
            <div className="admin-board">
              <div className="admin-board__header">
                <div className="admin-board__title">
                  {currentTab.icon} {currentTab.label}
                  <span className="admin-board__count">총 {list.length}건</span>
                </div>
                <button className="admin-upload-btn" onClick={handleUploadClick}>⬆ Upload</button>
                <input type="file" ref={fileInputRef} style={{ display: 'none' }} onChange={handleFileChange} />
              </div>

              <table className="admin-table">
                <thead>
                  <tr>
                    <th style={{ width: '50px' }}>번호</th>
                    <th>파일명</th>
                    <th style={{ width: '90px' }}>크기</th>
                    <th style={{ width: '170px' }}>업로드 일시</th>
                    <th style={{ width: '90px' }}>상태</th>
                    {currentTab.isImage && <th style={{ width: '70px' }}>미리보기</th>}
                    <th style={{ width: '70px' }}>삭제</th>
                  </tr>
                </thead>
                <tbody>
                  {list.length === 0 ? (
                    <tr>
                      <td colSpan={currentTab.isImage ? 7 : 6} className="admin-table__empty">
                        업로드된 파일이 없습니다. Upload 버튼을 눌러 파일을 추가하세요.
                      </td>
                    </tr>
                  ) : (
                    list.map((file, idx) => (
                      <tr key={file.id} className={preview?.id === file.id ? 'admin-table__row--selected' : ''}>
                        <td className="admin-table__center">{list.length - idx}</td>
                        <td className="admin-table__filename">{file.previewUrl ? '🖼 ' : '📄 '}{file.name}</td>
                        <td className="admin-table__center">{file.size}</td>
                        <td className="admin-table__center">{file.date}</td>
                        <td className="admin-table__center">
                          <span className={`admin-badge admin-badge--${file.status}`}>
                            {file.status === 'uploading' && '⏳ 업로드중'}
                            {file.status === 'success'   && '✅ 완료'}
                            {file.status === 'error'     && '❌ 실패'}
                          </span>
                        </td>
                        {currentTab.isImage && (
                          <td className="admin-table__center">
                            {file.previewUrl ? (
                              <button className="admin-preview-btn"
                                onClick={() => setPreview(preview?.id === file.id ? null : { id: file.id, name: file.name, url: file.previewUrl })}>
                                {preview?.id === file.id ? '닫기' : '🔍'}
                              </button>
                            ) : (
                              <span style={{ color: '#484f58', fontSize: '12px' }}>-</span>
                            )}
                          </td>
                        )}
                        <td className="admin-table__center">
                          <button className="admin-delete-btn" onClick={() => handleDelete(file.id)}
                            disabled={file.status === 'uploading'}>🗑</button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {preview && (
              <div className="admin-preview-panel">
                <div className="admin-preview-panel__header">
                  <span className="admin-preview-panel__title">🖼 {preview.name}</span>
                  <button className="admin-preview-panel__close" onClick={() => setPreview(null)}>✕</button>
                </div>
                <div className="admin-preview-panel__body">
                  <img src={preview.url} alt={preview.name} className="admin-preview-panel__img" />
                </div>
              </div>
            )}
          </div>
        )}
      </main>

      {/* 이미지 팝업 */}
      {modalItem && <ImageModal item={modalItem} onClose={() => setModalItem(null)} />}
    </div>
  )
}
