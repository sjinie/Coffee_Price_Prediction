// 화면의 문장. 매일 바뀌는 숫자는 API에서, 모델을 바꾸면 바뀌는 숫자는 research-data.json에서 읽는다.
// 여기 직접 적은 숫자의 출처는 노트북 01–05와 docs/decisions.md다.
import research from './research-data.json' with { type: 'json' }

export const RESEARCH = research
const REPO = 'https://github.com/sjinie/Coffee_Price_Prediction'
export const notebook = name => `${REPO}/blob/main/notebooks/${name}.ipynb`
const decision = anchor => `${REPO}/blob/main/docs/decisions.md#${anchor}`

// 각 값을 언제부터 쓰는지는 coffee/features.py와 같아야 한다
export const SPARKS = [
  { key: 'price', name: '커피 선물 종가', when: '그날 마감부터' },
  { key: 'brl', name: '브라질 헤알', when: '공개 다음 날부터' },
  { key: 'enso', name: '엘니뇨 지수', when: '집계한 달이 끝나고 10일 뒤부터' },
  { key: 'rain', name: '브라질 산지 강수', when: '관측 4일 뒤부터' },
  { key: 'news', name: '중요 뉴스 건수', when: '설명에만 쓴다' },
]
export const STEPS = [
  { title: '모은다', text: '커피 선물, 환율, 유가, 운임, 엘니뇨, 산지 여섯 곳의 날씨. 2005년부터 매일 쌓는다.' },
  { title: '그날 알던 것만 쓴다', text: '날씨는 관측 4일 뒤, 경제지표는 공개 다음 날부터 쓴다. 이 선 오른쪽은 모델도 모른다.' },
  { title: '예측하고 맞춰 본다', text: '한 달 뒤를 예측한 예다. 부채꼴은 실제 가격이 열 번에 여덟 번 들어오도록 잡은 80% 범위이고, 위쪽 끝이 예산 상한이다. 노란 점은 그 가운데다. 목표일이 지나면 실제 가격인 흰 점과 비교한다.' },
  { title: '날마다 되풀이한다', text: '띠는 하루하루 그날까지의 자료로만 계산한 범위를 이은 것이다. 흰 선이 띠 안에 머물렀는지가 이 모델의 성적이다.', legend: true },
]

export const NEWS_FACTS = [
  { term: '분류', text: `2006년부터의 커피 기사 제목 ${research.news.headlines.toLocaleString('ko-KR')}건을 "오를 압력, 내릴 압력, 없음"으로 나눴다. 정해진 선택지에 확률로 답하는 모델 10종에 같은 질문을 해서 하나를 골랐다.` },
  { term: '거르기', text: `새 사실이 있고 가격을 올리거나 내릴 만한 시장 기사만 남기니 ${research.news.important.toLocaleString('ko-KR')}건이었다. 2022–2026년 같은 날 가격과의 상관은 ${research.news.same_day.all}에서 ${research.news.same_day.important}로 커졌다.` },
  { term: '그래도 예측에 쓰지 않은 까닭', text: '2012–2021년 자료로 한 예측 시험 네 가지가 모두 떨어졌다. 뉴스가 가격을 움직였다기보다, 움직인 가격을 뉴스가 설명한 것일 수 있다.' },
]

// 예산 상한을 정하는 세 방법. 성적은 research-data.json의 budget_rules에 있다
export const RULES = [
  { key: 'recent', name: '최근 1년에 오른 만큼', how: '최근 1년의 기간별 상승률 중 상위 10% 지점' },
  { key: 'fixed', name: '늘 같은 여유', how: '2006–2021년의 기간별 상승률 중 상위 10% 지점' },
  { key: 'model', name: '이 프로젝트의 모델', how: '그날의 자료로 예측한 분포의 상위 10% 지점' },
]

// 무엇을 보고 무엇을 정했나
export const TURNS = [
  { title: '가격 하나를 맞히는 일을 그만뒀다', href: notebook('02_problem'), link: '노트북 02',
    saw: '2012–2021년의 석 달 뒤 가격에서 머신러닝 모델(LightGBM)은 "지금 가격 그대로"라고 답하는 것보다 오차가 7% 컸고, 가장 나은 방법도 0.6% 작은 데 그쳤다. LSTM, ARIMA, 미리 학습된 시계열 모델(Chronos)도 분명히 이기지 못했다.',
    did: '질문을 "얼마가 될까"에서 "얼마까지 오를 수 있나"로 바꿨다. 카페가 예산을 정하는 데는 뒤쪽이 필요하다.' },
  { title: '"사라, 기다려라"를 없앴다', href: decision('10-사라-기다려라를-없앴다'), link: '결정 기록 10',
    saw: '구매 신호의 적중률은 늘 사라고 할 때보다 3–8%p 높았다. 그런데 이미 여러 번 들여다본 기간의 성적이고, 석 달짜리 독립된 표본은 20개뿐이다.',
    did: '남의 돈이 걸린 판단에 쓰기엔 근거가 얇다. 신호 대신 확률을 그대로 보여 준다.' },
  { title: '뉴스를 예측에서 빼고 설명에 썼다', href: notebook('03_news'), link: '노트북 03',
    saw: `발행 다음 날부터의 가격을 맞히는 시험 네 가지를 모두 통과하지 못했다. 중요한 기사만 남겨도 2022–2026년 같은 날 가격과의 상관은 ${research.news.same_day.important}에 그쳤고, rise, fall 같은 낱말이 든 제목을 빼면 ${research.news.same_day.quiet}였다(2012–2021년에는 0.13이 남았다).`,
    did: '뉴스가 가격을 앞섰다기보다 움직인 가격을 설명한 것일 수 있다. 모델에는 넣지 않고, 크게 움직인 주에 무엇이 이유로 꼽혔는지 보여 주는 데만 쓴다.' },
  { title: '거꾸로 움직이던 계산을 뺐다', href: notebook('04_model'), link: '노트북 04',
    saw: '최근의 출렁임으로 예측 범위의 폭을 정하는 계산이 있었다. 노트북을 다시 쓰며 확인하니, 석 달과 여섯 달 뒤에는 범위를 넓게 잡은 때에 가격이 오히려 덜 출렁였다.',
    did: '고르는 규칙을 먼저 적고 후보 다섯을 견줘 가장 단순한 "늘 같은 폭"을 골랐다. 오차는 2012–2021년에 1.7% 줄었고 2022–2026년에는 그대로였다.' },
]

const ACTIONS = 'GitHub Actions', SERVER = 'Azure 서버'
export const PIPELINE = [
  { name: '수집', where: ACTIONS, what: 'Yahoo, FRED, NOAA, NASA에서 가격, 환율, 엘니뇨, 날씨 등 12개 자료를 받는다', guard: '하나가 실패해도 나머지는 저장하고 경고를 남긴다' },
  { name: '정리', where: ACTIONS, what: '오류 시세를 거르고, 선물 만기가 바뀌는 날의 가짜 점프를 빼고, 입력 36개를 만든다', guard: '미래 자료를 바꿔도 과거의 입력이 그대로인지 테스트한다' },
  { name: '예측', where: ACTIONS, what: '한 달과 여섯 달 뒤는 선형 결합, 석 달 뒤는 CatBoost로 가운데를 예측하고, 지금까지 틀린 정도를 붙여 가격의 분포를 만든다', guard: '종가가 늦으면 저장하지 않는다. 지난 날짜의 예측이 그날 낸 것처럼 남지 않게 하기 위해서다' },
  { name: '뉴스 분류', where: ACTIONS, what: 'Google News의 새 기사 제목을 Decision 모델(SubQ Snap 1.3)이 분류한다', guard: '실패해도 예측은 남는다. 하루 비용은 1센트가 안 된다' },
  { name: '저장과 채점', where: SERVER, what: 'PostgreSQL에 쌓는다. SQL 뷰가 빠진 날과 튀는 값을 찾고, 결과가 나온 예측을 실제 종가로 채점한다', guard: '그날 낸 예측과 나중에 계산한 예측을 섞지 않는다' },
  { name: '화면과 배포', where: SERVER, what: 'FastAPI가 읽고 Vue가 그린다. 코드를 main에 병합하면 GitHub Actions가 테스트한 뒤 이 서버에 배포한다', guard: 'API 계정은 읽기만 한다. 새 버전이 응답하지 않으면 이전 버전으로 되돌린다' },
]
export const STACK = 'Python(pandas, CatBoost), PostgreSQL, FastAPI, Vue 3, Docker Compose, GitHub Actions, Azure VM'

// 증상, 원인, 고친 것. 날짜와 횟수는 Actions 실행 로그와 커밋에서 셌다
export const FIXES = [
  { what: '예약 실행이 여섯 번 연속 실패로 끝났다 (9월 28일–10월 3일)', why: '한 번은 서버 접속 시간 초과였다. 다섯 번은 뉴스 사이트 한 곳이 접속을 막아(403) 전체가 실패로 끝난 것으로 본다',
    fix: '예측에 꼭 필요한 오류만 실패로, 나머지는 경고로 나눴다. 그 뒤 예약 실행에서 경고가 난 9번에도 예측은 모두 저장됐다' },
  { what: '환율, 유가, 운임(FRED)만 가끔 한꺼번에 받지 못했다', why: '실패한 5번은 모두 미국 중부가 아직 전날인 시각에 돌았다. FRED에 없는 "오늘"을 물은 것으로 본다',
    fix: '오늘이 아니라 장이 마감된 마지막 날까지만 요청한다' },
  { what: '일찍 손으로 돌린 실행의 예측을 고칠 수 없었다 (11월 11일)', why: '한 번 저장한 그날의 예측은 바꾸지 못하게 해 두었다',
    fix: '예약 실행만 그날의 예측을 다시 쓸 수 있고, 예약 시각 전에 손으로 돌리면 예측을 저장하지 않는다' },
]

export const LIMITS = [
  '뉴욕 아라비카 선물의 가격이다. 카페가 사는 원두 값에는 환율, 산지 프리미엄, 운송비, 로스터의 마진이 더 붙는다.',
  '80% 범위라고 했지만 2022–2026년에는 열 번에 일곱 번쯤만 들어왔다. 2021년까지의 경험으로 만든 범위라 그 뒤의 큰 움직임을 다 담지 못한다.',
  '2022–2026년 성적은 여러 모델을 견주며 이미 여러 번 확인했다. 앞으로의 시험은 배포한 뒤 매일 쌓이는 예측이다.',
]

export const QA = [
  { q: '미래 정보가 섞이지 않았는지 어떻게 확인했나',
    a: '값마다 "언제 알려졌나"를 날짜로 붙이고 그날 뒤부터만 쓴다. 테스트는 자료의 뒷부분을 엉뚱한 값으로 바꾼 뒤 앞부분의 입력과 학습된 모델이 그대로인지 확인한다. 배우는 자료는 결과까지 2021년 안에 나온 날로 끊었다.' },
  { q: '왜 딥러닝을 쓰지 않았나',
    a: '석 달 뒤 가격의 겹치지 않는 표본이 16년에 60개 남짓이다. 배울 것이 많은 모델일수록 우연을 외웠다. LSTM, iTransformer, Chronos를 시험했고 단순한 방법을 분명히 이긴 것이 없었다. 2001–2005년 자료로 표본을 늘려도 봤지만, 한 달과 여섯 달에 쓰는 선형 모델은 나아지지 않았다.' },
  { q: '성적이 좋은 기간만 골라 보여 준 것은 아닌가',
    a: '고르는 규칙을 계산 전에 노트북에 적고 2012–2021년 성적으로 골랐다. 예외는 석 달 뒤의 CatBoost다. 이 기간에는 선형이 조금 나았지만 차이가 분명하지 않아 쓰던 것을 두었다. 2022–2026년은 열 때마다 이유와 결과가 파일에 남고, 실패한 비교도 지우지 않았다.' },
  { q: '왜 해마다 다시 배우지 않나',
    a: '바로 앞 버전으로 시험해 보니 오차 차이가 거의 없었다(한 달 −0.07%, 석 달 +0.67%, 여섯 달 +0.31%). 고정해 두면 화면의 성적은 모두 모델이 배우지 않은 기간의 것이 된다.' },
  { q: '모자랄 확률을 날마다 새로 계산하는 것이 도움이 됐나',
    a: `조금 도움이 됐다. 날마다 같은 확률을 내는 방법과 비교했다. 확률이 실제 결과와 어긋난 정도(CRPS, 작을수록 좋다)는 2022–2026년에 석 달 뒤 ${Math.abs(research.gain[60]).toFixed(1)}%, 여섯 달 뒤 ${Math.abs(research.gain[120]).toFixed(1)}% 작았고, 한 달 뒤는 ${Math.abs(research.gain[20]).toFixed(1)}%로 거의 같았다. 다만 석 달 뒤의 이득은 2012–2021년에는 0.3%뿐이었고, 여섯 달 뒤의 이득은 2001–2005년에는 없었다.` },
]
