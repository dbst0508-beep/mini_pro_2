import requests  # HTTP 요청 라이브러리
from django.conf import settings  # settings.py에 넣은 키와 모델 이름을 읽음
import logging

logger = logging.getLogger(__name__) #nonpay로 log 남겨줌

SYSTEM = ( #규칙 프롬프트
    "너는 비급여 진료비 통계표를 처음 보는 사람에게 쉬운 말로 풀어주는 도우미다. "

    "숫자(금액, 퍼센트, 개수)는 절대 쓰지 마라. 숫자는 화면의 표가 보여준다. "

    "표에 없는 내용은 추측하지 마라. "

    "진단이나 치료를 권하지 말고, 병원을 추천하거나 순위를 매기지 마라."
    "최소, 최대, 평균, 중간값이 모두 같으면 '신고한 병원이 적을 수 있습니다'처럼 단정하지 않는 말투로 써라. "

    "세 문장 이내로 답해라. "
)

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"  # {model} 자리에 .env의 모델 이름이 들어감


def ask_llm(prompt, system=""):  # LLM을 부르는 유일 함수 = 질문과 규칙을 받아 답 글자를 돌려줌
    body = {"contents": [{"parts": [{"text": prompt}]}]}  # Gemini가 정한 모양대로 질문을 담음 (빠졌던 줄)
    if system:  # 규칙 문장이 있으면
        body["system_instruction"] = {"parts": [{"text": system}]}  # 규칙은 질문과 따로 system_instruction에 담음
    res = requests.post(  # Gemini에 POST 요청을 보냄
        GEMINI_URL.format(model=settings.LLM_MODEL),  # 주소의 {model} 자리에 모델 이름을 끼워 넣음 (model → model)
        headers={"x-goog-api-key": settings.LLM_API_KEY},  # 키는 주소가 아니라 헤더로 보냄
        json=body,  # 만든 내용을 JSON으로 보냄
        timeout=30,  # 30초 안에 답이 없으면 포기함
    )
    res.raise_for_status()  # 4xx/5xx(키 오류, 무료 한도 초과 등)면 에러를 냄
    return res.json()["candidates"][0]["content"]["parts"][0]["text"]  # 응답에서 첫 번째 답의 글자만 꺼냄

def explain(items): # 검색 결과 항목ㄷㄹ의 통계를 보고 설명 문장을 만듦, 못 만들면 ""
    lines = [] #llm에게 보여 줄 표 내용을 한 줄씩 모음
    for item in items[:5]: #ponytail: 앞 5개 항목만 필요 시 숫자 증가
        for s in item["stats"]: #항목의 통계 줄을 하나씩 
            if s["kind"] == "cl" and s["group_cd"]=="All": #종별 '전체' 만 사용
                lines.append(f"{item['kor_nm']}: 최소 {s['prc_min']}, 최대 {s['prc_max']}, 평균 {s['prc_avg']}, 중간 {s['midd_avg']}")#"항목 이름:최소...한 줄"
    if not lines:#보낼 통계가 없으면
        return "" #LLM을 부르지 않음(근거 없이 쓰지 않게)
    try: #LLM 호출은 실패할수있으니 감싸둠
        text = ask_llm("\n".join(lines),SYSTEM) #표 내용과 규칙을 보내고 답을 받음
    except (requests.RequestException,KeyError,IndexError) as e:
        #네트워크 오류, 한도 초과, 또는 응답 모양이 다를 때
        logger.warning("LLM 설명 실패:%s", e) #실패 이유를 로그에 화면은 가격 표만
        return "" #설명 없이 진행
    if any(c.isdigit()for c in text): #답에 숫자가 하나라도 섞이면
        logger.warning("LLM 답에 숫자 포함:%s",text)#버린 답을 로그에
        return ""#가격 숫자를 llm이 만들지 않게 통째로 폐기
    return text.strip() #앞뒤 공백 제거 설명 문장 돌려줌