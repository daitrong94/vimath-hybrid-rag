# Dữ liệu

> Mô tả nguồn dữ liệu, chính sách bản quyền, quy trình xử lý, lược đồ chunk, golden set và đồ thị kiến thức.
> Các thống kê (số trang, số chunk, …) chỉ được ghi sau khi chạy pipeline; mục chưa chạy ghi `TBD`.

## 1. Nguồn dữ liệu

### 1.1 Sách giáo khoa (corpus chính)

Bộ *Kết nối tri thức với cuộc sống* (NXB Giáo dục Việt Nam), Toán 6–9, mỗi lớp 2 tập, được chọn vì là bộ SGK thống nhất trên toàn quốc. Nguồn: Hành trang số (taphuan.nxbgd.vn). Người thực hiện tự tải và đặt file vào `data/raw/` **đúng tên** dưới đây (khai báo trong `configs/corpus.yaml: books`).

| `book_id` | Sách | File trong `data/raw/` | Trạng thái | `printed_page_offset` |
|---|---|---|---|---|
| `g6v1` | Toán 6 – Tập 1 | `toan6_tap1.pdf` | đủ, 126 trang | 1 |
| `g6v2` | Toán 6 – Tập 2 | `toan6_tap2.pdf` | đủ, 114 trang | 1 |
| `g7v1` | Toán 7 – Tập 1 | `toan7_tap1.pdf` | đủ, 122 trang | 1 |
| `g7v2` | Toán 7 – Tập 2 | `toan7_tap2.pdf` | đủ, 118 trang | 1 |
| `g8v1` | Toán 8 – Tập 1 | `toan8_tap1.pdf` | đủ, 127 trang | 2 |
| `g8v2` | Toán 8 – Tập 2 | `toan8_tap2.pdf` | đủ, 142 trang | 1 |
| `g9v1` | Toán 9 – Tập 1 | `toan9_tap1.pdf` | đủ, 123 trang | 2 |
| `g9v2` | Toán 9 – Tập 2 | `toan9_tap2.pdf` | đủ, 134 trang | 1 |

- `printed_page_offset` = số trang PDF − số trang in trong sách, dùng để trích dẫn đúng số trang.
- Cả 8 file đều chỉ là ảnh trang 1094×1536 px, không có lớp chữ.
- Khi thay file PDF, bước convert tự render lại ảnh trang (so mã băm của file), nhưng phải kiểm tra lại `printed_page_offset` và `toc_pages`: bản Toán 8 – Tập 2 tải lại có ít hơn một trang lót.

**Kết quả kiểm tra `g6v1` (24/11/2026):**

- File được ghép từ ảnh chụp từng trang (metadata: `pdf-lib`); mỗi trang là một ảnh 1094×1536 px nén không mất dữ liệu (ước tính khoảng 146 DPI với khổ sách rộng 19 cm), **không có lớp văn bản** nên phải OCR toàn bộ. Ảnh nét, dấu tiếng Việt rõ.
- Trang 1 là bìa, trang 2 là trang lót, trang 126 là bìa sau; số trang in liền mạch ở các trang lấy mẫu (PDF 3 → trang 2, …, PDF 124 → trang 123), nên `printed_page_offset = 1`.
- Mọi trang có watermark mờ "KẾT NỐI TRI THỨC / VỚI CUỘC SỐNG" ở giữa, cần lọc sau OCR (`normalize.strip_patterns`).
- Số bài nằm trong huy hiệu tròn "BÀI 8", không phải dòng tiêu đề; một số nhãn chỉ là biểu tượng (dấu "?" cho câu hỏi) nên OCR sẽ mất nhãn.
- Mỗi bài mở đầu bằng khung **"KHÁI NIỆM, THUẬT NGỮ"** liệt kê khái niệm của bài (ví dụ Bài 8: Chia hết, Ước, Bội), dùng để khởi tạo đồ thị kiến thức (mục 6.4).

### 1.2 Chương trình GDPT 2018 môn Toán (đối chiếu, tùy chọn)

- Ban hành kèm Thông tư 32/2018/TT-BGDĐT. Phần nội dung và "yêu cầu cần đạt" của từng lớp cho biết khái niệm nào thuộc lớp nào, có thể dùng để đối chiếu `grade_introduced` của đồ thị kiến thức. Bản nháp hiện tại lấy lớp từ SGK (mục 6.4).
- Văn bản quy phạm pháp luật không thuộc đối tượng bảo hộ quyền tác giả (Luật Sở hữu trí tuệ, Điều 15), nên danh sách khái niệm rút ra từ đó có thể commit. *(Ghi chú để tham khảo, không phải tư vấn pháp lý.)*
- Trạng thái: `TBD` (chưa tải).

### 1.3 Câu hỏi đánh giá

- **Golden set tự xây dựng** (96 câu), xem mục 5.
- **DHMATH (Hugging Face, tùy chọn):** lọc các bài phần THCS để bổ sung câu hỏi dạng vận dụng. `TBD`: mã dataset chính xác, giấy phép, cách lọc. Chỉ dùng nếu giấy phép cho phép; ghi `source: "dhmath"`.

## 2. Chính sách bản quyền

Nội dung SGK thuộc bản quyền của nhà xuất bản và tác giả. Repo này **không phân phối** nội dung SGK dưới bất kỳ hình thức nào.

| Được commit ✅ | Không được commit ❌ |
|---|---|
| Mã nguồn, cấu hình, test | PDF SGK (`data/raw/`) |
| Câu hỏi golden set (tự viết) + `chunk_id` | Markdown/OCR và chunk (`data/processed/`) |
| Cấu trúc đồ thị kiến thức: tên khái niệm, tên bài, quan hệ | Chỉ mục BM25/FAISS (sinh từ văn bản SGK) |
| Ví dụ tổng hợp (synthetic) | Kết quả từng câu có văn bản truy hồi/câu trả lời (`results/runs/`) |
| Bảng và biểu đồ số liệu tổng hợp | Output notebook chứa văn bản SGK |

**Cơ chế bảo vệ** (nhiều lớp):

1. `.gitignore` loại `data/raw/`, `data/processed/`, `results/runs/` và mọi file `*.pdf` (trừ trong `docs/`).
2. Hook pre-commit `forbid-textbook-data` và `forbid-pdf` chặn các file này, kể cả khi bị `git add -f`.
3. Hook `nbstripout` xóa output notebook trước khi commit.
4. CI kiểm tra lại không có file nào trong các thư mục trên được git theo dõi.

**Quy tắc bổ sung:**

- Câu hỏi golden set phải **tự viết bằng lời của mình**, không chép nguyên văn câu chữ hay bài tập trong SGK.
- Ứng viên KG do LLM gợi ý chỉ lưu tên khái niệm và `chunk_id` làm bằng chứng, không lưu trích dẫn văn bản.
- Demo Gradio chỉ chạy cục bộ (không `share=True`, không triển khai công khai) vì hiển thị đoạn trích SGK.
- Khi gửi đoạn trích SGK làm ngữ cảnh cho API LLM: điều khoản của một số gói miễn phí (ví dụ free tier của Gemini API) cho phép nhà cung cấp dùng dữ liệu gửi lên để cải thiện sản phẩm. Đọc điều khoản hiện hành trước khi chạy và hạn chế lượng văn bản gửi lên ở free tier.
- Báo cáo và slide chỉ trích ngắn (một định nghĩa, một công thức) để minh họa, có ghi nguồn.

## 3. Quy trình xử lý

```
data/raw/{file}.pdf
  └─ convert ───► data/processed/md/{book_id}.md (+ {book_id}.manifest.json)
       └─ normalize + chunk ─► data/processed/chunks/chunks.jsonl
```

### 3.1 Convert (OCR bằng mô hình đọc ảnh)

`uv run --extra ingest --extra llm python scripts/build_corpus.py --stage convert --books g6v1 --max-usd 0.5`

- PDF chỉ là ảnh nên phải OCR toàn bộ. Mỗi trang được gửi tới `gpt-6-luna` qua API OpenAI (`configs/corpus.yaml: ocr.vlm`, prompt `ocr-v2`), nhiều trang cùng lúc, có cache và giới hạn chi phí. Chạy lại chỉ gửi các trang còn thiếu.
- **Cách chọn:** so sánh Marker, MinerU, Gemini 3.8 Flash và 4 model OpenAI trên các trang mẫu, xem [kết quả so sánh](../results/tables/ocr_comparison_g6v1.md). Marker `fast` hỏng số mũ, MinerU `basic` mất chữ có dấu, Gemini miễn phí chỉ cho 20 lượt mỗi ngày.
- Đầu ra: `data/processed/md/{book_id}.md` có mốc `<!-- page: N -->`, kèm `{book_id}.manifest.json` (model, prompt, thời gian, token từng trang, trang lỗi). Chi phí mỗi lần chạy ghi vào `results/tables/ocr_runs.csv`.
- **Hạn chế đã biết:** model đôi khi đọc sai từ hoặc nhầm dấu chia hết `⋮` với dấu chia `:`, nên mỗi cuốn có thể có một file sửa lỗi (mục 3.2). `g6v1` đã rà riêng; ở 7 tập còn lại đã đối chiếu với ảnh trang các chunk dùng trong golden set, phần còn lại chưa rà từng từ.
- **Bên thứ ba:** ảnh trang được gửi tới nhà cung cấp mô hình (Google: 20 trang ở gói miễn phí; OpenAI: cả 8 tập), do người thực hiện quyết định ngày 21/12/2026. Theo tài liệu của OpenAI, dữ liệu API mặc định không dùng để huấn luyện; request đặt `store=False`. Trang bản quyền của sách (PDF tr. 125) ghi không được sao chép, lưu trữ khi chưa có văn bản cho phép của NXB, nên cần nêu rõ cách dùng dữ liệu này với giảng viên và trong báo cáo.

### 3.2 Sửa lỗi và chuẩn hóa

`uv run python scripts/build_corpus.py --stage chunk --books g6v1` lần lượt:

1. Unicode NFC, bỏ ký tự vô hình, đổi `&nbsp;` thành dấu cách.
2. Áp dụng các chỗ sửa OCR trong `configs/ocr_corrections/{book_id}.yaml`. Mỗi mục đã đối chiếu với ảnh trang; script dừng nếu chuỗi cần sửa không còn khớp (ví dụ sau khi OCR lại).
3. LaTeX: `\(...\)` → `$...$`; `\dfrac`, `\tfrac` → `\frac`; bỏ `\left`/`\right`; `{,}` → `,`; khoảng trắng hàng nghìn thống nhất là `\,`. Giữ dấu phẩy thập phân.
4. Bỏ dòng watermark.

Kiểu đặt dấu thanh (`luỹ`/`lũy`), biến thể i/y và viết công thức thành chữ chỉ áp dụng cho **khóa tìm kiếm** (tuần BM25), văn bản hiển thị giữ nguyên.

### 3.3 Chunk

- **Chương và bài lấy từ mục lục** (`toc_pages` trong config, `ingest/toc.py`), không lấy từ tiêu đề trang. Script dừng nếu số bài không liên tục hoặc chương sai thứ tự, và cảnh báo các bài có trong mục lục nhưng không có nội dung. Bỏ bảng tra cứu, bảng giải thích thuật ngữ và trang xuất bản.
- Trong mỗi bài, nhãn in đậm ("Ví dụ 1", "HĐ2", "3.14") và khung màu quyết định ranh giới. Mỗi định nghĩa, định lí, ví dụ (kèm lời giải), bài tập là một chunk; các đoạn giải thích liền nhau trong cùng mục được gộp tới `max_chars`.
- Khung kiến thức không có nhãn được phân loại bằng `box_rules`: xét mẫu câu trong khung, rồi đến tiêu đề mục ("Định lí Thalès", "Dấu hiệu nhận biết…"), để gán công thức, quy tắc/tính chất (`theorem`) hoặc định nghĩa; còn lại là `explanation`. Đây là quy tắc heuristic, có thể phân loại chưa đúng một số khung.
- Bong bóng lời thoại được giữ trong chunk mà nó đi kèm, mở đầu bằng "Ghi chú:".
- Đầu ra: `data/processed/chunks/{book_id}.jsonl` và `chunks.jsonl` (gộp mọi cuốn).

**Corpus v1 (cập nhật 24/12/2026):** 8 tập, 1.006 trang, **4.245 chunk**: 2.225 bài tập, 972 giải thích, 541 ví dụ, 159 định lí/quy tắc, 169 định nghĩa, 151 phần mở đầu bài (`other`), 28 công thức. Có nội dung của cả 151 bài học. Bảng theo từng tập và các bước kiểm tra: [ocr_full_corpus.md](../results/tables/ocr_full_corpus.md).

## 4. Lược đồ chunk

Nguồn chuẩn: lớp `Chunk` trong [`src/vimath_rag/schemas.py`](../src/vimath_rag/schemas.py).

| Trường | Kiểu | Mô tả |
|---|---|---|
| `chunk_id` | str | `g{grade}-{unit}-{type}-{nn}`, xem mục 4.1 |
| `grade` | int (6–9) | Lớp |
| `volume` | int (1–2) | Tập |
| `unit_id` | str | Đơn vị bài học, ví dụ `g8-b12`; trùng id nút bài học trong KG |
| `chapter`, `chapter_title` | int?, str? | Số chương (chữ số Ả Rập) và tên chương |
| `lesson`, `lesson_title` | int?, str? | Số bài và tên bài (`null` với đơn vị không phải bài) |
| `section` | str? | Tiêu đề mục trong bài |
| `type` | enum | `definition` · `theorem` · `formula` · `example` · `exercise` · `explanation` · `other` |
| `label` | str? | Nhãn hiển thị, ví dụ "Ví dụ 2", "Bài 2.15" |
| `text` | str | Markdown + LaTeX (`$...$`). **Có bản quyền, không commit** |
| `page_start`, `page_end` | int | Trang PDF (bắt đầu từ 1) |
| `concepts` | list[str] | Id khái niệm KG liên kết với chunk |
| `extraction` | `text_layer` \| `ocr` | Cách lấy văn bản (phục vụ phân tích lỗi) |
| `source_file` | str | Ví dụ `toan8_tap1.pdf` |
| `corpus_version` | str | Phiên bản corpus, tăng khi quy tắc chunk thay đổi |

Hai loại `explanation` (văn bản giải thích, hoạt động HĐ, nhận xét) và `other` được thêm vào năm loại của đề bài để khối nào cũng có loại.

Ví dụ (giá trị minh họa, văn bản tổng hợp, không trích SGK):

```json
{
  "chunk_id": "g6-b10-definition-01",
  "grade": 6, "volume": 1, "unit_id": "g6-b10",
  "chapter": 2, "chapter_title": "(minh họa)",
  "lesson": 10, "lesson_title": "(minh họa)",
  "section": "(minh họa)",
  "type": "definition", "label": null,
  "text": "(văn bản tổng hợp) Số nguyên tố là số tự nhiên lớn hơn 1 chỉ có hai ước là 1 và chính nó.",
  "page_start": 38, "page_end": 38,
  "concepts": ["so-nguyen-to"],
  "extraction": "ocr", "source_file": "toan6_tap1.pdf", "corpus_version": "v1"
}
```

### 4.1 Quy ước `unit_id` và `chunk_id`

`unit_id = g{grade}-{unit}`, trong đó `unit` là (bảng mã sẽ chốt sau khi xem cấu trúc PDF thật):

| Mã `unit` | Đơn vị | Ví dụ |
|---|---|---|
| `b{nn}` | Bài số nn (2 chữ số) | `g8-b05` |
| `c{nn}-ltc{m}` | Luyện tập chung thứ m của chương nn | `g6-c02-ltc1` |
| `c{nn}-btcc` | Bài tập cuối chương nn | `g7-c03-btcc` |
| `c{nn}-intro` | Phần mở đầu chương (nếu có nội dung) | `g9-c01-intro` |
| `v{t}-tn{m}` | Hoạt động thực hành trải nghiệm thứ m của tập t | `g6-v1-tn1` |

`chunk_id = {unit_id}-{type}-{nn}`, với `nn` là thứ tự (2–3 chữ số) **trong cùng đơn vị và cùng loại**, theo thứ tự đọc. Ví dụ: `g8-b12-theorem-01`, `g6-c02-ltc1-exercise-03`.

- **Ổn định:** vì đếm theo (đơn vị, loại), thêm hoặc bớt một đoạn giải thích không làm đổi id của định lí hay ví dụ.
- **Khi đổi quy tắc chunk:** tăng `corpus_version`; `run_eval.py` kiểm tra mọi id trong golden set còn tồn tại và báo các id bị mất để cập nhật nhãn.
- Số chương và số bài được giả định đánh liên tục qua hai tập của một lớp (cần xác nhận), nên `volume` không nằm trong id.

## 5. Golden set

### 5.1 Định dạng

- File chính: `data/golden_set/golden_v1.jsonl` (bản nháp 96 câu, đang duyệt nhãn). Ví dụ: `data/golden_set/examples.jsonl` (3 câu tổng hợp). JSON Schema: `data/golden_set/schema.json`, sinh từ lớp `GoldItem` bằng `scripts/export_schemas.py`.

| Trường | Bắt buộc | Mô tả |
|---|---|---|
| `qid` | ✅ | `q0001`, `q0002`, … (ví dụ tổng hợp: `ex-001`, …) |
| `question` | ✅ | Câu hỏi bằng lời của học sinh |
| `grade` | ✅ | Lớp của học sinh hỏi; mọi chunk gold phải có lớp ≤ `grade` |
| `qtype` | ✅ | `definition` · `formula` · `prerequisite` · `applied` |
| `gold_chunk_ids` | ✅ | Chunk trả lời trực tiếp (relevance = 2) |
| `supporting_chunk_ids` | | Chunk có ích nhưng chưa đủ để trả lời (relevance = 1) |
| `gold_concept_ids` | ✅ với `prerequisite` | Id khái niệm trong KG |
| `reference_answer` | | Đáp án ngắn tự viết |
| `source` | ✅ | `self` (người gán nhãn tự viết) · `dhmath` · `synthetic` (LLM soạn, người duyệt) |
| `split` | ✅ | `dev` · `test` |
| `notes` | | Ghi chú |

Ví dụ:

```json
{"qid": "ex-003", "question": "Trước khi học rút gọn phân số, em cần ôn lại những kiến thức nào?",
 "grade": 6, "qtype": "prerequisite",
 "gold_chunk_ids": ["g6-b11-definition-02"], "supporting_chunk_ids": ["g6-b10-example-03"],
 "gold_concept_ids": ["ucln"], "reference_answer": null,
 "source": "synthetic", "split": "dev", "notes": "Ví dụ tổng hợp: id chunk chỉ để minh họa."}
```

### 5.2 Quy mô và phân bố

- **96 câu = 4 lớp × 4 loại × 6 câu** (giảm từ 160 câu ngày 21/12/2026 theo tiến độ).
- Chia mỗi ô (lớp × loại) thành 2 câu `dev` + 4 câu `test`, tức **32 dev / 64 test**. Chỉ tinh chỉnh (prompt, trọng số RRF, ngưỡng, …) trên `dev`; báo cáo kết quả trên `test`.
- Biến thể "không dấu" của tập test được sinh tự động (bỏ dấu) cho ablation A8, không cần gán nhãn thêm.

### 5.3 Định nghĩa loại câu hỏi

| Loại | Mô tả | Ví dụ (tự viết) | Gold thường là |
|---|---|---|---|
| `definition` | Hỏi khái niệm, định nghĩa | "Số nguyên tố là gì?" | chunk `definition` |
| `formula` | Hỏi công thức, định lí, tính chất, quy tắc | "Công thức tính diện tích hình thang là gì?" | `formula` / `theorem` (+ `example` hỗ trợ) |
| `prerequisite` | Hỏi kiến thức cần có trước | "Muốn học phương trình bậc hai em cần ôn lại gì?" | định nghĩa/định lí của khái niệm tiên quyết trực tiếp (thường ở bài hoặc lớp trước) + `gold_concept_ids` |
| `applied` | Hỏi cách làm, giải thích "vì sao", vận dụng vào tình huống | "Làm sao biết một tam giác có vuông không khi biết độ dài ba cạnh?" | `theorem` + `example` minh họa |

### 5.4 Hướng dẫn gán nhãn

1. **Chọn ô cần lấp** (lớp × loại) để giữ cân bằng, rồi chọn một bài trong lớp đó.
2. **Viết câu hỏi bằng lời của học sinh.** Không chép câu chữ SGK: vừa vì bản quyền, vừa để tránh thiên lệch từ vựng có lợi cho BM25. Đa dạng cách hỏi: văn nói, viết tắt (ƯCLN), ký hiệu viết bằng chữ ("x bình phương") hoặc kiểu gõ máy ("x^2"). Viết có dấu; biến thể không dấu được sinh tự động.
3. **Tìm chunk gold bằng nhiều cách** (tìm bằng `scripts/search.py`, đọc cả bài với `--unit`, tìm bằng Dense trong `notebooks/colab_dense.ipynb`) để không thiên vị một phương pháp. Ghi `gold_chunk_ids` (đủ để trả lời) và `supporting_chunk_ids` (có ích).
4. **Đặt `grade`** là lớp của học sinh hỏi. Với câu `prerequisite`, chunk gold có thể thuộc lớp thấp hơn.
5. **Câu `prerequisite`:** ghi `gold_concept_ids` theo KG (chưa có KG thì đặt id theo quy ước slug ở mục 6.1; KG phải có các nút này). Chunk gold là định nghĩa/định lí của các khái niệm tiên quyết **trực tiếp** (1 bước), không liệt kê cả chuỗi; khái niệm xa hơn đưa vào `supporting_chunk_ids` nếu thật sự có ích.
6. **`reference_answer`** (khuyến khích với `definition` và `formula`): 1–2 câu tự viết.
7. **LLM chỉ được dùng để gợi ý cách diễn đạt câu hỏi.** Mọi nhãn do người gán nhãn kiểm tra; ghi vào `notes` nếu câu hỏi do LLM gợi ý.
8. **Kiểm tra chất lượng:** (a) câu hỏi trả lời được bằng SGK; (b) mọi id tồn tại trong corpus hiện tại, đủ số câu mỗi ô (`uv run python scripts/check_golden.py`, đồng thời sinh file duyệt `data/processed/golden_review.md` có nội dung các chunk được gán, git bỏ qua); (c) không có câu trùng lặp; (d) sau một tuần, gán nhãn lại 10% số câu để đo độ nhất quán của chính người gán nhãn (`TBD`).
9. **Đóng băng `golden_v1`** (mốc M3) trước khi chạy benchmark chính. Sửa sau thời điểm đó thì tạo `golden_v2` và ghi lý do.

## 6. Lược đồ đồ thị kiến thức (KG)

Nguồn chuẩn: [`data/kg/schema.yaml`](../data/kg/schema.yaml) (mã nguồn đọc trực tiếp file này). Ví dụ nhỏ: [`data/kg/example_graph.json`](../data/kg/example_graph.json). Kiểm tra: `uv run python scripts/build_kg.py --validate <file>`.

### 6.1 Nút

| Loại | Id | Thuộc tính bắt buộc | Thuộc tính tùy chọn | Ví dụ |
|---|---|---|---|---|
| `concept` | slug ASCII không dấu, ví dụ `so-nguyen-to` | `name`, `kind`, `grade_introduced` | `aliases`, `description`, `curriculum_ref` | Số nguyên tố (`kind: concept`, lớp 6) |
| `lesson` | trùng `unit_id`, ví dụ `g6-b10` | `grade`, `title` | `number`, `volume`, `chapter` | Toán 6, Bài 10 |
| `chapter` | `g{grade}-c{nn}`, ví dụ `g6-c02` | `grade`, `number`, `title` | | Toán 6, Chương II |

- `kind` ∈ `topic`, `concept`, `theorem`, `formula`, `property`, `method`.
- `grade_introduced` có thể nhỏ hơn 6 với khái niệm tiên quyết từ tiểu học (khái niệm đó không có bài trong corpus).

### 6.2 Cạnh

| Loại | Từ → Đến | Ý nghĩa | Ràng buộc | Ví dụ |
|---|---|---|---|---|
| `prerequisite_of` | concept → concept | Cần biết A trước khi học B | Không có chu trình; `grade_introduced(A) ≤ grade_introduced(B)` | `uoc-va-boi → so-nguyen-to` |
| `related_to` | concept — concept | Liên quan (đối xứng) | Chỉ lưu một chiều | `so-nguyen-to — hop-so` |
| `part_of` | concept → concept; lesson → chapter | Thuộc về | Không có chu trình | `g6-b10 → g6-c02` |
| `appears_in_lesson` | concept → lesson | Khái niệm xuất hiện trong bài | `role` ∈ `introduced`, `used` | `so-nguyen-to → g6-b10` (`introduced`) |

Ràng buộc theo chương trình: khái niệm từ lớp 6 trở lên có đúng một bài `introduced`, cùng lớp với `grade_introduced`; khái niệm tiên quyết không được giới thiệu ở bài sau khái niệm cần nó. Khái niệm học lại ở lớp trên (ví dụ hình bình hành: lớp 6, rồi lớp 8) là **một** nút, gắn `introduced` với bài đầu tiên.

### 6.3 Định dạng file

| File | Ai ghi | Nội dung |
|---|---|---|
| `data/kg/curated/concepts.csv` | hiệu đính tay | `id, name, kind, grade_introduced, introduced_in, aliases, status` (các tên khác cách nhau bằng `;`) |
| `data/kg/curated/edges.csv` | hiệu đính tay | `source, type, target, status` |
| `data/kg/derived/lessons.csv` | `build_kg.py --derive` | bài, chương (từ mục lục SGK) |
| `data/kg/derived/usage.csv` | `build_kg.py --derive` | khái niệm được dùng ở bài khác: `concept, lesson, n_chunks` |
| `data/kg/graph.json` | `build_kg.py` | đồ thị JSON node-link (`graph`, `nodes`, `edges`), cùng định dạng với `example_graph.json` |

- `status`: `candidate` (nháp, chưa duyệt) · `accepted` · `rejected`. `configs/corpus.yaml: kg_build.statuses` chọn loại nào được đưa vào đồ thị.
- Mọi file chỉ chứa tên và quan hệ, không có văn bản SGK. File duyệt `data/processed/kg_review.md` không commit.

### 6.4 Quy trình xây dựng

1. `chapter`, `lesson`: từ mục lục SGK (tên bài là thông tin ngắn mang tính sự kiện).
2. `concept` và quan hệ: bản nháp do Claude (LLM) soạn trong phiên làm việc, dựa trên khung "KHÁI NIỆM, THUẬT NGỮ", tiêu đề mục và khung kiến thức của từng bài. Mọi dòng ở trạng thái `candidate` cho tới khi có người duyệt.
3. `appears_in_lesson` (`used`): suy ra tự động. Tên hoặc tên khác của khái niệm phải có trong ít nhất `usage_min_chunks` chunk của bài. Khớp cụm dài nhất ("ước chung lớn nhất" không tính là "ước"), bỏ qua khác biệt `lí/lý`, `luỹ/lũy`, và không gắn khái niệm mà bài sau mới giới thiệu.
4. `scripts/build_kg.py` dựng đồ thị rồi kiểm tra bằng `kg.schema.validate_graph`. Hai khái niệm trùng tên là lỗi.
5. Người hiệu đính đọc `kg_review.md`, sửa CSV và đổi `status`, chạy lại script.

**Thống kê bản nháp (25/12/2026):** 39 chương, 151 bài, 280 khái niệm; cạnh: 517 `prerequisite_of`, 19 `related_to`, 158 `part_of`, 271 `introduced`, 686 `used`. **Chưa dòng nào được người duyệt** (823 dòng `candidate`).

**Hạn chế:**

- Golden set và KG đều do cùng một LLM soạn nháp, nên kết quả của phương pháp Graph (nhất là câu hỏi `prerequisite`) có thể cao hơn thực tế. Cần người duyệt độc lập và nêu rõ trong báo cáo.
- Lớp của các khái niệm tiểu học (`grade_introduced` < 6) chưa đối chiếu với Chương trình GDPT 2018.
