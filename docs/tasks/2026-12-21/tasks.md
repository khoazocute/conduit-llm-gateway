# Tuần 21/12/2026 - Đánh giá khả năng tùy chỉnh pipeline RAG của Conduit

Hùng soạn ngày 20/12, cập nhật kế hoạch ngày 24/12. **Hạn gửi thầy 27/12/2026.** Căn cứ [biên bản họp 19/12](../../meetings/2026-12-19.md) và [chẩn đoán offline 24/12](review-rag.md).

**Câu hỏi nghiên cứu** - Khi creator thay đổi cách cắt, cách lập chỉ mục, phương pháp truy hồi và các bước xử lý, chất lượng câu trả lời, chi phí và độ trễ thay đổi thế nào trong từng miền dữ liệu?

## 1. Đầu ra cần có khi họp thầy

- [ ] **Ba bảng benchmark độc lập** - Bảng 1 Qasper, bảng 2 ConditionalQA, bảng 3 MLQA tiếng Việt. Mỗi bảng chỉ chứa câu của một bộ. Không gộp điểm, không xếp hạng chung.
- [ ] **Một case study Luật Đất đai** - Bộ câu hỏi, đáp án và căn cứ riêng, một bảng kết quả riêng, 3-5 ví dụ có nguồn để phân tích.
- [ ] **Demo qua giao diện** - Creator tạo agent, nạp knowledge base, tùy chỉnh pipeline, kiểm thử truy hồi, chat và kiểm tra trích dẫn. Đổi một lựa chọn, chạy lại cùng câu hỏi và giải thích kết quả.
- [ ] **Hướng dẫn chọn cấu hình** - Mỗi khuyến nghị ghi bộ dữ liệu, thay đổi so với mặc định, mức chênh chất lượng, chi phí, p95 và trường hợp còn thất bại. Nếu chưa thấy lợi ích, ghi rõ.

Ba bảng chính thay cho kế hoạch A/B/C trên mỗi bộ. Phần khảo sát cách cắt, kích thước và ablation từng bước dùng để chọn trên dev hoặc đưa vào phụ lục. Giữ số liệu graph cũ làm tham khảo riêng nếu khác kho hoặc khác câu hỏi.

## 2. Dữ liệu và giả thuyết cần kiểm chứng

| Bộ | Câu hỏi cần kiểm chứng | Cách kiểm tra trên dev | Đầu vào chung cho bảng cuối |
|---|---|---|---|
| Qasper - bài báo khoa học | Việc biết tên bài có giúp tìm đúng bằng chứng trong kho nhiều bài? | So câu gốc với câu có tên bài. Đo thêm tỷ lệ tìm đúng bài trong top 5. Lọc theo mã bài chuẩn chỉ dùng để chẩn đoán. | Tên bài + câu hỏi, tìm toàn kho. Công bố đây là biến thể có tên bài. |
| ConditionalQA - chính sách | Tình huống và tiêu đề mục giúp trả lời đúng điều kiện đến đâu? | Giữ cách tìm cố định khi thêm tình huống. Sau đó giữ câu hỏi đầy đủ khi thử thêm tiêu đề. | `scenario + question`, giữ điều kiện kèm đáp án. |
| MLQA - Wikipedia tiếng Việt | Kết hợp từ khóa với vector có tăng tỷ lệ tìm thấy bằng chứng và giảm từ chối nhầm? | So R2 với R1. Tách lỗi thiếu bằng chứng khỏi lỗi đã có bằng chứng mà vẫn từ chối. | Câu hỏi tiếng Việt gốc. Tên bài chỉ lấy từ metadata tài liệu khi bật tùy chọn. |
| Luật Đất đai - ứng dụng riêng | Tiêu đề chương, điều có giúp tìm và dẫn đúng căn cứ? | So hai cấu hình chỉ khác metadata trên cùng văn bản. Kiểm tay điều, khoản được dẫn. | Câu hỏi do nhóm biên soạn, có phiên bản văn bản và căn cứ chuẩn. |

Các kết quả cũ trong [review-rag.md](review-rag.md) chỉ dùng để đặt giả thuyết. Không suy rộng từ một bộ sang mọi tài liệu cùng miền hoặc cùng ngôn ngữ.

### Quy tắc dữ liệu

- Mọi câu đã dùng ở TASK-76/76b/83 và đợt chẩn đoán 24/12 thuộc dev. Loại trùng theo ID và câu chuẩn hóa trước khi thêm tên bài hoặc tình huống. Ghi nguồn, split gốc, seed, số câu có/không có đáp án và số tài liệu dùng chung giữa dev/test.
- ConditionalQA dùng câu chưa khai thác từ train để tạo tập giữ lại nội bộ vì dev gốc đã dùng. Giữ nhãn không trả lời được của ConditionalQA và Qasper. Với MLQA, loại bài nguồn khỏi kho cho câu âm và kiểm tra không có căn cứ tương đương ở bài khác. Ghi rõ nhóm câu âm tự tạo.
- Mỗi bộ dùng một agent với danh sách tài liệu cố định nạp qua API knowledge base. Mọi câu tìm trên toàn kho của bộ đó. Lưu danh sách file, mã tài liệu, phiên bản và số đoạn. Đổi cách cắt hoặc nội dung embedding phải tạo lại chỉ mục sạch trên đúng danh sách này. Chỉ chuyển cấu hình trên giao diện sẽ không cập nhật đoạn đã nạp.
- Trước khi chạy thật, Hùng và Khoa ghi vào `log-hung.md` và `log-khoa.md` trong thư mục này các tập câu, chỉ số, đối chứng, cách chọn cấu hình, quy tắc xử lý lỗi và dự toán. **Chọn trên dev, khóa cấu hình, chạy test mới một lần cho bảng cuối.** Nếu lỗi hạ tầng, chỉ chạy tiếp phần thiếu và ghi lịch sử.

## 3. Cấu hình và cách so sánh

| Mã | Cách cắt | Truy hồi | Metadata thêm khi lập chỉ mục | Mục đích |
|---|---|---|---|---|
| R0 | fixed-1000 | Vector | Không | Mốc đơn giản |
| R1 | structure-500 | Vector | Không | Mốc mặc định Conduit, cấu hình sau TASK-83 |
| R2 | structure-500 | Vector + BM25 qua RRF | Không | Đo lợi ích của tìm từ khóa so với R1 |
| R3 | structure-500 | Vector | Trước embedding | Đo lợi ích của tiêu đề so với R1 |
| R4 | structure-500 | Vector + BM25 qua RRF | Trước embedding và BM25 | Đo lợi ích của tiêu đề so với R2 |
| R5 | Theo dev từng bộ | Theo dev từng bộ | Theo dev | Cấu hình creator chọn, ghi rõ từng bước bật/tắt |

- R0-R4 dùng cùng câu hỏi, mô hình, prompt, tham số sinh, overlap 0, ngân sách 5.000 ký tự nội dung gốc, tối đa 20 đoạn. R0 và R1 khác cả cách cắt lẫn cỡ đoạn. Muốn tách hai ảnh hưởng thì so cùng cỡ trên dev.
- Trên dev, đo truy hồi thuần trước khi bật gate, rewrite hoặc các bước gọi LLM. Thử thêm nhánh R2 chỉ thêm tiêu đề vào BM25 để tận dụng cache. Dùng cùng độ sâu ứng viên và hằng số RRF giữa script và backend, ghi giá trị thực tế.
- Khi đo đầu-cuối, R0-R4 giữ cùng pipeline mặc định, gồm `gate_only=true` và ngưỡng cosine 0,67. Ghi cả truy hồi trước và sau gate. Không dùng điểm RRF thay khoảng cách cosine. R1 phải chạy lại trên câu mới. Nhánh structure-500 cũ của TASK-83 chưa bật gate.
- R5 chọn trên dev từng bộ. Bắt đầu từ cấu hình có Context Recall tốt nhất, thử thay từng bước một như `detect_language`, `filter_relevance`, `rewrite_query`. Khi tắt filter, tắt cả `web_search` theo luật backend. Chỉ giữ thay đổi tăng Answer Recall mà không giảm Negative Rejection so với R1 trên mẫu dev đã chốt. Nếu hòa, ưu tiên chi phí thấp rồi p95 thấp. Nếu không đạt, giữ R1. Nếu trùng hàng khác, ghi rõ và dùng lại kết quả.
- Mục tiêu là đủ R0-R5 ở từng bảng. Nếu dự toán vượt trần, giảm số câu đồng đều giữa các cấu hình trong từng bộ trước khi khóa test. Nếu vẫn vượt, giữ R0, R1, R5 cho đầu-cuối và ghi rõ hàng chỉ đo truy hồi. Không điền 0 vào ô chưa đo.

### Mẫu dùng riêng cho từng bảng chính

| Cấu hình | Context Recall | Context Precision | F1 | Answer Recall | Faithfulness (n) | False Refusal | Negative Rejection | p95 (s) | USD/câu |
|---|---|---|---|---|---|---|---|---|---|
| R0 | | | | | | | | | |
| R1 | | | | | | | | | |
| R2 | | | | | | | | | |
| R3 | | | | | | | | | |
| R4 | | | | | | | | | |
| R5 | | | | | | | | | |

- Context Recall theo `budget_recall` tính tỷ lệ bằng chứng được các đoạn đúng tài liệu phủ ít nhất 50% ký tự. Context Precision tính tỷ lệ đoạn lấy được giao với bằng chứng chuẩn. Ghi rõ các cột chính dùng đoạn thực sự đưa vào prompt, báo truy hồi thuần riêng trên dev.
- Với câu có đáp án, báo F1 và Answer Recall trên toàn bộ câu, kể cả lần từ chối. Answer Recall lấy số token chung có tính lặp chia cho số token đáp án, lấy max qua các đáp án. Gold-in-answer kiểm tra dãy token chuẩn hóa liên tục. Nếu báo thêm trên nhóm đã trả lời, ghi mẫu số riêng.
- False Refusal là tỷ lệ từ chối trong nhóm có đáp án. Negative Rejection là tỷ lệ từ chối trong nhóm không có đáp án. Ghi riêng trạng thái PARTIAL và lỗi kỹ thuật. Không tính lỗi API thành từ chối đúng.
- Bổ sung theo bộ - Qasper ưu tiên Answer Correctness, ConditionalQA chấm cả điều kiện áp dụng, MLQA thêm EM và Gold-in-answer. Đọc kèm Answer Relevancy. Nếu dùng LLM chấm, lấy cùng mẫu câu đã khóa cho mọi cấu hình, báo số câu thực chấm và tỷ lệ bỏ qua. Chấm đúng / đúng một phần / sai / lạc đề, người kiểm 30 câu mỗi bộ hoặc toàn mẫu nếu ít hơn, báo Cohen's kappa khi tính được.
- So chính trong từng bộ - R2 với R1 và R4 với R2 về Context Recall, R5 với R1 về Answer Recall. Bootstrap ghép cặp theo câu, báo chênh lệch và khoảng tin cậy 95%, hiệu chỉnh Holm cho các kiểm định chính trong từng bộ. Phần còn lại mô tả. Báo token, chi phí nạp riêng, USD/câu gồm mọi lời gọi lúc hỏi và p95 đầu-cuối.

## 4. Case study Luật Đất đai và demo

- [ ] Khoa ghi nguồn, ngày lấy, phiên bản văn bản, phạm vi tài liệu và cách tách chương, điều, khoản. Hùng kiểm tra chéo đáp án. Lưu mỗi câu với nhóm, đáp án chấp nhận được, điều/khoản, đoạn bằng chứng và trạng thái có thể trả lời.
- [ ] Mục tiêu 50 câu đánh giá độc lập, mỗi nhóm 10 câu - tra cứu trực tiếp, diễn đạt lại, áp dụng có điều kiện, cần nhiều điều khoản, ngoài phạm vi. Dùng câu thử riêng để chọn cấu hình. Không dùng 50 câu cuối để chỉnh pipeline.
- [ ] Chạy qua sản phẩm ba cấu hình - R0, R1 và cấu hình chọn cho văn bản luật trên câu thử. Trên dev so R1 với R3 để tách tác động của tiêu đề. Bảng riêng báo Context Recall, Context Precision, Answer Correctness, Faithfulness, Citation Accuracy, Negative Rejection, p95 và USD/câu.
- [ ] Citation Accuracy tính số câu có đáp án được dẫn **đúng và đủ** căn cứ hỗ trợ kết luận chia cho tổng số câu có đáp án. Thiếu nguồn, dẫn sai điều hoặc thiếu một khoản bắt buộc đều không đạt. Người kiểm đối chiếu văn bản gốc. Ghi riêng số lần từ chối nhầm.
- [ ] Chọn 3-5 ví dụ có cả thành công và thất bại nếu có. Lưu câu hỏi, đoạn tìm được, thứ hạng, cấu hình, câu trả lời, trích dẫn và nhận xét lỗi nằm ở dữ liệu, truy hồi, lọc hay sinh.
- [ ] Demo trực tiếp bằng hai cấu hình trên cùng câu hỏi. Cho thấy lựa chọn đã lưu, đoạn được lấy, nguồn, câu trả lời và khác biệt quan sát được. Chuẩn bị sẵn chỉ mục nếu đổi cách cắt. Lưu ảnh và kết quả dự phòng cho buổi họp.

## 5. Chia việc và điều kiện hoàn thành

### Hùng - đo lường, pipeline và báo cáo

- [ ] **H1 - P0, offline.** Hoàn thiện Answer Recall và Gold-in-answer trong `experiments/rag/eval_rag_e2e.py`. Chấm lại các nhánh TASK-83 từ `per_question.csv`, xuất riêng Qasper và MLQA, kiểm tay 10 câu. Đối chiếu nhánh structure-500 với [script thăm dò](../../../experiments/rag/probe_context_offline.py). Ghi rõ khác biệt giữa đổi thước đo và cải thiện hệ thống.
  - *24/12: mã, chấm lại và báo cáo đã xong; 10 câu kiểm tay mới do AI đọc, chờ Hùng kiểm nên chưa tick.*
- [ ] **H2 - P0, dev.** Chẩn đoán 39 lần MLQA từ chối dù có nguyên đáp án. Dùng cả câu trả lời đúng lẫn câu âm làm đối chứng. So đoạn chuẩn đủ câu với ngữ cảnh truy hồi ở cùng prompt. Sau đó mới thử thay từng yếu tố như số đoạn, datamarking, hợp đồng trả lời. Prompt trả lời ngắn chỉ dùng chẩn đoán benchmark. Ghi luật giữ/bỏ trước khi chạy. Nếu sửa `ReferenceContext.java`, kiểm `AnswerContractTest`, `RagPromptInjectionTest`, `ReferenceContextHardenedTest` và `run_task77.py` theo D1.
  - *24/12: đã đóng thí nghiệm, giữ A1, không sửa `ReferenceContext.java` ([h2-report.md](h2-report.md)). Nhãn đọc tay do AI, chưa được người kiểm nên chưa tick.*
- [ ] **H3 - P0, chạy song song K1/K2.** Viết `experiments/rag/eval_rag_product.py` có chế độ đếm, chạy thử, lưu từng câu và tiếp tục từ phần thiếu. Tách hội thoại theo câu, cố định model và tắt memory. Lưu đoạn trước khi `ChatService` ẩn nguồn lúc từ chối, cấu hình thực chạy, trạng thái, token, thời gian, chi phí. Thử 5 câu dev mỗi bộ qua backend, đối chiếu với script offline trên cùng kho và câu. Giải thích sai khác trước khi chạy đủ.
  - *24/12: runner, phân tích phụ, module chấm, preflight đã xong và test offline; **chưa chạy câu nào qua backend thật** ([checklist](h3-integration-checklist.md)).*
- [ ] **H3 - P1, sau K3.** Khóa R5 và cỡ mẫu từng bộ, chạy ba bảng, xuất CSV từng câu, bảng Markdown và hướng dẫn chọn cấu hình. Ghi rõ kết quả chưa đo nếu có.
- [ ] **H4 - P2, hoãn.** Chỉ thử rerank nếu nhiều bằng chứng có trong top 30 bị mất sau khi chọn 5.000 ký tự. Khi làm cần lấy ứng viên trước, rerank rồi mới cắt ngân sách. Cập nhật cả danh sách bước backend, luật thứ tự và editor.

### Khoa - dữ liệu, truy hồi và sản phẩm

- [ ] **K1 - P0, làm trước.** Chuẩn bị ba kho và bộ câu theo mục 2. Kiểm tra giới hạn 500 ký tự của `RetrievalTestRequest` và giao diện với ConditionalQA, xử lý câu dài mà giữ nguyên tình huống. Xuất danh sách và thống kê từng bộ để Hùng đối chiếu.
- [ ] **K2a - P0, hybrid.** Thêm lựa chọn vector + BM25 riêng với `RrfFusion`. Giữ nguyên `hybrid` hiện có cho vector + graph. Đối chiếu điểm với `eval_retrieval_combo.py`. Nếu dùng `tsvector` và `ts_rank` hoặc `ts_rank_cd`, ghi tên vector + FTS trong giao diện và báo cáo, đánh giá lại đúng phương pháp thực chạy. Lọc theo agent, tài liệu ready, `conversation_id IS NULL`. Kiểm thử cách ly tenant, tệp trùng tên và đoạn chỉ khớp từ khóa.
- [ ] **K2b - P0, ngữ cảnh từ metadata.** Dùng `heading_path` đã có trong `ai-service/chunking.py`, tên tài liệu khi đáng tin cậy và chương/điều nếu có. Tạo `index_text` từ tiêu đề và nội dung ở `ai-service/main.py`. Truyền metadata và vị trí qua `ChunkEmbeddingResult`, lưu riêng với `chunk_text` gốc. Tùy chọn bật/tắt phải lưu được từ form, dùng đúng khi nạp. Kiểm thử thiếu tiêu đề, đoạn giáp ranh, trích dẫn và offset. Gọi đúng tên biến thể theo metadata, không sinh mô tả từng đoạn bằng LLM.
- [ ] **K3 - P0, sau K1/K2.** Đo R0-R4 trên dev, so theo từng câu, báo số đoạn, số ký tự, câu thiếu bằng chứng, câu bị gate loại và chi phí nạp. Sửa form thử retrieval để chỉ gửi `top_k` khi chủ động ghi đè vì backend sẽ bỏ `context_chars`. Đối chiếu kết quả UI với backend trên cùng cấu hình.
- [ ] **K4 - P0, song song K1.** Chuẩn bị dữ liệu luật và kịch bản demo theo mục 4. Chạy thử R0/R1 khi kho sẵn sàng, khóa cấu hình pháp luật trước đánh giá cuối.
- [ ] **K5 - P1/P2.** Ưu tiên xem đoạn, tiêu đề, thứ hạng và khoảng cách cosine trong màn hình kiểm thử. PCA 2D, graph và canvas kéo thả để sau nếu còn thời gian.
- [ ] **K6 - P1.** Review độc lập từ mã nguồn, ghi vào cuối `log-khoa.md`. Hùng review K2/K3, Khoa review H2/H3. Mỗi người đối chiếu kết quả, ghi nhận xét cuối log của người kia.

Hoãn thay đổi mặc định `auto`, lưới graph/semantic diện rộng và các thử nghiệm ngoài đối chứng chính. Giữ graph hiện có cho demo nếu đã có dữ liệu.

## 6. Ngân sách API và quy tắc dừng

**Trần dự kiến 6 USD, kiểm tra số dư thực trước khi chạy.** Các khoản dưới đây là giới hạn phân bổ, chưa phải báo giá hay phê duyệt chạy.

| Hạng mục | Trần USD |
|---|---:|
| H1, BM25 và phân tích cache offline | 0,00 |
| Embedding bổ sung và nạp chỉ mục | 0,30 |
| H2 chẩn đoán trên dev | 0,50 |
| H3 chạy thử và ba bảng đầu-cuối | 2,00 |
| LLM chấm trên mẫu | 0,70 |
| K4 case study | 0,50 |
| Demo, lỗi và dự phòng | 2,00 |
| **Tổng** | **6,00** |

- **D1** - Trước đợt gọi trên 10 lượt, mọi lần nạp graph hoặc dùng model đắt, chạy `--mode count`, báo model, số lượt, token vào/ra, USD ước tính và xin Hùng xác nhận. Tính cả embedding, rewrite, gợi ý khi từ chối, chấm điểm, kiểm thử và retry. Đếm trên kho mới bằng runner tương ứng. Chế độ count của script thăm dò chỉ dự toán lập chỉ mục trên dev cũ.
- **Đợt đầu tối đa 1 USD trong các khoản trên.** Sau chạy thử 5 câu mỗi bộ, đối chiếu chi phí thực với log nhà cung cấp. Cập nhật số dư chung sau mỗi đợt. Nếu dự báo vượt khoản còn lại, dừng trước khi gọi, thu nhỏ mẫu chấm rồi điều chỉnh theo mục 3. Giữ phần dự phòng cho demo và lỗi.
- Tận dụng cache theo model và nội dung. Dùng lại chỉ mục khi chỉ đổi phương pháp truy vấn trên cùng dữ liệu đã lập chỉ mục. Ghi riêng chi phí thực trả và chi phí ước tính khi không dùng cache.

## 7. Mốc thực hiện từ 24 đến 27/12

| Ngày | Hùng | Khoa | Điều kiện chuyển bước |
|---|---|---|---|
| 24/12 | H1, đăng ký H2, dựng H3 bằng dữ liệu giả | K1, chuẩn bị K4, thống nhất dữ liệu K2 | Khóa danh sách dev/test, định nghĩa chỉ số, có dự toán |
| 25/12 | H2, H3 thử 5 câu dev mỗi bộ | K2, K3, kiểm tra nạp kho và UI | Đối chiếu đúng kho, ngân sách ký tự, chi phí và lỗi trước khi chạy đủ |
| 26/12 | Khóa cấu hình và chạy ba bảng sau khi đủ điều kiện | K4, ghi lại demo và kiểm tra căn cứ | Có dữ liệu từng câu, không lẫn bộ, ghi rõ phần chưa đo |
| 27/12 | Tổng hợp hướng dẫn chọn và báo cáo | Review chéo và diễn tập demo cùng Hùng | Gửi thầy các bảng, case study, demo và hạn chế |

Nếu thiếu thời gian, ưu tiên ba bảng tách riêng, case study và khả năng tùy chỉnh thực sự chạy được trên UI. Báo rõ cấu hình chỉ thử offline, phần nào đã chạy qua sản phẩm và phần nào chưa hoàn thành. Không dùng kết quả dev thay cho test.
