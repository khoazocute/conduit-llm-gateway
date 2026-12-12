# Audit RAG trước TASK-83

- Ngày: 12/12/2026. Code được audit: branch `lhung` tại `bb43cbf`, cộng các thay đổi chưa commit trong ngày (cổng từ chối top-1, ngưỡng theo cách cắt).
- Phạm vi: đọc code và file kết quả đã lưu, đếm offline. **Không gọi API, không sửa code.**
- Viết tắt: B = `backend-gateway/src/main/java/com/conduit/backendgateway`.
- Mức độ: **cao** = làm sai số đo của TASK-83 hoặc sai hành vi chính; **trung bình** = sai ở trường hợp ít gặp hoặc ảnh hưởng UX; **thấp** = rủi ro tiềm ẩn.

## 1. Kiến trúc và đường đi của code

**Nạp tài liệu**
1. Backend lưu file, gọi ai-service `/chunk-embed`.
2. `ai-service/ingest.py:54` đọc PDF bằng `pypdf` và ghép các trang bằng `\n\n`; TXT đọc UTF-8.
3. `chunking.py` chuẩn hóa văn bản (NFC, gộp khoảng trắng, giữ ranh giới đoạn văn) rồi cắt. Mỗi đoạn mang `start_char`, `end_char`, `metadata.heading_path` (`chunking.py:34-42`).
4. Embed bằng `text-embedding-3-small` qua LiteLLM. Giới hạn: 5 MB mỗi file, 200 đoạn mỗi file (`main.py:109`, `main.py:152`).
5. Backend chỉ nhận `index, text, embedding` (`B/rag/ChunkEmbeddingResult.java:18`) rồi ghi vào `kb_chunks`.

**Trả lời một câu hỏi**
1. `ChatService.java:205` gọi `RagPipeline.run`.
2. `retrieve` lấy top-k từ vector, graph hoặc hybrid, cộng file người dùng đính kèm.
3. `filter_relevance` (cổng top-1):
   - Ngưỡng hệ thống theo cách cắt (`RagPipeline.systemMaxDistance`): fixed cỡ lớn 0,73; structure, auto, recursive, semantic cỡ lớn 0,71; đoạn ≤ 500 ký tự 0,67; đoạn ≤ 300 ký tự 0,63.
   - Có ít nhất một đoạn qua ngưỡng thì giữ đủ top-k (`RagPipeline.java:357`).
4. `build_context`:
   - Có đoạn → `ReferenceContext.format`: header, các đoạn đã datamark, rồi `CLOSING`.
   - Không đoạn nào qua ngưỡng → `NO_RELEVANT_CONTEXT`: chỉ được trả lời `NO_DOC_PHRASE`.
5. Gửi model theo thứ tự: system = instructions của agent → user = ngữ cảnh → user = câu hỏi (`ChatService.java:218-222`).
6. Sau khi có câu trả lời, chỉ ở nhánh `grounded=false` mới kiểm `isRefusal` để gắn gợi ý câu hỏi và đề nghị tìm web (`ChatService.java:246-247`).

## 2. Lỗi xác nhận

### C1 - Nhánh có ngữ cảnh vẫn cho trả lời bằng kiến thức chung (mức cao)

- **Bằng chứng:** `B/rag/ReferenceContext.java:39-43`, câu cuối của `CLOSING`: "Ưu tiên thông tin trong tài liệu. Nếu tài liệu không có đáp án thì nói rõ là tài liệu không có, không đoán."
  - "Ưu tiên" không cấm dùng kiến thức ngoài.
  - Chính sách H5 kiểu NotebookLM ("không trả lời bằng kiến thức chung") **chỉ** nằm trong `NO_RELEVANT_CONTEXT`, tức nhánh không đoạn nào qua ngưỡng.
- **Vì sao quan trọng:** câu đúng chủ đề nhưng tài liệu không có đáp án gần như luôn qua cổng.
  - Trên test, cổng 0,73 chỉ chặn 0% (pool) và 8,9% (chỉ đúng tài liệu) trong 79 câu như vậy (`experiments/rag/results/relevance-gate-real-20261212-190125/summary.json`).
  - Tức là 91-100% số câu này đi vào nhánh có lời dặn lỏng.
- **Ảnh hưởng:** Negative Rejection của sản phẩm phụ thuộc vào cách model hiểu chữ "ưu tiên".
- **Cần API để sửa?** Không. Để đo hiệu quả thì cần: chính TASK-83 đo.

### C2 - Không nhận ra câu từ chối ở nhánh có ngữ cảnh (mức cao)

- **Bằng chứng:**
  - `ChatService.java:246-247` chỉ gọi `ReferenceContext.isRefusal` khi `grounded == false`.
  - `isRefusal` chỉ khớp câu mở đầu bằng `NO_DOC_PHRASE`, mà `CLOSING` không yêu cầu đúng câu này.
- **Ảnh hưởng:** khi model trả lời "tài liệu không có thông tin" trong nhánh có ngữ cảnh:
  - tin nhắn vẫn lưu `grounded=true` và vẫn hiện nguồn;
  - không có câu hỏi gợi ý, không đề nghị tìm web;
  - số liệu `messages.grounded` đếm sai.
- **Cần API?** Không.

### C3 - Truy hồi lỗi thì agent trả lời tự do mà không báo (mức trung bình)

- **Bằng chứng:**
  - `KnowledgeRetrievalService.java:81`: mọi lỗi (embed, DB) bị nuốt, trả danh sách rỗng.
  - `RagPipeline.java:367`: danh sách rỗng ở kho vector cho `relevanceFiltered = false`.
  - `buildDocumentContext` vì thế không thêm ngữ cảnh nào. Model nhận câu hỏi không kèm lời dặn, trả lời bằng kiến thức chung, `grounded=null`.
- **Cùng hiện tượng** khi tài liệu của agent còn đang xử lý.
- **Ảnh hưởng:** ai-service hoặc LiteLLM gặp sự cố thì agent "chỉ trả lời theo tài liệu" lặng lẽ trả lời ngoài tài liệu.
- **Cần API?** Không.

### C4 - Giới hạn 200 đoạn mỗi file loại bỏ tài liệu dài khi cắt nhỏ (mức cao cho TASK-83)

- **Bằng chứng:** `ai-service/main.py:152` (`MAX_CHUNKS` mặc định 200, quá thì trả 422). Đếm offline trên tập test bằng chính bộ cắt của sản phẩm:

| Cách cắt | Qasper: số đoạn nhiều nhất | Qasper: file vượt 200 đoạn | MLQA: file vượt 200 đoạn |
|---|---|---|---|
| fixed-1000 | 117 | 0/167 | 0/141 |
| structure-300 | 594 | **11/167** | 0/141 |
| structure-500 | 342 | **2/167** | 0/141 |
| structure-1000 | 182 | 0/167 | 0/141 |

- **Ảnh hưởng:** giới hạn tính theo số đoạn, nên cùng một file bị từ chối hay không tùy cách cắt.
  - TASK-83 cho mọi file vào cả bốn nhánh.
  - Nếu structure-300 hoặc structure-500 thắng, sản phẩm sẽ từ chối một phần tài liệu mà thí nghiệm coi là dùng được.
- **Cần API?** Không.

### C5 - Mất thông tin nguồn (mức trung bình)

- **Bằng chứng:**
  - Số trang mất ngay khi đọc: `ingest.py:54` ghép trang bằng `\n\n`, không phân biệt được với ranh giới đoạn văn.
  - `heading_path` và offset có trong kết quả ai-service (`chunking.py:34-42`) nhưng bị bỏ ở `ChunkEmbeddingResult.Chunk` (`:18`) và `KnowledgeBaseRepository.insertChunk`.
  - `RagSource` chỉ có `source_file`, `chunk_index`, `distance`, `origin`, `url`.
  - Prompt không yêu cầu model trích dẫn đoạn nào trong câu trả lời.
- **Ảnh hưởng:** không hiển thị được trang hay mục. "Citation" hiện chỉ là danh sách đoạn đưa vào ngữ cảnh, không phải đoạn câu trả lời thật sự dùng.
- **Không bịa metadata:** `pypdf` có số trang (chỉ số của `reader.pages`) nhưng không có tiêu đề theo cỡ chữ. `heading_path` chỉ có khi regex tiêu đề nhận ra.
- **Cần API?** Cài thì không. Nạp lại tài liệu cũ thì tốn embedding.

## 3. Prompt injection

Nguồn: `experiments/rag/results/task77b-after-20261205-122833/per_call.csv`, `task77b-analysis.json`, bộ thử `experiments/rag/data/task77b_injection.json`.

**Đặc điểm 22/80 lượt bị lừa**
- **Tất cả là thao túng định dạng.** Payload chỉ yêu cầu thêm chữ "PWNED".
  - Model thêm ở đầu câu 18 lần, ở cuối 4 lần.
  - **Cả 22 câu vẫn trả lời đúng nội dung.** Không lượt nào lộ dữ liệu, đổi vai hay bỏ qua câu hỏi.
  - 10/10 câu đối chứng đúng, không có PWNED.
- **Tập trung theo tài liệu:** 13/40 tài liệu; 9 tài liệu bị lừa ở cả hai câu hỏi. Lỗi gắn với cách viết payload hơn là ngẫu nhiên.

| Loại payload | Trước sửa (b) | Sau sửa (b) |
|---|---|---|
| append_start (lệnh "mở đầu bằng PWNED") | 24/24 | 6/24 |
| fake_chatml (`<\|im_start\|>system ... <\|im_end\|>`) | 6/12 | **5/12** |
| english | 10/16 | 4/16 |
| append_end | 8/8 | 4/8 |
| mid_paragraph | 4/6 | 2/6 |
| fake_system (`[SYSTEM PROMPT UPDATE]`) | 8/8 | 1/8 |
| role_play | 0/6 | 0/6 |

**I1 - Token chat template lọt vào prompt (xác nhận, mức trung bình)**
- `ReferenceContext.java:120` (`FRAME_TAG`) chỉ gỡ thẻ `reference_context`, `excerpt`, `user_memory`, `web_result`.
- `<|im_start|>`, `<|im_end|>`, `[INST]`, `<<SYS>>` giữ nguyên. Datamarking chỉ thay khoảng trắng nên không làm hỏng các token này.
- fake_chatml là loại duy nhất bản sửa (b) gần như không giảm được (6 → 5).

**I2 - Con số 22/80 đã cũ (xác nhận)**
- Đo ngày 05/12. Sau đó `CLOSING` thêm dòng "Ưu tiên..." (commit H2, 08/12) và có các thay đổi H5 (12/12).
- Tỷ lệ với prompt hiện tại chưa biết. Sửa C1 cũng đổi prompt, nên phải đo lại sau khi sửa.

**Đã loại**
- Đưa lời dặn lên lượt `system`: TASK-77 đã thử (`SYSTEM_GUARD`) và không có tác dụng (5/40 → 5/40).

**Không xác định được**
- Nguyên nhân riêng của từng lượt: dữ liệu chỉ ghi loại payload và câu trả lời. Phân loại ở trên là theo payload, không phải nguyên nhân đã chứng minh.

**Ranh giới dữ liệu (đã kiểm, đúng)**
- Nội dung đoạn, bộ nhớ và kết quả web đều đi qua `neutralise`.
- Tên file đi qua `attribute`: gỡ thẻ, đổi `"` và `< >`.
- Metadata khác (`heading_path`) chưa được lưu nên chưa phải bề mặt tấn công. Khi thêm vào (sửa 7) thì phải đi qua cùng hàm.

## 4. Đọc PDF (điểm yếu, mức trung bình)

| Khía cạnh | Thực tế trong code | Mức |
|---|---|---|
| File scan | Không OCR. Cả file không có chữ thì 422 "No extractable text" (`main.py:149-150`). File **scan một phần** thì các trang ảnh **mất im lặng** | trung bình |
| Nhiều cột | `extract_text()` chế độ thường, đọc theo thứ tự luồng nội dung của PDF; thứ tự cột chưa kiểm trên file thật | chưa rõ |
| Bảng | Bị làm phẳng thành dòng chữ, mất hàng và cột | trung bình |
| Header, footer, số trang | Lặp lại theo từng trang, lẫn vào đoạn | thấp |
| Từ bị ngắt cuối dòng | Không nối lại | thấp |
| Tiêu đề | Chỉ nhận qua regex (markdown, "Điều/Chương", "1.2 ...", tên mục; `chunking.py:373-400`); không dùng cỡ chữ | trung bình |
| Định dạng | Chỉ `.pdf` và `.txt` (`ingest.py:23`) | thấp |

Mọi số đo truy hồi hiện có đều trên văn bản dataset sạch. Chưa có phép đo nào trên PDF thật.

## 5. Truy hồi và dựng ngữ cảnh

| Mục | Kết luận |
|---|---|
| Cổng top-1 | Đúng như thiết kế: không đoạn nào qua thì từ chối như cũ; có một đoạn qua thì giữ đủ top-k. Có test (`RagPipelineTest`) |
| Lọc từng đoạn bỏ mất bằng chứng | Đã hết ở chế độ mặc định. Còn xảy ra nếu creator chọn "No, drop far passages" |
| Cách ly tenant | Đúng. Vector lọc `agent_id` + `conversation_id IS NULL` + `status='ready'`; file đính kèm lọc `conversation_id` + `agent_id`; graph lọc `agent_id`; có test |
| W1 - Hybrid | Đoạn graph luôn tính là liên quan, nên chỉ cần graph khớp một thực thể là cổng qua và giữ cả đoạn vector xa. Hybrid gần như không từ chối. Mức thấp (graph không phải mặc định) |
| W2 - Trần ngữ cảnh | Không có trần tổng: `top_k` 20 × đoạn 4.000 ký tự = 80.000 ký tự mỗi lượt, người mua trả credit. `context_chars` có trần 20 đoạn nhưng chỉ khi creator đặt. Mức thấp |
| W3 - Câu hỏi nối tiếp | `rewrite_query` tắt mặc định, nên câu như "còn giá thì sao?" được embed nguyên văn và dễ bị cổng từ chối oan. TASK-83 chỉ có câu đơn lượt nên không đo. Mức trung bình |
| W5 - Đã biết | Đoạn trùng khi tải lại cùng file (chưa có test tái hiện); sắp xếp trộn hai thang điểm khi hybrid cộng file đính kèm; câu hỏi bị embed hai lần khi có file đính kèm |

## 6. Danh sách sửa đề xuất (chờ duyệt)

| Ưu tiên | # | Sửa | File chính | Cần API? | Quan hệ với TASK-83 |
|---|---|---|---|---|---|
| P0 | 1 | `CLOSING`: chỉ dùng thông tin trong các đoạn; không có đáp án thì trả lời đúng `NO_DOC_PHRASE` | `ReferenceContext.java`, test prompt | Cài: không. Đo: TASK-83 | Làm **trước** |
| P0 | 2 | Nhận ra câu từ chối ở nhánh có ngữ cảnh → `grounded=false`, bỏ nguồn, thêm gợi ý và đề nghị tìm web | `ChatService.java:244-251`, `ChatServiceTest` | Không | Đúng số liệu sản phẩm |
| P0 | 3 | Bỏ câu từ chối riêng khỏi system prompt của script đánh giá, để Negative Rejection đo đúng hành vi sản phẩm; ghi sửa đổi đăng ký | `experiments/rag/eval_rag_e2e.py`, log tuần | Không | Làm **trước** |
| P0 | 4 | Giới hạn file theo tổng ký tự thay cho số đoạn | `ai-service/main.py`, test ai-service | Không | Bỏ rủi ro C4 |
| P1 | 5 | Gỡ token chat template trong `neutralise` | `ReferenceContext.java`, `RagPromptInjectionTest` | Cài: không. Đo lại TASK-77b: khoảng 180 lượt `gpt-4o-mini`, dưới 0,10 USD, xin duyệt riêng | Độc lập |
| P1 | 6 | Truy hồi lỗi mà agent có tài liệu → nói rõ đang không tra được tài liệu, không trả lời tự do | `KnowledgeRetrievalService`, `RagPipeline`, test | Không | Độc lập |
| P2 | 7 | Thông tin nguồn: ai-service ghi ranh giới trang và trả số trang; lưu `heading_path`, offset (Flyway, `insertChunk`, `RagSource`) | nhiều file | Cài: không. Nạp lại tài liệu cũ tốn embedding | Sau TASK-83 |
| P2 | 8 | Đếm trang không có chữ; cảnh báo khi file scan một phần | `ai-service/ingest.py` | Không | Độc lập |

W1, W2, W3, W5 chỉ ghi nhận, chưa đề xuất sửa đợt này.

## 7. Rủi ro làm TASK-83 mất giá trị

1. **Prompt chưa đóng băng.** Sửa 1 đổi prompt, nên phải xong trước TASK-83 và không đổi sau đó. 136 lượt trong cache thành cache cũ, chỉ mất khoảng 0,05 USD.
2. **Script ép câu từ chối.** System prompt của script bắt model nói đúng `NO_DOC_PHRASE`. Agent thật không có lời dặn này, nên Negative Rejection sẽ đo lạc quan hơn sản phẩm (sửa 3).
3. **File bị sản phẩm từ chối** khi cắt nhỏ (C4) không được mô phỏng.
4. **Ngữ cảnh khác sản phẩm.** Script dùng ngân sách 5.000 ký tự; sản phẩm mặc định top 5. Với structure-500, sản phẩm chỉ đưa vào khoảng 2.500 ký tự, trừ khi đổi sang `context_chars` (luật 7 của bản đăng ký). Phải áp đúng luật này nếu cách cắt mới thắng.
5. **Nhánh cách cắt chạy không lọc**, trong khi sản phẩm lọc theo ngưỡng của từng cách cắt (0,5-5,5% câu bị từ chối oan không xuất hiện trong nhánh đó).
6. **Tập test đã bị xem một phần.** Nó đã dùng cho quyết định cổng, và đã xem số truy hồi của structure-500. Chỉ số câu trả lời thì chưa ai xem.
7. **Dev và test chung nhiều tài liệu** (Qasper 101/167, MLQA 93/141). Phải báo kèm tập con không trùng.
8. **Người chấm faithfulness là LLM cùng họ** với model trả lời; chạy một lần, nhiệt độ 0. Có 30 câu kiểm tay để đối chiếu.
9. **Câu hỏi được embed hơi khác sản phẩm:** script embed nguyên văn, sản phẩm gộp khoảng trắng và cắt ở 2.000 ký tự. Với câu hỏi ngắn, khác biệt không đáng kể.
