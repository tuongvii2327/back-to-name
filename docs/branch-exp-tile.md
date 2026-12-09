# Nhánh `exp/tile`: hướng 1, xếp sâu một khối k bộ rồi lát gạch

Tách từ `exp/sparrow-tune`. Lý do: sparrow trên cả tấm (~600 mảnh) dừng ở 172–173 / 205 dù đổi thời gian, seed, tham
số. Một khối k bộ (40–160 mảnh) là bài nhỏ hơn nhiều, cùng thời gian thì tìm sâu hơn; khối được lặp dọc L, phần
đuôi lấp bằng `strip`. Khác `split` (cắt tấm vải tuỳ ý): độ dài khối = dải ngắn nhất chứa đúng k bộ.

`nesting_core/strategies/tile.py` (s001): `ks="2;3;4"` (thử nhiều k, giữ k cho nhiều bộ nhất), `block_frac`.
Ngưỡng người dùng: trên hard9 dưới 0,8 thì bỏ hẳn.

## Kết quả (hard9, Actions)

| Run | Cấu hình | n/n_max |
|---|---|---|
