/**
 * 기상청 API허브 단기예보 서비스
 * - Vite 프록시를 통해 CORS 우회: /kma-api → apihub.kma.go.kr
 */

export const REGIONS = [
  { id: 'seoul',   name: '서울',   nx: 60,  ny: 127 },
  { id: 'busan',   name: '부산',   nx: 98,  ny: 76  },
  { id: 'daegu',   name: '대구',   nx: 89,  ny: 90  },
  { id: 'incheon', name: '인천',   nx: 55,  ny: 124 },
  { id: 'gwangju', name: '광주',   nx: 58,  ny: 74  },
  { id: 'daejeon', name: '대전',   nx: 67,  ny: 100 },
  { id: 'ulsan',   name: '울산',   nx: 102, ny: 84  },
  { id: 'sejong',  name: '세종',   nx: 66,  ny: 103 },
  { id: 'jeju',    name: '제주',   nx: 52,  ny: 38  },
]

export const SKY_CODE = {
  1: { icon: '☀',  label: '맑음',      color: '#FFD700' },
  3: { icon: '⛅', label: '구름많음',  color: '#A0C4D8' },
  4: { icon: '☁',  label: '흐림',      color: '#7db8cc' },
}
export const PTY_CODE = {
  0: { icon: null, label: null },
  1: { icon: '🌧', label: '비',      color: '#4fc3f7' },
  2: { icon: '🌨', label: '비/눈',   color: '#90caf9' },
  3: { icon: '❄',  label: '눈',      color: '#e3f2fd' },
  4: { icon: '🌦', label: '소나기',  color: '#29b6f6' },
}

const MOCK_DATA = {
  seoul:   { tmp: 24, sky: 1, pty: 0, pop: 10, reh: 52, wsd: 2.3, pcp: '0mm', vec: 'SW' },
  busan:   { tmp: 27, sky: 3, pty: 0, pop: 30, reh: 68, wsd: 3.1, pcp: '0mm', vec: 'S'  },
  daegu:   { tmp: 30, sky: 4, pty: 1, pop: 70, reh: 75, wsd: 1.8, pcp: '5mm', vec: 'SE' },
  incheon: { tmp: 22, sky: 1, pty: 0, pop: 5,  reh: 55, wsd: 3.5, pcp: '0mm', vec: 'NW' },
  gwangju: { tmp: 26, sky: 3, pty: 0, pop: 20, reh: 60, wsd: 2.0, pcp: '0mm', vec: 'W'  },
  daejeon: { tmp: 25, sky: 4, pty: 0, pop: 40, reh: 65, wsd: 1.5, pcp: '0mm', vec: 'N'  },
  ulsan:   { tmp: 28, sky: 3, pty: 1, pop: 60, reh: 72, wsd: 2.8, pcp: '3mm', vec: 'E'  },
  sejong:  { tmp: 24, sky: 1, pty: 0, pop: 15, reh: 50, wsd: 2.1, pcp: '0mm', vec: 'NE' },
  jeju:    { tmp: 29, sky: 4, pty: 4, pop: 80, reh: 85, wsd: 5.2, pcp: '12mm',vec: 'SE' },
}

function getBaseTime(date) {
  const h = date.getHours(), m = date.getMinutes()
  const bases = [2, 5, 8, 11, 14, 17, 20, 23]
  let base = 23
  for (let i = bases.length - 1; i >= 0; i--) {
    if (h > bases[i] || (h === bases[i] && m >= 10)) { base = bases[i]; break }
  }
  return String(base).padStart(2, '0') + '00'
}

function getBaseDate(date) {
  const h = date.getHours(), m = date.getMinutes()
  if (h === 0 && m < 10) {
    const yesterday = new Date(date)
    yesterday.setDate(yesterday.getDate() - 1)
    return yesterday.toISOString().slice(0, 10).replace(/-/g, '')
  }
  return date.toISOString().slice(0, 10).replace(/-/g, '')
}

function parseResponse(json) {
  try {
    // API허브는 response.body.items.item 또는 바로 items 구조일 수 있음
    let items = null
    if (json?.response?.body?.items?.item) {
      items = json.response.body.items.item
    } else if (json?.body?.items?.item) {
      items = json.body.items.item
    } else if (Array.isArray(json?.items?.item)) {
      items = json.items.item
    }

    if (!items) {
      console.error('[WeatherService] items 없음, 전체 응답:', JSON.stringify(json).slice(0, 500))
      return null
    }

    const result  = { tmp: null, sky: 1, pty: 0, pop: 0, reh: 0, wsd: 0, pcp: '0mm', vec: '-' }
    const nowHHMM = String(new Date().getHours()).padStart(2, '0') + '00'

    const byCategory = {}
    for (const item of items) {
      if (!byCategory[item.category]) byCategory[item.category] = []
      byCategory[item.category].push(item)
    }

    const pick = (cat) => {
      const list = byCategory[cat]
      if (!list) return null
      const future = list.filter(i => i.fcstTime >= nowHHMM)
      return (future[0] || list[list.length - 1])?.fcstValue
    }

    const tmp = pick('TMP'); if (tmp != null) result.tmp = parseFloat(tmp)
    const sky = pick('SKY'); if (sky != null) result.sky = parseInt(sky)
    const pty = pick('PTY'); if (pty != null) result.pty = parseInt(pty)
    const pop = pick('POP'); if (pop != null) result.pop = parseInt(pop)
    const reh = pick('REH'); if (reh != null) result.reh = parseInt(reh)
    const wsd = pick('WSD'); if (wsd != null) result.wsd = parseFloat(wsd)
    const pcp = pick('PCP'); if (pcp != null) result.pcp = pcp
    const vec = pick('VEC'); if (vec != null) result.vec = vec

    return result
  } catch (e) {
    console.error('[WeatherService] 파싱 오류:', e)
    return null
  }
}

export async function fetchWeather(regionId = 'seoul') {
  const API_KEY = import.meta.env.VITE_KMA_API_KEY

  if (!API_KEY || API_KEY === '여기에_authKey_붙여넣기') {
    await new Promise(r => setTimeout(r, 300))
    return MOCK_DATA[regionId] ?? MOCK_DATA.seoul
  }

  const region    = REGIONS.find(r => r.id === regionId)
  const now       = new Date()
  const base_date = getBaseDate(now)
  const base_time = getBaseTime(now)

  const url = `/kma-api/1360000/VilageFcstInfoService_2.0/getVilageFcst`
    + `?pageNo=1&numOfRows=300&dataType=JSON`
    + `&base_date=${base_date}&base_time=${base_time}`
    + `&nx=${region.nx}&ny=${region.ny}`
    + `&serviceKey=${API_KEY}`

  try {
    const res  = await fetch(url)
    const json = await res.json()

    // ── 응답 구조 디버깅 출력 ──────────────────────────────
    console.log('[WeatherService] 전체 응답:', JSON.stringify(json).slice(0, 1000))

    // 응답 코드 확인 (여러 구조 대응)
    const resultCode = json?.response?.header?.resultCode
                    ?? json?.header?.resultCode
                    ?? json?.resultCode

    const resultMsg  = json?.response?.header?.resultMsg
                    ?? json?.header?.resultMsg
                    ?? json?.resultMsg
                    ?? '알 수 없는 오류'

    if (resultCode && resultCode !== '00') {
      console.error('[WeatherService] API 오류 코드:', resultCode, '메시지:', resultMsg)
      return MOCK_DATA[regionId] ?? MOCK_DATA.seoul
    }

    const data = parseResponse(json)
    if (!data) return MOCK_DATA[regionId] ?? MOCK_DATA.seoul

    console.log(`[WeatherService] ${region.name} 성공:`, data)
    return data

  } catch (e) {
    console.error('[WeatherService] 요청 실패:', e)
    return MOCK_DATA[regionId] ?? MOCK_DATA.seoul
  }
}
