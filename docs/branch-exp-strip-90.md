# Nhánh `exp/strip-90`: tìm thuật toán đẩy n/n_max lên gần 0,9

Nhánh thí nghiệm, không merge vào `main` khi chưa được duyệt. Mục tiêu: nhãn train AI tốt nhất (n lớn nhất),
thời gian chạy không phải tiêu chí.

## Cách đo

- Tập `configs/hard9.txt`: 9 file chọn từ 1000 file, mỗi đặc trưng trong 10 đặc trưng đều có file ở 10 % thấp
  nhất và 10 % cao nhất (KS lớn nhất 0,159). Tổng n_max = 205; 0,9 cần 185 bộ.
- Chạy bằng workflow **Benchmark** trên GitHub Actions (`files=hard9`, `shards=9`, `workers=1`), mỗi job 1 file,
  máy 4 vCPU. Điểm = Σn / Σn_max; mọi lời giải qua checker nội bộ.

## Có gì trong nhánh

| Thành phần | Nội dung |
|---|---|
| `nesting_core/strategies/strip.py` | Xếp toàn bộ mảnh của n bộ như một bài strip packing bằng sparrow (thư viện `spyrrow`, MIT); s002–s007 |
| `nesting_core/strategies/chain.py` | sparrow CLI có khởi động ấm: thêm từng bộ vào bố cục đã chặt (workflow input `sparrow` = commit để build) |
| `configs/top5_strip.json` | Top 5 cấu hình hiện tại |
| `scripts/race*.py` | Hàng đợi đua tổ hợp (successive halving, không trùng việc) |
| sửa khác | bỏ cặp khi GEOS lỗi (`pairing.py`), bench ghi dòng n = 0 khi solver văng, `cpuCount()` |

## Kết quả trên hard9 (n/n_max)

| Cấu hình | Kết quả |
|---|---|
| portfolio 100 s (mốc cũ) | 0,7805 |
| strip bước 90°, 1200 s | 0,8390 |
| strip bước 90°, 3600 s | **0,8439** |
| ghép cặp / lấp khe / nới 0,5 mm / xoay tự do / dải dọc | 0,824–0,839 |
| tốt nhất từng file qua mọi run | 0,849 |
| chain (sparrow CLI khởi động ấm) 300 / 1200 / 3600 s | ~0,83 / 0,8390 / 0,8390 |

## Kết luận (2026-12-09)

- Mọi hướng đã thử (thời gian tới 1 giờ, seed, góc 45/90/180/tự do, dải dọc, ghép cặp, lấp khe NFP, nới 0,5 mm,
  khởi động ấm từng bộ) đều dừng ở 171–174 bộ / 205. Nén lặp lại từ cùng bố cục hội tụ ngay (vd. 6164 → 6161 mm).
- **Chốt top 5** ở `configs/top5_strip.json` (tốt nhất 0,8439; tốt nhất từng file 0,849). Chưa thuật toán nào thay được.
- `chain` có ích khi cần nhanh: 300 s đã gần bằng strip 1200 s.
