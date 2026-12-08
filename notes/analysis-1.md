# 문제 1 상품 목록 — 원인 분석 (코드는 고치지 않았다)

## 1. 왜 느린가

요청 `/products/` → `catalog/urls.py:9` → `catalog.views.product_list` → `templates/catalog/product_list.html` → `catalog/models.py:Product`의 속성 순서로 따라갔다.

뷰는 상품 목록 쿼리 하나만 만든다(`catalog/views.py:29`). `select_related` · `prefetch_related`가 없다. 그래서 템플릿이 상품 한 줄을 그릴 때마다 연관 데이터를 따로 조회한다(N+1).

| 줄 | 코드 | 쿼리 수(상품 1개당) |
|---|---|---|
| `product_list.html:20` | `product.category.name` — 종류를 따로 조회 | 1 |
| `product_list.html:23` → `models.py:54` | `ingredient_names` — `self.ingredients.order_by("name")` | 1 |
| `product_list.html:24` → `models.py:62` | `stock_total` — `self.stocks.filter(store__is_open=True).aggregate(...)` | 1 |
| `product_list.html:27` → `models.py:68` | `rating_summary` — `self.reviews.filter(...).aggregate(...)`. 템플릿이 두 번 부른다(`== '리뷰 없음'` 비교와 값 출력) | 2 |
| 합계 | | **5** |

상품 수와 무관한 고정 쿼리: 상품 목록 1개(`views.py:29`) + 종류 필터 `category_nav()` 1개(`views.py:37`). `?category=`가 있으면 종류 조회(`views.py:33`)가 1개 더 붙는다. `{{ products|length }}`(`product_list.html:5`)와 `{% for %}`는 같은 쿼리셋을 한 번만 평가해 재사용하므로 추가 쿼리가 없다.

회원가 칸(`member_price` 필터, `templatetags/member.py:14`)은 설정값과 정가로 계산만 하고 DB를 읽지 않는다. 쿼리 수에 영향이 없다.

### 계산한 쿼리 수와 잰 숫자 대조

| 화면 | 상품 수 | 읽은 대로 계산 | 잰 숫자 | 맞나 |
|---|---|---|---|---|
| 케이크 | 20 | 20×5 + 3 = 103 | 103 | 맞다 |
| 식빵·하드빵 | 120 | 120×5 + 3 = 603 | 603 | 맞다 |
| 전체 | 600 | 600×5 + 2 = 3,002 | 3,002 | 맞다 |

세 곳 모두 정확히 맞으므로 위 코드가 원인이다. 시간이 상품 수에 비례하는 것도 같은 이유다(쿼리 한 번의 비용 × 쿼리 수).

## 2. 어떻게 고치나 — 방법 두 가지

속성(`ingredient_names` · `stock_total` · `rating_summary`)은 `.order_by` · `.filter` · `.aggregate`를 직접 호출해서, 뷰에서 `prefetch_related`만 붙여서는 쿼리가 줄지 않는다. 속성이 미리 읽어 둔 값을 쓰게 하든가, 속성을 쓰지 않든가 둘 중 하나다.

| | 방법 A: 미리 읽어 두고 속성이 그 값을 쓴다 | 방법 B: 뷰가 값을 계산해 붙이고 템플릿이 그 값을 쓴다 |
|---|---|---|
| 바꾸는 곳 | `catalog/views.py`(`select_related("category")` + 재료 · 영업 매장 재고 · 보이는 리뷰를 `Prefetch`로 한 번에 읽기), `catalog/models.py`(속성 3개가 미리 읽어 둔 값이 있으면 그것으로 계산, 없으면 지금처럼 조회) | `catalog/views.py`(서브쿼리 · 집계 · 재료 문자열 계산), `templates/catalog/product_list.html`(칸마다 새 이름을 읽게 변경) |
| 파일 수 | 2개 | 2개(재료를 템플릿 필터로 만들면 3개) |
| 규칙 계산 | 규칙(R3 · R4 · R5)을 계산하는 코드가 모델 한 곳에 그대로 남는다 | R3 · R4 · R5 계산이 뷰에 한 벌 더 생긴다(규칙이 두 곳에 있게 된다) |
| 위험 | 상세 화면도 `rating_summary`를 쓴다(`product_detail.html:21`). 미리 읽어 둔 값이 없을 때 지금 방식으로 돌아가게 해야 한다 | 재고와 리뷰를 한 쿼리에서 함께 합치면 행이 곱해져 값이 틀어진다(서브쿼리로 나눠야 한다). R5 반올림을 DB 평균에 맡기면 4.25 → 4.2가 될 수 있다 |
| 화면 값 | 그대로 | 그대로 |

**추천: 방법 A.** 바꾸는 파일 수는 같지만(2개), 업무 규칙을 계산하는 코드가 한 곳에 남아서 R3 · R4 · R5가 어긋날 일이 줄고, 템플릿은 그대로다. 대신 상세 화면의 별점이 영향 범위에 들어가므로 그 값도 테스트로 지킨다(아래 3).

고친 뒤 예상 쿼리 수: 상품 목록(종류 포함) 1 + 재료 1 + 영업 매장 재고 1 + 보이는 리뷰 1 + 종류 필터 1 = 5개(`?category=`가 있으면 6개). 상품 수와 무관하고 G1의 「8개 이하」를 지킨다.

제약 확인: 한 화면에 모두 보인다(제약 1 — 페이지를 나누지 않는다). 결과를 저장해 두지 않고 요청마다 읽는다(제약 2 · R7).

## 3. 고치면 어디까지 영향이 가나

바꿀 코드를 쓰는 곳을 검색한 결과다(`ingredient_names` · `stock_total` · `rating_summary` · `product_list`).

| 바꿀 코드 | 쓰는 곳 | 영향을 받는 기능 |
|---|---|---|
| `views.py:product_list` | `urls.py:9` 한 곳 | 상품 목록 전체(R1 판매 중 상품, R2 순서, R6 링크 포함 모든 줄) |
| `models.py:Product.ingredient_names` | `product_list.html:23` 한 곳(상세는 자기 쿼리를 쓴다 `shop_views.py:24`) | 목록의 주요 재료(R3) |
| `models.py:Product.stock_total` | `product_list.html:24` 한 곳(상세는 자기 쿼리를 쓴다 `shop_views.py:25`) | 목록의 재고 · 품절(R4) |
| `models.py:Product.rating_summary` | `product_list.html:27`과 **`product_detail.html:21`** | 목록의 별점(R5), **상세 화면의 리뷰 머리 별점(지킬 기능 체크리스트에 없다)** |

바꾸지 않는 코드: `category_nav()`(홈 `home.html:13`과 공용이라 건드리지 않는다), `catalog/shop_views.py`, `templates/`, 회원가 필터(요청 2의 영역), `reservations/`(`new.html:15`가 `product.category.name`을 쓰지만 그 뷰는 이번 대상이 아니다), seed · `bakery/diagnostics.py`.

지킬 기능 후보: R1~R7(`CONTRACT-1.md`) + 상세 화면의 리뷰 별점(새 기능) + 속성을 미리 읽은 값 없이 부를 때(상세)의 값 + 종류 필터의 상품 수 칸 · 회원가 칸이 그대로 나오는 것.

주의: `notes/keep-1.md`에는 「상세 화면의 리뷰 별점」이 없다. 이 기능도 테스트로 지켜야 한다.

## 4. 바꿀 파일이 왜 이 둘인가 — 검색 결과

| 검색 | 결과 | 뜻 |
|---|---|---|
| `Product.objects` | 상품 목록 쿼리는 `catalog/views.py:29` 하나. 나머지는 홈 개수 `views.py:18`, 장바구니 `shop_views.py:62` · `:82`, 예약 `reservations/views.py:21` · `:32`, seed | 연관 데이터를 한 번에 읽어 두는 코드는 `views.py:29`에 붙인다 → **`catalog/views.py`** |
| `ingredient_names` · `stock_total` · `rating_summary` | 정의 `models.py:52` · `:60` · `:66`. 쓰는 곳은 `product_list.html:23` · `:24` · `:27`과 `product_detail.html:21`(`rating_summary`만) | 세 속성이 직접 DB에 묻는다(`.order_by` · `.filter` · `.aggregate`). 미리 읽은 값을 쓰게 바꿀 곳은 정의가 있는 **`catalog/models.py`** |
| `product.category` | 목록은 `product_list.html:20`, 상세는 `product_detail.html:5` · `:8`, 예약은 `reservations/new.html:15` | 종류는 `views.py`의 `select_related`로 해결된다. 모델 변경 불필요 |
| 템플릿 | 속성 이름으로 값을 읽기만 한다 | 방법 A는 이름과 값이 그대로여서 `product_list.html`을 바꿀 이유가 없다 |
| `product_list` | `catalog/urls.py:9`, `views.py:27` · `:40` | 이 화면을 만드는 뷰는 하나다. 다른 뷰가 같은 템플릿을 쓰지 않는다 |
