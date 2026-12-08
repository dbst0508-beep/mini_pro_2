#11-18일 기준 항목 목록을 받아 NonpayItem에 저장까지

import logging # 로그를 남기는 라이브러리
from datetime import datetime 

from celery import shared_task #task를 만드는 도구
from .hira import fetch_all # hira.py에 있는 일꾼 함수
from .models import NonpayItem,PriceStat # 저장할 모델

#현재 파일 이름이 붙은 로거
logger = logging.getLogger(__name__)

#"20180402" > date (2018, 4, 2)변환
def to_date(text):
    return datetime.strptime(text,  "%Y%m%d").date()

@shared_task #task를 등록
def collect_items(): # 비급여 항목 코드 수집
    #모든 페이지의 항목 줄 (dict 리스트)
    rows = fetch_all ("getNonPaymentItemCodeList2")

    items ={} #npayCd 열쇠로 모음 -> 같은 코드가 두 번 와도 하나만 남음
    for r in rows: #한줄 씩
        items[r["npayCd"]] = NonpayItem( #DB 저장 전, 객체만
            npay_cd=r["npayCd"],#비급여 코드(PK)
            kor_nm=r.get("npayKorNm") or "",#한글명, 태그없거나 비면 ""
            mdiv_cd = r.get("npayMdivCd") or "", #중분류 코드
            mdiv_nm =r.get("npayMdivCdNm") or "", #중분류 이름
            sdiv_cd = r.get("npaySdivCd") or "" ,#소분류 코드
            sdiv_nm = r.get("npaySdivCdNm") or "",#소분류 이름
            dtl_div_cd=r.get("npayDtlDivCd") or "",#상세분류코드
            dtl_div_nm=r.get("npayDtlDivCdNm") or "",#상세분류이름
            cmmt_txt=r.get("cmmtTxt") or "", #설명 
            adt_fr_dd=to_date(r["adtFrDd"]), #적용 개시일
            adt_end_dd= to_date(r["adtEndDd"]),#적용 종료일
        )
    NonpayItem.objects.bulk_create( #여러줄 한번에 저장 (943번>1번)
        items.values(),#저장할 객체들
        update_conflicts=True, #이미 있는 코드면 에러 대신 덮어쓰기
        unique_fields=["npay_cd"],#"이미 존재함"을 판단하는 기준
        update_fields=[ #덮어쓸 칸 목록
            "kor_nm", "mdiv_cd", "mdiv_nm", "sdiv_cd", "sdiv_nm",
            "dtl_div_cd", "dtl_div_nm", "cmmt_txt", "adt_fr_dd", "adt_end_dd",            
        ],
    )
    logger.info("비급여 항목 %d건 저장", len(items)) # 몇 건 저장했는지 기록
    return len(items) # 결과를 건수로 

#API 칸 이름 앞부분 > 모델 칸 이름 (예: prcMinSl의 "prcMin">prc_min)
STAT_FIELDS = {"prcMin": "prc_min", "prcMax": "prc_max", "prcAvg": "prc_avg", "middAvg": "midd_avg"}

def to_amount(text): # 통계 금액 글자 > 숫자, 단 데이터 없음은 None(=null)
    if not text or int(text) == 0: #태그가 비었거나 0이면
        return None # Null저장
    return int(text) # 그 외엔 원본 숫자 그대로

def save_stats(operation, kind): #통계 API 하나를 받아서 PriceStat에 세로로 저장
    rows = fetch_all(operation) # 714줄
    #DB에 있는 항목 코드 943개 모두
    known = set(NonpayItem.objects.values_list("npay_cd",flat=True))
    stats = {} # (코드,그룹, 기준일) > PriceStat 객체, 세로형으로 모음
    skipped = set() # 항목 목록에 없어서 건너뛴 코드

    for r in rows: #가로형 한 줄씩 (=항목 하나)
        code = r["npayCd"] #비급여 코드
        if code not in known: # 결정 1 : 항목 목록에 없는 코드면
            skipped.add(code) # 기록만하고
            continue #이 줄은 건너뜀
        std_date = to_date(r["stdDate"]) # 기준일

        #이 줄의 칸 전부 (예: "prcMinSl":"300000")
        for tag, text in r.items():
            #4가지 앞부분과 하나씩 비교
            for prefix, field in STAT_FIELDS.items():
                #"prcMinSl"이 "prcMin"으로 시작하면
                if tag.startswith(prefix):
                    #앞 부분을 잘라낸 나머지 = 그룹
                    group = tag[len(prefix):]
                    #세로형 한줄 이름표
                    key = (code, group, std_date)
                    #이 그룹 줄이 처음이면 새로 만듦
                    if key not in stats:
                        #그 줄의 prc_min 칸에 값 넣기
                        stats[key] = PriceStat(item_id=code, kind = kind, group_cd = group, std_date=std_date)
                    setattr(stats[key], field, to_amount(text))
    PriceStat.objects.bulk_create( #한번에 저장
        stats.values(),#세로형으로 푼 줄들
        update_conflicts=True, # 이미 있으면 덮어 쓰기(매일 돌려도 안늘어남)
        unique_fields= ["item","kind","group_cd","std_date"],#모델의 uniq_price_stat과 같은 기준
        update_fields=list(STAT_FIELDS.values()),#덮어쓸 칸 : 금액 4개
    )
    if skipped: #건너뛴 코드가 있으면 
        logger.warning("%s: 항목 목록에 없는 코드 %d개 건너뜀",operation,len(skipped))#경고로 남김
    return len(stats) #저장한 세로형 줄 수

@shared_task #셀러리 태스크 등록
def collect_stats(): #종별+지역 통계 수집
    return{
        "cl":save_stats("getNonPaymentItemClcdList", "cl"),# 종별
        "sido":save_stats("getNonPaymentItemSidoCdList", "sido"),#지역
    }