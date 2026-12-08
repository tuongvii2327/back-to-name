# Nhánh `exp/kick-split`: thoát cực trị của sparrow và chia nhỏ tấm vải

Tách từ `exp/strip-90` (đọc `docs/branch-exp-strip-90.md` trước). Lý do: mọi biến thể strip / chain đều dừng ở
171–174 / 205 bộ trên hard9 (n/n_max ≤ 0,849), và nén lặp lại từ cùng bố cục hội tụ ngay → cần thoát cực trị
hoặc đổi kích thước bài. Mục tiêu người dùng: n/n_max = 0,91 trên hard9 (thời gian không quan trọng).

## Ý thử trong nhánh

| Ý | Ở đâu | Cách |
|---|---|---|
| Ruin & recreate | `chain.py` s002, `kick_frac` | Khi nén không còn giảm ≥ 2 mm: lấy mọi mảnh có tâm trong một cửa sổ ngẫu nhiên rộng kick_frac × L ra cột cuối, cho sparrow dựng lại vùng đó; luôn đá từ bố cục tốt nhất của n hiện tại |
| Chia tấm vải | `split.py` s001 | Giải 1 phần L/parts (khe 1 mm giữa phần) bằng chain/strip rồi lặp lại; bài nhỏ hơn → sparrow tìm sâu hơn |

## Kết quả (hard9, Actions)

| Cấu hình | n/n_max |
|---|---|
| top 1 trước nhánh (strip 90°, 3600 s) | 0,8439 |
| kick20 (run 48129341280) | 0,8390 (172) |
| polish0 (run 48129742032, chain kick 0.1, lưu lời giải) | 0,8390 (172) |
| kick10 (run 48129332552) | 0,8390 (172) |
| split2 (run 48129349797) | 0,8098 (166) |
| split3 (run 48129356823) | 0,8049 (165) |
| polish1 (run 48156001200, warm từ polish0) | 0,8390 (172), từng file y hệt polish0 |

## Trạng thái khi bàn giao (2026-12-08, ~19:00 UTC)

Thêm trong nhánh: bench lưu lời giải hợp lệ kèm poses (`BENCH_SAVE_DIR`, workflow tự bật, artifact `part-*/solutions`);
`chain` s003 có `warm_dir` (bắt đầu từ bố cục tốt nhất đã lưu của file); workflow input `warm_runs` (id các run
để tải lời giải cũ vào `./warm`, dùng kèm `options=...,warm_dir=warm`). `scripts/hard9_summary.py` tổng hợp run.

Các run đang chạy / xếp hàng trên Actions (chưa có kết quả khi bàn giao):

| Run id | Tag | Cấu hình (3600 s/file) |
|---|---|---|
| 48129332552 | kick10 | chain step_s=180, first_frac=0.2, kick_frac=0.1 |
| 48129341280 | kick20 | chain như trên, kick_frac=0.2 |
| 48129349797 | split2 | split parts=2, inner=chain (i_step_s=180, i_first_frac=0.25, i_kick_frac=0.1) |
| 48129356823 | split3 | split parts=3, như trên |
| 48129742032 | polish0 | chain kick_frac=0.1, CÓ lưu lời giải (dùng cho warm_runs vòng sau) |


Ghi chú 2026-12-08 20:40 UTC: proxy của phiên cloud chặn tải artifact (blob.core.windows.net), nên đọc n từ log job (`gh run view <id> --log | grep file=`). Đã chạy polish1 (run 48156001200, warm từ polish0).

Kết luận 2026-12-08: kick, split và polish tích luỹ đều không vượt 173; polish1 không thêm bộ nào so với polish0 (hội tụ). Chia tấm vải làm kết quả tệ hơn (mất khe ghép giữa các phần).
