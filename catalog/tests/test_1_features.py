"""문제 1 상품 목록 — 회귀 테스트(지킬 기능: 고치기 전후 모두 통과).

맞다고 볼 값은 업무 규칙(docs/rules-1.md)으로 계산한 값이다. 검증 기준 harness/CONTRACT-1.md 「지킬 기능」 표와 같다.
"""

import re

from django.test import TestCase

from catalog.models import Review, Stock
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import by_name, names, read_rows

DETAIL_RATING = re.compile(r'<h2>리뷰 <span class="muted">(.*?)</span></h2>')


def list_rows(client, url="/products/"):
    return by_name(read_rows(client.get(url).content))


def detail_rating(client, product):
    html = client.get(f"/products/{product.slug}/").content.decode("utf-8")
    match = DETAIL_RATING.search(html)
    return match.group(1).strip() if match else None


class ProductListFeatureTest(TestCase):
    # 판매 중인 상품만 목록에 보인다
    def test_r1_only_active_products_listed(self):
        cake = make_category("케이크", "cake", display_order=1)
        for name in ["가 빵", "나 빵", "다 빵"]:
            make_product(name, cake)
        make_product("라 빵", cake, is_active=False)

        rows = read_rows(self.client.get("/products/").content)

        self.assertEqual(len(rows), 3, f"판매 중 3개 + 판매 중지 1개 → 3줄이어야 하는데 {len(rows)}줄")
        self.assertNotIn("라 빵", names(rows), "판매 중지 상품 「라 빵」이 목록에 보인다")

    # 종류 순서대로, 같은 종류 안에서는 상품명 가나다순으로 나열한다
    def test_r2_sorted_by_category_order_then_name(self):
        bread = make_category("식빵", "bread", display_order=2)
        cake = make_category("케이크", "cake", display_order=1)
        make_product("우유 식빵", bread)
        make_product("호두 롤", cake)
        make_product("녹차 롤", cake)

        rows = read_rows(self.client.get("/products/").content)

        self.assertEqual(names(rows), ["녹차 롤", "호두 롤", "우유 식빵"])

    # 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다
    def test_r3_ingredients_sorted_and_shortened(self):
        cake = make_category("케이크", "cake", display_order=1)
        # 재료를 가나다 역순으로 넣는다(넣은 순서대로 보이면 틀린다)
        make_product("재료 다섯", cake, ingredients=["호두", "설탕", "버터", "밀가루", "달걀"])
        make_product("재료 셋", cake, ingredients=["호두", "버터", "밀가루"])
        make_product("재료 넷", cake, ingredients=["호두", "설탕", "버터", "밀가루"])

        rows = list_rows(self.client)

        self.assertEqual(rows["재료 셋"]["ingredients"], "밀가루, 버터, 호두", "재료 3개는 줄이지 않는다")
        self.assertEqual(rows["재료 넷"]["ingredients"], "밀가루, 버터, 설탕 외 1개", "재료 4개 → 3개 + 외 1개")
        self.assertEqual(rows["재료 다섯"]["ingredients"], "달걀, 밀가루, 버터 외 2개", "재료 5개 → 3개 + 외 2개")

    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_stock_counts_open_stores_only(self):
        cake = make_category("케이크", "cake", display_order=1)
        main, gangnam = make_store("본점"), make_store("강남점")
        suwon = make_store("수원점", is_open=False)
        make_product("영업 합계", cake, stocks=[(main, 3), (gangnam, 4), (suwon, 10)], reviews=[5, 4])
        make_product("영업 0개", cake, stocks=[(main, 0)])
        make_product("영업 1개", cake, stocks=[(main, 1)])
        make_product("휴업에만", cake, stocks=[(suwon, 5)])

        rows = list_rows(self.client)

        self.assertEqual(rows["영업 합계"]["stock"], "7개", "본점 3 + 강남점 4 = 7개(휴업 수원점 10개 제외, 리뷰 수와 무관)")
        self.assertEqual(rows["영업 0개"]["stock"], "품절", "영업 매장 재고 0개 → 품절")
        self.assertEqual(rows["영업 1개"]["stock"], "1개", "영업 매장 재고 1개 → 1개")
        self.assertEqual(rows["휴업에만"]["stock"], "품절", "영업 매장 0개 + 휴업 매장 5개 → 품절")

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_rating_excludes_hidden_reviews(self):
        cake = make_category("케이크", "cake", display_order=1)
        make_product("반올림", cake, reviews=[4, 4, 5, 4, (1, True)])
        make_product("숨김만", cake, reviews=[(1, True)])
        make_product("리뷰 하나", cake, reviews=[5])

        rows = list_rows(self.client)

        self.assertEqual(rows["반올림"]["rating"], "4.3 (4)", "보이는 리뷰 17 ÷ 4 = 4.25 → 4.3, 리뷰 4개")
        self.assertEqual(rows["숨김만"]["rating"], "리뷰 없음", "보이는 리뷰 0개 → 리뷰 없음")
        self.assertEqual(rows["리뷰 하나"]["rating"], "5.0 (1)", "보이는 리뷰 1개 5 → 5.0 (1)")

    # 상품명을 누르면 그 상품의 상세 화면으로 간다
    def test_r6_name_links_to_detail(self):
        cake = make_category("케이크", "cake", display_order=1)
        make_product("호두 롤", cake, slug="cake-001")

        row = list_rows(self.client)["호두 롤"]
        self.assertEqual(row["href"], "/products/cake-001/")

        response = self.client.get(row["href"])
        self.assertEqual(response.status_code, 200)
        self.assertIn('<h1 id="product-name">호두 롤</h1>', response.content.decode("utf-8"))

    # 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다
    def test_r7_changes_visible_on_next_request(self):
        cake = make_category("케이크", "cake", display_order=1)
        main, gangnam = make_store("본점"), make_store("강남점")
        product = make_product("호두 롤", cake, stocks=[(main, 3), (gangnam, 4)], reviews=[4])

        before = list_rows(self.client)["호두 롤"]
        self.assertEqual((before["stock"], before["rating"]), ("7개", "4.0 (1)"))

        Stock.objects.filter(product=product, store=main).update(quantity=8)
        Review.objects.create(product=product, rating=5)

        after = list_rows(self.client)["호두 롤"]
        self.assertEqual(after["stock"], "12개", "본점 3 → 8로 바꾼 뒤 8 + 4 = 12개")
        self.assertEqual(after["rating"], "4.5 (2)", "리뷰 5를 더한 뒤 (4 + 5) ÷ 2 = 4.5, 리뷰 2개")

    # 상품 상세의 별점도 목록과 같게 보인다
    def test_r8_detail_rating_matches_list(self):
        cake = make_category("케이크", "cake", display_order=1)
        products = {
            "반올림": (make_product("반올림", cake, reviews=[4, 4, 5, 4, (1, True)]), "4.3 (4)"),
            "숨김만": (make_product("숨김만", cake, reviews=[(1, True)]), "리뷰 없음"),
            "리뷰 하나": (make_product("리뷰 하나", cake, reviews=[5]), "5.0 (1)"),
        }

        rows = list_rows(self.client)
        for name, (product, expected) in products.items():
            with self.subTest(상품=name):
                self.assertEqual(detail_rating(self.client, product), expected, f"상세 별점은 규칙 값 {expected}")
                self.assertEqual(rows[name]["rating"], expected, f"목록 별점도 같은 값 {expected}")
