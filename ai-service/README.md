# ai-service

FastAPI cho RAG cấu hình được (D21, đóng góp 2): nạp tài liệu, chunking, embedding, phân tích câu hỏi, đường graph.

> **Chưa có trong `docker-compose.yml`** — chạy tay bằng uvicorn (mục "Chạy"). Mọi endpoint trừ `/health`
> bắt buộc header `X-Internal-Token` (khớp `app.ai-service.token` của backend): **chỉ backend gọi**, không mở
> ra ngoài. Service không có quyền vào Postgres: backend kiểm ABAC, lưu file, rồi tự ghi `kb_chunks`.

## Endpoint

- `GET /health` → `{"status": "ok"}`
- `POST /chunk` (multipart: `file`, `method`, `params`) — TASK-75: đọc PDF/TXT → chia đoạn, **không embedding**
  (riêng `semantic` vẫn embedding câu để tìm chỗ đổi chủ đề). Trả `{source, method, params, chunking_prompt_tokens,
  chunks: [{index, text, start_char, end_char, method, metadata}]}`. Đường graph dùng chung chunker này.
- `POST /chunk-embed` (multipart: `file`, `method`, `params`) — chia đoạn như `/chunk` rồi embedding, mỗi đoạn có
  thêm `embedding[1536]`. Không gửi `method` → `fixed` với `CHUNK_SIZE`/`CHUNK_OVERLAP` (hành vi cũ).
- `POST /embed` (JSON `{"text": ...}`) — embedding **một câu hỏi chat** (gộp khoảng trắng, cắt `MAX_QUERY_CHARS`).
- `POST /analyze-query` — TASK-80: bước "phân tích câu hỏi" của pipeline (Hùng).
- `POST /graph/ingest`, `POST /graph/query`, `POST /graph/delete` — TASK-78: đường graph Neo4j (Hùng), mọi truy vấn lọc `agent_id`. `/graph/delete` xóa đồ thị của một file (dùng khi kho `hybrid` ghi DB lỗi sau khi đã nạp graph). Giới hạn token đầu ra của bước trích thực thể đặt qua biến môi trường `GRAPH_EXTRACT_MAX_TOKENS` (mặc định 1500; gặp `finish_reason=length` thì thử lại một lần với gấp đôi).

### Chunking (`chunking.py`)

| `method` | Thuật toán | `params` (tên đúng, sai tên → 422) |
|---|---|---|
| `fixed` | Cắt theo số ký tự, lùi về ranh giới từ | `size` (1000), `overlap` (0) |
| `recursive` | Gần giống `RecursiveCharacterTextSplitter` của LangChain: đoạn văn → dòng → câu → từ | `size`, `overlap` |
| `structure` | Cắt tại đầu mục (Markdown `#`, Phần/Chương/Mục/Điều, mục bài báo); mục dài cắt đệ quy bên trong | `size`, `overlap`, `min_size` (200) |
| `semantic` | Kamradt: cửa sổ ±1 câu, cắt khi khoảng cách cosine > phân vị | `breakpoint_percentile` (95), `buffer` (1), `min_size` (200), `max_size` (1000) |

- Ràng buộc: `size`/`max_size` ≤ 8000; `overlap` < size/2; `min_size` ≤ size.
- Chỉ gửi kích thước mà không gửi `overlap`/`min_size` → hai giá trị mặc định **co theo** kích thước
  (`overlap` mặc định 0 từ 04/12 theo TASK-76, `min_size = min(200, size)`); giá trị gửi tường minh giữ nguyên.
- Mọi đoạn giữ vị trí: `normalize(text)[start_char:end_char] == chunk.text`.

Embedding gọi **qua LiteLLM** (`/v1/embeddings`, alias `text-embedding-3-small` trong
`proxy-configs/litellm/config.yaml`), không gọi thẳng OpenAI (CLAUDE.md mục 5). Tất cả đoạn của một file đi
trong **một** request; `semantic` chia lô ≤ `EMBED_BATCH_SIZE` đầu vào.

## Chạy

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt     # Windows; Linux/macOS: .venv/bin/python
# Cần LITELLM_MASTER_KEY (lấy từ ../.env) và LiteLLM chạy ở localhost:4000
.venv/Scripts/python -m uvicorn main:app --port 8000
```

Kiểm cổng 8000 trước: dự án khác cũng có `/health` trả `ok`, dễ nhầm là ai-service của Conduit.

| Biến môi trường | Mặc định | Ghi chú |
|---|---|---|
| `AI_SERVICE_TOKEN` | `dev-only-ai-service-token` | Phải trùng `app.ai-service.token` của backend |
| `LITELLM_BASE_URL` | `http://127.0.0.1:4000/v1` | Dùng 127.0.0.1, không dùng localhost: trên Windows Python thử IPv6 trước và chờ ~21 giây mỗi lần gọi (TASK-77) |
| `LITELLM_MASTER_KEY` | `sk-1234` | |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | 1536 chiều, khớp `kb_chunks.embedding` |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `1000` / `0` | Ký tự; chỉ dùng khi không gửi `method`/`params` |
| `MAX_TEXT_CHARS` | `1600000` | Ký tự trích được; vượt → 422 trước khi chia đoạn hay embedding |
| `MAX_CHUNKS` | `1000` | File sinh nhiều đoạn hơn → 422 (cả file, không cắt bớt), không embed đoạn. Với `semantic`, chỉ file chắc chắn vượt mới bị chặn trước lần embed lúc cắt |
| `MAX_FILE_BYTES` | `5242880` | 5 MB |
| `EMBED_BATCH_SIZE` | `2048` | Số đầu vào tối đa mỗi request embedding (chunker `semantic`) |

PDF scan (chỉ có ảnh, không có lớp chữ) → 422 "No extractable text". Không làm OCR.

## Test (không gọi API thật)

```bash
.venv/Scripts/python -m unittest discover -s tests -t .
```
