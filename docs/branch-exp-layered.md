# Nhánh `exp/layered`: xếp theo lớp kích thước (ý người dùng) + cải tiến rows

Tách từ `exp/rows`. Lý do: rows cho thấy điểm nghẽn là lấp mảnh nhỏ của bộ n+1 vào khe. Ý người dùng: với n = n_max − d,
xếp n bản mảnh to nhất (mỗi bộ 1), rồi n bản mảnh to nhì, … tới mảnh nhỏ nhất; mảnh nhỏ tự rơi vào khe mảnh to.
d thử từ nhỏ đến lớn, dừng ở n đầu tiên vừa.

- `layered.py` s001: engine NFP đặt từng mảnh trên cả tấm theo thứ tự lớp; `d_min`, `d_max`, `scorer`, `dense`.
- `rows.py`: thêm `scorer` (vd. `hug`) cho bước lấp mảnh nhỏ.

## Kết quả (hard9, Actions, 1200 s) — dưới 0,8 thì bỏ

| Run | Cấu hình | n/n_max |
|---|---|---|
