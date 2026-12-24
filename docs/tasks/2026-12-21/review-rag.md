# Review RAG ngày 24/12/2026

Đề xuất cho [kế hoạch tuần](tasks.md) và [yêu cầu của thầy](../../meetings/2026-12-19.md). Ưu tiên ba bộ riêng, kho cố định, case study và demo pipeline. Đề xuất thu gọn phần so cấu hình để giữ ngân sách. Chưa thay đổi kế hoạch gốc.

## Cách đọc kết quả

- Đây là phân tích thăm dò trên dev cũ. Không dùng làm bảng test cuối hay xem là đăng ký trước. Chi phí API thực tế là 0 USD.
- Dùng toàn bộ tài liệu đã chuẩn bị **trong mỗi bộ TASK-76b**. Quét cosine chính xác trên vector có sẵn. Chưa chạy pgvector, API sản phẩm, gate, sinh câu trả lời mới hoặc contextual embeddings.
- Dùng `structure-500`, overlap 0, min_size 200. Lấy tối đa 20 đoạn, dừng trước đoạn làm vượt 5.000 ký tự gốc. Evidence Recall tính theo [budget_recall](../../../experiments/rag/eval_chunking_size.py#L91). Mỗi bằng chứng được tính khi các đoạn trong đúng tài liệu phủ ít nhất 50% ký tự của nó. Chỉ các câu có bằng chứng tham gia.
- BM25 Okapi dùng k1 = 1,2 và b = 0,75 trên từng kho, bỏ đoạn điểm 0. RRF dùng k = 60, sâu 50 mỗi nhánh. Bản có tiêu đề chỉ thêm `heading_path` vào BM25, riêng MLQA dùng tên bài Wikipedia từ doc_id vì không có heading. Giữ nguyên vector, câu hỏi và nội dung trả về. KTC 95% mô tả bằng bootstrap ghép cặp theo câu, chưa hiệu chỉnh Holm.
- Bảng dưới dùng câu hỏi cũ. Hai biến thể thêm tên bài Qasper và tình huống ConditionalQA được báo riêng để tách ảnh hưởng của việc sửa đầu vào.

## Qasper - 400 câu, 266 bài, 19.464 đoạn

| Truy hồi | Recall@5000c |
|---|---:|
| Vector | 17,01% |
| BM25 | 14,67% |
| BM25 có tiêu đề | 14,61% |
| RRF | 17,90% |
| RRF có tiêu đề | 18,86% |

- Khi giới hạn vector vào đúng bài bằng mã chuẩn, recall lên 68,45%. Đây là chẩn đoán có thông tin đặc quyền. Trong kho nhiều bài, câu hỏi như “What domain is their test set?” thiếu đối tượng.
- Khi ghép tên bài chuẩn vào câu hỏi, BM25 thuần đạt 21,04%, BM25 có tiêu đề đạt 29,02%. Hai nhánh đều biết tên bài. Trong demo, cho người dùng chọn tài liệu. Trong báo cáo, ghi rõ tên bài có sẵn khi hỏi hay do benchmark bổ sung. Giữ cùng đầu vào giữa các cấu hình. Không lọc bằng mã bài chuẩn ở bài toán tìm toàn kho.

## ConditionalQA - 271 câu, 59 tài liệu, 1.344 đoạn

| Truy hồi | Recall@5000c |
|---|---:|
| Vector | 78,19% |
| BM25 | 62,37% |
| BM25 có tiêu đề | 69,16% |
| RRF | 73,20% |
| RRF có tiêu đề | 76,21% |

- [prepare_data.py](../../../experiments/rag/prepare_data.py#L115) bỏ trường `scenario`. Khi dùng `scenario + question`, BM25 đạt 72,08%, BM25 có tiêu đề đạt 79,14%. Riêng hiệu ứng bổ sung tình huống ở nhánh có tiêu đề là +9,98 điểm phần trăm, KTC từ +5,42 đến +14,65. Chưa đo vector với câu mới. Phải chạy lại các đối chứng cùng đầu vào.
- Có 7 câu ghép vượt 500 ký tự, dài nhất 697. [RetrievalTestRequest](../../../backend-gateway/src/main/java/com/conduit/backendgateway/dto/agent/RetrievalTestRequest.java) giới hạn 500. Điều chỉnh và kiểm thử giới hạn trước khi đo qua API. Ghi nhận lỗi, tránh cắt tình huống hoặc loại câu ngầm. Giữ điều kiện đi kèm đáp án khi chấm đúng ý.

## MLQA tiếng Việt - 400 câu, 210 bài, 4.955 đoạn

| Truy hồi | Recall@5000c |
|---|---:|
| Vector | 69,50% |
| BM25 | 78,00% |
| BM25 có tiêu đề | 78,00% |
| RRF | 80,50% |
| RRF có tiêu đề | 81,00% |

- RRF tăng 11,00 điểm phần trăm so với vector, KTC từ +7,25 đến +15,00. Thêm tiêu đề vào RRF tăng 0,50 điểm, KTC từ -0,75 đến +1,75. Ưu tiên kiểm tra hybrid trước.
- Trên [kết quả TASK-83](../../../experiments/rag/results/rag-e2e-real-task83-20261212-230651/summary.csv), nhánh structure-500 dùng pool cũ, chưa bật gate. Dựng lại 200 ngữ cảnh từ cache, khớp số đoạn, tổng ký tự và recall từng câu. Trong 58 lần từ chối, 39 lần recall bằng 1. Cả 39 có đoạn đúng tài liệu chứa trọn bằng chứng và nguyên đáp án, 29 nằm trong top 3. Chưa đủ để kết luận nguyên nhân là datamarking. Kiểm tra cả các câu đúng và câu không trả lời được trước khi nới hợp đồng.
- H2 nên bắt đầu với cùng một prompt trên hai ngữ cảnh cho cùng câu hỏi, gồm đoạn gốc bao quanh đáp án và các đoạn đã truy hồi. Giữ đủ câu thay vì chỉ đưa chuỗi đáp án. Nếu chỉ sai khi có nhiều đoạn, thử giảm nhiễu hoặc đổi thứ tự. Nếu vẫn sai với đoạn chuẩn, mới thử thay từng yếu tố prompt và chạy bộ chống injection. Không chọn prompt dựa trên 39 câu lỗi rồi báo kết quả trên chính nhóm đó.

## Chấm lại một nhánh TASK-83 để chẩn đoán H1

- Chỉ tính `structure-500`. Answer Recall lấy tối đa qua đáp án theo số token trùng có đếm lặp. Gold-in-answer yêu cầu khớp dãy token liên tục sau chuẩn hóa của repo. Chỉ số này vẫn có thể trúng trong lời từ chối. Cần kiểm tay theo H1 trước khi công bố.
- Qasper, 200 câu có đáp án - Answer Recall 45,04%, Gold-in-answer 21,00%, F1 20,46%.
- MLQA, 200 câu có đáp án - Answer Recall 61,86%, Gold-in-answer 53,50%, F1 22,59%. Nếu chỉ xét 142 câu không mang trạng thái từ chối, Gold-in-answer là 105/142 = 73,94%. Cần ghi mẫu số khi dẫn con số gần 75%.

## Sửa gì trước khi chạy sản phẩm

- K1 và K3 - Chốt danh sách tài liệu, mã tài liệu và cách chia dev/test. Mỗi lần so chunking cần dựng chỉ mục riêng cùng danh sách hoặc nạp lại từ đầu, vì [đổi cấu hình](../../../frontend/components/rag-config-form.tsx#L150) không lập lại chỉ mục tài liệu cũ. Chọn cấu hình bằng dev rồi khóa trước test. Tách câu không trả lời được và kiểm tra đáp án có trong tài liệu khác của kho hay không.
- H3 - [Form thử truy hồi](../../../frontend/components/rag-config-form.tsx#L486) gửi `top_k`, khiến [RagPipeline](../../../backend-gateway/src/main/java/com/conduit/backendgateway/service/RagPipeline.java#L215) bỏ `context_chars`. Khi đo 5.000 ký tự, cấu hình rõ trên agent, bỏ trường top_k khỏi request thử. Tắt rewrite, memory và filter khi đo truy hồi thuần. Tắt cả web_search khi tắt filter theo luật cấu hình. Lưu danh sách đoạn trước khi sinh vì [ChatService](../../../backend-gateway/src/main/java/com/conduit/backendgateway/service/ChatService.java#L256) bỏ nguồn khi từ chối và có thể gọi thêm LLM tạo gợi ý dù đã tắt tìm web.
- K2 - `tsvector` và GIN hỗ trợ tìm toàn văn. [PostgreSQL](https://www.postgresql.org/docs/current/textsearch-controls.html#TEXTSEARCH-RANKING) dùng các hàm xếp hạng riêng. Nếu dùng ts_rank hoặc ts_rank_cd, đặt tên vector + FTS và đánh giá đúng triển khai đó. Muốn tái hiện BM25 cần tính tf, df, độ dài và độ dài trung bình trên kho cùng phạm vi. Giữ bộ lọc agent_id, conversation_id IS NULL, trạng thái ready như [nhánh vector](../../../backend-gateway/src/main/java/com/conduit/backendgateway/repository/KnowledgeBaseRepository.java#L79). Kiểm thử tệp trùng tên và cách ly hội thoại.
- Điểm RRF và khoảng cách cosine khác thang đo. Với đoạn chỉ có ở nhánh từ khóa, tránh dùng [distance đã quy đổi từ RRF](../../../backend-gateway/src/main/java/com/conduit/backendgateway/rag/RrfFusion.java) để so với 0,67. Lưu riêng cosine và đo lại gate trên câu có và không có đáp án. Đồng nhất độ sâu từng nhánh giữa offline và sản phẩm.
- H4 - [Pipeline](../../../backend-gateway/src/main/java/com/conduit/backendgateway/service/RagPipeline.java#L262) đang cắt tối đa 20 đoạn khi dùng ngân sách và gọi withinBudget trước bước rerank. Cần tách lấy ứng viên, xếp lại, chọn đoạn theo ngân sách. Bean riêng chưa đủ vì [backend](../../../backend-gateway/src/main/java/com/conduit/backendgateway/service/AgentRagConfigService.java#L154) và [editor](../../../frontend/components/pipeline-editor.tsx#L7) có danh sách bước cố định. Hoãn khi chưa chứng minh bằng chứng có ở top 30 và mất sau khi chọn ngữ cảnh.

## Áp dụng ý tưởng Contextual Retrieval

[Anthropic](https://www.anthropic.com/research/contextual-retrieval) sinh mô tả riêng cho từng đoạn từ toàn văn rồi thêm vào cả đầu vào embedding và BM25. Mức giảm lỗi 49% và 67% khi có thêm reranking là mức giảm tương đối của 1 - Recall@20 trong thí nghiệm của họ. Không dùng các số đó làm mục tiêu Recall@5000c.

- Thử trước trên Luật Đất đai với tên văn bản, chương, điều và tên điều từ [heading_path](../../../ai-service/chunking.py#L531). Kiểm tra thủ công đoạn giáp ranh vì chunker chọn mục chiếm nhiều ký tự nhất. Nếu thiếu tiêu đề đáng tin cậy, dùng đoạn gốc.
- Tách `index_text = prefix + newline + text` và `text` gốc. [main.py](../../../ai-service/main.py#L514) đang embed c.text. [ChunkEmbeddingResult](../../../backend-gateway/src/main/java/com/conduit/backendgateway/rag/ChunkEmbeddingResult.java) hiện chỉ giữ index, text, embedding. Lưu prefix riêng để tạo chỉ mục từ khóa và giữ offset gốc để chấm. Dùng văn bản nguồn cho trích dẫn. Thay prefix cần tạo lại vector nếu đổi đầu vào embedding.
- Chạy đối chứng cùng cấu hình hybrid với ba biến thể gồm không prefix, prefix cho BM25, prefix cho cả hai. So riêng câu hỏi theo số điều, diễn đạt lại, ngoại lệ và câu thiếu căn cứ. Ghi rõ đây là ngữ cảnh từ metadata. Chỉ cân nhắc sinh ngữ cảnh bằng LLM nếu còn lỗi thiếu chủ thể mà metadata chưa xử lý được.

## Dự toán và chạy lại

- Trên dữ liệu dev cũ, nếu gửi toàn văn + đoạn + 50 token hướng dẫn, giả định 100 token đầu ra mỗi đoạn, 25.763 lần sinh, không cache, [gpt-4o-mini](https://developers.openai.com/api/docs/models/gpt-4o-mini) có chi phí mô phỏng khoảng 21,23 USD. Ba phần lần lượt khoảng 17,42 USD, 0,52 USD và 3,29 USD. Đây là kịch bản tham khảo, chưa tính overhead và retry.
- Lập lại toàn bộ vector đoạn với prefix metadata khoảng 2.621.467 token, tương đương 0,0524 USD theo [text-embedding-3-small](https://developers.openai.com/api/docs/models/text-embedding-3-small). Chưa tính câu hỏi, sinh, chấm hay kho mới. Script dưới chỉ đếm, không tạo các vector đó.
- Với 6 USD, đề xuất giới hạn đợt đầu ở 1 USD sau khi đếm đúng kho mới và được Hùng xác nhận theo D1. Chạy thử 5 câu dev mỗi bộ qua backend, đo mọi lượt kể cả gợi ý và retry. Dùng số thực để quyết định cỡ bảng B. Dành phần còn lại cho đánh giá cuối, case study và dự phòng. Hoãn nạp graph diện rộng, rerank bằng LLM và chấm tự động toàn bộ.
- [Script chẩn đoán](../../../experiments/rag/probe_context_offline.py) cần dữ liệu cục bộ prepared-76b, prepared-83, ConditionalQA dev gốc, cache embeddings và kết quả TASK-83. Chế độ count dùng cache tokenizer cục bộ và chỉ dự toán hai cách lập chỉ mục ở trên. Không có chế độ gọi API. Từ thư mục gốc chạy hai lệnh sau.

```powershell
& experiments/rag/.venv/Scripts/python.exe -B experiments/rag/probe_context_offline.py --mode count
& experiments/rag/.venv/Scripts/python.exe -B experiments/rag/probe_context_offline.py --mode offline
```
