# RAG Audit - Conduit

- Ngày: 12/12/2026. Commit được audit: `bb43cbf` (branch `lhung`).
- Phạm vi: đọc code và dữ liệu đã lưu, đo thăm dò trên cache embedding. Không sửa code, không gọi API trả phí.
- Nhãn: **verified** = đọc code hoặc đo lại được; **likely** = suy ra từ code, chưa chạy kiểm; **unknown** = chưa có bằng chứng.
- Viết tắt: B = `backend-gateway/src/main/java/com/conduit/backendgateway`.

## 0. Tóm tắt: ba điều quan trọng nhất

1. **Bộ lọc liên quan 0,67 đang từ chối oan và làm mất bằng chứng** (F1). Với kho chỉ có đúng tài liệu, 15,5% câu tiếng Việt có đáp án bị trả lời "tài liệu không có thông tin". Lần hiệu chỉnh cho con số 6,7% vì đo trên pool 10 tài liệu.
2. **Chưa có con số nào về chất lượng câu trả lời** (F4). Mọi số hiện có là truy hồi. Script đánh giá đầu-cuối không đi đúng đường của sản phẩm.
3. **Con số "Qasper 35%" chủ yếu phản ánh cách dựng bộ đề**, không chỉ chất lượng truy hồi (F6). Chỉ tìm trong đúng tài liệu thì được 62%.

## 1. Đường đi thật của một câu hỏi (verified)

```
POST chat
 └ ChatService                          B/service/ChatService.java:205
    └ RagPipeline.run                   B/service/RagPipeline.java:163-177
       ├ rag_config == null và không có file đính kèm
       │     → đường cũ: vector top 4, KHÔNG lọc ngưỡng
       └ execute (module theo thứ tự creator)          :193-218
          ├ detect_language / rewrite_query / recall_memory   (mặc định tắt)
          ├ retrieve                                    :252-282
          │    ├ agentKnowledge: vector | graph | hybrid     :300-329
          │    └ ConversationAttachmentSource (file người dùng gửi)
          ├ filter_relevance (max_distance 0,67)        :336-358
          ├ build_context → ReferenceContext            :362-386
          └ web_search (chỉ đề nghị) → call_llm
```

| Khâu | Thực tế | Nguồn |
|---|---|---|
| Đọc tài liệu | PDF qua `pypdf`, ghép trang bằng dòng trống; TXT utf-8. Không OCR, không đọc bảng theo cấu trúc | `ai-service/ingest.py` `_read_text` |
| Chunking | Mặc định `fixed`, 1.000 ký tự, overlap 0. Có `recursive`, `structure`, `semantic`, `auto` | `ai-service/chunking.py:535-600` |
| Embedding | `text-embedding-3-small` (1536 chiều) qua LiteLLM; câu hỏi được gộp khoảng trắng, cắt ở 2.000 ký tự | `ai-service/main.py` `_embed`, `/embed` |
| Lưu | `kb_chunks(chunk_text, chunk_index, embedding, source_file, agent_id, knowledge_base_id, conversation_id)` | migration V1, V9; `B/repository/KnowledgeBaseRepository.java:34-45` |
| Chỉ mục | HNSW `vector_cosine_ops`, m = 16, ef_construction = 64; `hnsw.iterative_scan = relaxed_order`; `ef_search` mặc định | migration V5; `application.yml:13` |
| Truy vấn vector | CTE MATERIALIZED, toán tử `<=>`, lọc `agent_id`, `conversation_id IS NULL`, `kb.status='ready'` | `KnowledgeBaseRepository.java:75-87` |
| Hybrid | RRF k = 60, mỗi bên 20 đoạn (vector + graph). **Không có BM25 hay full-text** | `B/rag/RrfFusion.java`, `RagPipeline.java:308-312` |
| Số đoạn đưa vào | `top_k` 5 (agent có cấu hình) hoặc 4 (agent cũ); `context_chars` chỉ khi creator đặt, tối đa 20 đoạn | `RagConfigOptions.java:83`, `application.yml:59`, `RagPipeline.java:253-257` |
| Lọc | Cosine ≤ 0,67 áp **từng đoạn, sau khi đã cắt top-k**. Đoạn graph luôn giữ; hybrid dùng cosine phía vector | `RagPipeline.java:336-358`, `application.yml:72` |
| Prompt | Khối `<reference_context>` ở chế độ hardened (datamarking `ˆ`, câu nhắc lại) | `B/rag/ReferenceContext.java` |
| Không đoạn nào qua ngưỡng | Chỉ trả câu "Tài liệu của agent không có thông tin về câu hỏi này." và đề nghị tìm web | `ReferenceContext.java:59-71` |

**Khác với mô tả trong prompt yêu cầu:** sản phẩm không dùng ngân sách 5.000 ký tự. Đó là ngân sách của thí nghiệm. Với đoạn 1.000 ký tự thì top 5 cho xấp xỉ cùng cỡ (đo được 4.700-4.900 ký tự).

## 2. Định nghĩa "Recall 74% / 35%" (verified)

- Tên đúng: **Evidence Recall@5000c**.
- Mỗi câu hỏi tìm trên **pool 10 tài liệu**, quét cosine chính xác (không qua pgvector, không qua HNSW).
- Lấy đoạn theo thứ hạng tới khi đoạn kế làm tổng vượt 5.000 ký tự.
- Một bằng chứng tính là tìm thấy khi hợp các đoạn đã lấy (đúng tài liệu) phủ ≥ 50% ký tự của nó. Lấy tỷ lệ theo từng câu rồi trung bình.
- Nguồn: `experiments/rag/eval_chunking_size.py:91-113` (`budget_recall`).
- Đo lại độc lập cho Qasper fixed-1000 ra 0,348, khớp số đã báo cáo.

## 3. Phát hiện

### F1 - Bộ lọc 0,67 từ chối oan và bỏ bằng chứng (verified, mức cao)

Đo trên dữ liệu TASK-76b, fixed-1000. "Đúng tài liệu" nghĩa là chỉ tìm trong tài liệu chứa đáp án, giống agent chỉ có một file.

| Chỉ số | Qasper (400) | MLQA tiếng Việt (400) | ConditionalQA (271) |
|---|---|---|---|
| Câu có đáp án bị từ chối, pool 10 tài liệu | 3,3% | 6,8% | 4,4% |
| Câu có đáp án bị từ chối, đúng tài liệu | **11,5%** | **15,5%** | 6,6% |
| Evidence Recall@top5, đúng tài liệu, không lọc | 0,623 | 0,890 | 0,907 |
| Evidence Recall@top5, đúng tài liệu, **có lọc** | **0,495** | **0,708** | **0,835** |
| Chênh lệch (KTC 95%) | -0,129 [-0,161; -0,098] | -0,182 [-0,223; -0,145] | -0,072 [-0,102; -0,045] |
| Chênh lệch trên pool | -0,015 [-0,026; -0,005] | -0,068 [-0,092; -0,045] | -0,019 [-0,036; -0,005] |

Hai nguyên nhân tách biệt:
- **Hiệu chỉnh trên pool** (`experiments/rag/calibrate_relevance.py`): khoảng cách top-1 đo trên 10 tài liệu, nên đoạn gần nhất có thể thuộc tài liệu khác. Kho nhỏ thì top-1 xa hơn. p95 khoảng cách top-1 đúng tài liệu là 0,690-0,734, cao hơn 0,67.
- **Lọc từng đoạn**: kể cả khi câu hỏi không bị từ chối, các đoạn hạng 2-5 có cosine > 0,67 vẫn bị bỏ dù chứa bằng chứng. Hiệu chỉnh không đo phần này.

Nới ngưỡng lên 0,73 giảm từ chối oan trên MLQA đúng tài liệu còn 5,5% và đưa Evidence Recall@top5 lên 0,820 (lọc từng đoạn) hoặc 0,840 (cổng top-1). Bảng đầy đủ và phần đánh đổi ở [RAG_DEBATE.md](RAG_DEBATE.md) mục 0.

Hệ quả phụ (từ H5): mỗi lần từ chối oan là một lần người dùng được mời tìm web, tốn credit.

Phạm vi: áp cho agent **có** `rag_config` (mặc định bật, `RagConfigOptions.PIPELINE_DEFAULTS`). Agent cũ không có cấu hình thì không lọc (`RagPipeline.java:165-171`), nên hai loại agent cư xử khác nhau.

Giới hạn của phép đo: dữ liệu dev đã xem; chế độ "đúng tài liệu" là cận dưới của kho (kho nhiều file nằm giữa hai dòng); quét chính xác, không qua HNSW.

### F2 - Một ngưỡng cho mọi cách cắt (verified, mức trung bình)
Ngưỡng hiệu chỉnh khác nhau theo cách cắt (0,60 cho structure-300 tới 0,67 cho fixed-1000, xem `application.yml:66-72`), nhưng sản phẩm dùng 0,67 cho tất cả nếu creator không tự đặt.

### F3 - Mất metadata của đoạn (verified, mức trung bình)
`ai-service` trả `start_char`, `end_char`, `metadata` (gồm `heading_path`) cho mỗi đoạn (`chunking.py` `Chunk.to_dict`), nhưng `ChunkEmbeddingResult.Chunk` chỉ có `index, text, embedding` (`B/rag/ChunkEmbeddingResult.java:18`) và `insertChunk` không lưu. Hệ quả:
- Không trích dẫn được trang hay mục.
- Không làm được parent/child mà không nạp lại.
- Đoạn giữa một mục mất tiêu đề mục khi embed.

### F4 - Đánh giá đầu-cuối chưa đi đúng đường sản phẩm (verified, mức cao cho khóa luận)
`experiments/rag/eval_rag_e2e.py` (chưa chạy thật):
- Dùng system prompt riêng, câu từ chối `KHÔNG CÓ THÔNG TIN` (dòng 50-66), khác `NO_DOC_PHRASE`.
- Bản sao `CLOSING` (dòng 67-92) cũ hơn sản phẩm.
- **Không áp `filter_relevance`**, trong khi `docs/experiment-results.md` mục 20 ghi TASK-83 dùng ngưỡng theo từng cấu hình.

Nếu chạy nguyên trạng, kết quả so được các cách cắt nhưng không đại diện cho sản phẩm.

### F5 - Các vấn đề nhỏ

| Mã | Nhãn | Nội dung | Nguồn |
|---|---|---|---|
| F5a | verified | Hybrid cộng file đính kèm: sắp theo `distance` trộn hai thang (`1 - rrf/max` và cosine) | `RagPipeline.java:274-277`, `RrfFusion.java` |
| F5b | verified | Có file đính kèm thì câu hỏi bị embed hai lần mỗi lượt | `KnowledgeRetrievalService.java:69`, `ConversationAttachmentSource.java:51` |
| F5c | likely | Tải cùng một file hai lần sinh đoạn trùng chiếm chỗ trong top-k; nhánh vector không khử trùng | `KnowledgeRetrievalService.java:60-85` |
| F5d | likely | `rewrite_query` tắt mặc định, nên câu hỏi nối tiếp ("còn cái kia?") được embed nguyên văn, dễ trượt và bị từ chối theo F1 | `RagConfigOptions.PIPELINE_DEFAULTS` |
| F5e | verified | Module truy hồi lỗi chỉ ghi log rồi đi tiếp; chat vẫn trả lời | `RagPipeline.java:212-216` |

### F6 - "Qasper 35%" phụ thuộc cách dựng bộ đề (verified)

| Bộ (fixed-1000, 5.000 ký tự) | Pool 10 tài liệu | Đúng tài liệu | Phần ngân sách rơi đúng tài liệu | Top-1 đúng tài liệu |
|---|---|---|---|---|
| Qasper | 0,348 | 0,623 | 51% | 56% |
| MLQA | 0,743 | 0,890 | 66% | 77% |
| ConditionalQA | 0,833 | 0,907 | 76% | 90% |

Câu kiểu "What domain is their test set?" không nói bài báo nào, nên không kỹ thuật truy hồi nào đoán được. Báo cáo phải nêu cả hai cột.

### F7 - Những thứ **không** phải nút thắt
- **HNSW (verified):** TASK-75 trên Qasper, planner dùng HNSW 0/200 câu, recall@5 bằng quét chính xác (0,343). Trên FiQA: recall@10 = 0,985, p95 21,9 ms so với 112 ms khi không có chỉ mục.
- **Số bằng chứng nhiều:** MLQA 100% câu có một bằng chứng, Qasper 71%. ConditionalQA 80% câu nhiều bằng chứng (trung bình 4,3) nhưng recall vẫn 0,83.

## 4. Thăm dò từ vựng (BM25) - chưa phải kiểm định

BM25 Okapi tự cài (k1 1,2; b 0,75; tách `\w+`, chữ thường; IDF tính trên pool), RRF k = 60, mỗi danh sách 50, fixed-1000, 5.000 ký tự, bootstrap ghép cặp 10.000 lần.

| Bộ | Dense | BM25 | RRF | RRF - Dense (KTC 95%) |
|---|---|---|---|---|
| MLQA | 0,743 | 0,830 | 0,845 | +0,102 [0,065; 0,140] |
| Qasper | 0,348 | 0,248 | 0,374 | +0,026 [-0,015; 0,066] |
| ConditionalQA | 0,833 | 0,740 | 0,859 | +0,026 [-0,004; 0,055] |

- MLQA có thiên lệch trùng từ: người gán nhãn đặt câu hỏi khi đang đọc đoạn văn.
- Đây không phải `ts_rank` của PostgreSQL.

## 5. Bảo mật và toàn vẹn

| Yêu cầu | Trạng thái |
|---|---|
| Cách ly tenant | verified: mọi truy vấn vector lọc `agent_id`; file đính kèm lọc `conversation_id` đã kiểm chủ sở hữu; Neo4j lọc `agent_id`; có test |
| File đã xóa không quay lại | verified theo code: `deleteChunks` → graph delete → S3 → dòng DB; file đang xử lý thì 409 (`KnowledgeBaseService.java` khoảng 223-245). Chưa có cache hay bản tóm tắt nào giữ lại |
| Prompt injection | verified: khung dữ liệu + datamarking; đo ở TASK-77b giảm tấn công thành công 60/80 → 22/80, tức **vẫn còn 27,5%** |
| Metadata nguồn | verified: chỉ có file và `chunk_index`; không trang, mục, offset, content hash |

## 6. Chưa biết (unknown)

- Chất lượng câu trả lời, faithfulness, độ đúng của nguồn trích.
- TTFT và độ trễ đầu-cuối của lượt có RAG.
- Chất lượng với PDF thật (bảng, hai cột, bản scan).
- Hành vi ở kho lớn nhiều file cùng chủ đề.
- Độ trễ khi nhiều người dùng đồng thời.
- Token thật của ngữ cảnh đã datamark: phần văn bản đoạn đo được khoảng 1.000 token (tiếng Anh) và 1.370 token (tiếng Việt) cho top 5, chưa gồm khung và datamark.

Cách tái lập các số đo: phụ lục của [RAG_EXPERIMENT_PLAN.md](RAG_EXPERIMENT_PLAN.md).
