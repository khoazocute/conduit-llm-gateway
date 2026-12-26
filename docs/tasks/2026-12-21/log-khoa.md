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

- K2a: xong, xem mục dưới. K2b, K3, K4, K5 chưa bắt đầu.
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

