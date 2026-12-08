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
