# Notebooks

Chỉ dùng để **khám phá**: xem nhanh chunk, thử tham số, vẽ hình nháp. Mọi logic tạo ra kết quả trong báo cáo phải nằm trong `src/` và `scripts/`, chạy bằng file cấu hình trong `configs/`.

- Đặt tên: `NN_mo-ta-ngan.ipynb`, ví dụ `01_thong-ke-chunk.ipynb`.
- Ngoại lệ: các notebook `colab_*.ipynb` chỉ là trình chạy lệnh trên Colab (cài đặt, gọi `scripts/`, sao lưu kết quả sang Drive); không chứa logic.
  - `colab_dense.ipynb`: tạo chỉ mục bge-m3 + FAISS, tìm thử, so sánh BM25 và Dense ([mở trên Colab](https://colab.research.google.com/github/daitrong94/vimath-hybrid-rag/blob/main/notebooks/colab_dense.ipynb)).
  - `colab_ocr_spike.ipynb`: so sánh Marker và MinerU (đã xong, `scripts/ocr_spike.py`).
- Output notebook có thể chứa văn bản SGK, nên hook `nbstripout` (pre-commit) tự xóa output khi commit. Chạy `uv run pre-commit install` một lần sau khi clone.
- Kernel: dùng môi trường của dự án (`uv run jupyter lab` sau khi tự cài Jupyter, ví dụ `uv add --dev jupyterlab`).
