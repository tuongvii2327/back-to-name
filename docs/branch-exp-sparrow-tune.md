# Nhánh `exp/sparrow-tune`: chỉnh tham số tìm kiếm của sparrow

Tách từ `exp/kick-split` (đọc `docs/branch-exp-strip-90.md`, `docs/branch-exp-kick-split.md`). Lý do: mọi biến thể
strip / chain / kick / polish / split đều dừng ở 172–173 / 205 bộ trên hard9 với tham số mặc định của sparrow.
Chưa thử: tham số nội bộ của sparrow (độ sâu separator, số mẫu, đơn giản hoá đa giác, đóng chỗ lõm hẹp, tỉ lệ
exploration / compression, bước góc 60°/30°).

`strip` nhận `sp_<tên>=giá trị` → `spyrrow.StripPackingConfig` (vd. `sp_iter_no_imprv_limit=500`,
`sp_poly_simpl_tolerance=0`); `sp_nc_dist`, `sp_nc_area` → đóng chỗ lõm hẹp; `sp_expl_frac` → tỉ lệ thời gian exploration.

## Kế hoạch 15 vòng (hard9, Actions)

1–8: từng tham số ở 1200 s (mốc 1200 s: 0,8390 = 172 bộ). 9–12: ghép tham số thắng, 3600 s, nhiều seed.
13–15: ý mới tuỳ kết quả.

## Kết quả

| Vòng | Run | Cấu hình | n/n_max |
|---|---|---|---|
| 1 | 48185683256 | sp_iter_no_imprv_limit=500 | 0,8390 (172) |
| 2 | 48185691282 | sp_strike_limit=10 | 0,8341 (171) |
| 3 | 48185697661 | sp_n_container_samples=200, sp_n_focussed_samples=100 | 0,8390 |
| 4 | 48185703226 | sp_nc_dist=0.01, sp_nc_area=0.01 | 0,8390 |
| 5 | 48185709945 | sp_poly_simpl_tolerance=0 | 0,8390 |
| 6 | 48185715260 | sp_poly_simpl_tolerance=0.005 | 0,8390 |
| 7 | 48185720718 | sp_expl_frac=0.95 | 0,8390 |
| 8 | 48185726582 | angle_step=60 | 0,8049 (165) |
| 9 | 48198391954… (6 run, seed 11–16) | ensemble 6 seed, 1200 s | mỗi seed 0,8390; tốt nhất từng file không đổi (174) |
| 10 | 48198587688 | angle_step=90, tries=2, 7200 s | 0,8439 (173), bằng top 1 |
| 12 | 48198581768 | sp_small_step=15, sp_small_frac=0.3 | 0,8293 (170) |

Dừng ở vòng 11 (hết hạn mức). Chưa làm: 11 (ghép cặp ngưỡng thấp cho mảnh lõm), 13–15.
Phân tích bố cục 172 bộ: mật độ trong vùng đã xếp 0,77–0,87; phí rải trong khe, không ở đuôi.
