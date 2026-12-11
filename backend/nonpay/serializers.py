from rest_framework import serializers #DRF 시리얼라이즈 부름
from .models import NonpayItem, PriceStat #모델 두 개 

#통계 한 줄을 JSON으로 바꿈
class PriceStatSerializer(serializers.ModelSerializer):
    class Meta:#모델의 무슨 칸을 번역할지 적음
        model = PriceStat # 번역 모델
        fields = ["kind", "group_cd", "std_date", "prc_min", "prc_max", "prc_avg", "midd_avg"] #내보낼 칸, 금액은 계산 없이 DB값 그대로

class NonpayItemSerializer(serializers.ModelSerializer):#항목 하나와 그 항목의 통계 목록을 JSON으로 변환
    stats = PriceStatSerializer(many=True, read_only = True)
    # 모델.py의 related_name = "stats"로 이 항목 통계에 여러줄, 읽기 전용
    class Meta: # 설정
        model = NonpayItem # 번역 모델
        fields =   ["npay_cd", "kor_nm", "mdiv_nm", "sdiv_nm", "dtl_div_nm", "adt_fr_dd", "stats"]  # 코드, 이름, 분류, 기준일(적용개시일자), 통계 목록
        
