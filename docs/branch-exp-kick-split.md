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
