#11-18일 기준 항목 목록을 받아 NonpayItem에 저장까지

import logging # 로그를 남기는 라이브러리
from datetime import datetime 

from celery import shared_task #task를 만드는 도구
from .hira import fetch_all # hira.py에 있는 일꾼 함수
from .models import NonpayItem,PriceStat,Hospital,HospitalPrice # 저장할 모델

HOSPITAL_FIELDS = ["yadm_nm","cl_cd","cl_cd_nm","sido_cd","sido_cd_nm","sggu_cd","sggu_cd_nm","url_addr"]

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

@shared_task #셀러리 태스크 등록
def collect_hospital(): # 병원 목록 요약으로 병원 목록 수집
    codes = NonpayItem.objects.values_list("npay_cd", flat=True) #DB의 항목 코드 전부 943개
    seen = set() #지금까지 나온 병원 코드 (전체 병원 수 세기)
    for code in codes: # 항목 하나씩 
        rows = fetch_all("getNonPaymentItemHospList2",itemCd=code) #이 항목을 받는 병원 목록
        hospital = {} #이번 항목의 병원, ykiho로 중복 제거
        for r in rows : #병원 한줄 씩
            hospital[r["ykiho"]] = Hospital( #db저장전, 객체만
                ykiho=r["ykiho"], #병원 고유값 (pk,꼭 있어야함)
                yadm_nm=r["yadmNm"], #병원명 (있어야함)
                cl_cd=r.get("clCd") or "", #종별코드
                cl_cd_nm=r.get("clCdNm") or "", #종별이름
                sido_cd=r.get("sidoCd") or "", #시도 코드
                sido_cd_nm=r.get("sidoCdNm") or "", #시도 이름
                sggu_cd=r.get("sgguCd") or "", #시군구 코드
                sggu_cd_nm=r.get("sgguCdNm") or "" ,#시군구이름
                url_addr=r.get("urlAddr") or "" #비급여 안내 주소
             ) # 병원 객체 하나 끝
        Hospital.objects.bulk_create( #이번 항목의 병원들을 한 번에 저장 (A안 : 항목마다 저장)
            hospital.values(),#저장할 병원 객체
            update_conflicts=True,#이미 있는 병원은 에러 대신 덮어쓰기
            unique_fields=["ykiho"], #이미 존재함을 판단함
            update_fields=HOSPITAL_FIELDS, #덮어쓸 칸
        ) # 저장 끝
        seen.update(hospital)#이번 병원 코드들을 전체 집합에 추가
    logger.info("병원 %d곳 저장", len(seen))# 몇 곳 저장했는지 로그
    return len(seen)# 결과 병원 수 

@shared_task # 셀러리 태스크 등록
def collect_hospital_prices(): # 병원 목록 상세 API로 병원별 가격 수집
    known = set(NonpayItem.objects.values_list("npay_cd",flat=True))
    #DB에 있는 항목코드 전부 943개 
    #ponytail :  가격이 한 줄도 없는 병원만 부름 > 한도에 걸려 멈춰도 다음 날 이어서 받음. 이미 받은 병원의 가격은 갱신 X (Celery Beat 만들때 처리
    ykihos = Hospital.objects.filter(prices__isnull=True).values_list("ykiho",flat=True) # 가격 없는 병원 코드들
    saved = 0 # 저장한 가격 줄 수 (전체)
    skipped = set() #항목 목록에 없어서 건너뛴 코드
    for ykiho in ykihos: # 병원 하나씩
        rows = fetch_all("getNonPaymentItemHospDtlList",ykiho=ykiho)#이 병원의 가격표 전체
        prices = {} #이번 병원의 가격 줄, (sno, 적용개시일)로 중복 제거
        for r in rows: # 가격별 한 줄씩
            code = r ["npayCd"] #비급여 코드
            if code not in known: #항목 목록에 없는 코드면 (결정1과 같음)
                skipped.add(code)#기록만
                continue # 건너뜀
            adt_fr_dd = to_date(r["adtFrDd"])# 적용 개시일자 (중복 판단에도 사용)
            prices[(r["sno"],adt_fr_dd)] = HospitalPrice( #db저장전, 객체만 생성
                hospital_id=ykiho, #어느 병원인지(Hospital의 pk를 바로 넣음)
                item_id = code, # 어느 항목인지 (NonpayItem의 PK를 넣음)
                sno=int(r["sno"]), # 일련번호, 글자 > 숫자
                yadm_npay_cd_nm = r.get("yadmNpayCdNm") or "", #병원이 붙인 항목 이름, 없으면 ""
                cur_amt=int(r["curAmt"]), #현재 금액, 원본 숫자 그대로 (꼭있어야함)
                adt_fr_dd=adt_fr_dd, #적용개시일자
                adt_end_dd=to_date(r["adtEndDd"]),#적용종료일자(99991231=현재 유효)
            ) # 가격 객체 하나 끝
        HospitalPrice.objects.bulk_create(#이번 병원의 가격을 한번에 저장 (A안: 병원마다 저장)
            prices.values(), #저장할 가격 객체들
            update_conflicts=True, #이미 있는 줄이면 에러대신 덮어쓰기
            unique_fields=["hospital","sno","adt_fr_dd"], #모델의 uniq_hospital_price와 같은 기준 
            update_fields= ["item","yadm_npay_cd_nm","cur_amt","adt_end_dd"], #덮어쓸 칸
        )#저장 끝
        saved += len(prices) #이번 병원 줄 수를 전체에 더함
    if skipped: #건너뛴 코드가 있다면
        logger.warning("병원 가격 : 항목 목록에 없는 코드 %d개 건너뜀", len(skipped))#경고로 남김
    logger.info("병원 가격 %d줄 저장",saved)#몇 줄 저장됐는지
    return saved #결과는 저장한 가격 줄 수 