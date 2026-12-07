# hakathon-iu

Solver xếp sơ đồ cắt vải cho IT Hackathon 2026: xếp nhiều bộ mảnh rập (đa giác, hình tròn) nhất lên tấm vải 6000 × 1500 mm, khe cắt 1 mm giữa các mảnh, tối thiểu diện tích vải thừa (WA). Repo gồm checker nội bộ, engine xếp hình, chiến lược + tối ưu, phần AI hỗ trợ và app demo.

## Mục lục

- [Cài đặt](#cài-đặt)
- [Chạy nhanh](#chạy-nhanh)
- [Cấu trúc thư mục](#cấu-trúc-thư-mục)
- [Dữ liệu](#dữ-liệu)
- [Kiểm thử](#kiểm-thử)
- [Đóng góp](#đóng-góp)
- [Thành viên](#thành-viên)
- [Giấy phép](#giấy-phép)

## Cài đặt

<!-- TODO -->

## Chạy nhanh

<!-- TODO -->

## Cấu trúc thư mục

```
hakathon-iu/
├── nesting_core/          # Lõi solver (thư viện Python)
│   ├── engine/            # Đặt mảnh: bottom-left fill, no-fit polygon
│   ├── strategies/        # Chiến lược xếp: tham lam, lát gạch, kết hợp
│   └── optimize/          # Tối ưu thứ tự và góc xoay: GA, SA
├── ml/                    # Phần AI hỗ trợ solver
│   ├── model1_order_angle/  # Model gợi ý thứ tự mảnh và góc xoay
│   ├── model2_strategy/     # Model chọn chiến lược theo từng bộ test
│   ├── optuna/              # Dò siêu tham số
│   └── rl/                  # Nhánh thử nghiệm học tăng cường
├── app/                   # App demo
│   ├── backend/           # API gọi solver
│   └── frontend/          # Giao diện xem và chỉnh sơ đồ
├── data/
│   ├── raw/               # Dữ liệu train của BTC (không commit)
│   ├── processed/         # Dữ liệu sinh ra, kết quả chạy (không commit)
│   └── best_solutions/    # Lời giải tốt nhất cho từng bộ
├── configs/               # Cấu hình chạy solver, benchmark (YAML)
├── scripts/               # Script tiện ích: benchmark, sinh dữ liệu, ...
├── tests/                 # Test (pytest)
├── docs/
│   └── convention/        # Quy ước đặt tên và quy trình làm việc
├── .github/               # Template issue và PR
├── pyproject.toml         # Khai báo dự án, thư viện, cấu hình ruff và pytest
└── uv.lock                # Phiên bản cố định của thư viện (uv)
```

## Dữ liệu

<!-- TODO -->

## Kiểm thử

<!-- TODO -->

## Đóng góp

- [Quy ước đặt tên: nhánh, commit, PR, code, file](docs/convention/naming.md)
- [Quy ước làm việc](docs/convention/workflow.md)

## Thành viên

<!-- TODO -->

## Giấy phép

<!-- TODO -->
