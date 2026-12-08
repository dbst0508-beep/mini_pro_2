#"기능 이름을 주면, 모든 페이지를 돌면서 item 목록을 dict로 돌려주는 파일"
#"코드조회","종별, 지역 통계"가 이 함수 하나로 같이 사용함

# XML 파일을 읽는 기본 라이브러리 
import xml.etree.ElementTree as ET 
#HTTP 호출 
import requests  
#settings 값 읽기
from django.conf import settings

#심평원 비급여 API 공통 주소 (뒤에 기능 이름)
BASE_URL = "https://apis.data.go.kr/B551182/nonPaymentDamtInfoService"
#한 번에 받을 줄 
PAGE_SIZE = 1000

#operation : 기능 이름, params : 추가조건(ex. itemCd = ...)
def fetch_all(operation, **params):
    #.env에서 읽어둔 인증 키 
    key = settings.DATA_GO_KR_API_KEY
    if not key: 
        #key 값이 비어있으면 호출 전 정지
        raise RuntimeError ("DATA_GO_KR_API_KEY가 비어있습니다 (.env파일을 확인하십시오)")
    rows = [] #모든 페이지의 줄을 모을 리스트 정의
    page = 1 # 1페이지 부터 시작
    while True: # 마지막 페이지까지
        resp = requests.get( # API호출
            f"{BASE_URL}/{operation}", #기본 URL ... 기능 이름
            params={"serviceKey":key, "pageNo":page, "numOfRows":PAGE_SIZE, **params}, # 쿼리 값
            timeout=60, # 60초 미응답 시 포기
        )
         #raise_for_status()를 사용하면 URL(인증키 포함) 로그에 키가 남음
        if resp.status_code != 200:
            raise RuntimeError(f"{operation} HTTP {resp.status_code}") # 200이 아닐 경우 멈춤 에러 기능 이름 뒤 HTTP 코드 
        root = ET.fromstring(resp.content) #응답 XML을 트리구조로 읽음
        code = root.findtext("header/resultCode")#결과 코드 (00=정상)
        if code != "00": # 정상이 아니면 Key error,한도 초과 등
            raise RuntimeError(f"{operation} 실패 : {code} {root.findtext('header/resultMsg')}") # 00이 아니면 멈춤,예 : "getNonPaymentItemCodeList2 실패 : 30SERVICE KEY IS NOT REGISTERED ERROR."
        items = root.findall("body/items/item")# 이번 페이지의 <item> 
        #<item> 하나를 {"npayCd":"HE...", "korNm":"..."}같은 dict로 바꿔서 모음
        rows += [{child.tag: child.text for child in item} for item in items] 
        #전체 줄 수 (예 :943)
        total = int(root.findtext("body/totalCount")or 0)
        #이번 페이지가 비었거나 다 모았으면
        if not items or len(rows) >= total:
            return rows # 끝
        page += 1 #아니면 다음 페이지 
