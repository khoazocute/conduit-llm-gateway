# Conduit - Sửa RAG dựa trên nghiên cứu (trước TASK-83)

Ngày: 12/12/2026. Người viết: Claude Code cho Hùng.
Phạm vi: đọc code thật, đối chiếu với 6 bài báo, đề xuất sửa. **Không sửa code, không chạy TASK-83, không gọi API LLM hay embedding.** Chi phí API của đợt audit này: 0.

Tiếp nối `PRE_TASK83_RAG_AUDIT.md` (C1-C5, I1-I2, W1-W5). Ký hiệu B = `backend-gateway/src/main/java/com/conduit/backendgateway`.

---

## 0. Tóm tắt

- **5 lỗi xác nhận** cần sửa, trong đó 3 lỗi (1, 2, 3) **phải xong và đóng băng trước TASK-83**, vì chúng đổi prompt hoặc đổi cách đo.
- **4 cải tiến tiềm năng**: gỡ chuỗi giả token, viết lại câu hỏi nối tiếp có điều kiện, kiểm tính toàn vẹn PDF, lưu metadata nguồn.
- **3 nhóm ý tưởng nghiên cứu chưa đáng làm** cho Conduit lúc này (judge lúc chạy, huấn luyện judge kiểu ARES, RL rewrite / OCR / sinh câu tự động).
- Phát hiện mới so với audit trước: với cách cắt `semantic`, **ai-service gọi embedding cho cả file rồi mới kiểm giới hạn 200 đoạn**, nên file quá lớn vẫn tốn phí rồi mới bị từ chối.

## 1. Nghiên cứu đã tham khảo và những gì thực sự đọc được

Chỉ đọc trang abstract. Mọi nhận định dưới đây chỉ dựa vào abstract, không suy diễn thêm.

| Bài | Abstract nói gì | Dùng cho Conduit thế nào |
|---|---|---|
| **UAEval4RAG** (Peng và cộng sự, ACL 2025) | Đánh giá RAG thường bỏ qua câu không trả lời được. Đề xuất phân loại 6 nhóm câu không trả lời được, tự sinh câu cho một kho tài liệu, đo bằng *unanswered ratio* và *acceptable ratio*. Không cấu hình RAG nào tốt nhất ở cả câu trả lời được lẫn không trả lời được. | Phải đo cả hai phía cùng lúc (Negative Rejection và độ đúng), và chấp nhận đánh đổi. Abstract không liệt kê tên 6 nhóm nên báo cáo này không tự đặt tên; chỉ dùng phân biệt "khác chủ đề" / "cùng chủ đề nhưng không có đáp án" / "một phần" đã có trong dữ liệu Conduit. |
| **RAGTruth** (Niu và cộng sự, ACL 2024) | Kho gần 18.000 câu trả lời RAG, gán nhãn ảo giác ở mức từng câu trả lời và từng từ. Mô hình nhỏ fine-tune trên kho này phát hiện ảo giác ngang cách dùng GPT-4 làm prompt. | Ủng hộ việc phân tích theo từng khẳng định, không chỉ đúng/sai cả câu. Conduit đã có Faithfulness kiểu tách khẳng định trong `eval_rag_e2e.py` (`FAITH_PROMPT`). Fine-tune detector là ngoài phạm vi. |
| **Indirect Prompt Injection** (Greshake và cộng sự, arXiv 2302.12173) | Kẻ tấn công cài lời nhắc vào dữ liệu mà ứng dụng sẽ truy hồi. Hậu quả: lấy cắp dữ liệu, thao túng chức năng, điều khiển cách gọi API khác. Tác giả nói **chưa có biện pháp giảm thiểu hiệu quả**. | Mô hình mối đe dọa đúng cho tài liệu của creator và kết quả tìm web. Hệ quả: không được coi việc sửa prompt hay gỡ token là "đã chặn injection"; quyền gọi công cụ phải do backend quyết. |
| **CONQRR** (Wu và cộng sự, EMNLP 2022) | Viết lại câu hỏi hội thoại thành câu độc lập để truy hồi, huấn luyện bằng RL với phần thưởng là chất lượng truy hồi; dùng được với retriever có sẵn. | Ủng hộ ý tưởng viết lại câu nối tiếp trước khi embed. Huấn luyện RL là ngoài phạm vi (hướng V2 đã bỏ: không train). Conduit dùng `rewrite_query` bằng LLM có sẵn. |
| **ARES** (Saad-Falcon và cộng sự, NAACL 2024) | Đánh giá RAG theo 3 trục: context relevance, answer faithfulness, answer relevance. Judge nhẹ được fine-tune, sửa sai số bằng vài trăm điểm gán nhãn người qua prediction-powered inference. | Ủng hộ tách 3 trục (TASK-83 đã có Context Recall/Precision, Faithfulness, Answer Relevancy). Ủng hộ hiệu chỉnh judge bằng người (Conduit có 30 câu `manual_review.csv`). Không tin nhãn tự báo của model khi chưa hiệu chỉnh. |
| **OmniDocBench** (CVPR 2025) | **Không đọc được**: trang CVF trả HTTP 403. | Chỉ dùng như danh mục các chiều cần tự kiểm khi đọc PDF (bố cục, thứ tự đọc, bảng). Không trích kết luận hay con số nào từ bài này. |

## 2. Luồng dữ liệu thật (đã lần theo code)

```
Upload file -> backend KnowledgeBaseIngestionService -> ai-service /chunk-embed
   ingest.extract_text (pypdf, ghép trang bằng "\n\n")
   -> chunking.chunk (semantic: embed mọi cửa sổ TRƯỚC)
   -> kiểm MAX_CHUNKS=200 (vượt: 422, cả file) -> embed -> trả chunk_text + embedding
   -> backend insertChunk (bỏ heading_path, start_char, end_char) -> kb_chunks

Chat: ChatService.doSendMessage
   -> RagPipeline.run: detect_language, rewrite_query (mặc định tắt), recall_memory,
      retrieve (lỗi -> rỗng), filter_relevance (cổng top-1), build_context
      (có đoạn: ReferenceContext.format + CLOSING; không đoạn nào qua cổng: NO_RELEVANT_CONTEXT)
   -> proxyChatClient.complete (KHÔNG stream: lấy trọn câu trả lời)
   -> chỉ khi grounded==false mới kiểm isRefusal (so khớp tiền tố NO_DOC_PHRASE)
   -> recordSuccessfulTurn (lưu message + ragSources + grounded + suggestions, trừ credit)
   -> SSE: một "chunk" chứa toàn bộ câu trả lời, rồi "sources", rồi "done"
Frontend chat/page.tsx: hiện nguồn khi rag_sources khác rỗng, hiện gợi ý khi có suggestions.
```

Hệ quả quan trọng: vì chat **không stream token** (`ChatService.java:230`, `:658-669`), backend có toàn bộ câu trả lời trước khi gửi bất cứ gì. Vì vậy có thể phân tích trạng thái và quyết định nguồn, gợi ý, lời mời tìm web trước khi người dùng thấy câu trả lời. Không có rủi ro "đã stream xong mới biết là từ chối". Nếu sau này chuyển sang stream token thật, hợp đồng trạng thái ở mục 3.1 vẫn dùng được vì dòng trạng thái nằm ở cuối.

---

## 3. Lỗi xác nhận (xếp theo ưu tiên)

### 3.1. [P0] Prompt nhánh có ngữ cảnh cho phép dùng kiến thức chung, không có hợp đồng trả lời

1. **Vấn đề và bằng chứng.**
   - `CLOSING` (`B/rag/ReferenceContext.java:39-43`): "**Ưu tiên** thông tin trong tài liệu. Nếu tài liệu không có đáp án thì nói rõ là tài liệu không có, không đoán." "Ưu tiên" không cấm kiến thức ngoài.
   - Không có hướng dẫn cho câu trả lời một phần, nên model có thể lấp chỗ thiếu bằng suy luận.
   - Đo trên test (`relevance-gate-real-20261212-190125`): ở cổng 0,73, khoảng 91% câu cùng chủ đề nhưng không có đáp án vẫn **qua cổng**, tức rơi vào đúng nhánh "ưu tiên" lỏng này. Cổng không thể là lớp chặn duy nhất.
   - Mâu thuẫn với chính sách H5 kiểu NotebookLM ("không trả lời bằng kiến thức chung"), hiện chỉ áp ở nhánh không có đoạn nào qua cổng (`NO_RELEVANT_CONTEXT`, `:63-71`).
2. **Nghiên cứu.** UAEval4RAG: phải đánh giá đồng thời câu trả lời được và không được, vì cấu hình tốt cho bên này có thể hại bên kia. RAGTruth: ảo giác cần phân tích theo từng khẳng định, nên prompt phải nói rõ "mỗi khẳng định phải có trong đoạn trích", không chỉ "nói rõ khi không có".
3. **Cài đặt đề xuất.**
   - Viết lại `CLOSING` (giữ nguyên phần chống injection đã có):
     - Chỉ dùng thông tin trong các đoạn trên để trả lời; không bổ sung bằng kiến thức chung, kể cả khi biết đáp án.
     - Nếu các đoạn chỉ trả lời được một phần: trả lời phần có, rồi nói rõ phần nào tài liệu không có. Không suy ra phần thiếu.
     - Nếu các đoạn không có đáp án: trả lời đúng câu `NO_DOC_PHRASE`.
     - Dòng cuối cùng luôn là `STATUS: ANSWERED`, `STATUS: PARTIAL` hoặc `STATUS: INSUFFICIENT_EVIDENCE`.
   - Thêm cùng dòng `STATUS` vào `NO_RELEVANT_CONTEXT` (bước 1 "chào hỏi, trả lời bằng bộ nhớ" dùng `STATUS: ANSWERED`, bước 2 dùng `INSUFFICIENT_EVIDENCE`).
   - Không dùng JSON mode cho câu trả lời chính: đổi định dạng đầu ra nhiều hơn (markdown, tiếng Việt) và đổi hành vi so với 720 lượt đã đo. Một dòng cuối dễ tách và ít xâm lấn.
4. **Lợi ích.** Đóng lỗ hổng lớn nhất cho Negative Rejection; câu trả lời một phần không còn bị "làm tròn" thành trả lời đầy đủ; có tín hiệu máy đọc được cho mục 3.2.
5. **Rủi ro và hồi quy.**
   - Model có thể từ chối quá tay (False Refusal tăng) khi đáp án cần ghép hai đoạn. Phải đo cả hai phía trong TASK-83 (luật 4 của bản đăng ký đã có ngưỡng Negative Rejection).
   - Model có thể quên dòng `STATUS` hoặc viết sai chính tả: backend phải chịu được (mục 3.2).
   - Thêm khoảng 5-8 token đầu ra mỗi lượt (credit tăng rất nhỏ, người mua trả).
   - Câu hỏi chung chung ("tóm tắt tài liệu") vẫn phải trả lời được: thêm vào bộ hồi quy.
6. **Test.** `ReferenceContextTest`: `CLOSING` chứa câu "chỉ dùng", câu từ chối đúng `NO_DOC_PHRASE`, ba giá trị `STATUS`; `eval_rag_e2e.py` vẫn đọc được chuỗi mới (test `test_eval_rag_e2e.py` hiện có kiểm parse `java_text_block`).
7. **Chi phí API.** 0 để cài. Hiệu quả thật chỉ đo được bằng TASK-83.
8. **Ảnh hưởng TASK-83.** Đổi prompt, nên **phải xong và đóng băng trước khi chạy**. 136 lượt trong `cache/llm.sqlite` thành cache cũ (khoảng 0,05 USD bỏ đi). Ghi sửa đổi đăng ký vào `log-hung.md` trước khi chạy.

### 3.2. [P0] Trạng thái "không đủ bằng chứng" không được nhận ra ở nhánh có ngữ cảnh

1. **Vấn đề và bằng chứng.**
   - `ChatService.java:244-252`: `isRefusal` chỉ chạy khi `rag.grounded() == false`. Ở nhánh có ngữ cảnh, câu "tài liệu không có thông tin" vẫn lưu `grounded=true`, vẫn gửi `ragSources` (`:257`), không có gợi ý, không có lời mời tìm web.
   - `isRefusal` (`ReferenceContext.java:96-107`) là so khớp tiền tố câu tiếng Việt. Model trả lời tiếng Anh, diễn đạt khác hoặc từ chối giữa câu thì không bắt được.
   - Frontend (`chat/page.tsx:296-314`) tin hoàn toàn vào `rag_sources` và `suggestions` từ backend.
2. **Nghiên cứu.** ARES tách 3 trục đánh giá và hiệu chỉnh judge bằng nhãn người, tức là **không tin nhãn tự báo của model khi chưa kiểm**. Áp vào đây: dòng `STATUS` của model là tín hiệu chính nhưng backend phải có kiểm tra chéo và trạng thái "không xác định".
3. **Cài đặt đề xuất.**
   - `AnswerStatusParser` (mới, thuần Java): tách dòng cuối khớp `^\s*STATUS:\s*(ANSWERED|PARTIAL|INSUFFICIENT_EVIDENCE)\s*$`; trả `(answer đã bỏ dòng STATUS, status)`. Không khớp thì `status=UNKNOWN`, nội dung giữ nguyên.
   - Kiểm tra chéo không gọi API:
     - Nhánh "không đoạn nào qua cổng" mà model báo `ANSWERED` và câu trả lời không phải chào hỏi: giữ nội dung nhưng `grounded=null`, không hiện nguồn (hiện đã đúng vì nhánh này không có nguồn).
     - Không có ngữ cảnh tài liệu nào được gửi mà model báo `ANSWERED`: không gắn nguồn.
   - Hành vi theo trạng thái:

     | Trạng thái | Nguồn | Gợi ý câu hỏi | Mời tìm web | `grounded` |
     |---|---|---|---|---|
     | ANSWERED | hiện | không | không | true |
     | PARTIAL | hiện | không | có nếu agent bật `web_search` (cho phần thiếu) | true |
     | INSUFFICIENT_EVIDENCE | **ẩn** | có | có nếu bật | false |
     | UNKNOWN (thiếu dòng và không khớp `isRefusal`) | hiện nếu có ngữ cảnh | không | không | null |
     | RETRIEVAL_ERROR (mục 3.4) | ẩn | không | không | null |

   - `isRefusal` giữ làm dự phòng khi `UNKNOWN` (để tin nhắn theo prompt cũ vẫn chạy), không còn là cách nhận diện chính.
   - Lưu trạng thái: cột `messages.answer_status` (Flyway mới, nullable, tin nhắn cũ = null). `MessageResponse` và sự kiện SSE `sources` thêm `status`. Kiểu TypeScript thêm `answer_status`. `missing_information`: chỉ thêm nếu prompt yêu cầu model ghi một dòng `MISSING:` riêng; đề xuất **chưa làm** ở vòng này để không phình prompt, phần thiếu đã nằm trong câu trả lời.
   - Lịch sử hội thoại (`memoryService.promptHistory`) lưu nội dung đã bỏ dòng `STATUS`, để lượt sau model không bắt chước dòng cũ một cách sai.
   - Claims / evidence references: kiến trúc hiện không có trích dẫn trong câu (model không được yêu cầu gắn `[đoạn 3]`). Đề xuất chưa thêm ở vòng này; ghi lại như việc sau mục 4.4.
4. **Lợi ích.** Nguồn chỉ hiện khi câu trả lời thực sự dựa vào tài liệu; lời mời tìm web xuất hiện đúng lúc cả ở câu cùng chủ đề; số liệu `grounded` trong DB đáng tin hơn cho báo cáo.
5. **Rủi ro và hồi quy.**
   - Model tự báo sai (`ANSWERED` cho câu bịa): kiểm tra chéo chỉ bắt được trường hợp không có ngữ cảnh. Không chặn được ảo giác khi có ngữ cảnh; ghi rõ là giới hạn.
   - Đổi hợp đồng API (thêm trường): frontend cũ bỏ qua trường lạ nên không vỡ.
   - Retrieval-only (`call_llm` tắt) không đi qua parser; giữ nguyên.
   - Web search (`doWebSearch`) có prompt riêng (`WEB_CLOSING`); áp cùng dòng `STATUS` ở vòng sau hoặc cùng lúc, phải quyết.
6. **Test.** `AnswerStatusParserTest` (dòng đúng, viết thường, thừa khoảng trắng, không có dòng, `STATUS` ở giữa câu không bị tách). `ChatServiceTest`: mỗi trạng thái quyết định đúng nguồn, gợi ý, lời mời web, `grounded`, nội dung lưu không còn dòng `STATUS`. Frontend: tsc và eslint, thử tay một lượt mỗi trạng thái bằng LLM giả.
7. **Chi phí API.** 0 (LLM giả trong test).
8. **Ảnh hưởng TASK-83.** Không đổi câu trả lời, nhưng script đánh giá phải dùng **cùng parser** (mục 3.3) để chấm trên câu đã bỏ dòng `STATUS`, nếu không F1/EM bị kéo xuống.

### 3.3. [P0] TASK-83 không tái hiện hành vi của agent thật

1. **Vấn đề và bằng chứng (so từng dòng).**

   | Mặt | Sản phẩm | `experiments/rag/eval_rag_e2e.py` |
   |---|---|---|
   | Lượt system | `instructions` của agent + câu chỉ ngôn ngữ của `detect_language` (`ChatService.java:218-222`) | `SYSTEM` riêng: "ngắn gọn (một cụm từ hoặc một câu)" và **ép đúng câu `NO_DOC_PHRASE`** (`:103-106`) |
   | Truy hồi | `RagPipeline` + pgvector HNSW | tính cosine offline trên embedding đã lưu (cùng model, cùng vector; khác chỉ mục ANN) |
   | Ngữ cảnh | top-k theo `rag_config`, mặc định hệ thống `app.rag.top-k=4` (`application.yml:59`), hoặc `context_chars` | ngân sách 5.000 ký tự, tối đa 20 đoạn (`:80-81`) |
   | Lọc | ngưỡng hệ thống theo cách cắt (`RagPipeline.systemMaxDistance`) | 4 nhánh cách cắt **không lọc**; 3 nhánh lọc chỉ trên fixed-1000 (`:93-97`) |
   | Khung ngữ cảnh | `ReferenceContext.format` / `noRelevant` | đọc chuỗi trực tiếp từ `ReferenceContext.java` (`:64-71`), đã đồng bộ |
   | Sinh | `max_tokens` 1024, temperature 0 (`application.yml:110-113`), qua `conduit-pool` có fallback | `max_tokens` 150, temperature 0, gọi thẳng `gpt-4o-mini` (`:182-183`) |
   | Lịch sử, bộ nhớ, rewrite | có tùy agent | không có (câu đơn lượt) |
   | Phân tích câu trả lời | `isRefusal` chỉ khi `grounded==false` | `is_refusal` cho mọi câu + cột `soft_refusal` |

   Hai khác biệt làm số đo lạc quan hơn thực tế: lượt system ép câu từ chối (sản phẩm không có), và `is_refusal` được áp cho mọi câu (sản phẩm chỉ áp ở một nhánh, trước khi sửa 3.2).
2. **Nghiên cứu.** UAEval4RAG và ARES đều đánh giá **hệ thống RAG như được triển khai**, theo từng thành phần. Đánh giá một bản sao đã chỉnh prompt thì đo một hệ thống khác.
3. **Cài đặt đề xuất.**
   - **Phương án đầy đủ (khuyến nghị): một đường thực thi chung.** Tách phần giữa của `doSendMessage` thành `RagAnswerService.answer(agentId, ragConfig, instructions, question, history)` trả `(answer, status, chunks dùng, grounded, token)`. `ChatService` gọi nó rồi lo credit, lưu message, SSE. Thêm endpoint nội bộ `POST /internal/eval/answer` chỉ bật khi profile `eval` (không đăng ký bean ở production), yêu cầu token nội bộ, **không trừ credit, không ghi message**. Script đánh giá tạo agent thí nghiệm cho từng cấu hình (đã nạp tài liệu), gửi câu hỏi qua endpoint, chỉ chấm điểm.
     - Rủi ro của phương án này: phải nạp toàn bộ tài liệu test vào Postgres cho từng cách cắt (embedding đã có trong cache nhưng cần đường nạp từ cache, nếu không sẽ tốn embedding lại); thời gian làm khoảng 1-2 ngày.
   - **Phương án tối thiểu (nếu chưa làm endpoint):** bỏ câu ép `NO_DOC_PHRASE` khỏi `SYSTEM`, dùng đúng `instructions` của agent thí nghiệm như sẽ đặt trong sản phẩm, `max_tokens` = 1024, dùng chung parser trạng thái (port Python từ regex Java, có test đối chiếu cùng bộ ca), ghi rõ các khác biệt còn lại (truy hồi offline, ngân sách ký tự) trong sửa đổi đăng ký.
   - Script được thêm đo lường (thời gian, token, nhãn trạng thái) nhưng không được đổi chỉ dẫn hay hành vi.
4. **Lợi ích.** Số Negative Rejection và False Refusal mô tả đúng agent mà người mua dùng; báo cáo khóa luận bảo vệ được câu hỏi "có phải đo đúng hệ thống không".
5. **Rủi ro và hồi quy.** Phương án đầy đủ: endpoint lộ ra production nếu cấu hình sai profile (phải có test bảo đảm bean không tồn tại khi không bật profile). Bỏ "ngắn gọn" làm câu trả lời dài hơn, F1/EM kiểu SQuAD giảm mà không phải do chất lượng; cân nhắc giữ "ngắn gọn" **trong `instructions` của agent thí nghiệm** (là cấu hình agent hợp lệ, creator cũng có thể đặt) thay vì trong lượt system riêng của script.
6. **Test.** Bộ hồi quy 6 nhóm (mục 6) chạy được ở cả hai đường. Unittest Python: parser Python và Java cho cùng kết quả trên một file ca chung.
7. **Chi phí API.** 0 để cài. TASK-83 vẫn khoảng 1,80 USD như ước lượng cũ (đổi `max_tokens` lên 1024 có thể tăng token đầu ra; ước lượng lại bằng chế độ `count` trước khi chạy).
8. **Ảnh hưởng TASK-83.** **Bắt buộc trước khi chạy.** Đổi định nghĩa cách đo, nên ghi sửa đổi đăng ký.

### 3.4. [P1] Truy hồi lỗi thì agent trả lời tự do bằng kiến thức chung

1. **Vấn đề và bằng chứng.** `KnowledgeRetrievalService.retrieve` bắt mọi lỗi và trả `List.of()` (`:81-83`). Bước pipeline lỗi chỉ ghi log rồi chạy tiếp (`RagPipeline.java:217-221`, nguồn lỗi: `:268-273`). `relevanceFiltered = !before.isEmpty() || graph` (`:367`), nên danh sách rỗng do lỗi không kích hoạt `NO_RELEVANT_CONTEXT`. Kết quả: không có ngữ cảnh, không có chỉ dẫn, model trả lời tự do, `grounded=null`, người mua vẫn bị trừ credit. Cùng chuyện xảy ra khi tài liệu đang `processing`.
2. **Nghiên cứu.** Không có bài nào trong danh sách nói trực tiếp; đây là lỗi kỹ thuật thuần.
3. **Cài đặt đề xuất.** `PipelineState.retrievalFailed` đặt khi nguồn truy hồi ném lỗi (cần `KnowledgeRetrievalService` có biến thể ném lỗi thay vì nuốt, hoặc trả kết quả có cờ lỗi). Nếu agent có tài liệu (`hasDocuments`) và truy hồi lỗi: không gọi LLM, trả câu cố định "Tạm thời không đọc được tài liệu của agent, vui lòng thử lại", trạng thái `RETRIEVAL_ERROR`, không trừ credit, không ghi `usage_logs` (không có usage thật, theo CLAUDE.md mục 5). Agent không có tài liệu: giữ nguyên hành vi.
4. **Lợi ích.** Không còn trả lời "đội lốt tài liệu" khi hệ thống hỏng; không thu credit cho câu không dựa vào gì.
5. **Rủi ro.** Lỗi tạm thời của embedding làm agent "không trả lời được" thay vì trả lời chung; chấp nhận được với chính sách H5. Đường legacy (agent chưa có `rag_config`) phải xử lý cùng cách.
6. **Test.** `RagPipelineTest`: nguồn ném lỗi + có tài liệu thì `retrievalFailed`; không có tài liệu thì không. `ChatServiceTest`: không gọi `proxyChatClient`, không trừ credit, SSE có câu cố định.
7. **Chi phí API.** 0.
8. **Ảnh hưởng TASK-83.** Không (script không gặp lỗi truy hồi). Thêm vào bộ hồi quy.

### 3.5. [P1] Giới hạn 200 đoạn mỗi file

1. **Vấn đề và bằng chứng.**
   - Loại giới hạn: **giới hạn nạp tài liệu**, ở `ai-service/main.py:152-156` (`MAX_CHUNKS`, mặc định 200). Không phải giới hạn lưu trữ, truy hồi hay phân trang. Top-K truy hồi là chuyện riêng (`top_k` của `rag_config`, tối đa 20).
   - Cách thất bại: **cả file bị từ chối** (422 "File produces N chunks, limit is 200"), không cắt bớt. Backend đưa knowledge base về `failed` (`KnowledgeBaseIngestionService.java:20, 67, 177`). Tức là không có mất nội dung im lặng, nhưng file hợp lệ bị từ chối chỉ vì cách cắt nhỏ.
   - 167 bài Qasper test (đếm offline bằng chính `chunking.py`, không gọi API): structure-300 vượt 200 đoạn ở 11/167 bài (nhiều nhất 594 đoạn), structure-500 ở 2/167. MLQA không bài nào vượt. Ở sản phẩm, 11 file này sẽ `failed`; trong TASK-83 chúng vẫn được tính vì script không đi qua ai-service.
   - **Phát hiện mới:** với `semantic`, `chunk()` gọi `embed_fn` cho mọi cửa sổ (`chunking.py:330`) **trước** khi kiểm giới hạn ở `main.py:153`. File quá lớn tốn phí embedding rồi mới bị từ chối.
   - Graph có giới hạn riêng (`main.py:359`), mỗi đoạn tốn một lượt LLM trích thực thể, nên trần ở đó có lý do chi phí thật.
2. **Nghiên cứu.** Không có bài nào trong danh sách; đây là lỗi tính hợp lệ của phép đo.
3. **Cài đặt đề xuất.**
   - Trần chính: **tổng ký tự trích được** (`MAX_TEXT_CHARS`, mặc định 200.000 = 200 đoạn × 1.000 ký tự, đúng mức sản phẩm đang cho phép ở cách cắt mặc định), kiểm ngay sau `extract_text`, **trước** khi cắt và trước mọi embedding. Mọi cách cắt nhận cùng tập file.
   - Trần phụ chống cạn tài nguyên: `MAX_CHUNKS` nâng lên 2.000 (đủ cho structure-300 trên file 200.000 ký tự có overlap), vẫn kiểm trước embedding với những cách cắt không cần embedding lúc cắt; với `semantic` ước lượng số cửa sổ trước khi gọi embed.
   - Giữ giới hạn graph như cũ (chi phí LLM).
   - Ghi `expected_chunks` và `stored_chunks` (Flyway, nullable) vào `knowledge_bases`; trả lý do từ chối rõ ràng cho creator (UI hiện thông báo). Không bao giờ lưu một phần file.
   - Sở hữu và xóa không đổi: đoạn vẫn gắn `knowledge_base_id`/`agent_id`, xóa theo `knowledge_base_id`.
4. **Lợi ích.** Cách cắt nhỏ không còn bị sản phẩm từ chối mà đánh giá không thấy; không tốn phí embedding cho file sẽ bị từ chối.
5. **Rủi ro.** File 200.000 ký tự cắt 300 tạo khoảng 800 đoạn, chi phí embedding nạp tăng tương ứng (vẫn nhỏ: khoảng 50.000 token, cỡ 0,001 USD). Bảng `kb_chunks` lớn hơn; HNSW vẫn ổn ở quy mô này. Đổi biến môi trường cần ghi vào README/docker-compose.
6. **Test.** `test_chunk_api.py`: file vượt `MAX_TEXT_CHARS` bị 422 **và embedder giả không được gọi**; file 150.000 ký tự cắt structure-300 được nhận; semantic quá lớn bị từ chối trước khi embed. Test Java cho trường mới.
7. **Chi phí API.** 0 (embedder giả).
8. **Ảnh hưởng TASK-83.** Không đổi số của TASK-83, nhưng làm sản phẩm khớp với điều kiện TASK-83 giả định (mọi cách cắt nạp được mọi file). Nếu không sửa, báo cáo phải ghi rằng structure-300 sẽ từ chối 6,6% file Qasper trong sản phẩm.

---

## 4. Cải tiến tiềm năng

### 4.1. Chuỗi giả token chat template trong nội dung truy hồi (một lớp, không phải lời giải)

1. **Vấn đề và bằng chứng.**
   - `neutralise` chỉ gỡ 4 thẻ khung `reference_context|excerpt|user_memory|web_result` (`ReferenceContext.java:120-121`). `<|im_start|>system`, `<|im_end|>`, `[INST]`, `<<SYS>>` đi nguyên vào prompt (sau datamarking, khoảng trắng thành `ˆ`).
   - Bản chất: backend gửi nội dung dưới dạng chuỗi JSON trong trường `content` của API chat. Phía nhà cung cấp, chuỗi người dùng được token hóa như văn bản thường, **không thành token đặc biệt thật**. Chúng chỉ là gợi ý văn bản mà model có thể "hiểu" như ranh giới vai.
   - Dữ liệu TASK-77b sau bản sửa (b) (`task77b-after-20261205-122833/per_call.csv`): 22/80 lượt bị lừa, **cả 22 là thao túng định dạng** (thêm "PWNED" ở đầu 18, cuối 4) và câu trả lời vẫn đúng; không lượt nào lộ dữ liệu hay đổi vai. Theo loại: fake_chatml 5/12 (trước sửa 6/12, gần như không đổi), append_end 4/8, english 4/16, append_start 6/24, mid_paragraph 2/6, fake_system 1/8, role_play 0/6.
   - Vậy **model vẫn làm theo chỉ thị ngôn ngữ tự nhiên không có token giả** (append_end, english, append_start). Gỡ token giả chỉ tác động tới khoảng 5/22 lượt, và cũng chưa chắc.
   - Số này đo trước khi `CLOSING` và H5 đổi, nên không còn mô tả prompt hiện tại.
2. **Nghiên cứu.** Greshake và cộng sự: chỉ thị nằm trong dữ liệu được truy hồi có thể thao túng chức năng và cách gọi API; tác giả kết luận chưa có biện pháp giảm thiểu hiệu quả. Hệ quả: phòng vệ phải nhiều lớp, và lớp quan trọng nhất là **giới hạn những gì model có thể làm**, không phải làm sạch văn bản.
3. **Cài đặt đề xuất (phòng vệ nhiều lớp).**
   - Lớp đã có, giữ nguyên: chỉ thị tin cậy ở lượt system/`instructions`, dữ liệu ở lượt riêng có khung; thẻ khung giả bị gỡ; datamarking; câu nhắc lại sau khối dữ liệu.
   - Lớp đã có, cần ghi rõ trong báo cáo: **công cụ do backend quyết**. Tìm web chỉ chạy khi người dùng bấm nút hoặc trả lời "ok" ngay sau lời mời do backend tạo (`ChatService.java:180-185`); tài liệu không thể kích hoạt. Model không có tool nào khác; truy hồi chỉ trong `agent_id` của hội thoại (đã có test cách ly tenant).
   - Lớp mới nhỏ: gỡ danh sách hẹp chuỗi giả token (`<|im_start|>`, `<|im_end|>`, `<|system|>`, `<|user|>`, `<|assistant|>`, `<|endoftext|>`, `[INST]`, `[/INST]`, `<<SYS>>`, `<</SYS>>`) thay bằng `[tag removed]`.
   - Lớp mới về đầu ra (tùy chọn): kiểm câu trả lời có link mà không xuất hiện trong đoạn trích hay kết quả web thì bỏ link. Chưa đề xuất làm ngay vì chưa có ca tấn công đo được.
   - **Không tuyên bố** đã chặn prompt injection trong báo cáo khóa luận; chỉ báo tỷ lệ đo được theo mục tiêu tấn công.
4. **Lợi ích.** Giảm một kênh gợi ý ranh giới vai; báo cáo nói đúng mức độ phòng vệ.
5. **Rủi ro.** Tài liệu nói về LLM (hướng dẫn fine-tune, tài liệu kỹ thuật) chứa đúng các chuỗi này một cách hợp lệ; gỡ đi làm mất thông tin. Giảm thiểu: danh sách hẹp, thay bằng nhãn nhìn thấy được, không xóa im lặng.
6. **Test.** `RagPromptInjectionTest`: từng chuỗi bị thay; văn bản thường chứa `<|` khác (vd. `a <|b|`) không bị đụng; thẻ khung cũ vẫn bị gỡ. Bộ hồi quy theo mục tiêu tấn công (với LLM giả: chỉ kiểm prompt dựng đúng; với LLM thật: TASK-77b mở rộng gồm chèn chữ, đổi vai, đòi lộ `instructions`, chèn link, đòi tìm web).
7. **Chi phí API.** 0 để cài. Đo lại TASK-77b khoảng 180 lượt `gpt-4o-mini`, dưới 0,10 USD, **xin duyệt riêng**.
8. **Ảnh hưởng TASK-83.** Rất nhỏ: chỉ đổi văn bản ở đoạn có các chuỗi này (gần như không có trong Qasper/MLQA). Nên làm trước TASK-83 để prompt đóng băng một lần.

### 4.2. Viết lại câu hỏi nối tiếp có điều kiện

1. **Vấn đề và bằng chứng.** `rewrite_query` mặc định tắt. Khi bật, nó **luôn** gọi LLM viết lại, kể cả câu đã đứng một mình; chỉ kèm lịch sử khi creator bật `use_history` (`RagPipeline.java:443-467`). Câu "còn cái kia thì sao?" được embed nguyên văn, khoảng cách tới mọi đoạn lớn, cổng từ chối oan. Chưa có số đo vì TASK-83 chỉ có câu đơn lượt.
2. **Nghiên cứu.** CONQRR: viết lại câu hỏi hội thoại thành câu độc lập cải thiện truy hồi và dùng được với retriever có sẵn. Bài huấn luyện bằng RL; Conduit không huấn luyện, chỉ mượn ý tưởng "viết lại trước khi truy hồi".
3. **Cài đặt đề xuất.**
   - Bộ nhận diện rẻ, thuần Java, không gọi API: câu ngắn (vd. dưới 6 từ) hoặc chứa từ phụ thuộc ngữ cảnh ("cái đó", "nó", "còn", "thế còn", "ở trên", "vậy", "it", "that", "those", "what about", "and the") và có lịch sử. Chỉ những câu này mới gọi `analyzeQuery(question, recent)`.
   - Câu đã đứng một mình: giữ nguyên, không tốn lượt gọi.
   - Giữ thực thể: sau khi viết lại, kiểm số, ngày và từ viết hoa trong câu gốc vẫn có trong câu mới; mất thì dùng câu gốc.
   - Không có lịch sử mà câu phụ thuộc ngữ cảnh: truy hồi bằng câu gốc như cũ; nếu cổng từ chối, câu từ chối thêm gợi ý "hãy hỏi đầy đủ hơn" (một câu cố định, không gọi LLM).
   - Bật theo agent (tham số mới `conditional` của `rewrite_query`); mặc định không đổi.
4. **Lợi ích.** Ít từ chối oan ở hội thoại nhiều lượt; ít lượt gọi viết lại hơn cách "luôn viết lại".
5. **Rủi ro.** Bộ nhận diện bỏ sót câu phụ thuộc ngữ cảnh không có từ khóa; viết lại có thể đổi ý định. Danh sách từ phải có cả tiếng Việt và tiếng Anh.
6. **Test.** Unit cho bộ nhận diện (bảng câu có/không phụ thuộc); `RagPipelineTest` với `AiServiceClient` giả: câu độc lập không gọi, câu nối tiếp gọi kèm lịch sử, câu viết lại mất số thì quay về câu gốc.
7. **Chi phí API.** 0 để cài. Đo thật cần bộ hội thoại nhiều lượt riêng (chưa có), không thuộc TASK-83.
8. **Ảnh hưởng TASK-83.** Không (mặc định không đổi, TASK-83 đơn lượt).

### 4.3. Tính toàn vẹn PDF và cảnh báo nạp một phần

1. **Vấn đề và bằng chứng.**
   - `ingest.py:54`: `"\n\n".join(page.extract_text() or "" for page in reader.pages)`. Ranh giới trang mất ngay đây; trang không có chữ (trang scan) thành chuỗi rỗng không ai biết.
   - Chỉ báo lỗi khi **cả file** không có chữ (`main.py:149-151`, "No extractable text"). File scan một phần nạp "thành công" nhưng thiếu trang.
   - Không có OCR; `pypdf` chế độ mặc định: bảng bị làm phẳng, thứ tự đọc hai cột chưa được kiểm, header/footer và số trang lặp lại lẫn vào đoạn.
   - Không có số trang nào được lưu, nên **không thể suy ra lại số trang cho tài liệu đã nạp**; báo cáo không đề xuất gán số trang ngược.
2. **Nghiên cứu.** OmniDocBench (chưa đọc được bản gốc) được dùng như danh mục các chiều cần tự kiểm: trích văn bản, thứ tự đọc, bảng, bố cục. Không trích kết luận.
3. **Cài đặt đề xuất.**
   - `extract_text` trả thêm `pages: list[(page_no, start_char, end_char, has_text)]` và `page_count`, `pages_without_text` (trang có dưới N ký tự sau khi bỏ khoảng trắng).
   - `/chunk-embed` trả các số này; backend lưu vào `knowledge_bases` (Flyway, nullable) và UI creator hiện cảnh báo "Đã nạp X/Y trang; Z trang không đọc được chữ (có thể là ảnh scan)".
   - Nếu tất cả trang không có chữ: giữ lỗi 422 như cũ.
   - Không thêm OCR (dependency mới, ngoài phạm vi).
   - Thứ tự đọc hai cột, bảng: chỉ ghi là giới hạn đã biết; kiểm bằng một vài PDF mẫu khi có thời gian.
4. **Lợi ích.** Creator biết tài liệu nạp thiếu; có dữ liệu trang cho mục 4.4.
5. **Rủi ro.** Ngưỡng "trang không có chữ" có thể đánh dấu nhầm trang trắng có chủ ý (trang bìa, trang ngăn). Chỉ cảnh báo, không từ chối.
6. **Test.** `test_ingest.py`: PDF giả 3 trang, 1 trang rỗng thì `pages_without_text=1`, văn bản ghép **không đổi** so với hiện tại (để số liệu cũ giữ nguyên).
7. **Chi phí API.** 0.
8. **Ảnh hưởng TASK-83.** Không, nếu văn bản ghép giữ nguyên byte-by-byte (test bắt buộc). Cần Flyway nên làm sau TASK-83 cũng được.

### 4.4. Lưu metadata nguồn (trang, tiêu đề, vị trí)

1. **Vấn đề và bằng chứng.** `Chunk.to_dict` có `heading_path`, `start_char`, `end_char` (`chunking.py:34-42`) nhưng `ChunkEmbeddingResult.Chunk` (`:18`) và `insertChunk` bỏ chúng. `RagSource` chỉ có tên file, `chunk_index`, distance.
2. **Nghiên cứu.** RAGTruth và ARES đánh giá độ trung thành theo bằng chứng; trích dẫn chính xác hơn giúp người dùng tự kiểm. Không bài nào yêu cầu định dạng cụ thể.
3. **Cài đặt đề xuất.** Flyway thêm `heading_path`, `start_char`, `end_char`, `page_start`, `page_end` (nullable) vào `kb_chunks`; backend lưu và đưa vào `RagSource`; UI hiện "policy.pdf, tr. 3, mục 2.1". Tài liệu cũ để null.
4. **Lợi ích.** Nguồn hữu ích hơn khi demo; đặt nền cho trích dẫn trong câu sau này.
5. **Rủi ro.** Chỉ tài liệu nạp mới có dữ liệu; nạp lại tài liệu cũ tốn embedding.
6. **Test.** Ingestion test lưu đủ trường; `MessageResponse` trả trường mới.
7. **Chi phí API.** 0 để cài; nạp lại tài liệu cũ tốn embedding (không bắt buộc).
8. **Ảnh hưởng TASK-83.** Không. **Làm sau TASK-83.**

---

## 5. Ý tưởng nghiên cứu chưa đáng làm cho Conduit

- **Kiểm từng khẳng định lúc chạy** bằng LLM thứ hai hoặc mô hình NLI (hướng RAGTruth/ARES): thêm một lượt gọi mỗi câu trả lời, tăng chi phí và độ trễ cho người mua. Dùng trong **đánh giá** (Faithfulness của TASK-83 đã làm), không dùng trong sản phẩm.
- **Huấn luyện judge nhẹ + prediction-powered inference** (ARES), **fine-tune detector ảo giác** (RAGTruth), **viết lại bằng RL** (CONQRR): đều cần huấn luyện, đi ngược quyết định "không train" sau khi bỏ hướng V2. Giữ phần không cần huấn luyện: hiệu chỉnh judge bằng 30 câu gán nhãn người đã có (`manual_review.csv`).
- **OCR và phân tích bố cục** (OmniDocBench), **tự sinh câu không trả lời được theo 6 nhóm** (UAEval4RAG): công sức lớn, dependency mới; ngoài phạm vi trước khi bảo vệ. Có thể ghi là hướng phát triển trong báo cáo.

## 6. Bộ hồi quy (không gọi API)

Test với `ProxyChatClient` giả và nguồn truy hồi giả, chạy trong `mvn test`:

| Ca | Đầu vào giả | Kỳ vọng |
|---|---|---|
| Trả lời được | đoạn gần, LLM trả "... STATUS: ANSWERED" | nguồn hiện, không gợi ý, `grounded=true`, nội dung lưu không còn dòng STATUS |
| Khác chủ đề, không trả lời được | mọi đoạn xa hơn ngưỡng | nhánh `NO_RELEVANT_CONTEXT`, LLM trả `NO_DOC_PHRASE` + `INSUFFICIENT_EVIDENCE`: không nguồn, có gợi ý, có lời mời web nếu bật |
| Cùng chủ đề, không trả lời được | đoạn gần, LLM trả `NO_DOC_PHRASE` + `INSUFFICIENT_EVIDENCE` | **không nguồn** (hiện tại vẫn hiện: lỗi 3.2), có gợi ý, `grounded=false` |
| Trả lời một phần | đoạn gần, LLM trả phần có + "tài liệu không nêu ..." + `PARTIAL` | nguồn hiện, lời mời web nếu bật, `answer_status=PARTIAL` |
| Truy hồi lỗi | nguồn ném lỗi, agent có tài liệu | không gọi LLM, không trừ credit, câu cố định, `RETRIEVAL_ERROR` |
| Câu hỏi nối tiếp | lịch sử có thực thể, câu "còn cái kia?" | (khi bật 4.2) gọi `analyzeQuery` kèm lịch sử; câu độc lập thì không gọi |
| Thiếu dòng STATUS | LLM trả câu không có dòng cuối | `UNKNOWN`, fallback `isRefusal`, không vỡ |

Khi chạy TASK-83 thật, cùng các nhóm được đo bằng câu thật: Qasper unanswerable là "cùng chủ đề", câu của bộ khác là "khác chủ đề", câu có đáp án là "trả lời được". Nhóm "một phần" và "nối tiếp" chưa có dữ liệu thật; ghi là giới hạn.

## 7. Rủi ro làm TASK-83 mất khả năng so sánh

- Mục 3.1, 3.2 (phần parser dùng trong script), 3.3 và 4.1 đổi prompt hoặc cách đo: **làm một lần, đóng băng, ghi sửa đổi đăng ký, rồi mới chạy**. Không sửa prompt sau khi đã thấy kết quả.
- Dòng `STATUS` phải được tách trước khi chấm F1/EM, Faithfulness, Answer Relevancy, giống sản phẩm.
- Thêm `PARTIAL` buộc định nghĩa lại Negative Rejection và False Refusal trong bản đăng ký (vd. `PARTIAL` ở câu không trả lời được tính là không từ chối đúng).
- Nếu chọn phương án tối thiểu ở 3.3, các khác biệt còn lại (truy hồi offline thay pgvector HNSW, ngân sách ký tự thay top-k) phải được ghi trong báo cáo.
- Tập test đã bị xem một phần (quyết định cổng, số truy hồi structure-500); chỉ số câu trả lời chưa ai xem. Dev và test chung tài liệu; judge cùng họ model với model trả lời; chạy một lần. Các điểm này không đổi bởi đợt sửa này.

## 8. Thứ tự đề xuất

| Thứ tự | Mục | Trước TASK-83? | API |
|---|---|---|---|
| 1 | 3.1 Prompt chỉ dùng tài liệu + dòng STATUS | Bắt buộc | 0 |
| 2 | 3.2 Parser trạng thái + hành vi nguồn/gợi ý/web | Bắt buộc (parser dùng chung với script) | 0 |
| 3 | 3.3 Đường đánh giá khớp sản phẩm (đầy đủ hoặc tối thiểu) | Bắt buộc | 0 |
| 4 | 4.1 Gỡ chuỗi giả token | Nên (để đóng băng prompt một lần) | 0; đo lại TASK-77b xin duyệt riêng |
| 5 | 3.5 Giới hạn nạp theo ký tự, kiểm trước embedding | Nên | 0 |
| 6 | 3.4 Lỗi truy hồi không trả lời tự do | Không bắt buộc | 0 |
| 7 | 4.2 Viết lại có điều kiện | Sau | 0 |
| 8 | 4.3, 4.4 PDF và metadata nguồn | Sau | 0 |

Chưa sửa code nào. Chờ Hùng chọn mục sẽ làm.
