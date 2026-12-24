# Kết quả OCR 8 tập SGK Toán 6–9

Ngày OCR: 21/12/2026; tách chunk lại sau khi rà: 24/12/2026. Model `gpt-6-luna`, prompt `ocr-v2`. Nguồn số liệu: [`ocr_runs.csv`](ocr_runs.csv) (trang, token, chi phí) và `scripts/build_corpus.py --stage chunk` (bài, chunk). Lý do chọn model: [`ocr_comparison_g6v1.md`](ocr_comparison_g6v1.md).

## Tổng quan

| Tập | Trang OCR (lỗi) | Giá niêm yết (USD) | Bài học có nội dung / trong mục lục | Bài tập có số | Chunk |
|---|---|---|---|---|---|
| Toán 6 – Tập 1 | 126 (0) | 0,0840 | 22 / 22 | 233 | 660 |
| Toán 6 – Tập 2 | 114 (0) | 0,0738 | 21 / 21 | 162 | 514 |
| Toán 7 – Tập 1 | 122 (0) | 0,0778 | 19 / 19 | 165 | 500 |
| Toán 7 – Tập 2 | 118 (0) | 0,0739 | 18 / 18 | 164 | 481 |
| Toán 8 – Tập 1 | 127 (0) | 0,0815 | 20 / 20 | 182 | 547 |
| Toán 8 – Tập 2 | 142 (0) | 0,0910 | 19 / 19 | 192 | 538 |
| Toán 9 – Tập 1 | 123 (0) | 0,0826 | 17 / 17 | 168 | 535 |
| Toán 9 – Tập 2 | 134 (0) | 0,0855 | 15 / 15 | 173 | 470 |
| **Tổng** | **1.006 (0)** | **0,6501** | **151 / 151** | **1.439** | **4.245** |

- Giá niêm yết là chi phí nếu OCR cả tập một lần. Tổng thực trả cho OpenAI từ đầu dự án, gồm cả prompt cũ và thử model: 0,78 USD.
- Bốn file Tập 2 tải lần đầu bị thiếu nửa sau; đã thay bằng bản đầy đủ và OCR thêm 254 trang (0,1587 USD). Trang trùng với bản cũ (đã so ảnh) dùng lại kết quả OCR cũ. Vì vậy trong `ocr_runs.csv`, bốn tập này có hai dòng: dòng cuối là bản đầy đủ.

## Chunk theo loại

| Tập | Bài tập | Giải thích | Ví dụ | Định lí, quy tắc | Định nghĩa | Công thức | Khác |
|---|---|---|---|---|---|---|---|
| g6v1 | 364 | 151 | 71 | 28 | 22 | 2 | 22 |
| g6v2 | 267 | 134 | 52 | 17 | 23 | 0 | 21 |
| g7v1 | 267 | 112 | 56 | 27 | 18 | 1 | 19 |
| g7v2 | 252 | 112 | 59 | 18 | 19 | 3 | 18 |
| g8v1 | 280 | 122 | 72 | 26 | 20 | 7 | 20 |
| g8v2 | 292 | 114 | 72 | 20 | 18 | 3 | 19 |
| g9v1 | 257 | 122 | 94 | 12 | 27 | 6 | 17 |
| g9v2 | 246 | 105 | 65 | 11 | 22 | 6 | 15 |
| **Tổng** | **2.225** | **972** | **541** | **159** | **169** | **28** | **151** |

Loại của khung kiến thức được gán bằng luật (`chunking.box_rules`), có thể còn sai một số khung.

## Đã kiểm tra

- Số thứ tự bài tập trong mỗi chương liên tục, không thiếu số nào.
- Không có `$` chưa đóng, không có ký tự đánh dấu "không đọc được".
- Mục lục đọc đúng: số bài liên tục, chương đúng thứ tự.
- So với ảnh gốc 14 trang của 7 tập sau `g6v1` (5 trang nhiều công thức lớp 8–9; 9 trang hình học: g6v2 tr. PDF 62, g7v1 tr. 54 và 78, g7v2 tr. 76, g8v1 tr. 81, g8v2 tr. 87, g9v1 tr. 104, g9v2 tr. 74 và 99): không thấy lỗi chữ hay công thức.
- 24/12/2026: đối chiếu với ảnh trang mọi chunk dùng trong golden set của 7 tập sau `g6v1`. Có một từ sai (g7v2 tr. 69), một chỗ sai kí hiệu góc (g9v1 tr. 91); khung định nghĩa sin, côsin, tang, côtang (g9v1 tr. 70) bị gộp vào đoạn giải thích. Đã sửa trong `configs/ocr_corrections/`.

## Chưa kiểm tra

- Chỉ `g6v1` được rà từng từ và có file sửa lỗi (20 chỗ). 7 tập còn lại mới rà các chunk của golden set, **phần còn lại chưa rà từng từ**, nên có thể còn lỗi đọc nhầm; chưa đo tỉ lệ lỗi.
- Hình vẽ chỉ được ghi thành `[Hình x.y]` kèm nhãn; nội dung hình không có trong văn bản.
- Kí hiệu song song lúc là `//`, lúc là `\parallel`, chưa thống nhất. Kí hiệu đồng dạng `∽` được ghi là `\sim`.
