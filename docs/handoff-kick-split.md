# Prompt bàn giao (vòng 2): đẩy n/n_max lên 0,91, dán nguyên văn vào phiên mới

---

Bạn tiếp tục một việc đang dở trong dự án IT Hackathon 2026 (bài xếp sơ đồ cắt vải). Trả lời bằng tiếng Việt.

## Đọc trước

1. `CLAUDE.md` ở thư mục gốc dự án (quy tắc, file khoá, quy ước code: hàm camelCase, uv, ruff, mã `STRATEGY_VERSION`).
2. `context/locked/de-bai-va-tieu-chi.md` (CẤM SỬA), `context/briefs/04-chien-luoc.md` mục 9d, `08-benchmark-chot.md` mục 3e, 3f.
3. Repo `tuongvii2327/back-to-name`, nhánh `exp/kick-split`: `docs/branch-exp-strip-90.md`, `docs/branch-exp-kick-split.md`.

## Mục tiêu người dùng

- n/n_max = **0,91** trên `configs/hard9.txt` (9 file, tổng n_max 205, cần 187 bộ). Kết quả làm **nhãn train AI**, thời
  gian chạy không quan trọng.
- Lặp: thử ý → đo → nếu tốt hơn thì cập nhật top 5 (`configs/top5_strip.json`) → tới 0,91 thì dừng.
- Validate: workflow **Benchmark** (GitHub Actions), `files=hard9`, `shards=9`, `workers=1`, điểm = Σn/Σn_max, mọi lời
  giải qua checker nội bộ. Hạn chế chạy nặng ở local.
- Được tạo nhánh phụ, commit/push thoải mái. **Commit không có dòng Co-Authored-By.** Mỗi nhánh có
  `docs/branch-<tên>.md` (lý do, cách làm, kết quả). Không đụng `main`.

## Trạng thái (2026-12-08 ~23:00 UTC): không có run nào đang chạy

Top 5 (`configs/top5_strip.json`, không đổi): #1 strip angle_step=90, tries=3, seed 0, 3600 s = **0,8439 (173)**;
#2 như trên seed 200 = 0,8439; #3–5 = 0,8390. Tốt nhất từng file qua mọi run: 174/205 = 0,849.

Kết quả vòng này (nhánh `exp/kick-split`, 3600 s/file):

| Run id | Tag | Cấu hình | n/n_max |
|---|---|---|---|
| 48129332552 | kick10 | chain step_s=180, first_frac=0.2, kick_frac=0.1 | 0,8390 (172) |
| 48129341280 | kick20 | như trên, kick_frac=0.2 | 0,8390 (172) |
| 48129742032 | polish0 | kick 0.1, lưu lời giải | 0,8390 (172) |
| 48156001200 | polish1 | warm_runs=polish0, warm_dir=warm | 0,8390 (172), y hệt polish0 |
| 48129349797 | split2 | split parts=2, inner chain | 0,8098 (166) |
| 48129356823 | split3 | parts=3 | 0,8049 (165) |

n từng file (kick/polish): 130:37/42, 167:9/11, 238:9/11, 339:25/32, 371:17/20, 518:18/21, 629:14/17, 688:28/33, 694:15/18.

Kết luận: ruin&recreate, polish tích luỹ (hội tụ sau 1 vòng), chia tấm vải đều không vượt 173. Trước đó đã thử không
vượt: xoay tự do, bước 180°, transpose, seed khác, lấp khe NFP, pairs, prebuffer, chain thường. Ở file 694 width sau nén
dao động 6187–6268 mm, cần ≤ 6000. Mức dùng vải 0,76–0,87, 0,91 cần 0,86–0,93. → sparrow có vẻ chạm trần trên bộ này.

## Hướng tiếp theo (người dùng chưa chọn, hỏi lại trước khi làm)

1. Ensemble 8+ seed × 9 file, lấy tốt nhất từng file: rẻ, dự kiến chỉ +1–3 bộ (~0,85).
2. Đổi cách tiếp cận: chiến lược mới thay/kèm sparrow (cụm mảnh ghép sẵn theo bộ, chọn bộ bỏ ra cho vừa, xếp hàng
   theo cột/tile cho mảnh lớn, rồi sparrow lấp phần còn lại). Tốn công code nhưng là cách duy nhất có khả năng gần 0,91.
3. Dừng ở 0,844, dùng top 5 làm nhãn train.

## Cách chạy một thí nghiệm

```
gh workflow run bench.yml -R tuongvii2327/back-to-name --ref <nhánh> -f strategy=<strip|chain|split> \
  -f "options=k=v,k=v" -f files=hard9 -f time_limit=3600 -f shards=9 -f workers=1 -f tag=<nhãn> \
  -f sparrow=6186a79ecc33ba74a4b559b74eb68910c830e073 [-f "warm_runs=<id> <id>"]
```

- `sparrow=<commit>` cần cho `chain`/`split`. Options tách dấu phẩy (không dùng option dạng list); `split` nhận option
  inner dạng `i_<tên>=...`. `warm_runs` + `warm_dir=warm` để khởi động ấm từ lời giải đã lưu.
- Giới hạn 20 job cùng lúc, mỗi run 9 job (~1 h 10 phút với 3600 s).
- Đọc kết quả: `uv run python scripts/hard9_summary.py <id>:<tag> ...` (tải artifact). **Nếu proxy chặn tải artifact**
  (blob.core.windows.net, xảy ra ở phiên cloud), đọc từ log:
  `gh run view <id> -R tuongvii2327/back-to-name --log | grep -oE "file=set_[0-9]+.json valid=\w+ n=[0-9]+ n_max=[0-9]+" | sort`

## Lưu ý vận hành

- Workflow "Combination runs" trên `main` có cron mỗi 6 giờ (00:15, 06:15, 12:15, 18:15 UTC), chiếm 20 job. Nếu nó
  chạy thì `gh run cancel <id>`; tắt hẳn bằng `gh workflow disable "Combination runs" -R tuongvii2327/back-to-name`
  (có thể cần người dùng cho phép).
- Đổi kết quả mặc định của chiến lược → tăng `STRATEGY_VERSION`, commit ghi `[sNNN]`.
- Trước khi push code: `uv run ruff check .`, `uv run pytest -q tests/test_strategies.py -k strip`.
