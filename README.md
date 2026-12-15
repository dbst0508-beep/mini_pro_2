# 비급여 진료비 Q&A

건강보험심사평가원(심평원)이 공개하는 비급여 진료비 데이터로 질문에 답하는 Q&A 서비스입니다.
개인 포트폴리오 프로젝트입니다.

## 원칙
- **가격 숫자는 LLM이 만들지 않습니다.** DB에 저장된 값을 그대로 보여 주고, LLM은 설명 문장만 씁니다.
- 모든 답변에 출처, 기준일(적용개시일자), "병원급 이상 기준", "AI가 생성한 답변"을 붙입니다.
- 근거가 없으면 추정하지 않고 "데이터에 없음"으로 답합니다.
- 진단이나 치료를 권하는 질문에는 답하지 않습니다.
- 병원 추천, 순위, "최저가" 표시, 예약 연결 기능은 만들지 않습니다.

## 데이터 출처
- 공공데이터포털: 건강보험심사평가원_비급여진료비정보조회서비스 (공공누리 제1유형: 출처 표시)
- 의료법에 따라 **병원급 이상** 의료기관의 비급여 진료비만 들어 있습니다.
- API 요약: [docs/작업기록/api-guide.md](docs/작업기록/api-guide.md)

## 스택
| 영역 | 기술 |
|---|---|
| 백엔드 | Django, Django REST Framework |
| DB | PostgreSQL 16 + pgvector |
| 비동기 수집 | Celery, Celery Beat, Redis |
| 프론트엔드 | React (Vite) |
| LLM | Gemini API 무료 플랜 (`requests`로 직접 호출, 설명 문장만 씀) |
| 실행 | Docker Compose (지금은 db, redis만) |

## 데이터 모델

```mermaid
erDiagram
    NonpayItem ||--o{ HospitalPrice : "항목 1개 - 병원 가격 여러 개"
    NonpayItem ||--o{ PriceStat : "항목 1개 - 통계 여러 줄"
    Hospital ||--o{ HospitalPrice : "병원 1개 - 가격 여러 개"
```

| 모델 | 뜻 | 담는 것 |
|---|---|---|
| `NonpayItem` | 비급여 항목 | 항목 코드, 분류, 설명, 적용 기간 |
| `Hospital` | 병원 | 병원명, 종별, 위치, 비급여 안내 주소 |
| `HospitalPrice` | 병원별 가격 | 병원이 매긴 금액(원본 그대로)과 적용 기간 |
| `PriceStat` | 가격 통계 | 종별, 지역별 최소·최대·평균·중간 비용 (값이 없으면 NULL) |

설계 이유: [docs/작업기록/2026-11-17-데이터-모델.md](docs/작업기록/2026-11-17-데이터-모델.md)

## 폴더 구조
```
backend/          Django 프로젝트
  config/         설정, Celery 연결
  nonpay/         비급여 데이터 앱
    models.py     모델 4개
    hira.py       심평원 API 호출 (모든 페이지를 받아 dict 리스트로)
    tasks.py      수집 태스크 (항목, 종별·지역 통계, 병원, 병원별 가격 저장)
    serializers.py  조회 응답 양식 (DB 값 → JSON, 금액은 그대로)
    views.py      조회 API (GET /api/prices/?q=)
    llm.py        LLM 호출 함수 하나(ask_llm)와 설명 문장 만들기(explain)
    tests.py      테스트 (외부 API는 mock)
frontend/         React 화면 (Vite)
  src/App.jsx     검색창, AI 설명 상자, 항목 카드, 종별·지역 탭, 가격 표
  vite.config.js  개발 서버 설정 (/api 요청을 Django로 넘기는 proxy)
docs/작업기록/     작업마다 무엇을, 왜 바꿨는지 기록
docker-compose.yml
.env.example      필요한 환경변수 이름 (값은 비어 있음)
```

## 실행 방법

준비물: Docker, [uv](https://docs.astral.sh/uv/)

```bash
cp .env.example .env                                         # 환경변수 파일 만들기 (값은 직접 채우기)
docker compose up -d                                         # db, redis 켜기
cd backend
uv run --env-file ../.env python manage.py migrate           # DB 표 만들기
uv run --env-file ../.env python manage.py runserver         # Django 실행
uv run --env-file ../.env celery -A config worker -l info    # Celery 작업자 실행 (다른 터미널)
```

화면(React) 실행 — 준비물: Node.js 20 이상

```bash
cd frontend
npm install       # 처음 한 번: package.json에 적힌 패키지 설치
npm run dev       # 개발 서버 실행 → http://localhost:5173
```

개발 서버는 `/api`로 시작하는 요청을 Django(`127.0.0.1:8000`)로 넘깁니다. 그래서 Django `runserver`도 함께 켜 둡니다.

`.env`에 채울 값
- `POSTGRES_PASSWORD`, `DJANGO_SECRET_KEY`: 직접 정한 값
- `DATA_GO_KR_API_KEY`: 공공데이터포털에서 위 API를 활용신청한 뒤 받은 일반 인증키
- `LLM_API_KEY`: Google AI Studio에서 받은 Gemini API 키
- `LLM_MODEL`: 쓸 Gemini 모델 이름 (기본 `gemini-3.5-flash-lite`). 무료 플랜에서 쓸 수 있는 모델은 바뀔 수 있으니 AI Studio에서 확인하고, 바꿀 때는 코드 대신 이 값만 고칩니다

`.env`는 git에 올리지 않습니다.

## 데이터 수집

심평원 API는 서버의 Celery 태스크에서만 호출합니다. 화면은 우리 DB 결과만 받습니다.

| 태스크 | 가져오는 것 | 저장하는 곳 |
|---|---|---|
| `collect_items` | ③ 비급여 항목 목록 | `NonpayItem` |
| `collect_stats` | ⑥ 종별, ⑦ 지역 가격 통계 | `PriceStat` (가로형 응답을 (항목, 그룹)별 세로형으로 풀어서 저장) |
| `collect_hospital` | ④ 병원목록요약 (항목마다 그 항목을 하는 병원) | `Hospital` |
| `collect_hospital_prices` | ⑤ 병원목록상세 (병원마다 가격표 전체) | `HospitalPrice` |

지금은 손으로 실행합니다 (매일 자동 실행은 예정). 순서: **항목 → 통계**, **항목 → 병원 → 병원별 가격**. 앞 단계 결과로 다음 단계를 부릅니다.

```bash
cd backend
uv run --env-file ../.env python manage.py shell -c "from nonpay.tasks import collect_items; print(collect_items())"   # 항목 수집 (943건)
uv run --env-file ../.env python manage.py shell -c "from nonpay.tasks import collect_stats; print(collect_stats())"   # 통계 수집
uv run --env-file ../.env python manage.py shell -c "from nonpay.tasks import collect_hospital; print(collect_hospital())"   # 병원 수집 (④ 943번 호출)
uv run --env-file ../.env python manage.py shell -c "from nonpay.tasks import collect_hospital_prices; print(collect_hospital_prices())"   # 병원별 가격 수집 (⑤ 병원 수만큼 호출)
```

- 같은 데이터를 다시 받아도 줄이 늘지 않습니다 (덮어쓰기).
- 통계에서 0이나 빈 값은 "데이터 없음"이라 NULL로 저장합니다. 그 밖의 금액은 원본 그대로입니다.
- 항목 목록에 없는 코드(통계, 병원 가격)는 저장하지 않고 경고 로그로 개수를 남깁니다.
- 병원별 가격은 **가격이 아직 없는 병원만** 부릅니다. 하루 호출 한도(오퍼레이션마다 10,000번)에 걸려 멈추면 다음 날 같은 명령으로 이어서 받습니다. 이미 받은 병원의 가격은 아직 갱신하지 않습니다.
- 병원별 가격을 보여 줄 때도 병원 추천, 순위, 최저가 표시는 하지 않습니다.

## 조회 API

화면은 이 API로 우리 DB 결과만 받습니다. 심평원 API는 부르지 않습니다. LLM(Gemini)은 서버에서만 불러 설명 문장을 만듭니다.

```
GET /api/prices/?q=검색어
```

- 항목 이름에 검색어가 들어 있는 항목과 그 항목의 종별·지역 가격 통계를 돌려줍니다 (대소문자 무시).
- 금액은 DB 값 그대로입니다. 데이터가 없는 칸은 `null`입니다.
- 모든 응답에 출처(`source`), "병원급 이상 기준"(`basis`)이 붙고, 항목마다 기준일(`adt_fr_dd`, 적용개시일자)이 있습니다.
- 가격 통계가 있는 항목만 돌려줍니다 (가격이 없는 분류 이름은 빠짐).
- 통계 줄마다 그룹 코드(`group_cd`, 원본 그대로)와 이름(`group_nm`, 예: 서울)이 함께 오고, 이름표 순서(전체 → 상급종합 …, 전국 → 서울 …)로 정렬됩니다. 이름표에 없는 코드는 코드 그대로 보여 줍니다.
- 찾은 항목이 없으면 `message: "데이터에 없음"`, 검색어가 비어 있으면 400입니다.
- 가격 순 정렬, 순위, 최저가 표시는 하지 않습니다.
- `explanation`: LLM이 쓴 설명 문장입니다. 앞 5개 항목의 종별 '전체' 통계만 보고 씁니다. **숫자가 하나라도 섞이면 버리고** 빈 글자(`""`)를 보냅니다. LLM이 실패해도(한도 초과, 네트워크 오류) 빈 글자만 보내고 가격은 그대로 보여 줍니다.
- `ai_notice`: 모든 응답에 "AI가 생성한 답변"이 붙습니다. 화면은 설명 문장 옆에 이 문구를 표시합니다.
- 찾은 항목이 없으면 LLM을 부르지 않습니다.
- 지금은 키워드 검색만 합니다. 자연어 질문(임베딩 검색)은 예정입니다.

```bash
curl -s "http://127.0.0.1:8000/api/prices/?q=MRI" | python -m json.tool --no-ensure-ascii   # runserver를 켠 뒤
```

## 테스트
```bash
cd backend
uv run --env-file ../.env python manage.py test
cd ../frontend
npm run lint      # 화면 코드 검사 (ESLint)
```
외부 API(심평원, LLM)는 테스트에서 mock으로 대체합니다. 공공데이터포털 인증키와 Gemini 키가 없어도 돕니다.
테스트는 PostgreSQL에 테스트용 DB를 만들기 때문에 `docker compose up -d db`로 db가 켜져 있어야 합니다.

## 진행 기록
- [2026-11-11 개발 환경 뼈대](docs/작업기록/2026-11-11-개발환경-뼈대.md)
- [2026-11-17 데이터 모델 설계](docs/작업기록/2026-11-17-데이터-모델.md)
- [2026-11-18 수집 태스크: 비급여 항목과 가격 통계](docs/작업기록/2026-11-18-수집-태스크.md)
- [2026-12-08 병원 가격 수집: ④ 병원목록요약, ⑤ 병원목록상세](docs/작업기록/2026-12-08-병원-가격-수집.md)
- [2026-12-11 가격 조회 API (DRF)](docs/작업기록/2026-12-11-가격-조회-API.md)
- [2026-12-11 검색 화면 (React) + 그룹 이름표](docs/작업기록/2026-12-11-검색-화면.md)
- [2026-12-15 LLM 설명 문장 (Gemini)](docs/작업기록/2026-12-15-LLM-설명.md)
