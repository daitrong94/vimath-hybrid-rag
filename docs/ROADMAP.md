# Lộ trình (Roadmap)

**Hạn cuối:** Thứ Bảy 16/01/2027 · **Yêu cầu nộp bài:** `TBD` · Cập nhật kế hoạch: 21/12/2026.

Nguyên tắc: đạt **kết quả tối thiểu chạy được end-to-end (MVR)** càng sớm càng tốt, sau đó mới mở rộng. Mã chưa làm được đánh dấu `TODO(Mx)` theo mốc bên dưới.

Kế hoạch ban đầu (hạn 03/01/2027, golden set 160 câu) bị trễ khoảng 4 tuần ở bước dữ liệu. Bản này lùi các mốc theo hạn mới và giảm golden set còn **96 câu**.

## Mốc kiểm tra

| Mốc | Ngày | Tiêu chí hoàn thành |
|---|---|---|
| M0 – Khung dự án | 22/11/2026 ✅ | Skeleton, tài liệu, cấu hình, test smoke chạy được |
| M1 – Corpus v1 | 27/12/2026 | Đủ 8 tập đã OCR, sửa lỗi và tách chunk. Tối thiểu: lớp 6 và lớp 8 |
| **M2 – MVR** ⭐ | **30/12/2026** | `run_eval.py --methods bm25 dense` xuất bảng từ dữ liệu thật trên ít nhất 32 câu |
| M3 – Graph + golden v1 | 03/01/2027 | Golden set 96 câu đã đóng băng; KG đã hiệu đính và qua kiểm tra |
| M4 – Benchmark truy hồi | 07/01/2027 | Graph, Hybrid, Hybrid + Rerank; Bảng 1, 2, 4 trên test |
| M5 – Sinh + demo | 12/01/2027 | `answer()`, demo Gradio (10/01), đánh giá sinh (Bảng 3), phân tích lỗi |
| M6 – Nộp bài | 16/01/2027 | Báo cáo, slide, README có kết quả, kiểm tra tái lập từ bản clone sạch |

## Kế hoạch theo tuần

### 21/12 – 27/12: Dữ liệu → M1

- [x] Chọn công cụ OCR (so sánh 7 phương án trên `g6v1`): `gpt-6-luna`
- [x] OCR, sửa lỗi, tách chunk Toán 6 – Tập 1
- [x] Độ đo truy hồi, BM25, `run_eval.py` phần truy hồi, công cụ tìm chunk (`scripts/search.py`)
- [x] OCR và tách chunk 7 tập còn lại ([kết quả](../results/tables/ocr_full_corpus.md))
- [x] Rà lỗi OCR 7 tập: đối chiếu với ảnh trang mọi chunk dùng trong golden set
- [x] Golden set: bản nháp 96 câu do LLM soạn (câu hỏi + nhãn), `scripts/check_golden.py`
- [ ] Duyệt nhãn bản nháp (file duyệt: `data/processed/golden_review.md`)

### 28/12 – 03/01: MVR ⭐ → M2, M3

- [x] Dense (bge-m3 + FAISS): code, test, [notebook Colab](../notebooks/colab_dense.ipynb)
- [x] Chạy notebook trên Colab T4: mã hóa 4.247 chunk, tìm thử
- [ ] **M2:** bảng BM25 vs. Dense đầu tiên từ dữ liệu thật
- [ ] Hoàn thành golden set 96 câu, kiểm tra chất lượng, **đóng băng `golden_v1`**
- [x] KG bản nháp: bài/chương từ mục lục, khái niệm và quan hệ do LLM soạn, `scripts/build_kg.py`
- [ ] Duyệt KG (file duyệt: `data/processed/kg_review.md`), ưu tiên quan hệ `prerequisite_of`

### 04/01 – 10/01: Hybrid, sinh câu trả lời → M4

- [x] Liên kết khái niệm ↔ chunk; Graph retriever: code, test
- [ ] RRF, reranker; tinh chỉnh trên dev
- [ ] Benchmark truy hồi trên test; ablation ưu tiên: A3 (bỏ Graph), A2 (chuẩn hóa), A8 (câu hỏi không dấu)
- [ ] Prompt, `api.answer()`; chọn mô hình `final` và `judge`; demo Gradio

### 11/01 – 16/01: Đánh giá sinh, báo cáo → M5, M6

- [ ] Hiệu chỉnh LLM-judge, đánh giá sinh trong ngân sách (Bảng 3)
- [ ] Phân tích lỗi theo [EVALUATION.md, mục 9](EVALUATION.md#9-phân-tích-lỗi)
- [ ] Báo cáo theo [REPORT_OUTLINE.md](REPORT_OUTLINE.md); slide; cập nhật README

## Quy tắc ưu tiên khi trễ tiến độ

1. Giữ bằng được M2 (MVR): nếu chưa đủ sách, chạy MVR trên lớp 6 và 8 trước.
2. KG chỉ gồm các khái niệm liên quan đến golden set.
3. Đánh giá sinh có thể thu gọn về closed-book vs. Hybrid + Rerank.
4. Mục tùy chọn (fine-tune embedding, phân loại lớp/chủ đề) chỉ làm khi đã đạt M4.

## Việc còn mở (cần thông tin)

- [ ] Yêu cầu nộp bài của môn học (báo cáo, slide, demo, số trang)
- [ ] Mã dataset DHMATH trên Hugging Face + giấy phép
- [ ] Mô hình `final` (GPT hay Claude) và `judge`
- [ ] Tên hội thảo mục tiêu và định dạng bài báo
