# Nhánh `exp/labels-1000`: sinh nhãn train AI trên 1000 file, chia cho nhiều nơi chạy

Lý do: dò thông số quanh top 5 đã bão hoà (0,785–0,8439 trên hard9). Nhánh này chạy **40 cấu hình đạt ≥ 0,8 trên hard9**
(`configs/labels/configs.json`, mỗi cấu hình khác nhau một dòng; cấu hình của code cũ chạy lại bằng code hiện tại) trên
1000 file train để lấy nhãn: n tốt nhất từng file, bố cục, và n của từng cấu hình (nhãn chọn chiến lược).

## Không trùng việc giữa các máy

- Một **đơn vị** = (cấu hình, file): 40 × 1000 = 40 000 đơn vị.
- `scripts/label_plan.py` chia **tĩnh** mọi đơn vị cho 47 mã máy (`configs/labels/machines.json`) theo tốc độ, ghi
  `configs/labels/plan.json` (mã plan in trong mọi dòng CSV). Mỗi đơn vị nằm ở đúng 1 máy (assert + `tests/test_label_plan.py`).
- `scripts/label_worker.py --machine <mã>` chỉ chạy đơn vị của mã đó. **Mỗi mã máy chỉ được bật ở đúng 1 nơi.**
- chain/split cần sparrow CLI nên không giao cho `local` (Windows, không có cargo).
- Đổi máy hoặc chia lại: dừng **mọi** máy, gom kết quả, chạy `label_plan.py --done <thư mục kết quả>`, commit plan mới,
  rồi chạy lại. Không bao giờ chạy hai plan khác mã cùng lúc.
- `scripts/label_collect.py <thư mục...>` gộp kết quả, báo đơn vị trùng / sai máy, ghi `results/labels_best.csv`.

## Mã máy

| Nơi | Mã máy | Cách chạy |
|---|---|---|
| GitHub Actions tài khoản chính (20) | `gh_main_00`…`19` | `gh workflow run labels.yml -R tuongvii2327/back-to-name --ref exp/labels-1000 -f group=gh_main` (tự nối vòng 5,4 h tới khi xong) |
| GitHub tài khoản 2 (5) | `gh_b_00`…`04` | fork repo, bật Actions ở fork, chạy như trên với `-R <tk2>/back-to-name -f group=gh_b` |
| GitHub tài khoản 3 (5) | `gh_c_00`…`04` | như trên, `group=gh_c` |
| Local 8 nhân | `local_00` (2 slot × 4 nhân) | xem dưới |
| Colab A/B/C, 2 notebook mỗi tk | `colab_a_00`, `colab_a_01`, `colab_b_00`… | xem dưới |
| Kaggle A/B, 5 notebook mỗi tk | `kaggle_a_00`…`04`, `kaggle_b_00`…`04` | xem dưới |

Ước tính: tổng ~22 000 giờ-máy, chia đều mỗi mã ~400 h theo tốc độ (máy chạy liên tục ~17 ngày). Thứ tự trong
mỗi máy theo ưu tiên (cấu hình tốt nhất trước), nên dừng giữa chừng vẫn có nhãn của các cấu hình mạnh nhất.

### Local (PowerShell, trong `back-to-name`)

```
git clone --depth 1 https://github.com/miqua2308/ITHackathon.git ..\ITHackathon
$env:NESTING_CPUS = "4"; uv run python scripts/label_worker.py --machine local_00 --data ..\ITHackathon\train --out results/labels --slots 2
```

Dừng rồi chạy lại cùng lệnh là chạy tiếp.

### Colab (mỗi notebook một mã; kết quả ghi thẳng vào Drive nên mất phiên vẫn chạy tiếp)

```
from google.colab import drive; drive.mount('/content/drive')
!curl -sSLO https://raw.githubusercontent.com/tuongvii2327/back-to-name/exp/labels-1000/scripts/label_remote.sh
!bash label_remote.sh colab_a_00 /content/drive/MyDrive/labels/colab_a_00 11.5 2
```

### Kaggle (Settings: Internet on; mỗi notebook một mã)

```
!curl -sSLO https://raw.githubusercontent.com/tuongvii2327/back-to-name/exp/labels-1000/scripts/label_remote.sh
!bash label_remote.sh kaggle_a_00 /kaggle/working/labels 11.5 1
```

Chạy bằng "Save Version → Save & Run All" (chạy nền 12 h). Phiên sau: thêm output của version trước làm Input,
rồi thêm đường dẫn đó làm tham số resume:
`!bash label_remote.sh kaggle_a_00 /kaggle/working/labels 11.5 1 /kaggle/input/<tên-output-trước>`.

## Run

| Run id | Nhóm | Ghi chú |
|---|---|---|
| 48280309410 | (cũ) top3 riêng | đã huỷ, gộp vào plan |
