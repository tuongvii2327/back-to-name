# Nhánh `exp/rows`: hướng 2, khung mảnh lớn trước, mảnh nhỏ nhét vào khe

Tách từ `exp/tile`. Lý do: các file kém nhất (167, 238, 339) có mảnh quần dài (~400–560 mm) quyết định phần lớn chỗ
phí; sparrow trên cả tấm dừng ở 172–173 / 205. Ở đây sparrow chỉ xếp **mảnh lớn** của n bộ (diện tích ≥ big_frac ×
mảnh lớn nhất, xoay 0/180°) thành khung chặt, rồi engine NFP đặt **mọi mảnh nhỏ** của n bộ vào khe (nhiều góc).
n vừa khi mọi mảnh có chỗ.

`nesting_core/strategies/rows.py` (s001): `big_frac`, `big_step`, `start_ratio`, `tries`.
Ngưỡng người dùng: hard9 dưới 0,8 → bỏ hẳn.

## Kết quả (hard9, Actions)

| Run | Cấu hình | n/n_max |
|---|---|---|
| 48264500061 | big_frac=0.4, big_step=180, 1200 s | 0,8341 (171) |
| 48264505972 | big_frac=0.25, big_step=90, 1200 s | 0,8390 (172) |

Kết luận: khung mảnh lớn chỉ dài 3400–5300 mm (còn dư nhiều), nhưng engine NFP không nhét hết mảnh nhỏ của n+1 bộ
vào khe → điểm nghẽn là bước lấp mảnh nhỏ. Không vượt top 1.
