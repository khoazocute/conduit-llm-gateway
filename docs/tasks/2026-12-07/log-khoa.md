# Nhật ký Khoa - tuần 07/12/2026

Theo `docs/tasks/2026-12-07/tasks.md`. Thứ tự: K4 trước (không phụ thuộc khung pipeline M1 của Hùng), sau đó K1-K3 và K5.

## 06/12 (tối): K4 - xóa tài liệu và cách cắt tự động

### Kết quả
- **Xóa tài liệu:** `DELETE /agents/{agentId}/knowledge-base/{kbId}` trả 204.
  - Thứ tự đúng hợp đồng: xóa `kb_chunks` → `graphDelete` (chỉ khi file nằm ở kho graph hoặc hybrid) → xóa object S3 → xóa dòng `knowledge_bases`.
  - Kiểm quyền:
    - Chỉ chủ agent được xóa, người khác nhận 403.
    - `kbId` không thuộc `agentId` trả 404. Không thể ghép `agentId` của mình với `kbId` của agent khác để xóa chéo.
  - File đang `processing` trả 409 (`file_processing`).
  - Neo4j hoặc S3 lỗi trả 502 (`file_delete_failed`). Dòng `knowledge_bases` vẫn còn nên creator bấm xóa lại được. Mọi bước đều idempotent.
  - Giao diện: khối Documents có nút Delete, kèm hộp xác nhận. Nút bị khóa khi file đang processing. Đã bỏ dòng cảnh báo "chưa hỗ trợ xóa".
- **Cắt tự động (`auto`):**
  - `chunking.detect_structure(text)` dùng lại bộ phát hiện tiêu đề của `chunk_structure` (`_sections`).
  - Luật: ít nhất 3 tiêu đề **và** các mục có tiêu đề (tính cả dòng tiêu đề) phủ trên 50% số ký tự thì chọn `structure`. Còn lại chọn mặc định `fixed`, giữ nguyên mặc định vì Hùng chưa đổi trước TASK-83.
  - `/chunk`, `/chunk-embed` và `/graph/ingest` đều nhận `method=auto` và trả thêm `method_used`. Lý do: kho hybrid gọi cả hai endpoint, cả hai phải ra cùng một cách cắt. Luật chạy tất định trên cùng văn bản nên kết quả trùng nhau, và nếu lệch thì backend ghi cảnh báo.
  - `auto` chỉ nhận `chunk_size` và `overlap`, là hai tham số mà cả `structure` lẫn `fixed` đều hiểu.
  - Form: thêm lựa chọn "auto (recommended)" làm mặc định cho cấu hình mới, kèm giải thích luật.
- **`chunking_used` (V9):** lưu `{kb_type, requested_method, method, params}`. Thêm `kb_type` là theo duyệt của Khoa (06/12).
  - Ghi lúc upload: `kb_type`, phương pháp trong `rag_config`, tham số.
  - Bổ sung `method` (chunker thật) khi nạp xong.
  - Lý do cần `kb_type`: creator có thể đổi kho sau khi upload. Nếu xóa theo cấu hình hiện tại thì sẽ bỏ sót phần đồ thị trong Neo4j.
  - File upload trước V9 (`chunking_used` = NULL): xóa theo `rag_config` hiện tại.
  - Danh sách tài liệu hiển thị dạng `vector · auto → structure`.
- **V9 làm đủ theo hợp đồng mục 2.1:**
  - `knowledge_bases.conversation_id`, `kb_chunks.conversation_id` (FK `conversations`, có index), `knowledge_bases.chunking_used`.
  - Entity `KnowledgeBase` đã có trường `conversationId`, chuẩn bị cho K3.
  - Danh sách tài liệu và API xóa của agent chỉ lấy `conversation_id IS NULL`. Như vậy creator không bao giờ thấy hay xóa được file buyer đính kèm (K3).
  - **Chưa làm trong K4:** `findNearestChunks` thêm `c.conversation_id IS NULL`. Việc này thuộc K3 và bắt buộc phải làm trước khi có file buyer đầu tiên.

### Kiểm tra
- ai-service: 167/167 unittest, trước đây là 153.
  - `detect_structure`: văn bản pháp luật có "Điều", Markdown, bài báo đánh số, văn bản trơn, văn bản rỗng.
  - Hai trường hợp biên: chỉ có 2 tiêu đề; 3 tiêu đề nhưng chỉ ở cuối văn bản.
  - Mục liệt kê "1. ..." không bị nhận là tiêu đề.
  - Endpoint `auto` cho cả `/chunk-embed` và `/graph/ingest`.
- Java: 203/203, chạy trên DB dev.
  - Xóa tài liệu: thứ tự 4 bước (InOrder), 403, 404 khi xóa chéo agent, 404 với file buyer, 409, 502 rồi xóa lại thành công.
  - Kho ghi lúc upload được ưu tiên hơn cấu hình hiện tại, theo cả hai chiều.
  - File trước V9 dùng cấu hình hiện tại.
  - Ingestion ghi đúng `method`.
  - Validate `auto`.
  - `S3ObjectStorage.keyOf` từ chối URL của bucket khác.
  - Test DB thật: JSONB `chunking_used` đọc ghi đúng; `deleteChunks` chỉ xóa đoạn của một file.
- Frontend: `tsc` và `eslint` sạch.
- **Thử thật qua API**, backend 8081 và ai-service 8010, với 2 tài khoản creator tạo riêng:
  - vector + auto:
    - file có 3 tiêu đề Markdown ra `structure`, file văn bản trơn ra `fixed`;
    - 403, 404 xóa chéo, 404 với id không tồn tại; sau ba lần thất bại, đoạn và dòng vẫn còn nguyên;
    - xóa thành công: `kb_chunks` = 0, dòng = 0, S3 HEAD trả 404, file còn lại không bị ảnh hưởng;
    - xóa lần 2 trả 404.
  - hybrid + auto:
    - xóa ngay khi vừa upload trả 409;
    - khi ready: `chunking_used` = `hybrid/auto/structure`, có 2 đoạn ở pgvector và 2 Chunk ở Neo4j;
    - xóa xong: pgvector 0, Neo4j 0, S3 404, dòng 0.
  - Chi phí: 3 lượt embedding và 2 lượt gpt-4o-mini (trích quan hệ). Đã xóa 2 agent và 2 user test khỏi DB dev.
- Chưa thử bấm tay trên trình duyệt. Trang edit vẫn biên dịch được (200).

### Bất thường: lỗi có sẵn trong `chunk_structure` (TASK-75, 29/11), đã sửa theo duyệt của Khoa
- **Phát hiện:** khi viết test `auto` cho `/graph/ingest`, ai-service trả 500 IndexError.
- **Nguyên nhân:** dòng gộp nhóm cuối quá ngắn `groups[-2][1] = groups.pop()[1]`. Python tính vế phải (`pop`) trước, nên `groups[-2]` trỏ lùi thêm một nhóm.
  - Từ 3 nhóm trở lên: nhóm áp chót bị lặp, nằm trong 2 đoạn.
  - Đúng 2 nhóm: IndexError, ai-service trả 500 và file upload bị failed.
- **Sửa:** `last = groups.pop(); groups[-1][1] = last[1]`. Có test hồi quy cho cả hai trường hợp.
- **Ảnh hưởng tới TASK-76b:** so cách cắt cũ và mới trên đúng dữ liệu `prepared-76b`, chỉ chạy cục bộ, không gọi API.

  | Bộ | structure-300 | structure-500 | structure-1000 |
  |---|---|---|---|
  | Qasper (266 tài liệu) | 1 tài liệu khác, 0,00% ký tự lặp | 3; 0,01% | 21; 0,20% |
  | ConditionalQA (59) | 1; 0,05% | 12; 0,84% | 19; 1,68% |
  | MLQA (210) | 0 | 0 | 0 |

  - Không tài liệu nào rơi vào trường hợp IndexError, vì nếu có thì lần chạy 76b đã dừng.
  - Phần lặp nhỏ (tối đa 1,68% ký tự, ở ConditionalQA structure-1000) nên khó đổi kết luận 76b. Tuy vậy chưa chứng minh, vì chưa chạy lại.
  - **Không chạy lại 76b**, vì cần Hùng duyệt chi phí. TASK-83 (H4) sẽ chạy trên code đã sửa.

### Lưu ý cho Hùng
- **Flyway:** V9 đã áp vào DB dev của Khoa trước V8. Khi V8 (`messages.grounded`) về, DB dev nào đã có V9 phải khởi động backend **một lần** với `SPRING_FLYWAY_OUT_OF_ORDER=true` để Flyway áp V8 chen vào.
  - Áp lệch thứ tự an toàn vì V8 chỉ thêm một cột vào `messages`, độc lập với V9.
  - DB nào áp V8 trước V9 thì không cần làm gì.
- **Hợp đồng thêm:**
  - response của `/chunk`, `/chunk-embed`, `/graph/ingest` có thêm `method_used`;
  - `KnowledgeBaseResponse` có thêm `chunking_used`;
  - `RagConfigOptions.CHUNKING_METHODS` có thêm `auto`.
- **Chưa làm:** "file của buyer luôn dùng auto" thuộc luồng upload của K3, sẽ làm khi tới K3.
