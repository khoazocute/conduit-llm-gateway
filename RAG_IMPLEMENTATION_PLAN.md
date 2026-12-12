# RAG Implementation Plan

- Ngày: 12/12/2026. **Chưa sửa code nào.** Mỗi giai đoạn cần Hùng duyệt.
- Căn cứ: [RAG_AUDIT.md](RAG_AUDIT.md), [RAG_DEBATE.md](RAG_DEBATE.md), [RAG_EXPERIMENT_PLAN.md](RAG_EXPERIMENT_PLAN.md).
- Viết tắt: B = `backend-gateway/src/main/java/com/conduit/backendgateway`.

## Nguyên tắc chung
- Java giữ điều phối; Python giữ parsing, chunking, embedding; pgvector giữ nguyên; Neo4j vẫn tùy chọn.
- Mọi thay đổi hành vi có cờ tắt. Migration chỉ thêm, không sửa dữ liệu cũ.
- Không đổi cách tính credit. Không giai đoạn nào dưới đây thêm lượt gọi LLM.
- Giữ cách ly tenant, giữ hành vi từ chối, giữ toàn bộ test Java hiện có (279) pass.
- Không migration production trước khi có bằng chứng và duyệt.

## Thứ tự ưu tiên

| P | Giai đoạn | Điều kiện | Cỡ |
|---|---|---|---|
| P0 | A. Bộ lọc liên quan | E0f đạt | S |
| P0 | B. Đánh giá đầu-cuối (chỉ sửa script thí nghiệm) | duyệt chi phí | S |
| P1 | C. Lexical + RRF | E1b đạt trên test | M |
| P1 | D. Metadata đoạn và tiêu đề ngữ cảnh | E3 đạt | M |
| P3 | E. Sửa nhỏ | rảnh | S |

Hạn nộp bản nháp đã ghi trong tài liệu dự án là 27/11/2026, tức đã qua so với ngày của review này. Nếu lịch mới chưa rõ thì chỉ làm A và B.

## A. Bộ lọc liên quan (audit F1, F2)

| Mục | Nội dung |
|---|---|
| File | `B/service/RagPipeline.java` (`filterRelevance`, dòng 336-358); `B/domain/rag/RagConfigOptions.java` (`STEP_PARAMS`); `backend-gateway/src/main/resources/application.yml:66-72`; `frontend/components/pipeline-editor.tsx` (tham số và ghi chú `empty = 0.67`) |
| Thay đổi | Nếu E0f chọn **cổng top-1**: có ít nhất một đoạn qua ngưỡng thì giữ tất cả, không thì loại tất cả. Nếu chọn **ngưỡng mới**: chỉ đổi giá trị mặc định |
| API | Thêm tham số module `gate_only` (boolean) của `filter_relevance`; cập nhật `docs/openapi.json` nếu tham số module được liệt kê ở đó |
| Migration | Không |
| Cờ | `app.rag.relevance.gate-only` (biến `RAG_RELEVANCE_GATE_ONLY`); `RAG_RELEVANCE_MAX_DISTANCE` đã có |
| Rollback | Đặt lại hai biến môi trường |
| Test | `RagPipelineTest`: một đoạn qua thì giữ cả; không đoạn qua thì vẫn ra `NO_RELEVANT_CONTEXT`; graph giữ đoạn khớp thực thể; hybrid dùng cosine phía vector; agent tự đặt `max_distance` vẫn được tôn trọng |
| Benchmark | E0f trên dev rồi test; chạy lại bộ injection (`RagPromptInjectionTest`) vì ngữ cảnh có thêm đoạn |

Cần quyết thêm: agent không có `rag_config` hiện không lọc. Giữ nguyên, hay thống nhất hai đường? Đề xuất giữ nguyên để không đổi hành vi agent cũ.

## B. Đánh giá đầu-cuối (audit F4)

| Mục | Nội dung |
|---|---|
| File | `experiments/rag/eval_rag_e2e.py` (dòng 50-92) và test của nó |
| Thay đổi | Prompt và câu từ chối lấy đúng bản sản phẩm; thêm tùy chọn lọc liên quan theo kết luận A; thêm test so chuỗi với `ReferenceContext.java` để không lệch lần nữa |
| API, migration, cờ | Không |
| Benchmark | TASK-83, sau khi đăng ký sửa đổi |

## C. Lexical + RRF

| Mục | Nội dung |
|---|---|
| Migration | Flyway mới: `kb_chunks.text_search tsvector GENERATED ALWAYS AS (to_tsvector('simple', chunk_text)) STORED` và chỉ mục GIN. Thêm cột generated sẽ ghi lại bảng và khóa bảng; chấp nhận được ở cỡ hiện tại |
| File | `B/repository/KnowledgeBaseRepository.java` (`findLexicalChunks`); `B/service/KnowledgeRetrievalService.java`; `B/rag/RrfFusion.java` (tổng quát cho hai danh sách bất kỳ); `RagPipeline.agentKnowledge`; `RagConfigOptions.STEP_PARAMS`; `pipeline-editor.tsx` |
| Truy vấn | Cùng bộ lọc `agent_id`, `conversation_id IS NULL`, `kb.status='ready'`; dựng `tsquery` bằng OR từ lexeme, tham số hóa bằng `@Param`; trả thêm cosine distance để bộ lọc A vẫn đúng |
| API | Tham số `retrieve.params.lexical` (boolean) |
| Cờ, rollback | Mặc định tắt; tắt cờ là quay lại. Cột thừa vô hại |
| Test | Creator B không lấy được đoạn của A; file đã xóa hoặc đang xử lý không xuất hiện; câu hỏi chứa ký tự đặc biệt của `tsquery` không gây lỗi; lỗi lexical thì còn vector |
| Benchmark | E1b trên DB thật, p95 |

Ghi nhận: nếu `ts_rank` không giữ được mức tăng của BM25, **dừng ở đây**, không thêm extension.

## D. Metadata đoạn và tiêu đề ngữ cảnh

| Mục | Nội dung |
|---|---|
| Migration | Flyway mới: `kb_chunks` thêm `heading_path TEXT`, `start_char INT`, `end_char INT`, `content_hash TEXT`, đều cho phép null |
| File | `ai-service/main.py` (`/chunk-embed`: ghép tên file và tiêu đề vào văn bản đem embed, giữ `chunk_text` gốc); `B/rag/ChunkEmbeddingResult.java`; `HttpAiServiceClient`; `KnowledgeBaseIngestionService.writeChunksAndMarkReady`; `KnowledgeBaseRepository.insertChunk` |
| API | Hợp đồng `/chunk-embed` thêm trường; backend phải chấp nhận thiếu trường để deploy lệch phiên bản không vỡ |
| Cờ | `EMBED_CONTEXT_PREFIX` ở ai-service, mặc định tắt |
| Rollback | Tắt cờ rồi nạp lại file đã nạp khi cờ bật |
| Nạp lại | Agent cũ không có metadata tới khi creator tải lại file |
| Test | Metadata lưu đúng; `chunk_text` không chứa tiền tố; tiêu đề tài liệu chứa `</reference_context>` không thoát khung; ai-service test cho tiền tố |
| Benchmark | E3a/E3b, rồi hiệu chỉnh lại ngưỡng |

Parent/child (E3b) chỉ thêm khi đạt riêng; cần thiết kế cột `parent_text` hoặc bảng cha, quyết sau khi có số.

## E. Sửa nhỏ

| Việc | File | Test |
|---|---|---|
| Sắp xếp trộn thang đo hybrid + đính kèm (F5a): gộp theo thứ hạng hoặc dùng cosine | `RagPipeline.retrieve` | thứ tự ổn định khi có cả hai nguồn |
| Embed câu hỏi một lần mỗi lượt (F5b) | `PipelineState`, hai nguồn truy hồi | đếm số lần gọi `embedQuery` |
| Khử trùng đoạn theo nội dung (F5c): trước hết viết test tái hiện | `RagPipeline.retrieve` | tải một file hai lần |

## Không làm
RAPTOR, late chunking, ColBERTv2, Self-RAG, tinh chỉnh HNSW, sắp lại ngữ cảnh. Cross-encoder và tách câu hỏi hoãn. Lý do ở [RAG_DEBATE.md](RAG_DEBATE.md).
