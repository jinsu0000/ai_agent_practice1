"""문제 2 회원가 — 회귀 테스트(지킬 기능: 고치기 전후 모두 통과).

맞다고 볼 금액은 업무 규칙(docs/rules-2.md)으로 손계산한 값이다. 코드와 같은 수식으로 다시 계산하지 않는다.
검증 기준 harness/CONTRACT-2.md 「지킬 기능」 표와 같다. 화면에 보이는 금액 글자로만 확인한다(seam = 화면).
"""

import re

from django.conf import settings
from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from catalog.tests.pages import read_rows
from catalog.tests.pricing_flow import screen_prices, set_tier

# 정가 → 골드 10% 회원가(P2: 정가 × 90 ÷ 100, 10원 미만 버림). 끝자리가 남는 값과 남지 않는 값을 섞었다.
GOLD_10 = {
    4350: 3910,  # 3,915 → 버림
    2990: 2690,  # 2,691 → 버림
    5000: 4500,  # 끝자리 없음
    3800: 3420,  # 끝자리 없음
}


def won(amount):
    return f"{amount:,}원"


def to_int(text):
    return int(text.replace(",", "").replace("원", ""))


class PricingFeatureTest(TestCase):
    def setUp(self):
        self.category = make_category("식빵·하드빵", "bread")
        self.slugs = {}
        for price in GOLD_10:
            self.slugs[price] = make_product(f"{price}원 빵", self.category, price=price, slug=f"price-{price}").slug

    # 일반 등급에는 모든 화면에서 정가가 보인다
    def test_p1_basic_tier_sees_list_price_everywhere(self):
        for price, slug in self.slugs.items():
            with self.subTest(정가=price):
                seen = screen_prices(self.client, slug, quantity=2, tier="basic")
                for screen in ("list", "detail", "cart_unit", "order_unit"):
                    self.assertEqual(seen[screen], won(price), f"일반 등급 {screen} 화면에 정가 {won(price)}가 보여야 하는데 {seen[screen]}")
                self.assertEqual(seen["banner"], "", "일반 등급에는 할인 배너가 없어야 한다")

    # 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다
    def test_p2_gold_price_is_discounted_and_floored(self):
        for price, slug in self.slugs.items():
            with self.subTest(정가=price):
                seen = screen_prices(self.client, slug, quantity=2, tier="gold")
                expected = won(GOLD_10[price])
                for screen in ("list", "detail", "order_unit"):
                    self.assertEqual(seen[screen], expected, f"정가 {won(price)}의 골드 회원가는 {expected}인데 {screen} 화면에 {seen[screen]}")

    # 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다
    def test_p3_line_total_and_cart_total(self):
        set_tier(self.client, "gold")
        self.client.post("/cart/clear/")
        self.client.post(f"/cart/add/{self.slugs[4350]}/", {"quantity": 1})
        self.client.post(f"/cart/add/{self.slugs[2990]}/", {"quantity": 2})
        html = self.client.get("/cart/").content.decode("utf-8")
        rows = read_rows(html.replace("<tr data-line=", "<tr data-product="))
        self.assertEqual(len(rows), 2, "서로 다른 상품 둘이 장바구니에 보여야 한다")

        quantities = {self.slugs[4350]: 1, self.slugs[2990]: 2}
        lines = []
        for row in rows:
            line = to_int(row["unit_price"]) * quantities[row["slug"]]
            self.assertEqual(row["line_total"], won(line), f"줄 금액은 표시 단가 {row['unit_price']} × 수량 {quantities[row['slug']]} = {won(line)}여야 한다")
            lines.append(line)
        total = re.search(r'id="cart-total"[^>]*>(.*?)</', html, flags=re.S).group(1)
        self.assertEqual(" ".join(re.sub(r"<[^>]+>", "", total).split()), won(sum(lines)), "합계는 줄 금액의 합이어야 한다")

    # 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다
    def test_p4_banner_shows_applied_rate(self):
        slug = self.slugs[5000]
        rate = settings.MEMBER_DISCOUNT_RATES["gold"]
        gold = screen_prices(self.client, slug, quantity=1, tier="gold")
        self.assertEqual(gold["banner"], f"골드 회원 {rate}% 할인")
        by_rate = {10: 4500, 15: 4250}  # 정가 5,000원의 규칙 계산값(손계산)
        self.assertEqual(gold["list"], won(by_rate[rate]), "배너의 할인율과 실제 회원가의 할인율이 같아야 한다")
        basic = screen_prices(self.client, slug, quantity=1, tier="basic")
        self.assertEqual(basic["banner"], "", "일반 등급에는 배너가 보이지 않는다")
