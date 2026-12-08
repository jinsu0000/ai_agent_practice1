"""문제 3 픽업 예약 — 재현 테스트(고치기 전에는 실패가 정상, 고친 뒤 통과).

검증 기준 harness/CONTRACT-3.md 「재현 테스트」 표와 같다. 지금 화면의 결과(월요일 예약 완료 · 한도를 넘긴 예약 완료)를 정답으로 옮겨 적지 않는다.
정답은 업무 규칙(docs/rules-3.md)이다: 본점은 월요일이 휴무이고, 하루 한도는 시각이 달라도 그날 합계로 센다.
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity
from reservations.tests.flow import frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"  # 화요일
SLUG = "walnut-campagne"

MSG_CLOSED = "선택한 날(월요일)은 본점 휴무일입니다."
MSG_OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


class PickupProblemTest(TestCase):
    def setUp(self):
        category = make_category("식빵·하드빵", "bread")
        self.product = make_product("호두 깜빠뉴", category, price=4350, slug=SLUG)
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)  # 08:00~20:00, 월요일 휴무
        DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=12)

    def book(self, quantity, date, time):
        with frozen_now(NOW):
            return reserve(self.client, self.store, SLUG, quantity, date, time)

    # 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다
    def test_c1_closed_weekday_is_rejected(self):
        result = self.book(2, "2026-12-07", "11:00")  # 월요일

        self.assertEqual(result["message"], MSG_CLOSED)
        self.assertEqual(saved_counts(), {"reservations": 0, "notifications": 0}, "거절하면 아무것도 저장하지 않는다")

    # 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다
    def test_c1_non_closed_weekday_is_accepted(self):
        result = self.book(2, "2026-12-06", "11:00")  # 일요일은 본점 휴무가 아니다

        self.assertTrue(result["ok"], f"일요일은 받아야 하는데 「{result['message']}」")
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})

    # 하루 한도는 시각이 달라도 그날 합계로 센다
    def test_c2_daily_limit_counts_other_pickup_times(self):
        self.assertTrue(self.book(10, "2026-12-02", "11:00")["ok"])

        over = self.book(3, "2026-12-02", "12:00")  # 10 + 3 = 13 > 12

        self.assertEqual(over["message"], MSG_OVER)
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1}, "거절하면 아무것도 저장하지 않는다")

    # 하루 한도는 시각이 달라도 그날 합계로 센다
    def test_c2_daily_limit_exact_fill_is_accepted(self):
        self.assertTrue(self.book(10, "2026-12-02", "11:00")["ok"])

        exact = self.book(2, "2026-12-02", "12:00")  # 10 + 2 = 12, 한도를 딱 채운다

        self.assertTrue(exact["ok"], f"한도를 딱 채우는 예약은 받아야 하는데 「{exact['message']}」")
        self.assertEqual(saved_counts(), {"reservations": 2, "notifications": 2})
