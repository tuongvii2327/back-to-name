# Nhánh exp/ai-train

Khung train 3 mô hình của brief 07, mục 9b. Nhánh tách từ `exp/labels-1000`, nên dùng chung script đọc tag nhãn (`scripts/label_queue.py`, `scripts/label_poses.py`).

- Mã nguồn và hướng dẫn: `ml/ai/README.md`.
- Dữ liệu sinh ra ở `data/ai/`, kết quả mỗi lần train ở `ml/ai/runs/`; cả hai không commit.

## Tình trạng (2026-12-11)

Vòng nhãn xong: c24 992 file + c24p 83 file, tất cả hợp lệ, 1000/1000 file có sơ đồ (11593 loại mảnh).

| Mô hình | Dữ liệu | Hold-out val200 | Nhận xét |
|---|---|---|---|
| Mô hình n | 1000 nhãn c24 | MAE 0,545 bộ, đúng 47%, lệch ≤ 1: 98,5% | **Kém baseline** "ratio trung vị 0,84 × n_max, làm tròn": MAE 0,365, đúng 66%. Chưa dùng được. |
| Mô hình góc | 11593 loại mảnh | top-1 36,5%, top-2 73,5% | Baseline "luôn 1 góc" 32,5%. Tín hiệu yếu: sơ đồ thường dùng 2 góc đối xứng như nhau. |
| Mô hình chọn chiến lược | `strategy_runs.csv` từ stage 5 (f*, 110 s) | chưa có | Chờ chạy stage 5. |

- Nhãn góc: đề cho phép góc bất kỳ; 2,5% loại mảnh có góc lệch lưới 90°. `build_labels` làm tròn mỗi bản sao về bội 90° gần nhất và ghi thêm cột `off_grid`.
- Stage 5 của hàng đợi: 6 config nhanh f24, f11, f14, f33, f04, f06 (bản sao của c*, `run_s` = 110 s) trên 1000 file train. `scripts/label_queue.py` dùng `run_s` của config thay cho `time_limit` chung; claim bị coi là treo sau `run_s` + min(1 h, 2 × `run_s`).
- `ml/ai/build_strategy_runs.py` gom tag `ld/f*` thành `data/ai/strategy_runs.csv`.
