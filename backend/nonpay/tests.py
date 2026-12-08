#Django 테스트 기본 클래스 (DB를 깨끗하게 되돌려 줌)
from django.test import TestCase,SimpleTestCase, override_settings #DB 사용 테스트, DB안쓰는 테스트, 설정값 잠시 바꿈
from datetime import date # 날짜 값을 만들기 위함
#DB 규칙 (중복 금지)를 어겼을 때 나는 에러
from django.db import IntegrityError
#테스트할 모델 불러오기
from .models import Hospital, HospitalPrice, NonpayItem,PriceStat 
from .tasks import collect_items,save_stats #테스트할 task 
from .hira import fetch_all # 테스트할 API 호출 함수
from unittest import mock #진짜 함수를 가짜로 바꿔끼워줌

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

