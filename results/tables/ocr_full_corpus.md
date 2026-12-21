# Kết quả OCR 8 tập SGK Toán 6–9

Ngày chạy: 21/12/2026. Model `gpt-6-luna`, prompt `ocr-v2`. Nguồn số liệu: [`ocr_runs.csv`](ocr_runs.csv) (trang, token, chi phí) và `scripts/build_corpus.py --stage chunk` (bài, chunk). Lý do chọn model: [`ocr_comparison_g6v1.md`](ocr_comparison_g6v1.md).

## Tổng quan

| Tập | Trang OCR (lỗi) | Giá niêm yết (USD) | Bài học có nội dung / trong mục lục | Bài tập có số | Chunk |
|---|---|---|---|---|---|
| Toán 6 – Tập 1 | 126 (0) | 0,0840 | 22 / 22 | 233 | 660 |
| Toán 6 – Tập 2 ⚠️ | 58 (0) | 0,0374 | 13 / 21 | 99 | 321 |
| Toán 7 – Tập 1 | 122 (0) | 0,0778 | 19 / 19 | 165 | 500 |
| Toán 7 – Tập 2 ⚠️ | 60 (0) | 0,0404 | 11 / 18 | 99 | 279 |
| Toán 8 – Tập 1 | 127 (0) | 0,0815 | 20 / 20 | 182 | 548 |
| Toán 8 – Tập 2 ⚠️ | 73 (0) | 0,0492 | 12 / 19 | 101 | 303 |
| Toán 9 – Tập 1 | 123 (0) | 0,0826 | 17 / 17 | 168 | 535 |
| Toán 9 – Tập 2 ⚠️ | 68 (0) | 0,0440 | 9 / 15 | 99 | 243 |
| **Tổng** | **757 (0)** | **0,4969** | **123 / 151** | **1.146** | **3.389** |

7 tập chạy sau `g6v1` có giá niêm yết 0,4129 USD, thực trả 0,4064 USD (một số trang đã có trong cache). Tổng chi cho OpenAI từ đầu dự án, gồm cả lần chạy prompt cũ và thử model: 0,62 USD.

## ⚠️ Bốn file Tập 2 bị thiếu phần cuối

File PDF tải về dừng giữa sách rồi tới bìa sau, trong khi mục lục còn tiếp. Đây là lỗi của file nguồn, không phải của OCR.

| Tập | Số trang in cuối có trong file | Mục cuối trong mục lục bắt đầu ở trang | Bài bị thiếu |
|---|---|---|---|
| Toán 6 – Tập 2 | 56 | 111 | 36–43 |
| Toán 7 – Tập 2 | 58 | 115 | 31–37 |
| Toán 8 – Tập 2 | 70 | 139 | 33–39; Bài 32 có thể thiếu phần cuối |
| Toán 9 – Tập 2 | 66 | 131 | 27–32 |

Khi có file đầy đủ, chạy lại `--stage convert` và `--stage chunk` cho bốn tập này, đồng thời sửa `skip_pages` trong `configs/corpus.yaml`.

## Chunk theo loại

| Tập | Bài tập | Giải thích | Ví dụ | Định lí, quy tắc | Định nghĩa | Công thức | Khác |
|---|---|---|---|---|---|---|---|
| g6v1 | 364 | 150 | 71 | 28 | 23 | 2 | 22 |
| g6v2 | 173 | 66 | 39 | 16 | 14 | 0 | 13 |
| g7v1 | 267 | 110 | 56 | 26 | 21 | 1 | 19 |
| g7v2 | 153 | 55 | 37 | 9 | 14 | 0 | 11 |
| g8v1 | 280 | 122 | 72 | 27 | 20 | 7 | 20 |
| g8v2 | 160 | 56 | 47 | 13 | 15 | 0 | 12 |
| g9v1 | 257 | 122 | 94 | 13 | 26 | 6 | 17 |
| g9v2 | 136 | 44 | 37 | 5 | 11 | 1 | 9 |
| **Tổng** | **1.790** | **725** | **453** | **137** | **144** | **17** | **123** |

Loại của khung kiến thức được gán bằng luật (`chunking.box_rules`), có thể còn sai một số khung.

## Đã kiểm tra

- Số thứ tự bài tập trong mỗi chương hiện có liên tục, không thiếu số nào.
- Không có `$` chưa đóng, không có ký tự đánh dấu "không đọc được".
- Mục lục đọc đúng: số bài liên tục, chương đúng thứ tự.
- So với ảnh gốc 9 trang của 7 tập mới (5 trang nhiều công thức lớp 8–9; 4 trang hình học: g7v1 tr. PDF 54 và 78, g8v1 tr. 81, g9v1 tr. 104): không thấy lỗi chữ hay công thức.

## Chưa kiểm tra

- Chỉ `g6v1` được rà từng từ và có file sửa lỗi (20 chỗ). 7 tập còn lại **chưa rà từng từ**, nên có thể còn lỗi đọc nhầm; chưa đo tỉ lệ lỗi.
- Hình vẽ chỉ được ghi thành `[Hình x.y]` kèm nhãn; nội dung hình không có trong văn bản.
- Kí hiệu song song lúc là `//`, lúc là `\parallel`, chưa thống nhất.
