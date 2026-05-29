import React from 'react'
import './YajeokPanel.css'

export default function YajeokPanel({ data, onClose }) {
  if (!data) return null
  
  const hasAnalysis =
    data.분석가능 === true ||
    data.분석완료 === true ||
    (data.최고높이_m !== undefined && data.면적_m2 !== undefined && data.부피_m3 !== undefined)
  
  return (
    <div className="yajeok-panel">
      {/* 헤더 */}
      <div className="yajeok-panel__header">
        <div className="yajeok-panel__title">
          <span className="yajeok-panel__icon">🟠</span>
          <span>야적퇴비 현황</span>
        </div>
        <button className="yajeok-panel__close" onClick={onClose}>✕</button>
      </div>

      {/* 사진 (체적 분석 히트맵 또는 현장 사진) */}
      <div className="yajeok-panel__img-wrap">
        {data.사진 ? (
          <img
            src={data.사진}
            alt="야적퇴비 현장"
            className="yajeok-panel__img"
            onError={e => { e.target.src = ''; e.target.style.display = 'none' }}
          />
        ) : (
          <div className="yajeok-panel__no-img">📷 사진 없음</div>
        )}
      </div>

      {/* 정보 */}
      <div className="yajeok-panel__info">
        <div className="yajeok-panel__row">
          <span className="yajeok-panel__key">주소</span>
          <span className="yajeok-panel__val">{data.주소 || '-'}</span>
        </div>
        
        {data.비고 && (
          <div className="yajeok-panel__row">
            <span className="yajeok-panel__key">비고</span>
            <span className="yajeok-panel__val">{data.비고}</span>
          </div>
        )}

        {/* 분석 결과 */}
        {hasAnalysis ? (
          <>
            <div className="yajeok-panel__divider">체적 분석 결과</div>
            
            <div className="yajeok-panel__row">
              <span className="yajeok-panel__key">최고높이</span>
              <span className="yajeok-panel__val yajeok-panel__val--highlight">
                {data.최고높이_m?.toFixed(2)} m
              </span>
            </div>
            
            <div className="yajeok-panel__row">
              <span className="yajeok-panel__key">평균높이</span>
              <span className="yajeok-panel__val">{data.평균높이_m?.toFixed(2)} m</span>
            </div>
            
            <div className="yajeok-panel__row">
              <span className="yajeok-panel__key">퇴비면적</span>
              <span className="yajeok-panel__val yajeok-panel__val--highlight">
                {data.면적_m2?.toLocaleString('ko-KR', {maximumFractionDigits: 0})} m²
              </span>
            </div>
            
            <div className="yajeok-panel__row">
              <span className="yajeok-panel__key">퇴비부피</span>
              <span className="yajeok-panel__val yajeok-panel__val--highlight">
                {data.부피_m3?.toLocaleString('ko-KR', {maximumFractionDigits: 0})} m³
              </span>
            </div>
          </>
        ) : (
          <div className="yajeok-panel__row">
            <span className="yajeok-panel__key">분석</span>
            <span className="yajeok-panel__val yajeok-panel__val--red">체적분석중</span>
          </div>
        )}
      </div>
    </div>
  )
}
