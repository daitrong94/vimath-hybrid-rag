# So sánh công cụ OCR trên Toán 6 – Tập 1

Ngày chạy: 21/12/2026. Trang PDF 24, 26, 50, 76, 98 của `g6v1` (luỹ thừa, ngoặc lồng nhau, ký hiệu BC/BCNN, số âm + hai cột, hình vẽ + bài tập). Prompt `ocr-v1`, ảnh 1094×1536 px.

## Chi phí và tốc độ (đo được)

Số liệu từng trang: [`ocr_cost_g6v1.csv`](ocr_cost_g6v1.csv). Cột "ước tính" nhân chi phí trung bình của 5 trang này với số trang; đây là các trang nhiều chữ nên cả cuốn có thể rẻ hơn.

| Model | 5 trang (USD) | Mỗi trang (USD) | Giây/trang | Ước tính `g6v1` (126 trang) | Ước tính 1.000 trang |
|---|---|---|---|---|---|
| **gpt-6-luna** | 0,0039 | 0,0008 | 7,1 | 0,10 | 0,78 |
| gpt-5.6-luna | 0,0087 | 0,0017 | 10,1 | 0,22 | 1,74 |
| gpt-4.1-mini | 0,0127 | 0,0025 | 12,5 | 0,32 | 2,54 |
| gpt-5.4-mini | 0,0293 | 0,0059 | 5,5 | 0,74 | 5,86 |
| gemini-3.8-flash (giá từ 01/01/2027) | 0,0418 | 0,0084 | 29,9 (*) | 1,05 | 8,35 |

- Giá niêm yết đọc ngày 21/12/2026 (`configs/models.yaml`). Đến hết 31/12/2026 giá Gemini chỉ bằng một nửa. Lần chạy Gemini này dùng gói miễn phí nên thực trả 0 USD.
- (*) Gồm cả thời gian chờ và gửi lại ở gói miễn phí.

## Chất lượng (đối chiếu thủ công với ảnh trang)

So từng từ giữa các bản, chỗ nào khác nhau thì kiểm tra trên ảnh gốc. Chỉ có 5 trang, một người kiểm tra; đây không phải tỉ lệ lỗi thống kê.

| Model | Lỗi nội dung tìm thấy | Đánh giá |
|---|---|---|
| **gpt-6-luna** | Không thấy lỗi chữ hay công thức; bỏ hình chấm tròn minh họa số chính phương (tr. 24) | Tốt nhất |
| gemini-3.8-flash | Thiếu chữ "a" trong hai định nghĩa bình phương, lập phương (tr. 24); mô tả sai một hình (tr. 98) | Tốt |
| gpt-5.6-luna | Đọc sai một từ, bỏ một tiêu đề nhỏ, đẩy ghi chú bên lề xuống cuối trang (tr. 24); thêm nhãn không có trong sách (tr. 26, 50) | Khá |
| gpt-5.4-mini | "OA" thành "QA", đọc sai "hiên" 3 lần (tr. 98); bỏ hẳn khung điều kiện thuộc BC (tr. 50) | Không dùng |
| gpt-4.1-mini | **Bịa tiêu đề chương và bài không có trên trang** (tr. 24), sẽ làm sai trích dẫn; "OA" thành "QA" (tr. 98); sai chữ trong tiêu đề mục (tr. 24) | Không dùng |
| Marker `fast`, MinerU `basic` | Marker hỏng số mũ, MinerU mất chữ có dấu | Không dùng |

Các model GPT thường viết "lũy" thay cho "luỹ" của SGK. Khác biệt này chỉ là kiểu đặt dấu, được xử lý ở bước chuẩn hóa.

## Kết luận

Chọn **gpt-6-luna**: rẻ nhất và ít lỗi nhất trên mẫu này. Mẫu chỉ có Toán 6 – Tập 1, nên cần kiểm tra thêm vài trang nhiều công thức (căn thức, phân thức, hệ phương trình) của Toán 8–9 trước khi chạy các tập đó.

## Chạy cả cuốn với gpt-6-luna

Số liệu: [`ocr_runs.csv`](ocr_runs.csv), chạy ngày 21/12/2026.

| Mục | Kết quả |
|---|---|
| Số trang | 126/126, không trang nào bị từ chối |
| Chi phí (giá niêm yết) | 0,0773 USD, tức 0,0006 USD mỗi trang |
| Token vào / ra | 308.574 / 92.980 |
| Tổng thời gian gọi model | 525 giây; gửi 8 trang cùng lúc thì 90 trang cuối mất 55 giây |

**Kiểm tra toàn cuốn:**

- Bài tập đánh số liên tục trong cả 5 chương (59 + 62 + 56 + 36 + 20 = 233 bài), không thiếu, không trùng.
- Đủ tiêu đề của 22 bài học theo mục lục, nhưng **6 trang có số hoặc tiêu đề chương/bài sai**:
  - Tr. 23: ghi "Bài 3" thay vì "Bài 6". Tr. 78: ghi "Chương II" thay vì "Chương IV".
  - Tr. 1, 8, 32, 89: thêm số bài hoặc số chương không có trên trang.
  - Các số bịa phần lớn là "Bài 8" và "Chương II", trùng với ví dụ trong prompt `ocr-v1`, nên nhiều khả năng do prompt. Bước tách chunk phải lấy ranh giới chương/bài từ mục lục, không tin tiêu đề OCR.
- So từng từ với bản Gemini ở 14 trang khác: 13 trang giống từ 96% trở lên. Trang còn lại (tr. 3, hướng dẫn sử dụng sách) khác nhiều nhưng không có nội dung toán. Có vài chỗ thay từ, ví dụ "nhẩm" thành "nhanh" (tr. 18), "kilôgam" thành "kilogram" (tr. 92).
- Tr. 34 và 36 có số dấu `$` lẻ, cần xem lại công thức. Tr. 8 có 2 chỗ `[?]`.

## Prompt ocr-v2

Prompt `ocr-v1` có ba lỗi lặp lại: bịa số chương/bài theo ví dụ trong prompt, đọc dấu chia hết `⋮` thành dấu chia `:`, và bỏ chữ trong bong bóng lời thoại. Prompt `ocr-v2` sửa các điểm này; chạy lại cả cuốn hết 0,0840 USD (`ocr_runs.csv`).

| Kiểm tra trên `g6v1` | ocr-v1 | ocr-v2 |
|---|---|---|
| Trang có số/tiêu đề chương, bài sai (trừ bìa) | 5 | 0 |
| Bài tập đánh số đủ, không thiếu | 233/233 | 233/233 |
| Bong bóng lời thoại, ghi chú bên lề | hay bị bỏ | được giữ, đánh dấu "Ghi chú" |

Lỗi còn lại của `ocr-v2` tìm được bằng hai cách: rà mọi biểu thức `a : b` không có kết quả, và so từng từ giữa hai bản OCR rồi đối chiếu chỗ khác nhau với ảnh gốc. Kết quả là 20 mục sửa trong `configs/ocr_corrections/g6v1.yaml`, gồm 10 mục về dấu `⋮`. Cách so này không tìm được lỗi mà cả hai bản cùng mắc (ví dụ một từ sai ở tr. 91 chỉ thấy khi đọc ảnh), nên văn bản có thể còn vài từ sai.
