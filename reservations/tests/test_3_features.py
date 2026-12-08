"""문제 3 픽업 예약 — 회귀 테스트(지킬 기능: 고치기 전후 모두 통과).

맞다고 볼 결과는 업무 규칙(docs/rules-3.md)으로 정한 결과다. 검증 기준 harness/CONTRACT-3.md 「지킬 기능」 표와 같다.
예약 화면의 결과 문구와 저장 수로만 확인한다(seam = 화면). 지금 시각은 2026-12-01(화) 14:00으로 고정한다.
픽업 날짜는 화~토로 잡는다 — 월요일 · 일요일은 이번에 고칠 휴무 요일 판단(재현 테스트 C1)이 걸려 있다.
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"
SLUG = "walnut-campagne"

MSG_HOURS = "픽업 시각은 08:00~19:30 사이여야 합니다."
MSG_LEAD = "픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다."
MSG_DAYS = "픽업은 오늘부터 7일 이내로만 예약할 수 있습니다."
MSG_QUANTITY = "한 번에 1~10개까지 예약할 수 있습니다."
MSG_OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


class PickupFeatureTest(TestCase):
    def setUp(self):
        category = make_category("식빵·하드빵", "bread")
        self.product = make_product("호두 깜빠뉴", category, price=4350, slug=SLUG)
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)  # 08:00~20:00, 월요일 휴무
        DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=12)

    def book(self, quantity, date, time):
        with frozen_now(NOW):
            return reserve(self.client, self.store, SLUG, quantity, date, time)

    # 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다
    def test_ok_valid_reservation_is_saved_with_notification(self):
        result = self.book(2, "2026-12-02", "11:00")

        self.assertTrue(result["ok"], f"규칙을 지킨 예약은 받아야 하는데 「{result['message']}」")
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})

    # 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다
    def test_rp2_pickup_time_within_opening_hours(self):
        for time in ("08:00", "19:30"):
            with self.subTest(받는_시각=time):
                result = self.book(1, "2026-12-02", time)
                self.assertTrue(result["ok"], f"{time}은 받아야 하는데 「{result['message']}」")
        self.assertEqual(saved_counts(), {"reservations": 2, "notifications": 2})

        for time in ("07:59", "19:31"):
            with self.subTest(거절_시각=time):
                result = self.book(1, "2026-12-02", time)
                self.assertEqual(result["message"], MSG_HOURS)
        self.assertEqual(saved_counts(), {"reservations": 2, "notifications": 2}, "거절하면 아무것도 저장하지 않는다")

    # 픽업은 지금부터 2시간 뒤부터 받는다
    def test_rp3_pickup_two_hours_after_now(self):
        accepted = self.book(1, "2026-12-01", "16:00")
        self.assertTrue(accepted["ok"], f"정확히 2시간 뒤(16:00)는 받아야 하는데 「{accepted['message']}」")

        rejected = self.book(1, "2026-12-01", "15:59")
        self.assertEqual(rejected["message"], MSG_LEAD)
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})

    # 픽업 날짜는 오늘부터 7일 이내만 받는다
    def test_rp4_pickup_date_within_seven_days(self):
        accepted = self.book(1, "2026-12-08", "11:00")
        self.assertTrue(accepted["ok"], f"7일째(12-08)는 받아야 하는데 「{accepted['message']}」")

        rejected = self.book(1, "2026-12-09", "11:00")
        self.assertEqual(rejected["message"], MSG_DAYS)
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})

    # 한 번에 1~10개만 받는다
    def test_rp5_quantity_between_one_and_ten(self):
        for quantity, date in ((10, "2026-12-02"), (1, "2026-12-03")):
            with self.subTest(받는_수량=quantity):
                result = self.book(quantity, date, "11:00")
                self.assertTrue(result["ok"], f"{quantity}개는 받아야 하는데 「{result['message']}」")
        self.assertEqual(saved_counts(), {"reservations": 2, "notifications": 2})

        for quantity in (0, 11):
            with self.subTest(거절_수량=quantity):
                result = self.book(quantity, "2026-12-04", "11:00")
                self.assertEqual(result["message"], MSG_QUANTITY)
        self.assertEqual(saved_counts(), {"reservations": 2, "notifications": 2})

    # 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다
    def test_rp6_same_time_reservations_over_limit(self):
        first = self.book(10, "2026-12-02", "11:00")
        self.assertTrue(first["ok"])

        over = self.book(3, "2026-12-02", "11:00")  # 10 + 3 = 13 > 12
        self.assertEqual(over["message"], MSG_OVER)
        self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1}, "거절하면 아무것도 저장하지 않는다")

        exact = self.book(2, "2026-12-02", "11:00")  # 10 + 2 = 12, 한도를 딱 채운다
        self.assertTrue(exact["ok"], f"한도를 딱 채우는 예약은 받아야 하는데 「{exact['message']}」")

    # 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다
    def test_prio_highest_priority_message_only(self):
        # 수량(RP5) > 날짜 범위(RP4): 11개 + 8일째 + 영업시간 밖
        self.assertEqual(self.book(11, "2026-12-09", "07:00")["message"], MSG_QUANTITY)
        # 날짜 범위(RP4) > 영업시간(RP2)
        self.assertEqual(self.book(2, "2026-12-09", "07:00")["message"], MSG_DAYS)
        # 영업시간(RP2) > 2시간(RP3): 오늘 07:00은 영업시간 밖이면서 이미 지난 시각이다
        self.assertEqual(self.book(2, "2026-12-01", "07:00")["message"], MSG_HOURS)
        # 2시간(RP3) > 한도(RP6): 15:00은 2시간 안이고, 같은 시각에 10개가 이미 있어 3개는 한도도 넘는다
        Reservation.objects.create(store=self.store, product=self.product, quantity=10, pickup_at=at("2026-12-01 15:00"), created_at=at(NOW))
        self.assertEqual(self.book(3, "2026-12-01", "15:00")["message"], MSG_LEAD)
        self.assertEqual(Reservation.objects.count(), 1, "거절하면 아무것도 저장하지 않는다")
