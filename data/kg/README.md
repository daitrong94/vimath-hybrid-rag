# Đồ thị kiến thức chương trình (KG)

Chỉ chứa **cấu trúc**: tên khái niệm, tên bài/chương, quan hệ giữa chúng. Không chứa văn bản SGK.

| File | Nội dung |
|---|---|
| `schema.yaml` | Lược đồ nút/cạnh, nguồn chuẩn duy nhất (mã nguồn đọc trực tiếp file này) |
| `example_graph.json` | Đồ thị tổng hợp nhỏ minh họa định dạng (số bài, tên bài chỉ để minh họa) |
| `curated/` | `concepts.csv`, `edges.csv`: sửa tay; bản nháp do LLM soạn, `status` = `candidate` là chưa duyệt |
| `derived/` | `lessons.csv`, `usage.csv`: script sinh từ corpus, không sửa tay |
| `graph.json` | Đồ thị đầy đủ do `scripts/build_kg.py` xây dựng, không sửa tay |

- Xây dựng lại sau khi sửa CSV: `uv run python scripts/build_kg.py` (thêm `--derive` nếu chunk hoặc tên khái niệm thay đổi)
- Kiểm tra một đồ thị theo lược đồ: `uv run python scripts/build_kg.py --validate data/kg/example_graph.json`
- Mô tả lược đồ và quy trình xây dựng: [docs/DATA.md §6](../../docs/DATA.md#6-lược-đồ-đồ-thị-kiến-thức-kg).
