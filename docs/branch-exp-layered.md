# Nhánh `exp/layered`: xếp theo lớp kích thước (ý người dùng) + cải tiến rows

Tách từ `exp/rows`. Lý do: rows cho thấy điểm nghẽn là lấp mảnh nhỏ của bộ n+1 vào khe. Ý người dùng: với n = n_max − d,
xếp n bản mảnh to nhất (mỗi bộ 1), rồi n bản mảnh to nhì, … tới mảnh nhỏ nhất; mảnh nhỏ tự rơi vào khe mảnh to.
d thử từ nhỏ đến lớn, dừng ở n đầu tiên vừa.

- `layered.py` s001: engine NFP đặt từng mảnh trên cả tấm theo thứ tự lớp; `d_min`, `d_max`, `scorer`, `dense`.
- `rows.py`: thêm `scorer` (vd. `hug`) cho bước lấp mảnh nhỏ.

## Kết quả (hard9, Actions, 1200 s) — dưới 0,8 thì bỏ

| Run | Cấu hình | n/n_max |
|---|---|---|
| 48274161904 | layered, bottom_left | 0,7951 (163) → bỏ (< 0,8) |
| 48274170295 | layered, hug | 0,7902 (162) → bỏ (130 đạt 38 bằng kỷ lục) |
| 48274176627 | layered, nhiều góc | 0,7854 (161) → bỏ |
| 48274183254 | rows big 0.25/90°, hug | 0,8341 (171) |

Kết luận: đặt tham lam từng mảnh (engine NFP) thua sparrow ~10 bộ; xếp theo lớp không bù được. rows + hug không hơn rows.
