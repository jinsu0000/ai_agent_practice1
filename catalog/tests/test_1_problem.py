"""문제 1 상품 목록 — 재현 테스트(고치기 전에는 실패가 정상, 고친 뒤 통과).

검증 기준 harness/CONTRACT-1.md 「재현 테스트」 표와 같다.
"""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from catalog.tests.factories import make_category, make_products, make_store
from catalog.tests.pages import read_rows

QUERY_LIMIT = 8


class ProductListProblemTest(TestCase):
    def count_list_queries(self):
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get("/products/")
        return len(read_rows(response.content)), len(captured.captured_queries)

    # 목록을 여는 쿼리 수가 상품 수와 무관하다
    def test_g1_query_count_independent_of_product_count(self):
        category = make_category("대량", "bulk", display_order=1)
        stores = [make_store(), make_store(), make_store(is_open=False)]

        make_products(5, category, stores)
        rows_small, queries_small = self.count_list_queries()
        make_products(20, category, stores)
        rows_large, queries_large = self.count_list_queries()

        self.assertEqual((rows_small, rows_large), (5, 25))
        summary = (
            f"상품 {rows_small}개 → 쿼리 {queries_small}개, 상품 {rows_large}개 → 쿼리 {queries_large}개"
            f"({queries_large - queries_small}개 증가)"
        )
        self.assertEqual(queries_small, queries_large, f"쿼리 수가 상품 수에 따라 늘었다: {summary}")
        self.assertLessEqual(queries_large, QUERY_LIMIT, f"쿼리가 {QUERY_LIMIT}개를 넘는다: {summary}")
