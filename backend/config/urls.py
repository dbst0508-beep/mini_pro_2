from django.contrib import admin #관리자 
from django.urls import path # 주소와 view 연결
from nonpay import views # views.py 불러옴

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/prices/', views.price_search), #api/price/?q=검색어 > price 함수로 연결
]
