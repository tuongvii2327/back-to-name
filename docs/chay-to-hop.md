# Chạy bảng tổ hợp trên nhiều máy (hàng đợi chung)

Mỗi tổ hợp (mã 9 chữ cái, `docs/ma-to-hop.md`) chạy **370 file của `configs/eval370.txt` lần lượt** trong
một tiến trình. Nhiều tổ hợp chạy song song trên mọi máy. Không chia việc trước: mọi máy lấy việc từ
**một hàng đợi chung** nằm trong nhánh `results` của repo chính, nên thêm / bớt máy lúc nào cũng được.

## Hàng đợi hoạt động thế nào

- Danh sách việc = 2384 mã khác nhau, mã nặng (chạy lâu) đứng trước.
- Máy rảnh lấy mã đầu tiên **chưa xong và chưa có ai giữ**: ghi `claims/<mã>/<máy>.json`, đẩy lên nhánh.
  Hai máy lấy cùng lúc thì máy ghi trước giữ, máy kia lấy mã khác.
- Khi chạy, mỗi file đề xong là một dòng trong `combos/<mã>_e.._s../<máy>.csv` (n, n_max, WA, thời gian…).
  Cứ 10 phút máy đẩy các dòng mới lên và làm mới "nhịp tim" trong file claim của mình.
- **Xong** = mọi file trong 370 file đã có dòng (gộp CSV của mọi máy từng chạy mã đó); claim ghi `done`.
- **Ngắt giữa chừng** (Ctrl+C, hết phiên, `--stop-after`): máy đẩy hết dòng đã có rồi xoá claim → mã về lại
  hàng đợi, máy sau chạy tiếp từ file chưa có dòng.
- **Máy mất kết nối / sleep / bị tắt đột ngột**: nhịp tim ngừng; sau 45 phút claim hết hạn → máy khác nhận
  và chạy tiếp. Máy cũ thức dậy thấy mã đã có chủ mới thì tự dừng mã đó.
- Mỗi máy chỉ ghi file của riêng mình, nên đẩy từ hàng trăm máy không bao giờ xung đột.
  **Tên máy (`--runner`) phải khác nhau.**

## 0. Chuẩn bị một lần

1. Repo chính **public** (GitHub Actions free không giới hạn phút, máy 4 vCPU).
2. Tạo token để máy ngoài đẩy kết quả: GitHub → *Settings → Developer settings → Fine-grained tokens*:
   chỉ repo chính, quyền *Contents: Read and write*, hết hạn sau ~2 tuần. Có thể tạo **1 token dùng chung** cho
   bạn bè (token chỉ ghi được nội dung repo này; xoá token khi chạy xong).

## 1. GitHub Actions (5 tài khoản × 20 máy × 4 vCPU)

- Tài khoản chủ repo: *Settings → Secrets and variables → Actions → Variables*: `COMBO_ACCOUNT = a1`.
- 4 tài khoản còn lại: **fork** repo chính, bật Actions ở tab Actions của fork, đặt `COMBO_ACCOUNT = a2 … a5`,
  biến `RESULTS_REPO = <owner>/<repo chính>`, secret `RESULTS_TOKEN = <token>`.
- Mỗi tài khoản bấm **Run workflow** của *Combination runs* **một lần**. Lịch chạy mỗi 6 giờ tự mở vòng 5 giờ
  mới. Code luôn lấy từ `main` của repo chính, fork không cần sync.

## 2. Kaggle / Colab (bao nhiêu tài khoản cũng được, mỗi người một tài khoản)

Kaggle: notebook mới → Internet **On** (cần xác minh SĐT), *Add-ons → Secrets*: `RESULTS_TOKEN`.
Colab: *Secrets* (biểu tượng chìa khoá): `RESULTS_TOKEN`.
Một ô duy nhất (mẫu ở đầu `scripts/notebook_runner.py`), chỉ đổi `--runner` (vd `kaggle-an`, `colab-binh`):

- Kaggle: `--hours 11.5`, bấm **Save Version → Save & Run All** (chạy nền, tắt máy được). Hết phiên: chạy lại.
- Colab: `--hours 11`. Phải **giữ tab mở, máy không sleep**. Bị ngắt: chạy lại ô.
- Muốn chạy NFP trước: thêm `--engines N`.

## 3. Máy local

```bash
uv run python scripts/run_combos.py data/raw/train --queue --runner local-vi --files configs/eval370.txt \
    --slots 14 --sync-dir ../results_repo
```

Dừng bằng Ctrl+C lúc nào cũng được (đẩy hết dòng đã có lên rồi mới thoát). CSV nằm ở
`../results_repo/combos/<mã>_e.._s../local-vi.csv` và trên nhánh `results`. Log: `results/combo_logs/local-vi/`.

## 4. Lấy kết quả (một lệnh)

```bash
uv run python scripts/collect_results.py      # kéo nhánh results + results/combos_summary.csv
```

`combos_summary.csv`: mỗi mã một dòng: `n_total`, `n_max_total`, `WA_total` (tổng 370 file), `invalid`,
`complete`, `hosts` (máy nào đã chạy), thời gian. Xếp theo n tổng giảm dần. Chạy lúc nào cũng được để xem tiến độ.

## Tập 370 file (`configs/eval370.txt`)

Chọn từ 1000 file bằng lấy mẫu phân tầng: 11 đặc trưng bộ (số loại, số mảnh, A_bộ, n_max, diện tích mảnh lớn / nhỏ
nhất, độ lõm, tỉ lệ hộp bao, tỉ trọng mảnh lớn nhất, kích thước hộp bao lớn nhất) chuẩn hoá, chia ~92 cụm
k-means (khoảng 4 file một cụm được chọn), mỗi cụm lấy đúng 37 % số file, rải đều dọc trục chính của cụm.
Thử mọi cỡ 200–400 (bước 10), mỗi cỡ 40 cách chia cụm; giữ bộ có độ lệch phân bố nhỏ nhất. Cỡ 370 khớp nhất.

Kiểm chứng:
- Phân bố 11 đặc trưng: KS D lớn nhất 0,027 (mẫu ngẫu nhiên cùng cỡ trung bình 0,052); trung bình lệch tối đa
  0,023 độ lệch chuẩn; độ rộng phân bố lệch tối đa 3,7 %.
- Chạy thật 2 tổ hợp (A, lai) trên đủ 1000 file (không dùng để chọn file): n/n_max trung bình 0,6329 / 0,6318 (A)
  và 0,6966 / 0,6965 (lai); chênh lệch lai − A mỗi file 1,641 / 1,642 bộ. Mọi độ lệch nhỏ hơn nhiều so với độ dao
  động của một mẫu 370 file ngẫu nhiên (±0,004 / ±0,003 / ±0,08).
