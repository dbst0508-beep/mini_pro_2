from .serializers import PriceStatSerializer 
#Django 테스트 기본 클래스 (DB를 깨끗하게 되돌려 줌)
from django.test import TestCase,SimpleTestCase, override_settings #DB 사용 테스트, DB안쓰는 테스트, 설정값 잠시 바꿈
from datetime import date # 날짜 값을 만들기 위함
#DB 규칙 (중복 금지)를 어겼을 때 나는 에러
from django.db import IntegrityError
#테스트할 모델 불러오기
from .models import Hospital, HospitalPrice, NonpayItem,PriceStat 
from .tasks import collect_items,save_stats,collect_hospital,collect_hospital_prices #테스트할 task 
from .hira import fetch_all # 테스트할 API 호출 함수
from unittest import mock #진짜 함수를 가짜로 바꿔끼워줌
import requests #가짜 LLM이 네트워크 오류 흉내용

#HospitalPrice의 중복 금지 규칙
class HospitalPriceUniqueTest(TestCase):
    def setUp(self):  #각 테스트 직전 매번 실행되는 준비 함수
        self.hospital = Hospital.objects.create( #테스트용 병원 생성
            ykiho = "TEST_YKIHO", #암호화 값 대신 테스트용 값
            yadm_nm = "중앙대학교병원", # 병원명
            cl_cd = "01", cl_cd_nm = "상급종합", #종별
            sido_cd="110000", sido_cd_nm = "서울", #시도
            sggu_cd = "110008", sggu_cd_nm="동작구" #시군구
        ) # 병원 생성 완료
        self.item = NonpayItem.objects.create ( #테스트용 항목 생성
            npay_cd = "UM608F310", #PFM 크라운 코드
            kor_nm = "치과의 보철료/크라운/PFM",#항목 이름
            adt_fr_dd = date(2026, 9, 3), #적용개시일자
            adt_end_dd = date(9999, 12,31) #적용종료일자
        )

    def make_price(self, sno, amt): #가격 한 줄을 만드는 함수
        return HospitalPrice.objects.create( #가격 한줄 저장
            #같은 병원 같은 항목
            hospital = self.hospital, item=self.item, 
            #일련번호와 금액은 인자로
            sno = sno , cur_amt=amt, 
            #같은 적용 기간
            adt_fr_dd=date(2026, 9, 3), adt_end_dd = date(9999, 12, 31),
        )
    #테스트 1: 구치부 전치부처럼 sno만 다르면 둘 다 저장돼야함
    def test_same_item_different_sno_both_saved(self):
        #PFM 구치부 600,000원
        self.make_price(1248,600000)
        #PFM 전치부 650,000
        self.make_price(1247, 650000)
        # 두 줄 모두 저장됐는지 확인
        self.assertEqual(HospitalPrice.objects.count(),2)

    #테스트 2 : 병원 sno 적용 개시일자가 같으면 거부 돼야함
    def test_same_hospital_sno_date_rejected(self):
        #첫번째 저장은 성공
        self.make_price(1248, 600000)
        #이 블록 안에서 IntegrityError가 나야 통과
        with self.assertRaises(IntegrityError):
        #똑같은 조합으로 한번 더 저장 시도 > DB에서 막혀야함 
            self.make_price(1248, 600000)

FAKE_ITEMS = [
    { # 태그가 있는 항목
        "npayCd": "HE1130000", "npayKorNm": "MRI/척추",  # 코드, 이름
        "npayMdivCd": "1032A", "npayMdivCdNm": "MRI-기본검사",  # 중분류
        "adtFrDd": "20180402", "adtEndDd": "99991231",  # 적용 기간
    },
    {  # 분류, 설명 태그가 빠진 항목 (실제로 cmmtTxt는 안 왔음)
        "npayCd": "UW608F310", "npayKorNm": "PFM 크라운",  # 코드, 이름만
        "adtFrDd": "20200101", "adtEndDd": "99991231",  # 적용 기간

    },
]
#항목 수집 task 테스트 테스트 하는 동안만 tasks.py 안 fetch_all을 "FAKE_ITEMS로 돌려주는 가짜로 바꿈"
class CollectItemsTest(TestCase):  
    @mock.patch("nonpay.tasks.fetch_all", return_value=FAKE_ITEMS)
    def test_saves_items_and_rerun_does_not_duplicate(self,fake_fetch): #fake_fetch 끼워넣은 가짜
        self.assertEqual(collect_items(),2)#첫 실행: 2건 저장했다고 돌려줘야함
        collect_items() # 같은 응답으로 한 번 더 실행 (매일 돌리니까)
        self.assertEqual(NonpayItem.objects.count(),2)#DB는 2줄 그대로 (덮어쓰기)

        mri = NonpayItem.objects.get(npay_cd="HE1130000")#저장된 MRI 항목 꺼내기
        self.assertEqual(mri.adt_fr_dd,date(2018, 4, 2))# "20180402" > 날짜로 바꼇는지
        self.assertEqual(mri.adt_end_dd,date(9999, 12, 31))#99991231도 그대로 날짜로

        crown = NonpayItem.objects.get(npay_cd="UW608F310")#태그가 빠졋던 항목
        self.assertEqual(crown.mdiv_nm,"")#빠진 태그는 None이 아닌 문자열
        fake_fetch.assert_called_with("getNonPaymentItemCodeList2")#올바른 이름으로 불렀는지

FAKE_STATS = [ #가짜 지역 통계 응답 : 항목 1개 , 서울 sl, 금액 4칸 가로형
    {
        "npayCd": "HE1130000", "stdDate": "20240101",  # 항목 코드, 기준일
        "prcMinSl": "300000", "prcMaxSl": "800000",  # 서울 최소, 최대
        "prcAvgSl": "500000", "middAvgSl": "450000",  # 서울 평균, 중간
    },
]

class SaveStatsTest(TestCase): # 통계 저장 테스트
    def setUp(self): #각 테스트 전 통계가 연결될 항목을 DB에 먼저 생성
        NonpayItem.objects.create(
            npay_cd = "HE1130000", kor_nm = "MRI/척추", # 코드, 이름
            adt_fr_dd= date(2018, 4, 2), adt_end_dd=date(9999,12,31), #적용기간
        )
    #가짜 응답으로 바꿈
    @mock.patch("nonpay.tasks.fetch_all",return_value=FAKE_STATS)
    def test_wide_row_becomes_long_row_with_all_four_amounts(self,fake_fetch):
        self.assertEqual(save_stats("getNonPaymentItemSidoCdList","sido"),1) #가로 1줄 > 세로 1줄
        stat = PriceStat.objects.get() #저장된 줄 하나 꺼내기 (1줄이 아니면 에러)
        self.assertEqual(stat.item_id,"HE1130000")#어느 항목인지
        self.assertEqual(stat.kind,"sido") #구분
        self.assertEqual(stat.group_cd,"Sl") #prcMinsl에서 prcmin을 잘라낸 나머지
        self.assertEqual(stat.std_date, date(2024, 1, 1))# 기준일이 날짜로 

        #금액 4칸이 전부 들어갔는지 
        self.assertEqual(
            (stat.prc_min, stat.prc_max, stat.prc_avg, stat.midd_avg),  # 저장된 4칸을 묶어서
            (300000, 800000, 500000, 450000),  # 기대값 4개와 한 번에 비교
        )
    #0,빈 값, 빠진 태크, 항목 목록에 없는 코드가 섞인 가짜 응답으로 바꿈
    @mock.patch("nonpay.tasks.fetch_all",return_value=[{
        "npayCd": "HE1130000", "stdDate":"20240101",#DB에 있는 항목, 코드, 기준일
        "prcMinSl": "0",#최소금액 0> 데이터 없음이라 null
        "prcMaxSl":"800000",#최대 금액은 정상 숫자 > 그대로 저장
        "prcAvgSl":""#태그는 있는데 값이 빔 >Null 
        #middAvgSl 태그는 일부러 제외 > 아예 없는 칸도 null남는지 확인
    },
    {
        "npayCd":"XX0000000", "stdDate": "20240101", #항목에 없는 코드
        "prcMinSl":"100000", #값이 있어도 저장되면 안 됨
    },
    ])
    def test_zero_or_missong_amount_is_null_and_unknown_code_skipped(self,fake_fetch):
        #경고 로그가 nonpay.tasks 로거에서 warning으로 나오는지 잡아냄
        with self.assertLogs("nonpay.tasks",level="WARNING") as logs:
            saved = save_stats("getNonPaymentItemSidoCdList","sido")#통계 저장 실행
            self.assertEqual(saved,1)#알려진 코드 1줄만 세로형 저장
            self.assertEqual(PriceStat.objects.count(),1)#DB에도 1줄 뿐
            self.assertIn("1개 건너뜀",logs.output[0])#건너뛴 코드 1개가 로그에 남았는지
            stat = PriceStat.objects.get()#저장된 한 줄 꺼내기
            #금액 4칸: 0 > None, 정상 > 숫자, 빈 값 > none, 빠진 태그 > none
            self.assertEqual(
                (stat.prc_min, stat.prc_max, stat.prc_avg,stat.midd_avg),#저장된 4칸 묶음
                (None, 800000, None, None) # 기대값과 한 번에 비교
            )
    #같은 항목, 구분, 그룹, 기준일이면 DB가 두 번째 저장을 거부해야함
    def test_same_item_kind_group_date_rejectes(self):
        #첫 번째 저장은 성공 (서울 그룹, 2024-01-01 기준)
        PriceStat.objects.create(item_id = "HE1130000", kind="sido",group_cd="Sl", std_date=date(2024,1,1))
        #이 블록 안에서 IntegrityError가 나야 통과
        with self.assertRaises(IntegrityError):
            #금액만 다르고 네 칸 조합은 똑같음 > uniq_price_stat 규칙에 막혀야함
            PriceStat.objects.create(item_id="HE1130000",kind="sido",group_cd = "Sl",std_date=date(2024,1,1), prc_min = 100000)

#심평원이 "정상 아님" 결과 코드를 보냈을 때의 가짜 응답 (실제 에러 응답 모양)
FAKE_ERROR_XML = b"""<response>
<header><resultCode>30</resultCode><resultMsg>SERVICE KEY IS NOT REGISTERED ERROR.</resultMsg></header>
</response>"""

class FetchAllErrorTest(SimpleTestCase): #DB를 사용하지 않는 테스트
    #진짜 인증 키 대신 가짜 인증 키 비어있음 요청 전에 stop
    @override_settings(DATA_GO_KR_API_KEY = "fake-key")
    #hira.py 안 request.get 을 가짜로 > 인터넷 요청이 나가지 않음
    @mock.patch("nonpay.hira.requests.get")
    def test_error_result_code_raises(self, fake_get):
        fake_get.return_value.status_code = 200 # 응답을 정상으로 보이게끔
        fake_get.return_value.content = FAKE_ERROR_XML #내용에는 결과 코드30 

        #이 블록에서 RUNTIMEERROR가 나야 통과
        with self.assertRaises(RuntimeError) as ctx:
            fetch_all("getNonPaymentItemCodeList2") #항목 목록 요청 시도
        self.assertIn("30", str(ctx.exception))# 에러 문장에 결과 코드 30이 들어있는지
FAKE_HOSPITALS = {
    "HE1130000": [ # MRI 항목을 하는 병원들
        { # 병원 A : 모든 칸이 있음
            "ykiho": "YKIHO_A", "yadmNm": "중앙대학교병원", # 병원 코드, 병원명
            "clCd": "01", "clCdNm": "상급종합", # 종별
            "sidoCd": "110000", "sidoCdNm": "서울", # 시도
            "sgguCd": "110008", "sgguCdNm": "동작구", # 시군구
            "urlAddr": "http://example.com", # 비급여 안내 주소
        },
    ],
    "UW608F310": [ # 크라운 항목을 하는 병원들
        { # 병원 A가 또 나옴 > DB에는 한 줄만 남아야 함
            "ykiho": "YKIHO_A", "yadmNm": "중앙대학교병원", # 같은 병원
            "clCd": "01", "clCdNm": "상급종합", # 종별
            "sidoCd": "110000", "sidoCdNm": "서울", # 시도
            "sgguCd": "110008", "sgguCdNm": "동작구", # 시군구
            "urlAddr": "http://example.com", # 주소
        },
        { # 병원 B : urlAddr 태그가 빠짐 > ""로 저장돼야 함
            "ykiho": "YKIHO_B", "yadmNm": "경희대학교병원", # 병원 코드, 병원명
            "clCd": "01", "clCdNm": "상급종합", # 종별
            "sidoCd": "110000", "sidoCdNm": "서울", # 시도
            "sgguCd": "110007", "sgguCdNm": "동대문구", # 시군구
        },
    ],
}

def fake_hosp_fetch(operation, itemCd): #가짜 fetch_all : 받은 항목코드에 맞는 병원 목록을 돌려줌
    return FAKE_HOSPITALS[itemCd] # 딕셔너리에서 그 코드의 목록 꺼내기
class CollectHospitalTest(TestCase): #병원 목록 수집 테스트
    def setUp(self): #각 테스트 전에 항목 2개를 DB에 미리 생성 (태스트가 이 코드들로 API를 부름)
        for code in FAKE_HOSPITALS: # 가짜 목록의 항목 코드 2개
            NonpayItem.objects.create(#항목 저장
                npay_cd=code, kor_nm="테스트 항목", #코드, 이름
                adt_fr_dd = date (2018,4,2),adt_end_dd=date(9999, 12, 31), #적용기간
            ) # 항목하나 끝
    #fetch_all 을 가짜로 바꿈, 불릴때마다 fake_hosp_fetch가  대신 실행됨
    @mock.patch("nonpay.tasks.fetch_all", side_effect=fake_hosp_fetch)
    def test_same_hospital_in_two_items_saved_once(self, fake_fetch):
        self.assertEqual(collect_hospital(),2)#병원 A,B >2곳이라고 돌려줘야함
        collect_hospital() #한번 더 실행 (매일 돌려도 늘어나면 안 됨)
        self.assertEqual(Hospital.objects.count(),2)#DB에도 2줄 그대로

        a=Hospital.objects.get(ykiho="YKIHO_A")#병원 A 꺼내기
        self.assertEqual(a.yadm_nm,"중앙대학교병원")#병원명이 잘 들어갔는지
        self.assertEqual(a.sggu_cd_nm,"동작구")#시군구 이름까지 들어갔는지

        b= Hospital.objects.get(ykiho="YKIHO_B")# 병원 B꺼내기
        self.assertEqual(b.url_addr,"")#빠진 태그는 None이 아닌 빈 문자열
        #항목 코드마다 올바른 이름, itemCd로 불렀는지
        fake_fetch.assert_any_call("getNonPaymentItemHospList2",itemCd="UW608F310")

#가짜 병원 상세 응답 : 병원 A의 가격표 (병원 B는 이미 가격이 있어서 불리면 안 됨)
FAKE_PRICES = {
    "YKIHO_A": [ # 병원 A의 가격 줄들
        { # 같은 크라운 코드, 구치부
            "npayCd": "UW608F310", "sno": "1248", # 항목 코드, 일련번호
            "yadmNpayCdNm": "PFM(구치부)", "curAmt": "600000", # 병원이 붙인 이름, 금액
            "adtFrDd": "20260903", "adtEndDd": "99991231", # 적용 기간
        },
        { # 같은 크라운 코드, 전치부 (sno만 다름 > 따로 저장돼야 함)
            "npayCd": "UW608F310", "sno": "1247", # 항목 코드, 다른 일련번호
            "yadmNpayCdNm": "PFM(전치부)", "curAmt": "650000", # 병원이 붙인 이름, 금액
            "adtFrDd": "20260903", "adtEndDd": "99991231", # 적용 기간
        },
        { # 항목 목록에 없는 코드 > 건너뛰어야 함
            "npayCd": "XX0000000", "sno": "1", "curAmt": "100000", # 코드, 일련번호, 금액
            "adtFrDd": "20260903", "adtEndDd": "99991231", # 적용 기간
        },
    ],
}

def fake_price_fetch(operation,ykiho): #가짜 fetch_all : 받은 병원 코드에 맞는 가격표를 돌림
    return FAKE_PRICES[ykiho]#병원B가 불리면 keyError > 테스트 실패

class CollectHospitalPriceTest(TestCase):#병원 가격 수집 테스트
    def setUp(self): #각 테스트 전 항목 1개, 병원 2곳, 병원 B의 가격 1줄을 미리 만듦
        NonpayItem.objects.create( #크라운 항목
            npay_cd ="UW608F310", kor_nm = "PFM 크라운",#코드,이름
            adt_fr_dd=date(2026,9,3), adt_end_dd=date(9999,12,31),#적용기간
        ) #항목 끝
        Hospital.objects.create(ykiho="YKIHO_A",yadm_nm="중앙대학교병원")#병원 A : 가격 X > 불려야함
        b = Hospital.objects.create(ykiho="YKIHO_B",yadm_nm="경희대학교병원") #병원 B
        HospitalPrice.objects.create(#병원B는 이미 가격 1줄 있음 > 불리면 안됨
            hospital=b, item_id="UW608F310", sno=1, cur_amt=700000,#병원,항목,일련번호,금액
            adt_fr_dd=date(2026,9,3),adt_end_dd=date(9999,12,31),#적용기간
            ) # 가격 끝
    #fetch_all을 가짜로 바꿈, 불릴 때마다 fake_price_fetch가 대신 실행됨
    @mock.patch("nonpay.tasks.fetch_all", side_effect=fake_price_fetch)
    def test_saves_prices_skips_unknown_and_hospitals_with_prices(self, fake_fetch):
        #경고 로그가 nonpay.tasks 로거에서 WARNING으로 나오는지 잡아냄
        with self.assertLogs("nonpay.tasks", level="WARNING") as logs:
            self.assertEqual(collect_hospital_prices(), 2) # 병원 A의 크라운 2줄만 저장 (없는 코드 1줄 제외)
        self.assertIn("1개 건너뜀", logs.output[0]) # 건너뛴 코드 1개가 로그에 남았는지
        #병원 A만 정확한 이름으로 딱 한 번 불렀는지 (병원 B는 안 불림)
        fake_fetch.assert_called_once_with("getNonPaymentItemHospDtlList", ykiho="YKIHO_A")

        back = HospitalPrice.objects.get(hospital_id="YKIHO_A", sno=1248) # 구치부 줄 꺼내기
        self.assertEqual(back.cur_amt, 600000) # 금액이 원본 숫자 그대로인지
        self.assertEqual(back.yadm_npay_cd_nm, "PFM(구치부)") # 병원이 붙인 이름
        self.assertEqual(back.adt_end_dd, date(9999, 12, 31)) # "99991231" > 날짜로 바뀌었는지

        collect_hospital_prices() # 한 번 더 실행 > 이제 A도 가격이 있으니 아무도 안 불림
        self.assertEqual(fake_fetch.call_count, 1) # 호출 횟수는 처음 1번 그대로
        self.assertEqual(HospitalPrice.objects.count(), 3) # A 2줄 + B 1줄, 늘어나지 않음

class  PriceSearchApiTest(TestCase): # 검색 api 테스트
    def setUp(self): # 각 테스트 전 항목 1개 통계 1줄을 DB에 만듬
        NonpayItem.objects.create( #항목 만들기
            npay_cd = "HE1130000", kor_nm = "MRI/척추",#코드, 이름 (대문자 MRI)
            adt_fr_dd = date(2018,4,2), adt_end_dd=date(9999, 12,31),#적용기간
        ) # 항목 끝
        PriceStat.objects.create( #위 항목의 통계 한 줄
            item_id = "HE1130000", kind = "sido", group_cd = "Sl",std_date =date(2024, 1, 1), #항목, 지역, 서울, 기준일
            prc_min = None , prc_max = 800000, prc_avg = 500000, midd_avg = 450000, #최소값은 데이터 없음 (null)
        ) #통계 끝
        patcher = mock.patch("nonpay.llm.ask_llm", return_value="")  # 진짜 Gemini 대신 가짜 함수를 끼움   
        self.fake_llm = patcher.start()  # 가짜 끼우기 시작, 각 테스트에서 답을 바꿀 수 있게 저장
        self.addCleanup(patcher.stop)  # 테스트가 끝나면 원래 함수로 되돌림

    def test_found_item_returns_db_values_as_is(self): #찾으면 DB 숫자가 그대로 표시
        res = self.client.get("/api/prices/", {"q":"mri"})#소문자로 검색 > 대문자 무시
        self.assertEqual(res.status_code, 200) #정상응답
        body = res.json()#응답 json을 dict로
        self.assertEqual(body["message"], "") #찾았으니 빈 메세지
        self.assertEqual(body["source"], "건강보험심사평가원 비급여진료비 정보 (공공데이터포털)") #출처가 붙었는지
        self.assertEqual(body["basis"],"병원급 이상 기준") #기준 문구가 붙었는지
        item = body["items"][0] #찾은 첫 항목
        self.assertEqual(item["adt_fr_dd"],"2018-04-02")#기준일이 글자로
        stat = item["stats"][0]# 그 항목의 통계한줄
        self.assertEqual( #금액 4칸을 한 번에 비교
            (stat["prc_min"], stat["prc_max"], stat["prc_avg"], stat["midd_avg"]), #응답 4칸
            (None,800000,500000,450000), #DB에 넣은 값 그대로 
        ) # 비교 끝
        self.assertEqual(stat["group_nm"],"서울")

    def test_no_match_says_no_data(self): #못 찾으면 추정하지 않고"데이터에 없음"
        res = self.client.get("/api/prices/",{"q":"없는 항목"})#DB에 없는 검색어
        self.assertEqual(res.status_code,200)#요청 자체는 정상
        self.assertEqual(res.json()["items"],[])#항목 0개
        self.assertEqual(res.json()["message"],"데이터에 없음")#안내문구
        self.fake_llm.assert_not_called()  # 데이터가 없으면 LLM을 부르지 않음 (근거 없이 쓰지 않게)

    def test_blank_query_is_400(self): #검색어가 공백뿐이면 거절
        res = self.client.get("/api/prices/",{"q": "  "}) #공백만 보냄 > strip 후 빈 글자
        self.assertEqual(res.status_code,400) # 잘못된 요청 
    def test_unknown_group_code_shown_as_is(self): #이름표에 없는 코드는 지어내지 않고 코드 그대로
        stat = PriceStat(item_id="HE1130000",kind = "sido", group_cd="Kw", std_date = date(2024, 1, 1))#DB에 저장하지 않은 통계 객체
        self.assertEqual(PriceStatSerializer(stat).data["group_nm"],"Kw") #이름 대신 코드로 
        
    def test_items_without_stats_are_hidden(self):  # 통계 없는 분류(폴더) 항목은 결과에서 빠짐
        NonpayItem.objects.create(  # 가격 없는 분류 항목 하나 더
            npay_cd="1032A", kor_nm="MRI-기본검사",  # 이름에 MRI가 들어가지만 통계 없음
            adt_fr_dd=date(2024, 11, 26), adt_end_dd=date(9999, 12, 31),  # 적용기간
        )  # 항목 끝
        res = self.client.get("/api/prices/", {"q": "mri"})  # 두 항목 모두 이름에 MRI가 있음
        self.assertEqual([i["npay_cd"] for i in res.json()["items"]], ["HE1130000"])  # 통계 있는 항목만 남음

    def test_stats_follow_name_table_order(self):  # 표 줄 순서가 이름표 순서 (가격 순 아님)
        PriceStat.objects.create(  # setUp의 서울(Sl)보다 나중에 전국(All)을 저장
            item_id="HE1130000", kind="sido", group_cd="All", std_date=date(2024, 1, 1), prc_max=900000,  # 전국 통계
        )  # 통계 끝
        res = self.client.get("/api/prices/", {"q": "mri"})  # 검색
        self.assertEqual([s["group_cd"] for s in res.json()["items"][0]["stats"]], ["All", "Sl"])  # 저장 순서와 상관없이 전국이 먼저

    def add_total_stat(self):  # 종별 '전체' 통계 한 줄 추가 (explain이 LLM에 보내는 줄)
        PriceStat.objects.create(  # 통계 만들기
            item_id="HE1130000", kind="cl", group_cd="All", std_date=date(2024, 1, 1),  # 항목, 종별, 전체, 기준일
            prc_min=300000, prc_max=800000, prc_avg=500000, midd_avg=450000,  # 금액 4칸
        )  # 통계 끝

    def test_explanation_and_ai_notice_added(self):  # LLM 설명과 "AI가 생성한 답변"이 응답에 붙음
        self.add_total_stat()  # LLM에 보낼 통계 준비
        self.fake_llm.return_value = "검사 비용은 병원마다 차이가 큽니다."  # 가짜 LLM의 답 (숫자 없음)
        body = self.client.get("/api/prices/", {"q": "mri"}).json()  # 검색하고 응답을 dict로
        self.assertEqual(body["explanation"], "검사 비용은 병원마다 차이가 큽니다.")  # 설명 문장이 그대로 들어감
        self.assertEqual(body["ai_notice"], "AI가 생성한 답변")  # AI 표시가 붙음
        self.assertIn("최대 800000", self.fake_llm.call_args.args[0])  # LLM에 보낸 질문에 DB 값이 그대로 들어감

    def test_llm_failure_still_returns_prices(self):  # LLM이 실패해도 가격 표는 나옴
        self.add_total_stat()  # LLM에 보낼 통계 준비
        self.fake_llm.side_effect = requests.RequestException("429 한도 초과")  # 가짜 LLM이 네트워크 오류를 냄
        with self.assertLogs("nonpay.llm", "WARNING"):  # 실패 로그가 남는지 확인 (테스트 화면에 로그가 섞이지도 않음)
            res = self.client.get("/api/prices/", {"q": "mri"})  # 검색
        self.assertEqual(res.status_code, 200)  # 500이 아니라 정상 응답
        self.assertEqual(res.json()["explanation"], "")  # 설명만 빠짐
        self.assertEqual(len(res.json()["items"]), 1)  # 가격 항목은 그대로 있음

    def test_answer_with_number_is_dropped(self):  # LLM 답에 숫자가 섞이면 버림
        self.add_total_stat()  # LLM에 보낼 통계 준비
        self.fake_llm.return_value = "최대 80만 원입니다."  # 규칙을 어기고 숫자를 쓴 답
        with self.assertLogs("nonpay.llm", "WARNING"):  # 버렸다는 로그가 남는지 확인
            body = self.client.get("/api/prices/", {"q": "mri"}).json()  # 검색
        self.assertEqual(body["explanation"], "")  # 숫자 섞인 답은 응답에 안 들어감