# Nhánh exp/gen-diverse

Sinh dữ liệu đa dạng trong ràng buộc đề để tìm điểm yếu của solver và tinh chỉnh f24 (kế hoạch 2026-12-12). Tách từ `exp/ai-train`.

- `scripts/gen_instances.py`: 8 họ file (pants, convex, concave, rect, circles, mixed, tiny, huge), lặp lại được theo seed. Lệnh: `uv run python scripts/gen_instances.py --count 3000 --out data/gen --seed 0`.
- Kết quả ở `data/gen/` (không commit), kèm `index.csv` (họ, số loại, số mảnh, số đỉnh lớn nhất, số hình tròn).
- Tình trạng: 3000 file đạt ràng buộc; f24 chạy hợp lệ trên 1 file mỗi họ (40 s). Chưa đưa lên hàng đợi.
