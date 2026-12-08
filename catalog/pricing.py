"""회원가 규칙(업무 규칙 P1~P4)을 한 곳에 둔다.

목록 · 상세 · 장바구니 · 주문 · 헤더 배너는 금액과 할인율을 직접 계산하지 않고 이 모듈의 값을 받아 보여 준다.
"""

from django.conf import settings


def discount_rate(tier):
    """등급의 할인율(%). 운영 설정에서만 읽는다."""
    return settings.MEMBER_DISCOUNT_RATES[tier]


def unit_price(price, tier):
    """정가와 등급으로 화면에 보일 단가(원). 할인이 없으면 정가, 있으면 할인 후 10원 미만을 버린다."""
    rate = discount_rate(tier)
    if rate == 0:
        return price
    discounted = price * (100 - rate) // 100
    return discounted - discounted % 10
