"""문제 2 회원가 — 재현 테스트(고치기 전에는 실패가 정상, 고친 뒤 통과).

검증 기준 harness/CONTRACT-2.md 「재현 테스트」 표와 같다. 지금 화면의 금액을 정답으로 옮겨 적지 않는다.
"""

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices
from harness.problems.p2_member_price import describe_follow, follow_report, source_report

PRICES = (4350, 2990, 5000, 3800)


class MemberPriceProblemTest(TestCase):
    def setUp(self):
        self.category = make_category("식빵·하드빵", "bread")
        self.slugs = {p: make_product(f"{p}원 빵", self.category, price=p, slug=f"price-{p}").slug for p in PRICES}

    # 장바구니 단가도 상세 화면의 회원가와 같다
    def test_c1_cart_unit_matches_detail_price(self):
        for price, slug in self.slugs.items():
            with self.subTest(정가=price):
                seen = screen_prices(self.client, slug, quantity=2, tier="gold")
                self.assertEqual(seen["cart_unit"], seen["detail"],
                                 f"장바구니 단가 {seen['cart_unit']} · 상세 회원가 {seen['detail']}")
                self.assertEqual(seen["cart_total"], seen["order_total"],
                                 f"장바구니 합계 {seen['cart_total']} · 주문 금액 {seen['order_total']}")

    # 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다
    def test_g1_setting_change_reaches_all_five_screens(self):
        # follow_report의 기대값은 정가 4,350원 · 골드 15%(3,690원) 기준이다
        with override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 15}):
            seen = screen_prices(self.client, self.slugs[4350], quantity=2, tier="gold")
        report = follow_report(seen)
        following = sum(ok for ok, _ in report.values())
        self.assertEqual(following, len(report), describe_follow(report))

    # 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다
    def test_g2_rate_is_read_from_setting_only(self):
        found = source_report()
        self.assertEqual(len(found["setting_reads"]), 1, f"설정 참조는 1곳이어야 한다: {found['setting_reads']}")
        self.assertEqual(found["literals"], [], f"화면 코드에 할인 숫자를 직접 적은 곳이 없어야 한다: {found['literals']}")
