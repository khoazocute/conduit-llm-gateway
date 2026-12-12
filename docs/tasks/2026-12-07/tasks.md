# Tuần 07/12/2026 - Hoàn thiện RAG, pipeline kéo thả, bộ nhớ, rồi đánh giá một lần cuối

Soạn: Hùng, 06/12/2026. Hạn bản nháp báo cáo: 27/11 đã qua, bản chỉnh sửa tiếp tục theo GVHD. Tuần này chốt hệ thống RAG cuối cùng rồi chạy đánh giá **một lần** trên hệ thống đó.

## 1. Mục tiêu và quyết định đã chốt (Hùng, 06/12)

- **Làm xong RAG trước, rồi mới chạy đánh giá (TASK-83).** Bản đăng ký TASK-83 đã có ở `docs/tasks/2026-11-16/log-hung.md` (chưa chạy). Trước khi chạy sẽ bổ sung bản đăng ký, ghi rõ từng điểm sửa (mục 5).
- **Chỉ dùng OpenAI** cho đánh giá (gpt-4o-mini), không dùng Claude Haiku.
- **Chọn cách cắt tốt nhất trong cùng chi phí mỗi lượt chat**, không chọn rẻ nhất. Tie-break chi phí của TASK-76b (structure-300) **không** tự áp dụng; TASK-83 đầu-cuối quyết định.
- **Câu hỏi ngoài tài liệu hoặc lạc chủ đề:** mọi agent theo chế độ "ưu tiên tài liệu". Agent nói rõ tài liệu không có thông tin, rồi trả lời bằng kiến thức chung, gắn nhãn "Ngoài tài liệu". **Đổi 12/12 (H5):** không trả lời bằng kiến thức chung nữa, bỏ nhãn; hiện gợi ý câu hỏi và nút tìm trên web.
- **Làm thêm hai yêu cầu của GVHD (họp 20/11):** pipeline module kéo thả; bộ nhớ ngắn hạn và dài hạn.
- **Hướng phát triển (không làm):** trực quan hóa vector và đồ thị, hỗ trợ .docx, OCR, xếp hạng lại bằng cross-encoder.

## 2. Hợp đồng chung (đọc trước khi code, đổi gì phải báo người kia)

### 2.1 Flyway - giữ số trước để không đụng nhau
- **V8 (Hùng):** `messages.grounded boolean NULL`.
- **V9 (Khoa):**
  - `knowledge_bases.conversation_id`, `kb_chunks.conversation_id` (uuid NULL, FK `conversations`, có index).
  - `knowledge_bases.chunking_used jsonb NULL`.
- **V10 (Khoa):** `conversations.summary text NULL`, `conversations.summary_upto timestamptz NULL`.
- **V11 (Khoa):** bảng `user_agent_memories(id, user_id, agent_id, content, embedding vector(1536), source_message_id, created_at, updated_at)`, index theo `(user_id, agent_id)`.

### 2.2 `PipelineStep` mới
- `{step, enabled, params}`. `params` là map, có thể trống. Cột là jsonb nên không cần migration; dòng cũ đọc ra `params = null`.

### 2.3 Danh mục module và luật thứ tự (Hùng cài, Khoa cắm module vào)

| Module | Tham số | Ghi chú |
|---|---|---|
| `detect_language` | không | heuristic Java, không gọi LLM |
| `rewrite_query` | `use_history` (bool), `history_turns` (1-10) | tên mới của `analyze_query`, vẫn nhận tên cũ |
| `recall_memory` | `top_k` (1-5) | Khoa cài (K2) |
| `retrieve` | `top_k`, `context_chars` | `context_chars` trống thì giữ hành vi `top_k` cũ |
| `filter_relevance` | `max_distance` | Hùng cài (H2) |
| `build_context` | không | |
| `call_llm` | không | |

Luật, chỉ kiểm các bước đang bật:
- `detect_language` và `rewrite_query` đứng trước `retrieve`.
- `filter_relevance` đứng sau `retrieve`.
- `recall_memory` và `retrieve` đứng trước `build_context`.
- `build_context` cần có `retrieve` hoặc `recall_memory`.
- `call_llm` đứng cuối.
- Mỗi module tối đa một lần.
- Vi phạm trả 400, nêu rõ luật. Cấu hình cũ 4 bước vẫn hợp lệ; bước thiếu được chèn vào vị trí chuẩn, mặc định tắt. **Đổi 09/12 (H2):** riêng `filter_relevance` thiếu thì được chèn **bật** (khi `retrieve` bật) với ngưỡng hệ thống 0,67, nên agent đã lưu cấu hình trước 09/12 cũng chuyển sang chế độ "ưu tiên tài liệu" mà không cần lưu lại (Khoa đồng ý ở review 10/12).

### 2.4 Khung thực thi (Hùng cài, mốc M1)
- `PipelineStepHandler { String name(); void apply(PipelineState s, Map<String,Object> params); }`
- `PipelineState`: question, query, language, history, chunks, memories, referenceContext, grounded, callLlm.
- `RetrievalSource { List<RetrievedChunk> retrieve(PipelineState s, int limit); }`: có nguồn kho của agent (vector, graph, lai) và nguồn file của hội thoại (Khoa cài ở K3). Gộp theo khoảng cách cosine, rồi lọc ngưỡng, rồi cắt theo ngân sách. **Thực tế (review 10/12):** `retrieve` gộp rồi cắt theo `top_k`/`context_chars`, sau đó module `filter_relevance` mới lọc ngưỡng. Với kho vector kết quả y hệt (cả hai phép đều giữ một tiền tố của danh sách đã xếp theo khoảng cách); với kho lai (xếp theo RRF) một đoạn xa có thể chiếm ngân sách rồi bị lọc. Giữ nguyên, ghi vào báo cáo.

### 2.5 Bộ nhớ (Khoa cài, Hùng gọi): `ConversationMemoryService`
- `List<ChatTurn> promptHistory(conversationId)`: tóm tắt cộng N lượt gần nhất.
- `List<ChatTurn> recentTurns(conversationId, n)`: lịch sử cho `rewrite_query`.
- `List<Memory> recall(userId, agentId, query, k)`: bộ nhớ dài hạn.

### 2.6 ai-service (Khoa)
- `/analyze-query` nhận thêm `history: [{role, content}]`, không bắt buộc.
- Thêm `/memory/extract` và `/summarize`.
- `/chunk-embed` nhận `method=auto` (K4).

### 2.7 SSE `sources` (Hùng)
- Payload: `{sources: [...], grounded: true|false}`. Khoa hiện nhãn ở trang chat.

## 3. Việc của Hùng

### H1. Pipeline module kéo thả (ưu tiên cao nhất, làm khung trước để Khoa cắm vào)
- **Backend:**
  - `RagConfig.PipelineStep` thêm `params`; sửa `RagConfigRequest`.
  - `RagConfigOptions` thêm danh mục module, kiểu tham số và giới hạn.
  - Viết lại `normalizePipeline` để giữ thứ tự, kiểm luật thứ tự và tham số.
  - `RagPipeline` chạy theo `PipelineStepHandler`; 4 bước hiện có chuyển thành handler, giữ nguyên hành vi.
  - `detect_language`: heuristic dấu tiếng Việt, thêm câu "Trả lời bằng tiếng X" vào prompt.
  - `RagRetrievalTestService` chạy pipeline tới trước `call_llm`.
- **Frontend (`rag-config-form.tsx`, phần Pipeline):**
  - Kéo thả bằng HTML5 drag-and-drop (không thêm thư viện) kèm nút lên/xuống cho bàn phím.
  - Bảng module để thêm, nút gỡ module không bắt buộc, ô tham số theo từng module.
  - Sơ đồ ngang "Câu hỏi → … → LLM"; hiện lỗi thứ tự từ backend.
- **Test:** `AgentRagConfigServiceTest` (giữ thứ tự, từng luật, tham số sai, cấu hình cũ), `RagPipelineTest` (thứ tự, `detect_language`, `top_k`), `e2e_test.sh` (PUT đổi thứ tự hợp lệ 200, sai luật 400).

### H2. Ưu tiên tài liệu
- **Hiệu chỉnh ngưỡng:** `experiments/rag/calibrate_relevance.py` trên dữ liệu TASK-76 (0 đồng). So khoảng cách top-1 của câu đúng tài liệu với câu lạc chủ đề; chọn ngưỡng giữ ít nhất 95% câu đúng tài liệu. Ghi vào `log-hung.md`.
- **`filter_relevance`:** lọc vector theo `max_distance`; kho lai lọc phần vector trước RRF; graph rỗng nghĩa là không có đoạn liên quan.
- **`ReferenceContext`:**
  - `CLOSING` thêm luật phần ngoài tài liệu ghi "Ngoài tài liệu:".
  - Thêm `NO_RELEVANT_CONTEXT`: agent có tài liệu nhưng không đoạn nào qua ngưỡng thì yêu cầu mở đầu đúng câu `NO_DOC_PHRASE` "Tài liệu của agent không có thông tin về câu hỏi này.", rồi trả lời bằng kiến thức chung, kèm tối đa 2 đoạn gần nhất gắn nhãn "độ liên quan thấp".
  - Agent không có tài liệu nào: giữ nguyên như cũ.
- **V8** `messages.grounded`; SSE `sources` thêm `grounded`.
- **Test:** `ReferenceContextHardenedTest`, `ChatServiceTest` (3 tình huống), `RagPromptInjectionTest`.

### H3. Lấy đoạn theo ngân sách ký tự
- Tham số `context_chars` của `retrieve`; cắt theo đúng quy tắc 76b (luôn lấy đoạn đầu, dừng khi đoạn kế vượt ngân sách, tối đa 20 đoạn), sau RRF với kho lai.
- Giá trị mặc định do TASK-83 quyết định.

### H4. Đánh giá một lần cuối và TTFT
- Làm **sau khi H1-H3 và K1-K5 đã merge**. Chi tiết ở mục 5.

## 4. Việc của Khoa

### K1. Bộ nhớ ngắn hạn
- `promptHistory`: giữ N tin nhắn gần nhất (`app.chat.memory.recent-turns`, mặc định 10); phần cũ hơn thay bằng một lượt "Tóm tắt cuộc trò chuyện trước" lấy từ `conversations.summary` (V10).
- Cập nhật tóm tắt bất đồng bộ khi phần cũ vượt cửa sổ: ai-service `/summarize` (gpt-4o-mini). Token ghi log, **không trừ credit**, như `analyze_query`.
- `ChatService` dùng `promptHistory` thay cho cách nạp toàn bộ lịch sử (giảm token và credit ở hội thoại dài).
- `/analyze-query` nhận `history`; `recentTurns` cấp lịch sử cho `rewrite_query` khi `use_history=true`.
- **Test:** `ConversationMemoryServiceTest` (cửa sổ, tóm tắt, tóm tắt lỗi thì dùng cửa sổ), unittest cho `/summarize` và `/analyze-query` có lịch sử.

### K2. Bộ nhớ dài hạn
- Bảng `user_agent_memories` (V11).
- Sau mỗi lượt thành công, chạy bất đồng bộ `/memory/extract` rút thông tin bền về người dùng (tên, sở thích, mục tiêu, ngữ cảnh) dạng JSON; embedding từng mục; mục mới giống mục cũ trên 0,9 cosine thì cập nhật, không thêm.
- Module `recall_memory`: lấy `top_k` mục gần câu hỏi nhất theo `(user_id, agent_id)`, đưa vào ngữ cảnh dưới khối "Thông tin đã biết về người dùng". Khối này là dữ liệu, không phải chỉ dẫn.
- API `GET/DELETE /agents/{id}/memories` (chỉ của chính user); trang chat có mục "Agent nhớ gì về bạn": xem, xóa từng mục, xóa hết.
- **Test:** cách ly (A không thấy và không truy hồi được bộ nhớ của B; agent khác không thấy), trùng lặp được gộp, lỗi trích không làm hỏng lượt chat.

### K3. Buyer đính kèm file trong chat
- V9 `conversation_id`.
- `findNearestChunks` thêm điều kiện `c.conversation_id IS NULL` - **bắt buộc**, để file của buyer không lộ sang người khác hay sang agent.
- Cài `RetrievalSource` cho file của hội thoại; header ngữ cảnh phân biệt tài liệu của agent với tài liệu người dùng đính kèm.
- API `POST/GET/DELETE /conversations/{id}/files`, kiểm quyền bằng `conversationService.getOwned`. Giới hạn: pdf/txt, 5 MB, 200 đoạn, tối đa 5 file mỗi hội thoại.
- Dùng lại `KnowledgeBaseService.upload` và ingestion, thêm tham số scope.
- **Test:** `RagTenantIsolationTest` thêm 3 test; `e2e_test.sh` upload, liệt kê, xóa, 403.

### K4. Xóa tài liệu và cách cắt tự động (làm trước, độc lập với khung của Hùng)
- **Xóa:** `DELETE /agents/{agentId}/knowledge-base/{kbId}`. Thứ tự: xóa `kb_chunks` → `graphDelete` (kho graph hoặc lai) → object S3 → dòng `knowledge_bases`. Đang `processing` trả 409. Nút xóa trong khối Documents.
- **Auto:** ai-service `detect_structure(text)` dùng lại bộ phát hiện tiêu đề trong `chunking.py`. Luật: ít nhất 3 tiêu đề và tiêu đề phủ trên 50% văn bản thì chọn `structure`, còn lại chọn mặc định. `/chunk-embed` nhận `method=auto`. Ghi `knowledge_bases.chunking_used` (V9). Form có lựa chọn "Auto", mặc định cho cấu hình mới. File của buyer luôn dùng auto.
- **Test:** unittest cho văn bản có "Điều", Markdown, văn bản trơn, bài báo đánh số; test Java cho xóa (ABAC, thứ tự, 409) và auto.

### K5. Trang chat
- Nút đính kèm và danh sách file kèm trạng thái.
- Xử lý SSE `sources` ngay khi stream xong.
- Nhãn "Ngoài tài liệu" khi `grounded=false`.
- Mục "Agent nhớ gì về bạn".

## H5. "Ngoài tài liệu" kiểu NotebookLM (Hùng, thêm 12/12)

Lý do: nhãn "Ngoài tài liệu" được quyết trước khi gọi LLM nên câu trả lời lấy từ bộ nhớ người dùng cũng bị gắn (review K1-K5). Hùng chốt làm giống NotebookLM.

- Không đoạn nào qua ngưỡng: agent chỉ nói tài liệu không có thông tin. Chào hỏi và câu trả lời được từ bộ nhớ vẫn trả lời bình thường.
- `grounded` chốt sau khi có câu trả lời: mở đầu bằng `NO_DOC_PHRASE` thì `false`, còn lại `null`.
- Dưới câu từ chối: nút "Tìm trên web" và 2 câu hỏi gợi ý (ai-service `/suggest-questions`, gpt-4o-mini, không trừ credit). Lưu ở `messages.suggestions`.
- Module pipeline mới `web_search` (mặc định bật khi có `filter_relevance`). Người dùng bấm nút hoặc trả lời "ok" mới tìm.
- Backend tự gọi Tavily (5 kết quả, mỗi đoạn tối đa 800 ký tự) rồi đưa cho model chat thường trả lời, kèm link. Đổi từ search có sẵn của Claude Haiku ngày 12/12 vì tốn khoảng 22.000 credit mỗi lượt.
- Credit tính theo token như lượt thường. Phí mỗi lượt tìm chỉ ghi vào `usage_logs.cost_upstream`, không tính cho người dùng.
- Flyway V12, V13, V14. Cần `TAVILY_API_KEY` trong `.env`.

## 5. Đánh giá một lần cuối (H4, Hùng)

Bổ sung bản đăng ký TASK-83 trong `log-hung.md` **trước khi chạy**, ghi rõ điểm nào đổi so với bản 06/12:
- Prompt là prompt cuối của sản phẩm (ưu tiên tài liệu, ngưỡng liên quan, `NO_DOC_PHRASE`).
- **Phép thử ngoài tài liệu:**
  - 79 câu Qasper không trả lời được (Negative Rejection, đúng chủ đề).
  - 100 câu lạc chủ đề: 50 câu MLQA hỏi trên pool Qasper và 50 câu Qasper hỏi trên pool MLQA, câu chưa dùng, seed 42.
  - Đo tỷ lệ mở đầu bằng `NO_DOC_PHRASE`, tỷ lệ từ chối nhầm ở câu trả lời được. (Đổi 12/12, trước khi chạy: bỏ chỉ số "tỷ lệ có nhãn Ngoài tài liệu" vì H5 bỏ nhãn này.) Chấm bằng khớp chuỗi, không dùng LLM.
- **Bộ nhớ:** 30 hội thoại hai lượt có câu nối tiếp (lấy từ Qasper). So Context Recall và F1 của lượt 2 khi `rewrite_query` có và không có lịch sử. So token vào mỗi lượt với cách gửi toàn bộ lịch sử trên hội thoại 20 lượt mô phỏng.
- **TTFT và độ trễ đầu-cuối:** 30 lượt qua backend thật, đo tới sự kiện `chunk` đầu tiên; báo trung bình và p95.
- **Giữ nguyên:** 4 cấu hình cắt (fixed-1000, structure-300/500/1000), ngân sách 5.000 ký tự, luật quyết định theo F1 gộp với paired bootstrap. Faithfulness và Answer Relevancy chỉ để mô tả.
- **Chi phí (D1):** chạy `--mode count` lại, báo số lượt, model, ước lượng token, **chờ Hùng duyệt** rồi mới chạy thật. Ước 2-2,5 USD, trần đề xuất 3 USD.
- Áp kết quả: cách cắt và `context_chars` mặc định theo `decision.json`; bảng chỉ số chuẩn vào `docs/experiment-results.md` mục 21 (mục 20 là hiệu chỉnh ngưỡng liên quan) và báo cáo 5.4.2 (mỗi chỉ số: đo gì, tính thế nào, đơn vị và chiều tốt, nguồn).

## 6. Mốc và thứ tự

1. **Ngày 1 (07/12):** Hùng commit `tasks.md` (file này), push `lhung`, tạo PR. Khoa pull hoặc chờ PR merge.
2. **M1 (Hùng, ngày 1-2):** khung `PipelineStepHandler`, `PipelineState`, `RetrievalSource` và `params` merge vào `main` để Khoa cắm K1-K3. **Trong lúc chờ, Khoa làm K4** (độc lập).
3. **Song song sau M1:** Hùng làm H1 (giao diện), H2, H3. Khoa làm K1, K2, K3, K5.
4. **Mỗi phần:** có unit test và mục trong `log-*.md` của người làm; PR vào `main`.
5. **Kiểm toàn bộ trên `main`:** Java, ai-service, `e2e_test.sh` 0 fail, `e2e_workflow_test.sh` đúng 1 lần, `tsc` và `eslint` sạch. Thử tay trên trình duyệt: kéo thả pipeline, câu lạc chủ đề bị từ chối kèm gợi ý, tìm trên web, câu nối tiếp, bộ nhớ dài hạn, buyer đính kèm file, xóa tài liệu.
6. **H4:** bổ sung đăng ký, chạy `count`, dừng chờ duyệt chi phí, chạy thật một lần, áp kết quả, cập nhật báo cáo.

## 7. Review chéo

- Hùng review K1-K5; Khoa review H1-H3.
- Quy ước: đọc `tasks.md` này + `log-*.md` của người kia, tự chạy lại code và test, ghi `## Review - <người review> (<ngày>)` vào cuối chính file `log-*.md` đó.
- Mỗi người ghi nhật ký vào `docs/tasks/2026-12-07/log-hung.md` hoặc `log-khoa.md`.

## 8. Ràng buộc chung

- Không gọi API tính phí khi dev/test: dùng mock, key giả, model rẻ. Đợt gọi >10 lượt hoặc dùng model đắt phải báo Hùng trước.
- Mọi chỗ dùng bộ nhớ và file buyer phải có test cách ly tenant (CLAUDE.md mục 7).
- Commit không có dòng `Co-Authored-By` hay attribution nào. Không commit thẳng `main`.
- Viết tài liệu dùng "-" thay "—", liệt kê bằng bullet, không trích mã commit trong văn bản khóa luận.

## 9. Việc phụ

- **Neo4j:** cổng host 7474 đang bị Windows chặn; đổi cổng host trong `docker-compose.yml` trước khi thử kho graph và lai.
- **Checklist cuối tuần:**
  - [ ] M1 merge
  - [ ] H1, H2, H3 xong, có review
  - [ ] K1-K5 xong, có review
  - [ ] Kiểm toàn bộ trên `main` xanh
  - [ ] H4 chạy xong, kết quả vào `experiment-results.md` và báo cáo
