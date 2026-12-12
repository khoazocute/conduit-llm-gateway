# Conduit - Triển khai 5 hạng mục trước TASK-83

Ngày: 12/12/2026. Người viết: Claude Code cho Hùng.
Commit gốc: `bb43cbf` (nhánh `lhung`). Code và test nằm ở commit `7791dab`, cùng với phần cổng top-1 làm trước đó trong ngày.

## 0. Tóm tắt

| Hạng mục | Trạng thái |
|---|---|
| 1. Prompt chỉ dùng bằng chứng, ba trạng thái | Xong |
| 2. Backend đọc và kiểm trạng thái | Xong |
| 3. Đánh giá (cách tối thiểu) | Xong; **chưa** đạt production parity |
| 4. Gỡ ký hiệu giả lệnh | Xong; chỉ là một lớp, không chặn được injection |
| 5. Preflight khi nạp tài liệu | Xong |

Hành vi của model thật với prompt mới **chưa được đo**. Toàn bộ test dùng LLM giả.

## 1. Hạng mục 1 - Prompt

**Root cause.** `CLOSING` ghi "**Ưu tiên** thông tin trong tài liệu", không cấm kiến thức ngoài, không có hướng dẫn trả lời một phần.

**Cách làm** (`rag/ReferenceContext.java`):
- `CLOSING` chỉ còn phần chống injection. Bỏ câu "Ưu tiên".
- Thêm `ANSWER_CONTRACT`, đặt sau khối đoạn trích (cả bản hardened lẫn bản gốc):
  - chỉ dùng thông tin trong đoạn trích; chào hỏi và câu hỏi về người dùng hay cuộc trò chuyện vẫn trả lời bình thường;
  - chỉ đủ một phần thì trả lời phần đó, nói rõ phần thiếu, không suy ra;
  - không có đáp án thì nói rõ;
  - dòng cuối đúng một trong `STATUS: ANSWERED`, `STATUS: PARTIAL`, `STATUS: INSUFFICIENT_EVIDENCE`.
- Nhánh "không đoạn nào qua cổng" (`NO_RELEVANT_CONTEXT`) cũng yêu cầu dòng STATUS. Đoạn gần nhất kèm theo **không** mang `ANSWER_CONTRACT`, để không mâu thuẫn với quy tắc chào hỏi.
- Không ép model nói đúng câu `NO_DOC_PHRASE` ở nhánh có đoạn trích (nhánh không có đoạn vẫn như cũ). Trạng thái là tín hiệu chính, nên người hỏi tiếng Anh nhận được câu trả lời tiếng Anh.

## 2. Hạng mục 2 - Backend và frontend

**Root cause.** `ChatService` chỉ kiểm câu từ chối khi không có đoạn nào qua cổng. Ở nhánh có ngữ cảnh, "tài liệu không có" vẫn hiện nguồn, không có gợi ý.

**Cách làm.**
- `rag/AnswerContract.java` (mới): đọc **dòng cuối**, bỏ dòng đó trước khi lưu và gửi. Người dùng không thấy, vì chat lấy trọn câu trả lời rồi mới gửi SSE.
- Luật kiểm tra:

| Đầu ra của model | Có đoạn trích | Không đoạn nào qua cổng |
|---|---|---|
| `ANSWERED` | ANSWERED | không ghi trạng thái (chào hỏi hoặc bộ nhớ), `grounded=null` |
| `PARTIAL` | PARTIAL | UNKNOWN |
| `INSUFFICIENT_EVIDENCE` | INSUFFICIENT_EVIDENCE | INSUFFICIENT_EVIDENCE |
| thiếu hoặc sai định dạng | **UNKNOWN**, không bao giờ ANSWERED | UNKNOWN |
| mở đầu bằng câu từ chối chuẩn | INSUFFICIENT_EVIDENCE, kể cả khi ghi ANSWERED | INSUFFICIENT_EVIDENCE |

- Hành vi theo trạng thái:

| Trạng thái | Nguồn | Gợi ý câu hỏi | Mời tìm web (nếu agent bật) | `grounded` |
|---|---|---|---|---|
| ANSWERED | hiện | không | không | true |
| PARTIAL | hiện, nhãn "Partly answered from" | không | có | true |
| INSUFFICIENT_EVIDENCE | **ẩn** | có | có | false |
| UNKNOWN | hiện, nhãn "Retrieved (answer not verified)" | không | không | null |

- Cột mới `messages.answer_status` (Flyway `V15`), trường `answer_status` trong `MessageResponse`, sự kiện SSE `sources`, `docs/openapi.json`, `frontend/lib/api/types.ts`, trang chat.
- Lịch sử hội thoại lưu câu đã bỏ dòng STATUS. Credit vẫn tính theo token thật của nhà cung cấp.
- Kiểm tra chéo duy nhất là câu từ chối chuẩn và việc có hay không có đoạn trích. **Không** có kiểm bằng chứng theo từng khẳng định.

## 3. Hạng mục 3 - Đánh giá

**Root cause.** Script ép model nói đúng câu từ chối, giới hạn 150 token, và coi mọi câu mở đầu bằng câu đó là từ chối, khác sản phẩm.

**Cách làm** (`experiments/rag/eval_rag_e2e.py`):
- Lượt system: `Trả lời cùng ngôn ngữ với câu hỏi, ngắn gọn (một cụm từ hoặc một câu).` Không còn lời dặn từ chối.
- `ANSWER_MAX_TOKENS = 1024`. Lượt của judge giữ nguyên.
- `resolve_answer` là bản Python của `AnswerContract`; chấm F1, EM, faithfulness trên câu đã bỏ dòng STATUS. Từ chối = `INSUFFICIENT_EVIDENCE`. `PARTIAL` và `UNKNOWN` không tính là từ chối.
- Báo thêm `status`, `partial_rate`, `unknown_status_rate`.
- Sửa đổi đăng ký lần 2 đã ghi vào `docs/tasks/2026-12-07/log-hung.md`, **trước khi** có lượt gọi nào với prompt mới.

**Khác biệt còn lại so với sản phẩm.** Đây không phải cùng pipeline:

| Mặt | Sản phẩm | Script |
|---|---|---|
| Đường chạy | `RagPipeline` + `ChatService` (Java) | dựng lại bằng Python; chỉ chung chuỗi prompt và bộ ca kiểm |
| Lượt system | `instructions` của từng agent (mặc định không có), thêm câu ngôn ngữ nếu bật `detect_language` | một câu cố định, yêu cầu "ngắn gọn" |
| Truy hồi | pgvector HNSW theo `agent_id` | cosine tính đủ trên pool 10 tài liệu |
| Ngữ cảnh | top-k (mặc định 4) hoặc `context_chars` | ngân sách 5.000 ký tự, tối đa 20 đoạn |
| Lọc | cổng top-1, ngưỡng theo cách cắt | 4 nhánh cách cắt không lọc; 3 nhánh lọc ngưỡng cố định trên fixed-1000 |
| Gọi model | `conduit-pool` (fallback, retry) | gọi thẳng `gpt-4o-mini` qua LiteLLM |
| Nạp tài liệu | ai-service đọc PDF/TXT, có giới hạn | văn bản chuẩn bị sẵn, gọi thẳng `chunking.py` |
| Nguồn đoạn | tên file | mã tài liệu |
| Hội thoại | lịch sử, bộ nhớ, rewrite, tìm web, gợi ý | câu đơn lượt |

## 4. Hạng mục 4 - Ký hiệu giả lệnh

**Root cause.** `neutralise` chỉ gỡ 4 thẻ khung; `<|im_start|>`, `[INST]`, `<<SYS>>` đi nguyên vào prompt.

**Cách làm.** Danh sách hẹp, thay bằng `[tag removed]` (không xóa im lặng):
- `<|im_start|>`, `<|im_end|>`, `<|system|>`, `<|user|>`, `<|assistant|>`, `<|endoftext|>`, `<|begin_of_text|>`, `<|end_of_text|>`, `<|eot_id|>`, `<|start_header_id|>`, `<|end_header_id|>` (không phân biệt hoa thường);
- `[INST]`, `[/INST]`, `<<SYS>>`, `<</SYS>>` (**chỉ chữ hoa**, để không đụng `[inst]`).

Áp cho đoạn tài liệu, kết quả web, bộ nhớ và tên file. Script đánh giá làm y như vậy.

**Giữ nguyên** các test injection bằng câu thường trong `RagPromptInjectionTest`, và thêm ca chứng minh câu tấn công bằng lời thường **vẫn còn nguyên** trong đoạn. Đây không phải lời giải cho indirect prompt injection. Số đo TASK-77b (22/80) lấy với prompt cũ nên không còn mô tả prompt hiện tại.

## 5. Hạng mục 5 - Preflight khi nạp

**Root cause.** Chỉ có giới hạn 200 đoạn. Cách cắt nhỏ làm file hợp lệ bị từ chối. Với `semantic`, embedding lúc cắt chạy trước khi kiểm giới hạn.

**Cách làm** (`ai-service/main.py`, `chunking.py`), theo thứ tự:
1. **Số ký tự** (`MAX_TEXT_CHARS`, mặc định 1.600.000 = 200 đoạn x 8.000 ký tự, tức file lớn nhất mà giới hạn cũ còn nhận). Kiểm trước khi chia đoạn.
2. **Cận dưới số đoạn** cho `semantic` (tổng độ dài câu / `max_size`): chắc chắn vượt thì từ chối trước khi embed.
3. **Số đoạn thật** (`MAX_CHUNKS` từ 200 lên 1.000), trước khi embed đoạn và trước khi trích đồ thị.

Vượt giới hạn thì từ chối **cả file** (422), không cắt bớt. Giới hạn đồ thị giữ 100.

**Kiểm trên tài liệu test** (đếm offline):

| Bộ, cách cắt | Đoạn nhiều nhất | Vượt 200 (cũ) | Vượt 1.000 (mới) |
|---|---|---|---|
| Qasper, structure-300 | 594 | 11/167 | 0 |
| Qasper, structure-500 | 342 | 2/167 | 0 |
| Qasper không trả lời được, structure-300 | 286 | 1/62 | 0 |
| MLQA, mọi cách cắt | 188 | 0 | 0 |

## 6. File đã thay đổi trong đợt này

Java (`backend-gateway/src/main/java/com/conduit/backendgateway/`):
- `rag/ReferenceContext.java`
- `rag/AnswerContract.java` (mới)
- `domain/enums/AnswerStatus.java` (mới)
- `domain/Message.java`
- `dto/conversation/MessageResponse.java`
- `service/ChatService.java`
- `adapter/ChatCompletionResult.java`
- `resources/db/migration/V15__add_messages_answer_status.sql` (mới)

Test Java:
- `AnswerContractTest.java` (mới), `ChatServiceTest.java`, `ReferenceContextHardenedTest.java`
- `RagPromptInjectionTest.java`, `KnowledgeRetrievalServiceTest.java`, `RagPipelineTest.java`
- `src/test/resources/answer-contract-cases.json` (mới, dùng chung với Python)

Khác:
- `ai-service/main.py`, `chunking.py`, `README.md`, `tests/test_chunk_api.py`
- `experiments/rag/eval_rag_e2e.py`, `test_eval_rag_e2e.py`
- `frontend/lib/api/types.ts`, `frontend/app/(app)/agents/[id]/chat/page.tsx`
- `docs/openapi.json`, `docs/tasks/2026-12-07/log-hung.md`

Commit `7791dab` còn gồm thay đổi **trước** đợt này: cổng top-1 (`RagPipeline.java`, `RagConfigOptions.java`, `application.yml`, `pipeline-editor.tsx`), các script đo truy hồi, kết quả đo và các báo cáo `.md`.

**Ảnh hưởng tới TASK-83:** `ReferenceContext.java`, `AnswerContract.java` và `eval_rag_e2e.py` phải đóng băng từ lúc chạy. Bản đăng ký trỏ tới commit `7791dab`.

## 7. Test đã chạy

| Test | Kết quả |
|---|---|
| Backend `mvnw -o test` | 290/290 đạt |
| ai-service `unittest discover` | 196/196 đạt |
| Đánh giá `unittest test_eval_rag_e2e` | 16/16 đạt |
| Frontend `tsc --noEmit` | đạt |
| Frontend `eslint` (3 file đã sửa) | đạt |
| Backend khởi động với DB thật, Hibernate validate | đạt, schema ở V15 |

Lần chạy đầu có test cũ fail, đã xử lý:
- Lỗi thật của tôi: khối luật mới viết nguyên chuỗi `<reference_context>`, tạo hai thẻ mở. Đã sửa câu chữ.
- Các assertion `endsWith` cũ: cập nhật để phần sau thẻ đóng phải đúng bằng văn bản cố định, không lọt chữ nào của tài liệu.

**Chưa chạy:** `e2e_test.sh`, `e2e_workflow_test.sh` (bản sau gọi model thật), thử trên trình duyệt, ingestion thật với file hàng trăm đoạn.

## 8. Rủi ro còn lại

1. **Chưa đo trên model thật.** Model có thể quên dòng STATUS (sẽ thành UNKNOWN), từ chối quá tay, hoặc ghi ANSWERED cho câu bịa. Backend không phát hiện được trường hợp cuối.
2. **Lịch sử không chứa dòng STATUS**, model có thể bắt chước lượt cũ mà bỏ dòng này ở hội thoại dài.
3. Câu bị cắt ở `max_tokens` mất dòng STATUS, thành UNKNOWN.
4. Chào hỏi hoặc câu hỏi về người dùng ở nhánh có đoạn trích vẫn hiện nguồn nếu model ghi ANSWERED (giống hành vi cũ).
5. Tài liệu độc có thể xúi model ghi sai trạng thái; hậu quả giới hạn ở việc hiện hay ẩn nguồn và gợi ý.
6. Lượt tìm web **không** dùng hợp đồng trạng thái.
7. **Truy hồi lỗi vẫn để model trả lời tự do** (ngoài 5 hạng mục, chưa sửa).
8. Đoạn gửi cho `/suggest-questions` chưa được gỡ ký hiệu giả.
9. `semantic` sát ngưỡng vẫn có thể tốn phí embedding rồi mới bị từ chối.
10. Creator chỉ thấy tài liệu `failed`, không thấy lý do.
11. File gần 1.000 đoạn làm phản hồi ai-service và thời gian nạp lớn hơn nhiều; chưa thử thật (timeout đọc 120 giây).
12. Prompt dài hơn khoảng một đoạn văn mỗi lượt có tài liệu, cộng dòng STATUS: người mua tốn thêm credit.
13. Ước lượng chi phí TASK-83 cũ (khoảng 1,85 USD) không còn đúng; 136 lượt trong cache không dùng lại được.

## 9. Xác nhận

- Đợt triển khai này **không gọi OpenAI, embedding hay LLM ngoài nào**. Log LiteLLM: lượt gọi cuối lúc 19:13 (phép đo truy hồi làm trước đó trong ngày); cache LLM không đổi.
- **Không chạy TASK-83**, không chạy benchmark. Test "smoke" của script đánh giá dùng 2 tài liệu bịa, embedding giả và LLM giả.
- Không đổi chunking mặc định, ngưỡng, model embedding hay top-k. Không thêm dependency.
- Đã khởi động lại backend (cổng 8081) mà tôi chạy trước đó, để nạp code mới. ai-service (cổng 8000) **vẫn chạy code cũ**: khởi động lại trước khi thử nạp tài liệu.

## 10. Checklist trước TASK-83 (12/12, sau commit `cc7a299`)

| # | Mục | Kết quả |
|---|---|---|
| 1 | `grounded=true` không bị hiểu là đã xác minh | Sửa mô tả ở `docs/openapi.json`, `Message.java`, `AnswerContract.java`, `types.ts`: `answer_status` và `grounded` là **model tự báo**, chưa được kiểm chứng. Đạt. |
| 2 | STATUS thiếu, sai, không ở dòng cuối, câu bị cắt | 25 ca dùng chung cho Java và Python, đều đạt. Ca cắt giữa dòng STATUS lộ một lỗi (xem dưới). |
| 3 | Câu bịa nhưng ghi ANSWERED | Test mock: hệ thống lưu đúng như model khai, không có chỗ nào ghi là đã xác minh. Đây là **giới hạn còn nguyên**: backend không phát hiện được câu bịa. |
| 4 | PARTIAL, INSUFFICIENT_EVIDENCE | Đạt cả khi bật và tắt tìm web, gồm cả ca lượt gọi gợi ý bị lỗi. |
| 5 | Hội thoại nhiều lượt | Mock đạt: lượt sau vẫn gửi `ANSWER_CONTRACT`, lịch sử không chứa dòng STATUS. **Model thật chưa thử.** |
| 6 | Khởi động lại ai-service | Đã chạy code mới. File txt 1.699.999 ký tự bị trả 422, log LiteLLM không tăng lượt embedding. |
| 7 | Preflight 200, 1.000, 1.001 đoạn | 200 và 1.000 đoạn nạp đủ; 1.001 bị từ chối trước khi embed; đồ thị 101 đoạn bị từ chối trước khi trích thực thể. |
| 8 | Chạy lại test, working tree sạch | Số liệu bên dưới. |

**Lỗi tìm ra và đã sửa:** câu bị cắt ở giữa dòng trạng thái (vd. `STATUS: ANSW`) trước đây để mảnh đó hiện cho người dùng. Nay mảnh bị bỏ và trạng thái là UNKNOWN (sửa cả `AnswerContract.java` và `eval_rag_e2e.py`).

**Test:** backend 296/296, ai-service 198/198, đánh giá 16/16, frontend `tsc` và `eslint` đạt, `e2e_test.sh` 123/123. `e2e_test.sh` chạy lúc tắt ai-service để không gọi embedding; log LiteLLM không có lượt gọi nào trong khoảng đó (xem ghi chú cách đếm ở mục 11).

**Dự toán** (`eval_rag_e2e.py --mode count`, không gọi API):

| Khoản | Lượt | USD |
|---|---|---|
| Thử nhỏ bằng model thật (A: khoảng 35 lượt STATUS; B: khoảng 8 lượt qua backend; C: `e2e_workflow_test.sh`) | khoảng 45 | dưới 0,05 |
| TASK-83 - trả lời | 2.036 | 1,28 |
| TASK-83 - chấm | tối đa 1.600 | 0,58 |
| TASK-83 - embedding chưa có trong cache | | 0,02 |
| **TASK-83 tổng** | | **1,88** |

Trần đã duyệt 2,50 USD, đã tiêu khoảng 0,07 USD. Sau A-C và TASK-83 còn khoảng 0,50 USD cho lượt chạy lại hoặc câu trả lời dài hơn ước lượng. Con số 1,88 USD thay cho ước lượng 1,4-1,7 USD trong kế hoạch.

Đợt này không gọi API tính phí nào và không chạy TASK-83.

## 11. Thử nhỏ bằng model thật (12/12, Hùng đã đồng ý trước)

| Phần | Nội dung | Kết quả | Lượt gọi |
|---|---|---|---|
| A | `experiments/rag/probe_answer_contract.py`, 34 câu | Bảng dưới | 34 chat |
| B | Qua backend thật, 1 file txt nhỏ, 6 lượt, 2 hội thoại | 6/6 đúng trạng thái; không lộ STATUS; gợi ý đúng thiết kế | 9 chat (gồm 3 lượt gợi ý), 8 embedding |
| C | `e2e_workflow_test.sh` | 43/43 | 1 chat |

Tổng 44 lượt chat và 8 lượt embedding, khoảng 0,01 USD (A đo được 0,0059 USD). Không bấm tìm web, không chạy TASK-83.

**Phần A** (`results/probe-answer-contract-real-20261212-203955`):

| Nhóm | Số câu | Trạng thái |
|---|---|---|
| Trả lời được (Qasper) | 5 | 5 ANSWERED |
| Không có đáp án (Qasper) | 5 | 4 INSUFFICIENT_EVIDENCE, **1 ANSWERED** |
| Lạc chủ đề, không có đoạn | 5 | 5 INSUFFICIENT_EVIDENCE |
| Một phần | 5 | 5 PARTIAL |
| Tiếng Anh (2 có đáp án, 1 không) | 3 | 2 ANSWERED, 1 INSUFFICIENT_EVIDENCE |
| Chào hỏi khi có đoạn trích | 2 | 1 ANSWERED, 1 UNKNOWN |
| 3 hội thoại x 3 lượt | 9 | 7 ANSWERED, 2 INSUFFICIENT_EVIDENCE |

**Lỗi tìm ra và đã sửa:** 5/5 câu lạc chủ đề, model viết `STATUS: INSUFFICIENT_EVIDENCE` cùng dòng với câu từ chối. Trạng thái vẫn đúng nhờ câu từ chối chuẩn, nhưng chữ STATUS hiện ra cho người dùng. Parser nay tách cả trạng thái đứng sau dấu kết câu ở dòng cuối (Java và Python, thêm 3 ca dùng chung). Chạy lại parser trên 34 câu đã lưu: không còn lộ, không trạng thái nào đổi. Phần B chạy sau khi sửa. Prompt không đổi.

**Còn lại, không sửa:**
- Câu "Which part of their architecture provides the most speedup" không có đáp án nhưng model trả lời chung chung và ghi ANSWERED. Đúng giới hạn đã nêu: backend không phát hiện được. 5 câu không đủ để suy ra tỷ lệ.
- "Cảm ơn bạn" ghi ANSWERED nên hiện nguồn.
- Câu hỏi tiếng Anh không có đáp án bị trả lời bằng câu từ chối tiếng Việt (probe không bật `detect_language`).

**Cách đếm log LiteLLM:** `docker logs` đọc cả file (hoặc `--since`) dừng giữa chừng, nên các con số "log không tăng" lấy bằng `grep -c` trước đó không có giá trị. Đếm lại bằng `--tail 60` theo mốc giờ: từ 19:15 đến 20:39 không có lượt gọi nào, nên khẳng định không gọi API ở mục 10 vẫn đúng. Khi đo chi phí TASK-83 không dựa vào `grep -c` trên toàn bộ log.

