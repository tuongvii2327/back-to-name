# Nhánh `exp/labels-1000`: sinh nhãn train AI trên 1000 file

Lý do: dò thông số quanh top 5 (`configs/top5_strip.json`) đã bão hoà (thời gian 1200–7200 s, seed, góc 45/60/90/180/tự do,
strike limit, tỉ lệ exploration, bước góc mảnh nhỏ, ensemble seed, chain, tile, rows, layered: tất cả 0,785–0,8439 trên hard9).
Nhánh này chạy top 5 trên toàn bộ 1000 file train để lấy nhãn (n tốt nhất + bố cục) cho mô hình.

## Cách chạy

Workflow **Benchmark**, `files=all`, `workers=1`, code `strip` s007 (engine ghi trong CSV). Mỗi lời giải hợp lệ được lưu
(poses) trong artifact `part-*` (`BENCH_SAVE_DIR`). Tag ghi mã: `top<hạng>_s007_all`.

GitHub huỷ job xếp hàng quá 24 h và chỉ chạy 20 job cùng lúc, nên chạy **từng cấu hình một**:

| Thứ tự | Cấu hình | time | shards (file/job) | Ước lượng |
|---|---|---|---|---|
| 1 | top3: strip 90°, tries 3 | 1200 s | 67 (15) | ~21 h |
| 2 | top1: strip 90°, tries 3, seed 0 | 3600 s | chia 2 đợt × 100 shards (5) | ~2 × 26 h |
| 3 | top4: như top3 + prebuffer | 1200 s | 67 | ~21 h |
| 4 | top2: seed 200 | 3600 s | 2 × 100 | ~2 × 26 h |
| 5 | top5: góc 45° | 3600 s | 2 × 100 | ~2 × 26 h |

Nhãn cuối = n lớn nhất từng file qua mọi cấu hình (kèm cấu hình đạt được, dùng cho mô hình chọn chiến lược).

## Run

| Run id | Tag | Trạng thái |
|---|---|---|
| 48280309410 | top3_s007_all | đang chạy (2026-12-09 10:21 UTC) |
