from rest_framework import serializers #DRF 시리얼라이즈 부름
from .models import NonpayItem, PriceStat #모델 두 개 

GROUP_NAMES = {  # 그룹 코드 → 사람이 읽는 이름 (실제 DB 값 기준, 2026-12-11 확인)
    "cl": {  # 종별
        "All": "전체", "Usgh": "상급종합", "Gnhp": "종합병원", "Hosp": "병원",  # 전체, 상급종합, 종합병원, 병원
        "Recu": "요양병원", "Dety": "치과병원", "Cmdc": "한방병원",  # 요양, 치과, 한방
    },  # 종별 끝
    "sido": {  # 지역 (광주는 원본 응답에 없음)
        "All": "전국", "Sl": "서울", "Ps": "부산", "Tg": "대구", "Ich": "인천",  # 전국, 특별·광역시
        "Dj": "대전", "Usn": "울산", "Sj": "세종", "Kyg": "경기", "Kaw": "강원",  # 대전, 울산, 세종, 경기, 강원
        "Ccb": "충북", "Ccn": "충남", "Clb": "전북", "Cln": "전남",  # 충청, 전라
        "Ksb": "경북", "Ksn": "경남", "Chj": "제주",  # 경상, 제주
    },  # 지역 끝
}  # 이름표 끝


#통계 한 줄을 JSON으로 바꿈
class PriceStatSerializer(serializers.ModelSerializer):
    group_nm = serializers.SerializerMethodField() #모델에 없는 칸, get_group_nm 함수의 결과로 채움
    class Meta:#모델의 무슨 칸을 번역할지 적음
        model = PriceStat # 번역 모델
        fields = ["kind", "group_cd","group_nm","std_date", "prc_min", "prc_max", "prc_avg", "midd_avg"] #내보낼 칸, 금액은 계산 없이 DB값 그대로

    def get_group_nm(self, obj): #그룹 이름 칸을 채우는 함수, obj = 통계 한 줄 
        return GROUP_NAMES[obj.kind].get(obj.group_cd, obj.group_cd)
        #이름표에서 찾고, 없으면 코드를 그대로

class NonpayItemSerializer(serializers.ModelSerializer):#항목 하나와 그 항목의 통계 목록을 JSON으로 변환
    stats = serializers.SerializerMethodField()#통계 목록, 아래 get_stats가 이름표 순서로 정렬해서 채움
    class Meta: # 설정
        model = NonpayItem # 번역 모델
        fields =   ["npay_cd", "kor_nm", "mdiv_nm", "sdiv_nm", "dtl_div_nm", "adt_fr_dd", "stats"]  # 코드, 이름, 분류, 기준일(적용개시일자), 통계 목록
    def get_stats(self, obj): #stats 칸을 채우는 함수, obj = 항목 하나
        def position(s): # 통계 한 줄이 이름표에서 몇 번째인지
            codes = list(GROUP_NAMES[s.kind]) #그 구분(종별/지역)의 코드를 이름표에 적은 순서대로
            return codes.index(s.group_cd) if s.group_cd in codes else len(codes) # 이름표에 없는 코드는 맨 뒤
        rows = sorted(obj.stats.all(), key=position) #prefetch로 미리 가져온 통계를 이름표 순서대로 정렬
        return PriceStatSerializer(rows, many=True).data #정렬한 통계를 기존 양식대로 json으로 
    

