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

## Kết quả stage 5 (2026-12-12, 6000 lượt 110 s, 0 lỗi)

| Chiến lược (110 s) | f24 | f14 | f11 | f04 | f33 | f06 | oracle 6 cái | c24 60 phút |
|---|---|---|---|---|---|---|---|---|
| ratio trung bình | 0,8131 | 0,8106 | 0,8096 | 0,8093 | 0,7942 | 0,2545 | 0,8211 | 0,838 |

- 60 phút hơn f24/oracle 2 phút: bằng nhau 61% file, hơn 1 bộ 38,8%, hơn 2 bộ 0,2%.
- Mô hình chọn chiến lược (val200): 3751 bộ, kém "luôn f24" 3775; oracle 3832. Không dùng.
- Mô hình n với nhãn 2 phút (n của f24, val200, làm tròn): MAE 0,30, đúng 71%, đoán quá 15%; baseline ratio trung vị: MAE 0,37, đúng 66%, quá 17,5%. Hơn chút.
