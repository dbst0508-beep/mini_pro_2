from rest_framework.decorators import api_view #함수를 DRF API로 만들어주는 데코레이터
from rest_framework.response import Response #파이썬 dict를 json응답으로 돌려줌
from .models import NonpayItem 
from .serializers import NonpayItemSerializer
from .llm import explain #검색 결과 통계를 보고 문장을 만드는 함수

SOURCE = "건강보험심사평가원 비급여진료비 정보 (공공데이터포털)"#출처
BASIS = "병원급 이상 기준" # 기준 문구
AI_NOTICE = "AI가 생성한 답변" #AI 사용함을 알리는 문구 

@api_view(["GET"]) #get 요청만 받음, 다른 http요청은 405
def price_search(request): #검색어로 항목, 가격을 찾아 돌려줌
    q = request.query_params.get("q","").strip()# 주소의 ?q= 값을 꺼냄, 없으면 빈글자, 앞뒤공백제거
    if not q: #검색어가 비어있으면
        return Response({"detail": "검색어(q)를 입력하세요."},status =400) #요청이 잘못된 경우 400
    items = NonpayItem.objects.filter(kor_nm__icontains=q,stats__isnull=False).distinct().prefetch_related("stats")#이름에 검색어가 있고 통계가 1줄 이상인 항목만, 중복 제거, 통계는 한번에 
    data = NonpayItemSerializer(items, many = True).data #찾은 항목들을 응답 양식대로 json 변환
    explanation = explain(data) if data else "" #찾은 항목이 있을때만 LLM설명
    return Response({ # 응답 보냄
        "query": q, #받은 검색어
        "items" : data, # 찾은 항목과 통계 (금액은 DB값)
        "message": "" if data else "데이터에 없음", #하나도 못찾으면 추정하지 않고 "데이터에 없음" 
        "explanation": explanation,#llm이 쓴 설명 문자
        "ai_notice": AI_NOTICE, #AI가 생성한 답변표시
        "source" : SOURCE , #출처
        "basis" : BASIS, # 병원급 이상 기준
    })