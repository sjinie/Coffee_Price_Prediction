import assert from 'node:assert/strict'
import * as lib from '../src/lib.js'
import { test } from 'node:test'

import { bandPath, barPath, extent, linePath, linearScale, nearestIndex, safeUrl, ticks } from '../src/lib.js'

test('선은 결측에서 끊기고 범위 띠는 닫힌 영역이 된다', () => {
  assert.equal(linePath([[0, 1], [1, 2], null, [3, 4]]), 'M0.0,1.0 L1.0,2.0 M3.0,4.0')
  assert.equal(bandPath([[0, 1], [1, 1]], [[0, 3], [1, 3]]), 'M0.0,1.0 L1.0,1.0 L1.0,3.0 L0.0,3.0 Z')
  assert.equal(bandPath([], []), '')
  // 범위가 없는 날(null)에서 끊는다: 없는 범위를 이어 그리지 않는다
  assert.equal(bandPath([[0, 1], null, [2, 1], [3, 1]], [[0, 3], null, [2, 3], [3, 3]]),
    'M0.0,1.0 L0.0,3.0 Z M2.0,1.0 L3.0,1.0 L3.0,3.0 L2.0,3.0 Z')
})

test('척도와 역변환, 범위 여백', () => {
  const x = linearScale([0, 10], [100, 200])
  assert.equal(x(5), 150)
  assert.equal(x.invert(150), 5)
  assert.deepEqual(extent([10, 20, NaN, null]), [9.5, 20.5])
  assert.deepEqual(extent([]), [0, 1])
  assert.equal(nearestIndex([0, 10, 20], 13), 1)
  assert.deepEqual(ticks([209, 450]), [250, 300, 350, 400, 450])
  assert.deepEqual(ticks([-1, 1], 3), [-1, 0, 1])
})

test('막대는 기준선에서 시작한다', () => {
  assert.match(barPath(10, 100, 50, 8), /^M6,100 /)  // 위로 가는 막대
  assert.match(barPath(10, 100, 150, 8), /L14,100 Z$/)  // 아래로 가는 막대
})

test('외부 링크는 http(s)만 허용한다', () => {
  assert.equal(safeUrl('https://news.google.com/a'), 'https://news.google.com/a')
  assert.equal(safeUrl('javascript:alert(1)'), null)
  assert.equal(safeUrl(null), null)
})

test('연간 시계는 1월 1일부터 7일씩 52주를 쓴다', () => {
  for (const [date, expected] of [
    ['2025-01-01', 0], ['2025-01-07', 0], ['2025-01-08', 1],
    ['2025-12-24', 51], ['2025-12-31', 51], ['2024-12-31', 51],
    ['2024-02-29', 8], ['2026-01-01', 0],
  ]) assert.equal(lib.weekIndex(date), expected, date)
})

test('연간 시계: 주간 수익률은 앞 종가가 있을 때만 더하고, 강수는 7일 기준으로 바꾼다', () => {
  const prices = [
    { date: '2024-01-01', close: 100 }, { date: '2024-01-02', close: 110 },
    { date: '2024-01-03', close: null }, { date: '2024-01-09', close: 121 },
  ]
  const grid = lib.weeklyReturnGrid(prices, [2024])
  assert.ok(Math.abs(grid[0][0] - Math.log(1.1)) < 1e-12)   // 1월 1~7일
  assert.equal(grid[0][1], null)                            // 앞 거래일(1/3) 종가가 결측이면 계산하지 않는다
  assert.equal(grid[0][2], null)
  assert.equal(lib.weeklyReturnGrid([prices[0], { ...prices[1], roll_day: true }], [2024])[0][0], null)  // 만기가 바뀐 날은 더하지 않는다

  const weather = { years: [2024], days: [[7, ...Array(50).fill(7), 9]], precip: [[14, ...Array(50).fill(null), 18]] }
  const rain = lib.weeklyRainGrid(weather, [2023, 2024])
  assert.deepEqual(rain[0], Array(52).fill(null))           // API에 없는 해는 비워 둔다
  assert.equal(rain[1][0], 14)
  assert.equal(rain[1][1], null)
  assert.equal(rain[1][51], 14)                             // 9일 18mm → 7일 14mm
})

test('계절 일관성: 해마다 같은 모양이면 1, 모양이 뒤집히면 낮다', () => {
  const wave = Array.from({ length: 52 }, (_, w) => Math.sin(w / 52 * 2 * Math.PI))
  assert.ok(lib.seasonality([wave, wave, wave]) > 0.999)
  assert.ok(lib.seasonality([wave, wave.map(v => -v), wave, wave.map(v => -v)]) < 0)
  assert.equal(lib.seasonality([Array(52).fill(null)]), null)
})

test('고리 조각은 12시 방향에서 시작한다', () => {
  assert.equal(lib.arcPath(10, 20, 0, Math.PI / 2), 'M0.00,-20.00 A20,20 0 0 1 20.00,-0.00 L10.00,-0.00 A10,10 0 0 0 0.00,-10.00 Z')
})

test('강수: 관측일이 7일보다 적은 주는 늘려 그리지 않는다(기상 API 계약)', () => {
  const weather = { years: [2024], days: [[3, 7, ...Array(50).fill(0)]], precip: [[30, 21, ...Array(50).fill(null)]] }
  const rain = lib.weeklyRainGrid(weather, [2024])
  assert.equal(rain[0][0], null)   // 3일 30mm를 70mm로 부풀리지 않는다
  assert.equal(rain[0][1], 21)
})

test('좁은 화면의 현재 단계는 고정 차트 바로 아래에서 온전히 보이는 첫 문단이다', () => {
  const paragraphs = [
    { step: 2, top: 300, bottom: 380 },   // 일부가 차트(아래 끝 341) 밑에 있다
    { step: 3, top: 450, bottom: 530 },   // 온전히 보인다
    { step: 4, top: 780, bottom: 860 },   // 화면 아래로 잘린다
  ]
  assert.equal(lib.activeStep(paragraphs, 341, 812), 3)
  assert.equal(lib.activeStep([{ step: 5, top: 360, bottom: 440 }, { step: 4, top: 100, bottom: 180 }], 341, 812), 5)
  assert.equal(lib.activeStep([{ step: 2, top: 200, bottom: 400 }], 341, 812), null)   // 온전한 문단이 없으면 단계를 바꾸지 않는다
})

test('기온 편차: 같은 주 평년과의 차이이고, 관측일이 7일보다 적은 주는 그리지 않는다', () => {
  const week = values => [...values, ...Array(50).fill(null)]
  const weather = { years: [2020, 2021], days: [week([7, 7]), week([7, 3])], t_min: [week([10, 8]), week([4, 2])] }
  const grid = lib.weeklyAnomalyGrid(weather, [2020, 2021], 't_min')
  assert.deepEqual(grid.map(row => row.slice(0, 2)), [[3, 0], [-3, null]])   // 0주 평년 7, 1주는 2020년만 남아 평년 8
  assert.deepEqual(lib.extremeWeek(grid, [2020, 2021], true), { year: 2021, week: 0, value: -3 })
  assert.deepEqual(lib.extremeWeek(grid, [2020, 2021], false), { year: 2020, week: 0, value: 3 })
  assert.equal(lib.extremeWeek([[null]], [2020], true), null)
})

test('예산을 넘을 확률: 분위 지점에서는 그 확률이고, 사이는 잇고, 끝 밖은 단정하지 않는다', () => {
  const quantiles = Array.from({ length: 19 }, (_, i) => 200 + 10 * i)   // 5% 지점 200, 90% 지점 370, 95% 지점 380
  const near = (value, expected) => assert.ok(Math.abs(value - expected) < 1e-9, `${value}`)
  near(lib.probAbove(quantiles, 370), 0.1)    // 예산 상한(90% 지점)을 넘을 확률은 10%
  near(lib.probAbove(quantiles, 290), 0.5)
  near(lib.probAbove(quantiles, 375), 0.075)
  assert.equal(lib.probText(quantiles, 500), '5% 미만')
  assert.equal(lib.probText(quantiles, quantiles.at(-1) + 0.4), '5%')   // 5% 상한을 반올림해도 5%다
  for (const risk of [0.05, 0.1, 0.2]) assert.ok(Math.abs(lib.probAbove(quantiles, lib.capAt(quantiles, risk)) - risk) < 1e-9)
  assert.equal(lib.probText(quantiles, 100), '95% 초과')
  assert.equal(lib.probText(null, 100), '-')
})

test('점 20개: 상한 오른쪽에 두 개(10%)가 남고, 같은 자리의 점은 위로 쌓인다', () => {
  const quantiles = Array.from({ length: 19 }, (_, i) => 200 + 10 * i)
  const dots = lib.quantileDots(quantiles)
  assert.equal(dots.length, 20)
  assert.equal(dots.filter(value => value > 370).length, 2)
  assert.deepEqual(lib.stackDots([10, 11, 30], 10), [{ x: 10, level: 0 }, { x: 10, level: 1 }, { x: 30, level: 0 }])
})

test('크게 움직인 주에는 그 기간에 나온 같은 방향의 중요 기사만 붙인다', () => {
  const day = i => new Date(Date.UTC(2026, 0, 1 + i)).toISOString().slice(0, 10)
  const prices = Array.from({ length: 40 }, (_, i) => ({ date: day(i), close: i < 10 ? 100 : i < 25 ? 130 : 90 }))
  const article = (i, pressure, impact, important = true) => ({ day: day(i), pressure, impact, important, title: `${i}${pressure}${impact}` })
  const news = [article(9, 'up', 1.2), article(10, 'up', 1.9), article(10, 'up', 2, false), article(10, 'down', 2), article(24, 'up', 2)]
  const moves = lib.biggestMoves(prices, news, 2)
  assert.deepEqual(moves.map(move => [move.side, move.article?.title ?? null]), [['up', '10up1.9'], ['down', null]])
  assert.ok(moves[1].index - moves[0].index >= 10)
  assert.deepEqual([moves[0].same, moves[0].opposite], [2, 1])
  const rolled = prices.map((row, i) => ({ ...row, roll_day: i === 10 }))
  assert.deepEqual(lib.biggestMoves(rolled, news, 1).map(move => move.side), ['down'])  // 선물 만기가 바뀐 날이 낀 기간은 뺀다
  assert.deepEqual(lib.biggestMoves(prices.slice(0, 3), news), [])
})
