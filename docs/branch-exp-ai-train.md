# Nhánh exp/ai-train

Khung train 3 mô hình của brief 07, mục 9b. Nhánh tách từ `exp/labels-1000`, nên dùng chung script đọc tag nhãn (`scripts/label_queue.py`, `scripts/label_poses.py`).

- Mã nguồn và hướng dẫn: `ml/ai/README.md`.
- Dữ liệu sinh ra ở `data/ai/`, kết quả mỗi lần train ở `ml/ai/runs/`; cả hai không commit.

## Tình trạng

| Mô hình | Dữ liệu | Tình trạng |
|---|---|---|
| Mô hình n | 60 nhãn c24 (eval60, 60 phút) | Chạy được từ đầu đến cuối; chờ nhãn của 1000 file |
| Mô hình góc | cần sơ đồ trong tag (`poses_gz`) | Chờ vòng nhãn chạy code mới |
| Mô hình chọn chiến lược | cần `data/ai/strategy_runs.csv` | Chưa có dữ liệu |
