# Dàn ý báo cáo tiến độ cho GVHD - 14/12/2026

Người trình bày: Khoa. Trọng tâm: RAG (tính năng, pipeline). Đánh giá RAG đầu-cuối trình bày là "đang tối ưu".

## Slide 1 - Ba đóng góp của đề tài (chốt 20/11)
- Mô hình routing và đánh giá routing, từ đó chọn model.
- Nền tảng để người dùng tự tạo RAG trên dữ liệu của họ, cấu hình trên giao diện.
- Ứng dụng demo Conduit triển khai hai đóng góp trên.

## Slide 2 - Tiến độ theo yêu cầu của thầy
| Yêu cầu (họp 20/11) | Trạng thái |
|---|---|
| Bảng chỉ số chuẩn cho 3 proxy | Xong |
| Knowledge base: vector, graph, lai | Xong, có đánh giá |
| Phương pháp index | Xong, có đánh giá |
| Nhiều phương pháp chunking, chọn tối ưu | Đã đánh giá, chọn được ứng viên theo luật; chưa đổi mặc định sản phẩm |
| Pipeline module kéo thả | Xong |
| Bộ nhớ ngắn hạn, dài hạn | Xong tính năng, chưa đo hiệu quả |
| Trực quan hóa vector, đồ thị | Chưa làm |

## Slide 3 - Đóng góp 1: routing (nói ngắn, đã xong)
- 720 lượt, 80 câu, 4 benchmark. Chọn LiteLLM theo luật khóa trước.
- Bảng chính: lấy nguyên từ `docs/experiment-results.md` mục 16.1.
- Nhắc đúng ý thầy: MMLU, GSM8K, HumanEval, IFEval là bộ đề; chỉ số là Accuracy, Exact Match, Pass@1, instruction-following accuracy, latency, cost, error rate, routing consistency (nhóm tự định nghĩa).
- TTFT và throughput: ghi "chưa đo".
- Chủ động nêu: nếu áp 80% cho từng chỉ số thì LiteLLM trượt Exact Match GSM8K (75%). Luật đã khóa áp cho con số gộp nên kết luận không đổi.

## Slide 4-9 - Đóng góp 2: RAG (phần chính)

### Knowledge base
- Ba lựa chọn: vector (pgvector), graph (Neo4j), lai (RRF).
- Đo trên 200 câu HotpotQA, Recall-all@5 (cả 2 đoạn bằng chứng nằm trong 5 đoạn đầu, cao là tốt): vector 0,91; lai 0,84; graph 0,29.
- Nạp graph đắt hơn vector khoảng 126 lần. Hướng dẫn cho creator: mặc định vector.
- Giới hạn: một bộ dữ liệu tiếng Anh, một cách xếp hạng graph. Không kết luận graph luôn kém.

### Index
- Đo trên FiQA, 76.773 đoạn. Chọn HNSW (m=16, ef_search=40): recall@10 0,985, p95 21,9 ms.
- Phát hiện: HNSW khi lọc theo agent trả thiếu kết quả nếu không bật quét lặp.

### Chunking
- 4 phương pháp: fixed, recursive, structure, semantic. Thêm chế độ auto tự chọn theo tiêu đề tài liệu.
- Cách chọn tối ưu: thí nghiệm nhiều vòng, luật quyết định khóa trước khi chạy.
- Khi cho cùng lượng ngữ cảnh, structure hơn fixed-1000 ở hầu hết trường hợp. Đánh giá đầu-cuối chọn structure-500.

### Pipeline kéo thả
- 8 module: detect_language, rewrite_query, recall_memory, retrieve, filter_relevance, build_context, web_search, call_llm.
- Kéo thả, chỉnh tham số, sơ đồ luồng; sai thứ tự thì hệ thống từ chối lưu.
- Ảnh cần chụp: màn hình cấu hình pipeline.

### Bộ nhớ
- Ngắn hạn: giữ 10 tin nhắn gần nhất, phần cũ được tóm tắt.
- Dài hạn: trích thông tin người dùng theo từng agent; người dùng xem và xóa được.
- Ảnh cần chụp: mục "Agent nhớ gì về bạn".

### Trải nghiệm chat và bảo mật
- Câu ngoài tài liệu: agent nói tài liệu không có thông tin, gợi ý 2 câu hỏi, có nút tìm trên web.
- Người mua đính kèm file trong chat; hiển thị nguồn trích; xóa tài liệu.
- Prompt injection: tỷ lệ tấn công thành công giảm từ 75% xuống 27,5% (80 lượt). Chưa chặn hết, token vào tăng khoảng 63%.
- Cách ly dữ liệu giữa các người dùng và agent có test tự động.

## Slide 10 - Đánh giá RAG đầu-cuối (đang tối ưu)
- Đã chạy một lần: Qasper 200 câu, MLQA tiếng Việt 200 câu, 79 câu không có đáp án.
- Chỉ số đang đo:
  - Truy hồi: Context Recall, Context Precision.
  - Câu trả lời: Answer F1, Exact Match.
  - Từ chối: Negative Rejection, False Refusal.
  - Mô tả thêm: Faithfulness, Answer Relevancy.
- Đang tối ưu:
  - Từ chối nhầm còn cao.
  - Câu không có đáp án vẫn bị trả lời nhiều.
  - Câu trả lời dài hơn đáp án chuẩn nhiều lần làm F1 và Exact Match thấp, cần xem lại cách chấm và độ dài câu trả lời.
  - Truy hồi trên bài báo dài tiếng Anh còn yếu.

## Slide 11 - Demo
- Tạo agent, cấu hình RAG, nạp tài liệu, admin duyệt, mua agent, chat có nguồn trích, hỏi ngoài tài liệu, tìm web.

## Slide 12 - Việc tiếp theo
- Tìm nguyên nhân từ chối nhầm, sửa, đo lại.
- Đo hiệu quả bộ nhớ và TTFT.
- Chấm tay mẫu 60 câu.
- Trực quan hóa vector và đồ thị (nếu thầy yêu cầu).
- Deploy, hoàn thiện báo cáo khóa luận.

## Slide 13 - Xin ý kiến thầy
- "Tool rank tự tính toán chỉ số" là xếp hạng đa tiêu chí (TOPSIS, AHP) hay công cụ đánh giá tự động?
- Chỉ số câu trả lời: giữ F1 và Exact Match, hay thêm chấm bằng LLM hoặc người?
- Trực quan hóa vector và đồ thị có bắt buộc cho bản bảo vệ không?

## Phụ lục - chỉ mở khi thầy hỏi số của đánh giá đầu-cuối
| Chỉ số (gộp 400 câu) | fixed-1000 | structure-500 | Tốt khi |
|---|---|---|---|
| Context Recall | 0,553 | 0,620 | cao |
| Answer F1 | 0,187 | 0,215 | cao |
| Exact Match | 0,0% | 0,2% | cao |
| False Refusal | 30,2% | 25,0% | thấp |
| Negative Rejection (79 câu) | 62,0% | 54,4% | cao |
| Faithfulness | 0,794 | 0,882 | cao |

- Chênh F1: +0,029, khoảng tin cậy 95% [0,011; 0,047].
- Context Recall của structure-500: MLQA 0,875, Qasper 0,364.
- Faithfulness do chính model trả lời tự chấm (gpt-4o-mini), một phần lượt chấm bị lỗi nên bị bỏ. Chỉ để tham khảo.
- Script đánh giá dựng lại pipeline bằng Python, không chạy qua backend thật.
- Cách nói an toàn: "đã chạy đánh giá lần đầu, so được các cấu hình với nhau; mức tuyệt đối còn thấp và đang tối ưu".

## Nguồn để đối chiếu
- `docs/experiment-results.md` mục 16, 18, 19, 20.
- `docs/tasks/2026-11-16/log-hung.md`, `log-khoa.md` (index, prompt injection).
- `docs/tasks/2026-12-07/tasks.md`, `log-hung.md`, `log-khoa.md`.
