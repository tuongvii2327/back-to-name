# Chạy bảng tổ hợp trên nhiều máy

Mỗi tổ hợp (mã 9 chữ cái, `docs/ma-to-hop.md`) chạy **500 file của `configs/eval500.txt` lần lượt**
trong một tiến trình. Nhiều tổ hợp chạy song song. Mọi máy đẩy CSV về **một nơi**: nhánh `results`
của repo chính (`<nền tảng>/<job>/<mã>_e.._s...csv`, mỗi file đề một dòng: n, n_max, WA, thời gian...).
Máy nào bị ngắt thì chạy lại, nó tự làm tiếp từ file chưa xong.

## 0. Chuẩn bị một lần

1. Đo số nhân Colab: mở runtime TPU, chạy `import os; os.cpu_count()`.
2. Chia job: `uv run python scripts/plan_jobs.py --colab-slots <số nhân Colab>` → `jobs/` + `jobs/plan.md`. Commit + push lên `main`.
   Không chia lại sau khi đã bắt đầu chạy (mã sẽ đổi runner).
3. Mỗi thành viên tạo token GitHub (fine-grained, quyền *Contents: Read and write* trên repo chính) và
   được thêm làm collaborator của repo chính.

## 1. GitHub Actions (5 tài khoản, mỗi tài khoản 20 job × 4 vCPU)

- Tài khoản chủ repo (a1): *Settings → Secrets and variables → Actions → Variables*: `COMBO_ACCOUNT = a1`.
- 4 tài khoản còn lại: **fork** repo chính, bật Actions trong tab Actions của fork, rồi đặt
  `COMBO_ACCOUNT = a2 … a5`, `RESULTS_REPO = <owner>/<repo chính>`, secret `RESULTS_TOKEN = <token>`.
- Mỗi tài khoản bấm **Run workflow** của *Combination runs* **một lần**. Sau đó lịch chạy mỗi 6 giờ tự mở
  một vòng 5 giờ mới, làm tiếp từ nhánh `results`. Code luôn lấy từ `main` của repo chính, fork không cần sync.

## 2. Kaggle (5 người, mỗi người 1 tài khoản)

Notebook mới → *Settings*: Internet **On** (cần xác minh số điện thoại); *Add-ons → Secrets*: `RESULTS_TOKEN`.
Một ô duy nhất (xem đầu file `scripts/notebook_runner.py`), đổi `--job kaggle/k1` … `k5`, `--hours 11.5`.
Bấm **Save Version → Save & Run All** để chạy nền (tắt máy được). Hết 12 giờ: lại *Save & Run All*.

## 3. Colab (5 người, mỗi người 1 tài khoản, runtime TPU)

*Secrets* (biểu tượng chìa khoá): `RESULTS_TOKEN`. Cùng ô như Kaggle, đổi `--job colab/c1` … `c5`,
`--hours 11` (Pro có thể đặt dài hơn). **Phải giữ tab mở và máy không sleep.** Bị ngắt thì chạy lại ô.

## 4. Máy local

```bash
uv run python scripts/run_combos.py data/raw/train --codes jobs/local.txt --files configs/eval500.txt \
    --slots 14 --sync-dir ../results_repo --job local
```

Không cho máy sleep. Dừng (Ctrl+C) và chạy lại lúc nào cũng được.

## 5. Lấy kết quả (một lệnh, bất kỳ máy nào)

```bash
uv run python scripts/collect_results.py      # kéo nhánh results + results/combos_summary.csv
```

`combos_summary.csv`: mỗi mã một dòng, `n_total`, `n_max_total`, `WA_total` (tổng trên 500 file),
`invalid`, `complete` (đủ 500 file chưa), thời gian. Xếp theo n tổng giảm dần.

## Tập 500 file (`configs/eval500.txt`)

Chọn từ 1000 file bằng lấy mẫu phân tầng: 11 đặc trưng bộ (số loại, số mảnh, A_bộ, n_max, diện tích mảnh
lớn / nhỏ nhất, độ lõm, tỉ lệ hộp bao, tỉ trọng mảnh lớn nhất, kích thước hộp bao lớn nhất) được chuẩn
hoá, chia 100 cụm k-means; mỗi cụm lấy đúng một nửa số file, rải đều dọc trục chính của cụm.
Phân bố 500 file khớp 1000 file (kiểm định KS p ≥ 0,99 ở cả 11 đặc trưng).
