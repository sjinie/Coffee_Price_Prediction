// 화면 계산 함수. 컴포넌트에서 분리해 node --test로 검사한다.

export const HORIZONS = [20, 60, 120]
export const HORIZON_NAMES = { 20: '한 달 뒤', 60: '석 달 뒤', 120: '여섯 달 뒤' }
export const PRESSURE_LABELS = { up: '오를 압력', down: '내릴 압력', none: '방향 없음' }

export const isNumber = value => typeof value === 'number' && Number.isFinite(value)

export function formatNumber(value, digits = 1) {
  if (!isNumber(value)) return '-'
  return value.toLocaleString('ko-KR', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

export const formatPercent = (value, digits = 0) => (isNumber(value) ? `${(value * 100).toFixed(digits)}%` : '-')

// 반올림해서 0이 되면 부호를 붙이지 않는다(−0.014 → '0.0', '−0.0'이 아니다).
export const formatSigned = (value, digits = 1) => {
  if (!isNumber(value)) return '-'
  const text = Math.abs(value).toFixed(digits)
  return Number(text) === 0 ? text : `${value < 0 ? '−' : '+'}${text}`
}

export function formatTime(value) {
  if (!value) return '-'
  return new Date(value).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul', dateStyle: 'short', timeStyle: 'short' })
}

// 'YYYY-MM-DD'를 UTC 자정의 밀리초로 바꾼다. 날짜끼리만 비교하므로 시간대 영향이 없다.
export const toTime = date => Date.parse(`${date}T00:00:00Z`)

// 기후 API와 같은 주: 1월 1일부터 7일씩, 남은 8~9일은 51주다(ISO 주차 아님).
export function weekIndex(date) {
  const time = toTime(date)
  const year = new Date(time).getUTCFullYear()
  return Math.min(51, Math.floor((time - Date.UTC(year, 0, 1)) / (7 * 86400000)))
}

export function linearScale([d0, d1], [r0, r1]) {
  const span = d1 - d0 || 1
  const scale = value => r0 + ((value - d0) / span) * (r1 - r0)
  scale.invert = position => d0 + ((position - r0) / (r1 - r0 || 1)) * span
  return scale
}

export function extent(values, padding = 0.05) {
  const finite = values.filter(isNumber)
  if (!finite.length) return [0, 1]
  const min = Math.min(...finite)
  const max = Math.max(...finite)
  const pad = (max - min) * padding || 1
  return [min - pad, max + pad]
}

// 1·2·5×10^k 간격의 '읽기 쉬운' 눈금. 범위 안에 대략 count개가 들어간다.
export function ticks([min, max], count = 5) {
  const raw = (max - min) / Math.max(count - 1, 1)
  const power = 10 ** Math.floor(Math.log10(raw || 1))
  const gaps = step => Math.abs((max - min) / step - (count - 1))
  const step = [1, 2, 5, 10].map(m => m * power).reduce((best, s) => (gaps(s) < gaps(best) ? s : best))
  const result = []
  for (let value = Math.ceil(min / step) * step; value <= max + 1e-9; value += step) result.push(+value.toFixed(10))
  return result
}

// [x, y] 점을 잇는 SVG 경로. null을 만나면 선을 끊는다(가격이 없는 날).
export function linePath(points) {
  let drawing = false
  return points
    .map(point => {
      if (!point) {
        drawing = false
        return ''
      }
      const command = drawing ? 'L' : 'M'
      drawing = true
      return `${command}${point[0].toFixed(1)},${point[1].toFixed(1)}`
    })
    .filter(Boolean)
    .join(' ')
}

// 위쪽 선을 따라가고 아래쪽 선을 거꾸로 돌아오는 닫힌 영역(예측 범위 띠).
// null(범위가 없는 날)에서 끊어 조각마다 따로 닫는다. 없는 범위를 이어 그리지 않기 위해서다.
export function bandPath(upper, lower) {
  const pieces = []
  let start = 0
  for (let i = 0; i <= upper.length; i += 1) {
    if (i < upper.length && upper[i] && lower[i]) continue
    if (i > start) {
      const top = linePath(upper.slice(start, i))
      const bottom = linePath(lower.slice(start, i).reverse()).replace(/^M/, 'L')
      pieces.push(`${top} ${bottom} Z`)
    }
    start = i + 1
  }
  return pieces.join(' ')
}

// 기준선(base)에서 end까지 가는 막대. 데이터 끝만 둥글게, 기준선 쪽은 각지게 그린다.
export function barPath(x, base, end, width, radius = 4) {
  const r = Math.min(radius, width / 2, Math.abs(end - base))
  const left = x - width / 2
  const right = x + width / 2
  const dir = end < base ? 1 : -1 // SVG는 아래로 갈수록 y가 커진다
  return [
    `M${left},${base}`, `L${left},${end + dir * r}`, `Q${left},${end} ${left + r},${end}`,
    `L${right - r},${end}`, `Q${right},${end} ${right},${end + dir * r}`, `L${right},${base}`, 'Z',
  ].join(' ')
}

export function nearestIndex(values, target) {
  let best = 0
  values.forEach((value, index) => {
    if (Math.abs(value - target) < Math.abs(values[best] - target)) best = index
  })
  return best
}

// 기사 링크는 외부 자료다. http(s)가 아니면(javascript: 등) 링크로 만들지 않는다.
export const safeUrl = url => (/^https?:\/\//i.test(url || '') ? url : null)

// ---------- 연간 시계 (1월 1일 기준 52주, 기후 API와 같은 주) ----------

// 연도 × 52주 칸마다 일간 로그수익률의 합. 앞 거래일 종가가 없으면 그날 수익률은 계산하지 않는다(결측을 채우지 않는다).
// 선물 만기가 바뀐 날(roll_day)의 변화는 두 계약의 가격 차이라 더하지 않는다. 결측 행을 먼저 지우면 결측을 건너뛴 여러 날의 변화가 하루 수익률로 들어가므로 지우지 않는다.
export function weeklyReturnGrid(prices, years) {
  const grid = years.map(() => Array(52).fill(null))
  const rowOf = new Map(years.map((year, i) => [year, i]))
  const sorted = [...prices].sort((a, b) => a.date.localeCompare(b.date))
  for (let i = 1; i < sorted.length; i += 1) {
    if (!isNumber(sorted[i].close) || !isNumber(sorted[i - 1].close) || sorted[i].roll_day) continue
    const row = rowOf.get(Number(sorted[i].date.slice(0, 4)))
    if (row === undefined) continue
    const week = weekIndex(sorted[i].date)
    grid[row][week] = (grid[row][week] ?? 0) + Math.log(sorted[i].close / sorted[i - 1].close)
  }
  return grid
}

// /api/weather의 주간 강수 합계를 7일 기준으로 바꾼다. 마지막 주는 8~9일이라 그대로 두면 많아 보인다.
// 관측일이 7일보다 적은 주(결측이 있는 주)는 늘려 그리지 않는다.
export function weeklyRainGrid(weather, years) {
  const rowOf = new Map((weather?.years ?? []).map((year, i) => [year, i]))
  return years.map(year => {
    const i = rowOf.get(year)
    if (i === undefined) return Array(52).fill(null)
    return weather.precip[i].map((value, week) => {
      const days = weather.days[i][week]
      return isNumber(value) && days >= 7 ? (value / days) * 7 : null
    })
  })
}

// 기온(t_min·t_max·t_mean)이 같은 주의 평년(years 안 해들의 평균)보다 얼마나 높았는지(℃). 이상기후를 보려는 그림용이다.
// 관측일이 7일보다 적은 주는 최저·최고가 덜 극단적으로 나오므로 그리지 않는다. 피처는 직전 10년만 쓰므로 이 평년과 다르다.
export function weeklyAnomalyGrid(weather, years, key) {
  const rowOf = new Map((weather?.years ?? []).map((year, i) => [year, i]))
  const grid = years.map(year => {
    const i = rowOf.get(year)
    if (i === undefined) return Array(52).fill(null)
    return weather[key][i].map((value, week) => (isNumber(value) && weather.days[i][week] >= 7 ? value : null))
  })
  const normal = Array.from({ length: 52 }, (_, week) => {
    const column = grid.map(row => row[week]).filter(isNumber)
    return column.length ? column.reduce((sum, v) => sum + v, 0) / column.length : null
  })
  return grid.map(row => row.map((value, week) => (isNumber(value) && isNumber(normal[week]) ? value - normal[week] : null)))
}

// 격자에서 가장 낮은(lowest) 또는 가장 높은 칸. 없으면 null.
export function extremeWeek(grid, years, lowest) {
  let best = null
  grid.forEach((row, y) => row.forEach((value, week) => {
    if (isNumber(value) && (!best || (lowest ? value < best.value : value > best.value))) best = { year: years[y], week, value }
  }))
  return best
}

function correlation(a, b) {
  const pairs = a.map((value, i) => [value, b[i]]).filter(([u, v]) => isNumber(u) && isNumber(v))
  if (pairs.length < 3) return null
  const mean = values => values.reduce((sum, value) => sum + value, 0) / values.length
  const mu = mean(pairs.map(p => p[0]))
  const mv = mean(pairs.map(p => p[1]))
  let cov = 0, su = 0, sv = 0
  for (const [u, v] of pairs) { cov += (u - mu) * (v - mv); su += (u - mu) ** 2; sv += (v - mv) ** 2 }
  return su && sv ? cov / Math.sqrt(su * sv) : null
}

// 해마다의 52주 모양이 나머지 해들의 평균과 얼마나 닮았는지(상관의 중앙값). 계절이 뚜렷할수록 1에 가깝다.
export function seasonality(grid) {
  const values = grid.map((row, y) => {
    const others = Array.from({ length: 52 }, (_, w) => {
      const column = grid.filter((_, i) => i !== y).map(r => r[w]).filter(isNumber)
      return column.length ? column.reduce((sum, v) => sum + v, 0) / column.length : null
    })
    return correlation(row, others)
  }).filter(isNumber).sort((a, b) => a - b)
  if (!values.length) return null
  const mid = Math.floor(values.length / 2)
  return values.length % 2 ? values[mid] : (values[mid - 1] + values[mid]) / 2
}

// 좁은 화면의 작동 방식 구간: 위에 고정된 차트 바로 아래에서 온전히 보이는 첫 문단의 단계. 없으면 null(단계를 바꾸지 않는다).
export function activeStep(paragraphs, stageBottom, viewportHeight) {
  const readable = paragraphs.filter(p => p.top >= stageBottom - 1 && p.bottom <= viewportHeight)
  return readable.length ? readable.reduce((a, b) => (b.top < a.top ? b : a)).step : null
}

// 12시 방향에서 시계 방향으로 a0→a1(라디안)만큼의 고리 조각. 중심은 (0, 0)이다.
export function arcPath(r0, r1, a0, a1) {
  const point = (r, a) => `${(r * Math.sin(a)).toFixed(2)},${(-r * Math.cos(a)).toFixed(2)}`
  const large = a1 - a0 > Math.PI ? 1 : 0
  return `M${point(r1, a0)} A${r1},${r1} 0 ${large} 1 ${point(r1, a1)} L${point(r0, a1)} A${r0},${r0} 0 ${large} 0 ${point(r0, a0)} Z`
}

// ---------- 예산 (예측 분포의 5%, 10%, …, 95% 지점 가격 19개로 계산한다) ----------

// 실제 가격이 budget보다 비쌀 확률. 지점 사이는 직선으로 잇고, 양 끝 밖은 5%·95%로만 말한다(그 밖은 모른다).
export function probAbove(quantiles, budget) {
  if (!quantiles?.length || !isNumber(budget)) return null
  if (budget <= quantiles[0]) return 0.95
  if (budget >= quantiles.at(-1)) return 0.05
  const i = quantiles.findIndex(value => value > budget)
  const inside = (budget - quantiles[i - 1]) / (quantiles[i] - quantiles[i - 1])
  return 0.95 - 0.05 * (i - 1 + inside)
}

// 비싸질 확률이 risk인 가격. risk는 0.05의 배수다.
export const capAt = (quantiles, risk) => quantiles[19 - Math.round(20 * risk)]

// 끝 지점 밖이면 '5% 미만'처럼 말한다.
export function probText(quantiles, budget) {
  const p = probAbove(quantiles, budget)
  if (p === null) return '-'
  if (budget < quantiles[0] - 0.5) return '95% 초과'   // 예산은 1센트 단위로 반올림한 값이다
  if (budget > quantiles.at(-1) + 0.5) return '5% 미만'
  return formatPercent(p)
}

// 분포를 점 20개로 나눈다. 점 하나가 5%의 가능성이다. 양 끝 점(2.5%, 97.5%)은 끝 간격의 절반만큼 바깥에 둔다.
export function quantileDots(quantiles) {
  const middle = quantiles.slice(1).map((value, i) => (value + quantiles[i]) / 2)
  return [quantiles[0] - (quantiles[1] - quantiles[0]) / 2, ...middle, quantiles.at(-1) + (quantiles.at(-1) - quantiles.at(-2)) / 2]
}

// 겹치는 점은 위로 쌓는다. 돌려주는 값은 점마다 {x, level}이다.
export function stackDots(xs, size) {
  const count = new Map()
  return xs.map(x => {
    const column = Math.round(x / size)
    const level = count.get(column) ?? 0
    count.set(column, level + 1)
    return { x: column * size, level }
  })
}

export const toKg = centsPerPound => (centsPerPound / 100) * 2.20462  // 센트/파운드 → 달러/kg

// ---------- 크게 움직인 주와 그때의 뉴스 ----------

// 5거래일 변화가 가장 컸던 때를 겹치지 않게 count개 고르고, 그 기간에 나온 같은 방향의 중요 기사 하나와 방향별 기사 수를 붙인다.
// 선물 만기가 바뀐 날이 낀 기간은 실제 움직임이 아닌 차이가 섞여 뺀다. 같은 방향의 기사가 없으면 비워 둔다.
export function biggestMoves(prices, articles, count = 5) {
  const rows = prices.filter(row => isNumber(row.close))
  const moves = rows.slice(5).map((row, i) => ({ index: i + 5, from: rows[i], to: row, change: row.close / rows[i].close - 1 }))
    .filter(move => !rows.slice(move.index - 4, move.index + 1).some(row => row.roll_day))
    .sort((a, b) => Math.abs(b.change) - Math.abs(a.change))
  const picked = []
  for (const move of moves) {
    if (picked.length === count) break
    if (picked.every(other => Math.abs(other.index - move.index) >= 10)) picked.push(move)
  }
  return picked.sort((a, b) => a.index - b.index).map(move => {
    const side = move.change > 0 ? 'up' : 'down'
    const near = articles.filter(a => a.important && a.day > move.from.date && a.day <= move.to.date)
    const same = near.filter(a => a.pressure === side)
    return { ...move, side, same: same.length, opposite: near.length - same.length, article: same.sort((a, b) => b.impact - a.impact)[0] ?? null }
  })
}
