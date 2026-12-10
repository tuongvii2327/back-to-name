# Train AI (brief 07, mục 9b)

Ba mô hình giúp solver 2 phút đi gần tới nhãn (kết quả chạy lâu của c24). Mỗi mô hình là một thư mục có `train.py` và `config.json`. Phần dùng chung nằm ở `common.py`, `trainer.py` và `estimators.py`.

```
ml/ai/
  common.py          đường dẫn, đọc/ghi CSV, chia hold-out (val200) + GroupKFold theo file, thư mục run, log
  estimators.py      các loại mô hình config được gọi: rf, et, hgb (sklearn)
  trainer.py         thử mọi (loại × seed) bằng CV, chọn tốt nhất, fit lại trên toàn tập train
  build_features.py  data/raw/train → data/ai/set_features.csv, piece_features.csv
  build_labels.py    tag ld/* trên GitHub → data/ai/labels_n.csv, labels_angle.csv
  model_n/           mô hình n          (ưu tiên 1)
  model_angle/       mô hình góc        (ưu tiên 2)
  model_strategy/    mô hình chọn chiến lược (ưu tiên 3)
  runs/<model>/<thời điểm>/   config.json, cv.csv, metrics.json, train.log, model.joblib   (không commit)
data/ai/             các bảng sinh ra (không commit)
```

## Ba mô hình

| | Mô hình n | Mô hình góc | Mô hình chọn chiến lược |
|---|---|---|---|
| 1 dòng | 1 file | 1 loại mảnh trong 1 file | 1 file |
| Đầu vào | `set_features.csv` (13 đặc trưng bộ) | `piece_features.csv` (10 đặc trưng mảnh + 13 đặc trưng bộ) | `set_features.csv` |
| Nhãn | `ratio = n / n_max` của c24 (`labels_n.csv`) | `best_angle`: góc chiếm nhiều bản sao nhất trong sơ đồ c24 (`labels_angle.csv`) | chiến lược nhanh cho n lớn nhất, hòa thì nhanh hơn (`strategy_runs.csv`) |
| Bài toán | hồi quy | phân lớp 0/90/180/270 | phân lớp |
| Điểm CV (nhỏ = tốt) | sai lệch trung bình số bộ | 1 − top-1 | regret: n tốt nhất − n của chiến lược chọn |
| Hold-out | MAE, đúng tuyệt đối, lệch ≤ 1, đoán quá cao | top-1, top-2, so với "luôn một góc" | n theo mô hình, "luôn 1 chiến lược", oracle |
| Dùng trong solver | strip bắt đầu ở n dự đoán, dự phòng n − 1 | sparrow chỉ thử 2 góc có xác suất cao | chọn chiến lược cho từng file |
| Tình trạng dữ liệu | ✅ có 60 nhãn (eval60, 60 phút); chờ vòng nhãn 1000 file | ⏳ cần sơ đồ: chỉ có từ vòng nhãn mới (tag có `poses_gz`) | ⏳ cần chạy các chiến lược nhanh trên các file train |

## Chia dữ liệu và chọn mô hình

- **Hold-out:** 200 file trong `configs/val200.txt`, không bao giờ được train.
- **Phần còn lại:** dùng `GroupKFold` 5 phần theo file, nên các dòng của cùng một file không nằm ở cả hai phía.
- **Chọn mô hình:** `config.json` liệt kê các loại mô hình và các seed. Mỗi cặp (loại, seed) được đánh giá bằng CV, kết quả ghi vào `cv.csv`. Chọn loại có điểm CV trung bình tốt nhất qua các seed, lấy seed tốt nhất của loại đó, rồi fit lại trên toàn tập train và lưu `model.joblib`.
- **Quyết định giữ hay bỏ:** không dựa trên `metrics.json`. Phải chạy solver 2 phút trên val200, một lần có mô hình và một lần không, cùng commit (brief 07, mục "Quy trình đánh giá").

## Lệnh chạy

```powershell
uv run python -m ml.ai.build_features
```
```powershell
uv run python -m ml.ai.build_labels --config c24
```
```powershell
uv run python -m ml.ai.model_n.train
```
```powershell
uv run python -m ml.ai.model_angle.train
```
```powershell
uv run python -m ml.ai.model_strategy.train
```

- `build_features` đọc 1000 file, mất khoảng 1 phút.
- `build_labels` cần git và mạng, vì nó fetch tag về `results/.tag_cache`.
- Mỗi lệnh train mất vài giây đến vài phút.

## Định dạng `strategy_runs.csv` (cần tạo)

```
file,strategy,n,n_max,valid,time_s
set_000001,c24_120,26,32,1,118.2
set_000001,tile_120,24,32,1,119.0
```

Mỗi chiến lược nhanh chạy **cùng ngân sách thi**, dưới 2 phút, trên cùng các file. Thiếu file ở chiến lược nào thì file đó bị bỏ.
