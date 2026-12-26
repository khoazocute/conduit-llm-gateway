# Nhật ký Khoa - tuần 21/12/2026

Kế hoạch: [tasks.md](tasks.md). Chẩn đoán: [review-rag.md](review-rag.md). Runner của Hùng: [h3-integration-checklist.md](h3-integration-checklist.md).

## 26/12 - K1 (dữ liệu ba bộ)

**Chi phí API: 0 USD.** Không gọi LLM hay embedding. Tải thêm `train.json` của ConditionalQA (dữ liệu công khai).

| Việc | Kết quả | File | Hùng cần làm |
|---|---|---|---|
| K1 - ba kho cố định, dev/test | Xong, chạy offline, runner `eval_rag_product.load_dataset` và `check_knowledge_base` đọc được cả 6 tập | [prepare_k1.py](../../../experiments/rag/prepare_k1.py) | Đối chiếu số câu, SHA bên dưới; xem quyết định cỡ test |
| ConditionalQA giữ scenario, đáp án, điều kiện, câu not_answerable | `load_conditionalqa(path, full=True)`; mặc định cũ giữ nguyên để không đổi dữ liệu 76b | [prepare_data.py](../../../experiments/rag/prepare_data.py) | - |
| Câu hỏi dài hơn 500 ký tự | Nâng giới hạn retrieval-test 500 -> 2000 ở backend, form và openapi; test mới 3 ca | [RetrievalTestRequest.java](../../../backend-gateway/src/main/java/com/conduit/backendgateway/dto/agent/RetrievalTestRequest.java), [RetrievalTestRequestTest.java](../../../backend-gateway/src/test/java/com/conduit/backendgateway/dto/agent/RetrievalTestRequestTest.java) | Không cần ghi lỗi "câu dài" trong runner nữa |
| `eval_backend_e2e.py` (tuần 14/12) | Dừng, trùng việc với `eval_rag_product.py` (H3). Giữ trong lịch sử, không phát triển tiếp | - | - |

Test: `RetrievalTestRequestTest` 3/3, `RagRetrievalTestServiceTest` 7/7.

### Thiết kế dữ liệu

- **Mỗi bộ một kho cố định** = tài liệu của mọi câu dev và test (trừ bài nguồn của câu âm MLQA tự tạo). Dev và test dùng chung kho, nên mỗi cấu hình chỉ mục chỉ nạp một lần cho cả hai. Kho chỉ gồm tài liệu có câu hỏi, cùng một luật cho cả ba bộ.
- **Dev** = câu đã dùng (chỉ để chọn cấu hình). **Test** = câu chưa dùng, loại theo qid và câu chuẩn hóa (NFC, chữ thường, bỏ dấu câu) so với mọi qid trong `results/*/*.csv` đã commit (1.950 qid), task81, câu probe-answer-contract và câu dev. Với ConditionalQA so trên câu gốc, trước khi ghép tình huống.
- **Cỡ test 150 câu có đáp án + 50 câu không có đáp án mỗi bộ** (seed 42). Lý do: Hùng đề nghị tối đa 200 câu mỗi bộ cho H3; 50 câu âm đồng đều để Negative Rejection ba bộ có cùng cỡ mẫu. Đổi được bằng hằng số `N_TEST_ANS`, `N_TEST_UNANS`, `N_NEG`.
- Qasper giữ câu gốc; runner tự ghép tên bài (dòng `# ...` đầu tài liệu) khi `question_mode = "title+question"`. ConditionalQA: `question` = scenario + câu gốc, giữ `original_question`, `scenario`, `answers` và `conditions` cùng thứ tự.
- File nạp là `.txt` (backend chỉ nhận .pdf/.txt). Tên file: Qasper `<mã arXiv>.txt`, ConditionalQA `<đường dẫn gov.uk>.txt`, MLQA `<tên bài Wikipedia>.txt`. Ánh xạ tên file -> doc_id ở `files.json`, khai vào manifest mục `files`.

### Số liệu (đầu ra `experiments/rag/data/prepared-k1/<bộ>/`, gitignore, sinh lại bằng script)

| Bộ | Kho | Tài liệu dùng chung dev/test | Token kho (cl100k) | USD/lần lập chỉ mục | Dev | Test |
|---|---:|---:|---:|---:|---|---|
| Qasper | 375 bài | 97 | 1.820.766 | 0,036 | 400 có đáp án (76b) + 79 không (83) | 150 có đáp án + 50 không (unanswerable dev v0.3) |
| ConditionalQA | 219 trang | 0 | 358.902 | 0,007 | 271 có đáp án + 14 not_answerable (toàn bộ dev.json) | 150 + 50 (train.json) |
| MLQA tiếng Việt | 243 bài | 73 | 940.913 | 0,019 | 400 (76b) + 50 câu âm tự tạo | 150 + 50 câu âm tự tạo |

USD/lần lập chỉ mục là chi phí embedding nội dung gốc với text-embedding-3-small; K2b thêm tiền tố metadata sẽ tăng nhẹ. Ba bộ một lần lập chỉ mục khoảng 0,063 USD.

| Bộ | SHA-256 docs.jsonl | SHA-256 dev/questions.jsonl | SHA-256 test/questions.jsonl |
|---|---|---|---|
| Qasper | `f84c4eb654c30a55…` | `517b8273858ca6ba…` | `6bd28db30eadcf08…` |
| ConditionalQA | `3cbd06bc4c5de53d…` | `6f59609dbe9b7b34…` | `0d7ecf77c34e10f9…` |
| MLQA | `eab1db822bd45f06…` | `99ac5169a72b67db…` | `6ebbfe06cace0bb0…` |

SHA đầy đủ, nguồn, số câu bị loại theo lý do: `report.json` của từng bộ.

### Phát hiện quan trọng

- **ConditionalQA dev và train không chung tài liệu nào** (dev 59 trang, train 436 trang). Kho ConditionalQA vì vậy gồm hai nhóm tách biệt: câu test không bao giờ có bằng chứng ở tài liệu của dev và ngược lại. Câu dev vẫn tìm trên toàn kho (nhiều nhiễu hơn kho 59 trang của TASK-76b), nên Recall dev qua sản phẩm sẽ không bằng số offline trong review-rag.
- **8 câu dev ConditionalQA dài hơn 500 ký tự** (dài nhất 697). Review-rag ghi 7; khác 1 câu vì tôi gộp khoảng trắng trong tình huống. Test dài nhất 476. Đã nâng giới hạn lên 2000.
- `prepare_data.py` cũ không chỉ bỏ `scenario` mà còn bỏ `answers`, điều kiện và **loại hẳn câu not_answerable**. Bản mới giữ đủ.
- **Câu âm MLQA:** 321 câu chưa dùng có bài nguồn nằm ngoài kho, 207 câu qua sàng lọc (chuỗi đáp án chuẩn hóa không xuất hiện trong tài liệu nào của kho), lấy 100 (50 dev, 50 test). Sàng lọc chuỗi không bắt được căn cứ diễn đạt khác; **chưa kiểm tay**. Một số câu khá mơ hồ (vd. "Loại địa hình nào có nhiều trong đồi núi?") nên có thể có bài khác trả lời được theo nghĩa rộng.
- Kho Qasper lớn hơn tập offline của review-rag (375 so với 266 bài) vì thêm bài của câu test và câu không đáp án. Số offline cũ chỉ để đặt giả thuyết, cần đo lại trên kho này.

### Cần bàn cùng nhau

1. **Cỡ test 150 + 50 mỗi bộ**: đồng ý không? Tăng lên 200 + 50 thì Qasper vẫn còn 521 câu ứng viên, ConditionalQA 2.246, MLQA 1.576.
2. **Câu âm MLQA**: đề nghị Hùng hoặc tôi kiểm tay 50 câu test trước khi khóa (đọc câu, tìm bằng từ khóa trong kho). Dev để nguyên nhãn tự động.
3. Ba mục "Cần bàn" trong [log-khoa tuần 14/12](../2026-12-14/log-khoa.md) coi như đã đóng theo kế hoạch mới: dùng kho chung theo bộ thay pool 10 tài liệu; ngân sách theo bảng tasks.md mục 6; chạy thử 5 câu theo H3.

### Còn lại

- K2a, K2b: xong, xem các mục dưới. K3, K4, K5 chưa bắt đầu.
- Kiểm tay 50 câu âm MLQA của test.

## 26/12 - K2a (vector + BM25 qua RRF)

**Chi phí API: 2 lượt embedding, 25 token** (kiểm thử retrieval-test thật trên agent dev). Không gọi LLM.

| Việc | Kết quả | File | Hùng cần làm |
|---|---|---|---|
| BM25 Okapi tính trong PostgreSQL | Cột sinh tự động `lexical_tsv` (từ + vị trí) và `lexical_len` trên `kb_chunks`; điểm BM25 tính trong truy vấn, không dùng `ts_rank` | [V16__add_kb_chunks_bm25.sql](../../../backend-gateway/src/main/resources/db/migration/V16__add_kb_chunks_bm25.sql), [KnowledgeBaseRepository.java](../../../backend-gateway/src/main/java/com/conduit/backendgateway/repository/KnowledgeBaseRepository.java) | Flyway tự chạy V16 khi khởi động, không cần lập chỉ mục lại |
| Lựa chọn trong pipeline | `retrieve.params.bm25: true`, chỉ nhận khi `kb_type = vector` (graph/hybrid bị từ chối 400). `hybrid` cũ (vector + graph) giữ nguyên | [RagPipeline.java](../../../backend-gateway/src/main/java/com/conduit/backendgateway/service/RagPipeline.java), [AgentRagConfigService.java](../../../backend-gateway/src/main/java/com/conduit/backendgateway/service/AgentRagConfigService.java) | Dùng cấu hình R2 bên dưới |
| Gộp RRF giữ cosine thật | `RrfFusion.fuseKeepingDistance`: thứ tự theo RRF, `distance` của mỗi đoạn vẫn là cosine thật nên `filter_relevance` (0,67) so đúng ngưỡng cosine; khóa gộp = tệp + chỉ số đoạn + nội dung (tệp trùng tên không bị gộp) | [RrfFusion.java](../../../backend-gateway/src/main/java/com/conduit/backendgateway/rag/RrfFusion.java) | - |
| Giao diện | Công tắc "Add keyword search (BM25)" ở bước Retrieve | [pipeline-editor.tsx](../../../frontend/components/pipeline-editor.tsx) | - |
| Đối chiếu với offline | Script so điểm SQL với công thức Python trên đoạn K1 dev (structure-500), chạy trong transaction rồi rollback | [check_bm25_sql.py](../../../experiments/rag/check_bm25_sql.py) | Có thể chạy lại, không tốn phí |

### Giao diện cho runner (R2)

```json
{"kb_type": "vector",
 "chunking": {"method": "structure", "params": {"chunk_size": 500}},
 "pipeline": [
   {"step": "retrieve", "enabled": true, "params": {"context_chars": 5000, "bm25": true}},
   {"step": "filter_relevance", "enabled": true, "params": {"max_distance": 0.67, "gate_only": true}},
   {"step": "build_context", "enabled": true, "params": {}},
   {"step": "call_llm", "enabled": true, "params": {}}]}
```

- Mỗi nhánh lấy 50 ứng viên (`BM25_DEPTH`), RRF k = 60, hòa điểm giữ thứ tự xuất hiện (vector trước), giống `eval_retrieval_combo.py`. Sau gộp áp ngân sách 5000 ký tự, tối đa 20 đoạn (quy tắc 76b).
- Tách từ: chuẩn hóa NFC, chữ thường, chuỗi `[[:alnum:]_]+` (tương đương `\w+` của script). Từ trong câu hỏi tính một lần. k1 = 1,2; b = 0,75; IDF = ln(1 + (N - df + 0,5)/(df + 0,5)). N, df, độ dài trung bình tính trên kho của chính agent (tài liệu ready, không tính tệp đính kèm hội thoại). Bỏ đoạn điểm 0.
- API trả `distance` = cosine thật; điểm BM25 không trả ra. Truyền `top_k` khi gọi retrieval-test thì bỏ `context_chars` như trước.
- Chế độ đo truy hồi thuần (tasks.md mục 6): tắt `filter_relevance` hoặc đặt `gate_only` tùy R; nhớ ghi rõ khi báo cáo.

### Kiểm thử

- Toàn bộ test backend: **319 test, 0 lỗi** (`./mvnw -o test`). Mới: RrfFusionTest 3, RagPipelineTest 4 (gộp ở độ sâu 50 giữ cosine; lọc từng đoạn bỏ đoạn chỉ khớp từ khóa có cosine 0,8; `gate_only` từ chối khi cosine tốt nhất > 0,67; không bật bm25 thì không gọi nhánh BM25), AgentRagConfigServiceTest 3, KnowledgeRetrievalServiceTest 2. Frontend: eslint và `tsc --noEmit` sạch.
- **Khớp với công thức offline** (`check_bm25_sql.py`, 30 câu dev mỗi bộ, top-50):

| Bộ | Top-50 trùng hoàn toàn | Top-10 trùng hoàn toàn | Lệch điểm lớn nhất |
|---|---:|---:|---:|
| Qasper | 30/30 | 30/30 | 1,9e-4 |
| ConditionalQA | 30/30 | 30/30 | 7e-15 |
| MLQA | 28/30 | 30/30 | 0,04 |

  Lệch còn lại ở MLQA: ký tự ½ ² ³ là `\w` trong Python nhưng không là `[[:alnum:]]` trong PostgreSQL. Không ảnh hưởng top-10.
- **Chạy thật qua Hibernate** (agent dev "Agent Research", 11 đoạn tiếng Việt): câu "Phiếu nhận xét thực tập tải ở đâu?" cho vector 11, BM25 10 ứng viên; đoạn đúng (mục 2. PHIẾU NHẬN XÉT) đứng đầu, cosine 0,416. Câu tiếng Anh trên cùng kho cho BM25 0 ứng viên (đúng, không có từ chung). Cấu hình agent đã trả về như cũ sau khi thử.
- **Cách ly tenant trên SQL thật:** chạy đúng truy vấn của repository với agent A và từ khóa chỉ có trong kho agent B: A ra 0 đoạn, B ra 7. Unit test mock repository nên không phủ được điều này; chưa có test tích hợp DB tự động.

### Phát hiện quan trọng

- **Phiên bản đầu dùng `to_tsvector('simple', ...)` sai lệch nhiều**: parser của PostgreSQL tách `_` (Qasper có `x_a`, `__start__`) và không chuẩn hóa NFC (câu hỏi MLQA ở dạng NFD), Qasper chỉ 3/30 câu khớp top-50. Đã thay bằng hàm tách từ riêng `conduit_lexical_terms` để khớp script.
- Đoạn chỉ khớp từ khóa (cosine xa) vẫn bị bước lọc theo cosine loại nếu bật lọc từng đoạn; với `gate_only` thì giữ lại miễn đoạn tốt nhất qua ngưỡng. Đây là đúng thiết kế (review-rag mục gate 0,67), cần ghi khi so R1 và R2.
- Tồn tại từ trước: `PipelineState` lưu cosine theo khóa tệp + chỉ số đoạn, hai tệp trùng tên có thể ghi đè cosine của nhau ở nhánh hybrid vector + graph. Nhánh bm25 không dùng bảng này.
- Không thêm chỉ mục GIN: BM25 quét toàn bộ đoạn của một agent (cần N, df). Kho Qasper (1,8 triệu token) có thể tới hàng chục nghìn đoạn; đo thời gian truy vấn ở K3, chậm thì mới tính chỉ mục hoặc bảng thống kê df riêng.

### Cần bàn cùng nhau

1. Runner có cần điểm BM25 hay thứ hạng riêng từng nhánh trong phản hồi retrieval-test không? Hiện chỉ trả thứ tự sau gộp và cosine.

## 26/12 - K2b (tiền tố metadata: tên tài liệu và các cấp tiêu đề)

**Chi phí API: 2 lượt embedding** (1 lần nạp tệp luật mẫu 3 đoạn, 1 câu hỏi retrieval-test, đều chỉ vài trăm token). Không gọi LLM, không sinh mô tả đoạn bằng LLM.

Tên biến thể: **tiền tố metadata** (tên tài liệu + đường dẫn tiêu đề). Không gọi là "contextual retrieval" vì không có ngữ cảnh do LLM sinh.

| Việc | Kết quả | File | Hùng cần làm |
|---|---|---|---|
| Tạo tiền tố ở ai-service | `chunk_context.py`: tên tài liệu + `heading_path` của chunker structure, nối bằng " > ", tối đa 300 ký tự. Ví dụ `Luat Dat dai mau > Chương II > Điều 11. Hành vi bị nghiêm cấm...` | [chunk_context.py](../../../ai-service/chunk_context.py), [main.py](../../../ai-service/main.py) | - |
| Lưu riêng với nội dung gốc | V17 thêm `context_prefix`, `chunk_metadata` (heading, heading_path), `start_char`, `end_char`; `chunk_text` giữ nguyên nên trích dẫn và vị trí không đổi | [V17__add_kb_chunks_metadata.sql](../../../backend-gateway/src/main/resources/db/migration/V17__add_kb_chunks_metadata.sql), [KnowledgeBaseIngestionService.java](../../../backend-gateway/src/main/java/com/conduit/backendgateway/service/KnowledgeBaseIngestionService.java) | - |
| Bật/tắt trước embedding (lúc nạp) | `chunking.params.metadata_prefix: true`; ai-service embedding chuỗi "tiền tố + dòng trống + nội dung". Chỉ kho vector/hybrid. Ghi trong `chunking_used.params` nên `check_knowledge_base` của runner phân biệt được hai kho | [ChunkingParams.java](../../../backend-gateway/src/main/java/com/conduit/backendgateway/rag/ChunkingParams.java), [rag-config-form.tsx](../../../frontend/components/rag-config-form.tsx) | Thêm khóa này vào cấu hình R3/R4 |
| Bật/tắt cho BM25 (lúc hỏi) | `retrieve.params.bm25_metadata: true` (cần `bm25: true`): BM25 tìm trên tiền tố + nội dung (cột sinh `lexical_ctx_tsv`). Tiền tố luôn được lưu nên **không cần nạp lại, không tốn phí** | [KnowledgeBaseRepository.java](../../../backend-gateway/src/main/java/com/conduit/backendgateway/repository/KnowledgeBaseRepository.java), [pipeline-editor.tsx](../../../frontend/components/pipeline-editor.tsx) | Dùng cho nhánh "R2 chỉ thêm tiêu đề vào BM25" |

### Nguồn tên tài liệu

1. Dòng đầu văn bản là tiêu đề Markdown cấp 1 (`# Tên bài`): Qasper, ConditionalQA. Tiêu đề này cũng là `heading_path[0]` nên không lặp.
2. Không có thì lấy tên tệp nếu có chữ cái: MLQA (tên bài Wikipedia). Bỏ tên chỉ gồm số (mã arXiv `1601.02403`) hoặc giống UUID.
3. Không có cả hai thì tiền tố chỉ còn các cấp tiêu đề.

Chunker khác structure (fixed, recursive, semantic) không có `heading_path`, nên tiền tố chỉ còn tên tài liệu.

### Cấu hình cho runner

| Mã | `chunking.params` | `retrieve.params` |
|---|---|---|
| R1 | `{"chunk_size": 500}` | `{"context_chars": 5000}` |
| R2 | `{"chunk_size": 500}` | `{"context_chars": 5000, "bm25": true}` |
| R2 + tiêu đề trong BM25 (cùng kho R2) | `{"chunk_size": 500}` | `{"context_chars": 5000, "bm25": true, "bm25_metadata": true}` |
| R3 | `{"chunk_size": 500, "metadata_prefix": true}` | `{"context_chars": 5000}` |
| R4 (cùng kho R3) | `{"chunk_size": 500, "metadata_prefix": true}` | `{"context_chars": 5000, "bm25": true, "bm25_metadata": true}` |

Tất cả `"method": "structure"`, kho `vector`. R1 và R2 dùng chung một kho; R3 và R4 dùng chung một kho khác. Vậy chỉ cần **hai lần nạp** cho mỗi bộ.

### Ước lượng thêm chi phí nạp (offline, structure-500, không gọi API)

| Bộ | Số đoạn | Đoạn có tiền tố | Tiền tố trung bình | Ký tự embedding tăng |
|---|---:|---:|---:|---:|
| Qasper | 28.013 | 100% | 102 ký tự | +32,7% |
| ConditionalQA | 5.257 | 100% | 88 ký tự | +27,8% |
| MLQA | 5.546 | 100% | 16 ký tự | +4,5% |

Kho R3/R4 của Qasper khoảng 0,036 × 1,33 ≈ 0,048 USD. Số token chính xác sẽ đếm bằng tiktoken ở K3 trước khi xin duyệt.

### Kiểm thử

- ai-service: **198 test, 0 lỗi**. Mới có 11 test ở `tests/test_chunk_context.py`:
  - thiếu tên tài liệu hoặc thiếu tiêu đề;
  - tên tệp là mã số;
  - tiền tố quá dài;
  - đoạn giáp ranh hai mục lấy mục chứa nhiều nội dung hơn;
  - văn bản luật Chương/Điều;
  - `text[start_char:end_char] == chunk_text`;
  - endpoint: bật cờ chỉ đổi chuỗi đưa vào embedding, nội dung trả về giữ nguyên.
- Backend: **328 test, 0 lỗi**. Mới có 9 test:
  - Cấu hình (3): `metadata_prefix` nhận ở mọi phương pháp, phải là boolean, kho graph từ chối; `bm25_metadata` cần `bm25`.
  - Nạp (2): cờ gửi riêng, không lọt vào tham số chunker; metadata và vị trí ghi đúng; thiếu metadata thì ghi NULL.
  - Truy hồi (2): `bm25_metadata` truyền xuống nhánh BM25.
  - **Test trên PostgreSQL thật (2)**:
    - BM25 chỉ thấy đoạn của đúng agent và tệp đã ready, giữ cosine;
    - cột metadata lưu đúng; BM25 chỉ khớp tiền tố khi bật `bm25_metadata`, và vẫn trả nội dung gốc.

    Test thứ nhất cũng là test cách ly tenant tự động mà K2a còn thiếu.
- Frontend: eslint và `tsc --noEmit` sạch.
- **Chạy thật qua toàn hệ thống:** tài khoản creator tạm và agent nháp, cấu hình structure-500 với `metadata_prefix`, tải tệp luật mẫu 3 điều.
  - 3 đoạn có tiền tố dạng `Luat Dat dai mau > Chương II > Điều 11. ...`, có heading và vị trí 0-221, 223-430, 432-669.
  - Câu "Chương II có điều nào?" với `bm25` + `bm25_metadata`: đoạn Điều 11 đứng đầu, dù nội dung đoạn không chứa "Chương II" (chỉ khớp qua tiền tố).
  - Đã xóa tệp và đoạn. Agent nháp và tài khoản `k2b-check-creator@conduit.test` còn trong DB dev local vì chưa có API xóa agent.

### Phát hiện quan trọng

- **Tên chương ở dòng kế tiếp không vào tiêu đề**: "Chương II" rồi xuống dòng "QUYỀN CỦA NHÀ NƯỚC" cho tiền tố chỉ có "Chương II". Đây là cách trình bày phổ biến của văn bản luật Việt Nam. Sửa ở `chunking._heading` khi làm K4, trước khi nạp Luật Đất đai.
- Tên tệp người dùng tải lên có thể vô nghĩa (vd. "final_v2"). Vì vậy tiền tố là tùy chọn của creator, mặc định tắt.
- Đoạn nạp trước V17 không có tiền tố: `bm25_metadata` trên các đoạn này không có tác dụng. Kho K3 nạp mới nên không ảnh hưởng.
- Lỗi có sẵn, ngoài phạm vi: `DELETE /agents/{id}` (chưa có endpoint) trả 500 thay vì 405, vì `GlobalExceptionHandler` không xử lý `HttpRequestMethodNotSupportedException`.

### Cần bàn cùng nhau

1. Đồng ý tách hai công tắc (embedding lúc nạp, BM25 lúc hỏi) như bảng cấu hình trên không? Bảng R0-R4 của tasks.md coi R4 là "trước embedding và BM25", tương ứng bật cả hai.

## 26/12 - K3: đếm token trước khi xin duyệt (chưa chạy, chưa tốn phí)

Đếm bằng tiktoken `cl100k_base` (tokenizer của text-embedding-3-small, 0,02 USD/1 triệu token) trên đúng chunker structure-500 và tiền tố của ai-service. Script: [count_index_tokens.py](../../../experiments/rag/count_index_tokens.py).

| Bộ | Tệp | Đoạn | Kho R1/R2 (không tiền tố) | Kho R3/R4 (có tiền tố) |
|---|---:|---:|---:|---:|
| Qasper | 375 | 28.013 | 1.817.262 token, 0,0363 USD | 2.363.392 token, 0,0473 USD |
| ConditionalQA | 219 | 5.257 | 357.735 token, 0,0072 USD | 453.262 token, 0,0091 USD |
| MLQA | 243 | 5.546 | 941.232 token, 0,0188 USD | 980.642 token, 0,0196 USD |
| **Tổng** | 837 | 38.816 | 3.116.229 token, **0,062 USD** | 3.797.296 token, **0,076 USD** |

- **Nạp hai kho cho cả ba bộ: khoảng 0,14 USD**, 837 × 2 = 1.674 lượt tải tệp; mỗi tệp gọi embedding 1 request vì chưa tệp nào quá 2.048 đoạn. Đoạn dài nhất 286 token.
- **Đo truy hồi dev**: 1.214 câu × 5 cấu hình (R1, R2, R2 + tiêu đề BM25, R3, R4) = 6.070 lượt embedding câu hỏi. Ước khoảng 300 nghìn token, **dưới 0,01 USD**. Không gọi LLM vì retrieval-test bỏ qua build_context và call_llm; tắt rewrite_query.
- R0 (fixed-1000 hay cấu hình mặc định cũ) chưa tính, sẽ đếm khi chốt cấu hình R0.
- **Chưa chạy. Chờ Hùng duyệt** (D1: hơn 10 lượt).

## 26/12 - Sửa form thử truy hồi (K3), màn hình xem đoạn (K5), tên chương xuống dòng (K4)

**Chi phí API: 0 USD.**

| Việc | Kết quả | File | Hùng cần làm |
|---|---|---|---|
| K3: form thử truy hồi luôn gửi `top_k` | **Lỗi có thật.** Form lấy ô Top-k của cấu hình gửi kèm mọi lần thử, nên backend bỏ `context_chars`: giao diện thử theo top-k, còn chat và runner chạy theo ngân sách 5.000 ký tự. Nay có ô "top-k: saved" để trống mặc định, chỉ gửi khi creator tự ghi đè | [rag-config-form.tsx](../../../frontend/components/rag-config-form.tsx) | Không ảnh hưởng runner (runner đã không gửi top_k) |
| K5: thông tin từng đoạn khi thử truy hồi | Phản hồi thêm `rank`, `context` (tên tài liệu > tiêu đề), `heading_path`, `start_char`, `end_char`. Đầu phản hồi thêm `context_chars` (`top_k` null khi dùng ngân sách) và `distance_kind` (`cosine` / `graph` / `rrf`). Giao diện hiện thứ hạng, tệp, số đoạn, vị trí, loại khoảng cách và đường dẫn tiêu đề | [RagRetrievalTestService.java](../../../backend-gateway/src/main/java/com/conduit/backendgateway/service/RagRetrievalTestService.java), [RetrievalTestResponse.java](../../../backend-gateway/src/main/java/com/conduit/backendgateway/dto/agent/RetrievalTestResponse.java), openapi | Có thể dùng `start_char`/`end_char` để định vị bằng chứng thay vì tìm chuỗi (đoạn nạp từ V17) |
| K4: tên chương ở dòng kế tiếp | "Chương II" + dòng "QUYỀN CỦA NHÀ NƯỚC" thành tiêu đề "Chương II. QUYỀN CỦA NHÀ NƯỚC". Chỉ gộp dòng kế tiếp ngắn (≤150 ký tự), toàn IN HOA, không phải đầu mục | [chunking.py](../../../ai-service/chunking.py) | - |

- Metadata của đoạn lấy bằng **một truy vấn phụ** cho tối đa 20 đoạn, ghép theo tệp + số đoạn + md5 nội dung. Hai tệp trùng tên có cùng số đoạn vẫn không bị ghép nhầm. Đoạn từ đồ thị hoặc nạp trước V17 thì các trường này null.
- Ranh giới đoạn không đổi: đếm lại ba kho K1 ra đúng 28.013 / 5.257 / 5.546 đoạn và cùng số token, nên ước lượng chi phí K3 giữ nguyên. Thay đổi chỉ ảnh hưởng tiêu đề của văn bản luật.
- Kiểm thử:
  - Backend **331 test, 0 lỗi**. Mới có 3 test:
    - ngân sách được báo thay `top_k`, đoạn có thứ hạng, tiêu đề, vị trí, và đoạn trùng tệp + số đoạn nhưng khác nội dung không nhận metadata;
    - `top_k` ghi đè ngân sách;
    - test trên PostgreSQL thật: md5 của PostgreSQL trùng md5 UTF-8 của Java với tiếng Việt có dấu, và chỉ lấy đoạn của đúng agent.
  - ai-service **199 test, 0 lỗi**.
  - Frontend: eslint và `tsc --noEmit` sạch.

## 26/12 - K3: script nạp kho và ghi manifest (chưa chạy thật)

**Chi phí API: 0 USD.**

[k3_index.py](../../../experiments/rag/k3_index.py) có hai chế độ.

`count` (mặc định, không mạng) đếm token. Ba chỉ mục trên ba bộ:

| Chỉ mục | Mã dùng | Qasper | ConditionalQA | MLQA |
|---|---|---:|---:|---:|
| `r0` fixed-1000 | R0 | 0,0364 USD | 0,0072 USD | 0,0188 USD |
| `plain` structure-500 | R1, R2 | 0,0363 USD | 0,0072 USD | 0,0188 USD |
| `meta` structure-500 + `metadata_prefix` | R3, R4 | 0,0473 USD | 0,0091 USD | 0,0196 USD |

- `plain` + `meta`: **0,14 USD**, 1.674 lượt tải.
- Thêm `r0`: **0,20 USD**, 2.511 lượt tải, 10,0 triệu token.

`real` cần `--confirm-cost` và `--max-usd`, dừng nếu ước lượng vượt trần. Các bước:
1. Mỗi (bộ, chỉ mục) một agent tên `K3 eval <bộ> <chỉ mục>`.
2. Đặt cấu hình trước khi tải lên, vì `chunking_used` được chốt lúc tải lên.
3. Tải tệp, giữ tối đa 4 tệp đang processing. Hàng đợi backend đầy thì tệp failed ngay, không tốn phí.
4. Tệp failed được xóa rồi tải lại, tối đa 2 lần.
5. Dừng nếu kho có tệp lạ hoặc tệp nạp bằng cách cắt khác.
6. Ghi `product-manifest.json` (gitignore) cho runner: tệp → doc_id, agent của từng mã, `rag_config` R0-R4.

Chạy lại được: tệp đã ready thì bỏ qua.

Ghi chú:

- **Runner của Hùng dễ chạy R3 nhầm trên kho R1.** `check_knowledge_base` chỉ kiểm params của cấu hình là tập con của `chunking_used.params`, mà `CONFIGS` trong runner không có `metadata_prefix`.
  - Manifest do script ghi đặt `metadata_prefix: true` trong `rag_config.R3/R4.chunking.params`, nên runner từ chối R3/R4 trên kho không có tiền tố. Có test gọi đúng hàm của runner.
  - Hùng nên dùng manifest này thay vì `CONFIGS`.
- Runner còn `MAX_QUESTION_CHARS = 500`; backend đã nhận 2.000 (K1).
- Tên tệp tiếng Việt (MLQA) giữ nguyên qua upload multipart. Đã kiểm **miễn phí**: tải tệp chỉ có khoảng trắng tên `Chiến dịch Guadalcanal.txt`, ai-service trả 422 trước khi embedding, `file_name` trả về đúng từng ký tự. Đã xóa tệp thử.
- Test: [test_k3_index.py](../../../experiments/rag/test_k3_index.py), 6 test, dùng backend giả:
  - cấu hình R1-R4 và manifest;
  - runner từ chối R3 trên kho plain;
  - giới hạn số tệp đang processing, nạp lại tệp lỗi;
  - dừng khi có tệp lạ hoặc tệp lỗi mãi.
- Còn thiếu cho phần chat của runner: tài khoản buyer, agent published và đã mua, credit. Các bước này cần admin duyệt agent và thanh toán giả lập; chưa làm.

**Chờ Hùng duyệt:** nạp `plain` + `meta` (0,14 USD), có thêm `r0` không (0,06 USD), rồi đo truy hồi dev (dưới 0,01 USD).


## 26/12 - K4: dữ liệu case study Luật Đất đai (offline, chưa chạy qua sản phẩm)

**Chi phí API: 0 USD.**

| Việc | Kết quả | File | Hùng cần làm |
|---|---|---|---|
| Kho và bộ câu hỏi | Văn bản luật và câu hỏi theo đúng định dạng runner, chia `dev/` và `test/` giống K1 | [prepare_k4.py](../../../experiments/rag/prepare_k4.py) | Kiểm chéo đáp án (mục "Cần bàn") |
| Tên chương dài nhiều dòng | Nối tối đa 5 dòng IN HOA liền sau "Chương X" thành một tiêu đề. Cả 13 chương có tên đầy đủ, ví dụ "Chương X. ĐIỀU TRA, ĐÁNH GIÁ ĐẤT ĐAI; ... VÀ CƠ SỞ DỮ LIỆU QUỐC GIA VỀ ĐẤT ĐAI" (4 dòng). Bản trước chỉ nối một dòng | [chunking.py](../../../ai-service/chunking.py) | - |
| Kiểm thử | [test_prepare_k4.py](../../../experiments/rag/test_prepare_k4.py) 8 test trên luật tự soạn: tách điều dừng ở chương kế tiếp, khoản/điểm có "và", điểm "đ", dòng mở đầu khoản, căn cứ không tồn tại thì dừng, chia tập ổn định theo seed | | - |

### Nguồn (ngoài repo, script ghim SHA-256 và dừng nếu khác)

- Văn bản: **Luật Đất đai số 47/2026/QH16**, bản .docx `luat-47-2026-qh16_0612091542.docx`, tải ngày 19/12/2026. SHA-256 `008eec73a82596cc8ab95996ba4d02d3b4712ec59ea15dcf2ff907b564956bf7`. Phạm vi: toàn văn 13 chương, 112 điều, 233.423 ký tự sau khi bỏ dòng gạch "____".
- Câu hỏi: `golden_dataset_luat_dat_dai_2026.jsonl`, 120 câu nhóm soạn với trợ giúp AI ngày 08/12/2026, **chưa kiểm tay**. SHA-256 `fcc0b8e49ad13ccfe1c964249d7ebd29a0107a191576af86808717d4a2312468`.
- Chạy lại: `python prepare_k4.py --law <docx> --golden <jsonl>`. Đầu ra `experiments/rag/data/prepared-k4/luat-dat-dai/` (gitignore).

### Cách tách chương, điều, khoản

- Kho: một tệp `Luật Đất đai 47-2026-QH16.txt`, chunker `structure` của ai-service. Tiêu đề có dạng "Chương II. ... > Mục 1. ... > Điều 15. ...". Có 1 đoạn không có tiêu đề (phần mở đầu trước Chương I).
- Bằng chứng (`evidence`) lấy theo căn cứ trong câu hỏi gốc:
  - "Điều N": cả điều, đến đầu điều, chương hoặc mục kế tiếp;
  - "khoản 1, 3, 4 và 5 Điều 90": từng khoản;
  - "điểm a, b khoản 1 Điều 54": từng điểm, kèm dòng mở đầu của khoản (dòng này mang chủ thể mà các điểm không nhắc lại);
  - căn cứ không tìm thấy thì script dừng. 82/82 câu tìm đủ.

### Luật chọn câu

| Nhóm | Số câu | Xử lý |
|---|---:|---|
| `answer`, chỉ dẫn Luật 47/2026 | 75 | Câu có đáp án |
| `out_of_scope` | 4 | Câu âm, đúng là phải từ chối |
| `insufficient_legal_source` | 3 | Câu âm |
| `clarify` | 16 | Loại: sản phẩm chưa có hành vi hỏi lại |
| `reject_false_premise` | 3 | Loại: đúng là phải sửa tiền đề chứ không từ chối; chấm tay riêng nếu cần |
| Cần nghị định hoặc luật khác | 19 | Loại: kho chỉ có Luật 47 |

Chia tập (seed 42, phân tầng theo nhóm câu):

| Tập | Câu | Tra cứu điều | Tình huống | Hiệu lực, chuyển tiếp | Câu âm |
|---|---:|---:|---:|---:|---:|
| test | 50 | 14 | 21 | 8 | 7 |
| dev | 32 | 11 | 15 | 6 | 0 |

- Trong 43 câu test có đáp án, 7 câu dẫn từ hai căn cứ trở lên.
- Câu dài nhất 256 ký tự, dưới giới hạn 500 của runner.
- SHA-256 đầu ra: `test/questions.jsonl` `8f06c153...49ecf`, `dev/questions.jsonl` `b1a4a036...7a264b`, `test/docs.jsonl` `5e66c46c...224db0`.

### Ước lượng chi phí nạp (offline, tiktoken `cl100k_base`)

| Cách cắt | Đoạn | Không tiền tố | Có tiền tố |
|---|---:|---:|---:|
| structure-300 | 1.257 | 116.074 token, 0,0023 USD | 271.163 token, 0,0054 USD |
| structure-500 | 696 | 116.081 token, 0,0023 USD | 202.443 token, 0,0040 USD |
| structure-1000 | 328 | 116.092 token, 0,0023 USD | 156.491 token, 0,0031 USD |

- Tiền tố làm số token tăng mạnh hơn ba bộ K1 (+74% ở structure-500) vì tên chương luật dài (tối đa 300 ký tự).
- Nạp đủ R0, R1, R3 cho luật dưới 0,01 USD. **Vẫn chờ Hùng duyệt cùng đợt K3.**
- Đếm lại ba kho K1 sau khi sửa tên chương: vẫn 28.013 / 5.257 / 5.546 đoạn, cùng số token. Ước lượng K3 giữ nguyên.

### Kiểm thử

- ai-service **200 test, 0 lỗi** (thêm 1 test tên chương hai dòng).
- experiments: test_prepare_k4 + test_k3_index + test_h3_quality + test_eval_rag_product + test_eval_rag_e2e **84 test, 0 lỗi**.
- `eval_rag_product.load_dataset` nạp được `test/` (50 câu, 43 có đáp án) và `dev/` (32 câu).

### Phát hiện quan trọng

- **Bộ câu hỏi do AI soạn, chưa ai kiểm tay.** Đọc thử: 21 câu có đáp án trùng dưới 60% từ với đoạn bằng chứng. Đọc LDD-006, LDD-008, LDD-031: là diễn đạt lại, căn cứ đúng. Các câu còn lại chưa đọc. Mỗi câu có `manual_check: "pending"`.
- LDD-083 dẫn Điều 110-112, bằng chứng dài 11.312 ký tự, vượt ngân sách ngữ cảnh 5.000 ký tự. Context Recall của câu này không thể đạt 100%; nên ghi riêng hoặc thay câu.
- Bản cũ chỉ nối một dòng tên chương, nên 7/13 chương bị cắt tên (Chương II, V, VI, VIII, X, XI, XII). Đã sửa trước khi nạp.

### Cần bàn cùng nhau

- **Lệch với tasks.md mục 4.** tasks.md muốn 5 nhóm x 10 câu: tra cứu trực tiếp, diễn đạt lại, áp dụng có điều kiện, nhiều điều khoản, ngoài phạm vi. Bộ hiện có theo nhóm của tệp golden:
  - chỉ có 7 câu âm (cần 10);
  - không có nhãn "diễn đạt lại", chỉ có 7 câu nhiều căn cứ;
  - tập dev không có câu âm nên không chỉnh được ngưỡng từ chối trên dev.
  - Đề xuất: giữ bộ này để chạy thử. Muốn đúng 5x10 thì cần soạn thêm và kiểm tay khoảng 3 câu âm cho test và vài câu âm cho dev. Hùng quyết.
- Hùng kiểm chéo đáp án 43 câu test có đáp án, ưu tiên 21 câu trùng từ thấp.
- Có nên commit văn bản luật (văn bản pháp luật, không có bản quyền) và tệp golden vào repo để người khác chạy lại được không? Hiện cả hai nằm ngoài repo.
