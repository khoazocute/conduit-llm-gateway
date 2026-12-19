# Tuần 21/12/2026 - Đánh giá RAG theo từng bộ dữ liệu, case study, demo

Soạn: Hùng, 20/12/2026. Căn cứ: [biên bản họp 19/12](../../meetings/2026-12-19.md). **Hạn: xong trước cuối tuần (27/12)** để họp thầy lần nữa.

- Quy ước viết: dùng "-", liệt kê bằng bullet, không trích mã commit.
- Mỗi người ghi nhật ký ở `log-hung.md` / `log-khoa.md` trong folder này, review chéo ghi vào cuối file của người kia.
- **Chi phí API (D1):** trước mọi đợt gọi > 10 lượt hoặc dùng nạp graph, chạy `--mode count`, nêu số lượt, model, ước lượng token và xin Hùng xác nhận.
- **Đăng ký trước:** bộ đề, chỉ số và luật đọc kết quả phải ghi vào log trước khi chạy thật. Câu dùng ở TASK-76/76b/83 là tập **dev**; tập **test** mới chỉ chạy một lần cho bảng cuối.

## Yêu cầu của thầy (tóm tắt)
- Chạy và báo cáo **từng bộ dữ liệu riêng**, không trộn câu. 3 bộ dữ liệu, 3 bảng.
- Thêm **case study** cụ thể để chứng minh framework chạy được.
- Demo có knowledge base, pipeline tùy chỉnh; trực quan hóa vector/graph là tùy chọn.

## Quyết định đã chốt
- 3 bộ: **Qasper, ConditionalQA, MLQA tiếng Việt.** Case study: **Luật Đất đai** (Khoa đã có dữ liệu).
- Mỗi bộ có 3 bảng:
  - **A. Kho × cách cắt × cỡ đoạn**, chỉ đo truy hồi. Kho: vector, graph, hybrid graph, hybrid BM25 (khi K2 xong). Cách cắt: fixed, recursive, structure, semantic. Cỡ: 300, 500, 1000. Ngân sách ngữ cảnh 5.000 ký tự.
  - **B. Đầu-cuối** (có LLM trả lời): hàng "cấu hình TASK-83" + 3-4 cấu hình tốt nhất của bảng A + cấu hình graph tốt nhất.
  - **C. Ablation pipeline:** từ pipeline mặc định, mỗi lần bật/tắt một bước (rewrite_query, detect_language, filter_relevance, rerank).
- Cuối cùng: bảng "hướng dẫn chọn" cho creator (mỗi lựa chọn một dòng: dùng để làm gì, hơn/kém mặc định bao nhiêu ở từng bộ, khi nào nên chọn, tốn thêm bao nhiêu). **Không gộp số giữa các bộ.**
- Không chạy mọi tổ hợp (khoảng 960 cấu hình, thắng do ngẫu nhiên). Phép so nhiều cấu hình: bootstrap ghép cặp, hiệu chỉnh Holm cho các phép so chính đã đăng ký trước, phần còn lại ghi là mô tả.
- Mỗi bộ là **một agent với một kho tài liệu cố định** nạp qua API của sản phẩm (không dùng pool 10 tài liệu riêng cho từng câu như TASK-83).
- Bỏ kế hoạch 17/12 (Chain-of-Note). Thay bằng sửa cách đo, chẩn đoán, rồi module `rerank`.

## Chỉ số câu trả lời (thêm các chỉ số không phạt độ dài)
F1 theo token phạt câu trả lời đúng nhưng dài (ví dụ đáp án "Abul Wafa", câu trả lời "Abul Wafa đã dịch các tác phẩm ...": Answer Recall 1,0, F1 chỉ 0,21). Ba chỉ số dưới đây dùng **cạnh** F1, không thay F1.

| Chỉ số | Đo gì | Tính thế nào | Đơn vị, chiều tốt | Nguồn |
|---|---|---|---|---|
| Answer Recall | Đáp án chuẩn có mặt trong câu trả lời bao nhiêu phần | Số token chung / số token đáp án chuẩn, lấy max qua các đáp án | 0-1, cao tốt | Phần recall của SQuAD F1 |
| Gold-in-answer | Câu trả lời chứa nguyên đáp án chuẩn không | 1 nếu đáp án chuẩn (đã chuẩn hóa) nằm trong câu trả lời, ngược lại 0 | %, cao tốt | Liu và cộng sự 2023; Mallen và cộng sự 2023 |
| Answer Correctness (LLM chấm) | Đúng ý so với đáp án chuẩn dù diễn đạt khác | gpt-4o-mini xếp 4 mức: đúng / đúng một phần / sai / lạc đề; người kiểm 30 câu mỗi bộ, báo Cohen's kappa | %, cao tốt (mức lạc đề thấp tốt) | Kiểu LLM-as-judge (Zheng và cộng sự 2023), chỉ số phụ |

- Hai chỉ số đầu có điểm yếu ngược lại: câu trả lời lan man vẫn có thể "trúng". Luôn đọc kèm **Answer Relevancy** (đã có) và mức "lạc đề" của LLM chấm.
- Gold-in-answer không hợp với đáp án dài tự do của Qasper; ở Qasper ưu tiên Answer Recall và Answer Correctness.
- Giữ các chỉ số đã có: Context Recall, Context Precision, F1, EM, Negative Rejection, False Refusal, Faithfulness, Answer Relevancy, token, chi phí, độ trễ p95.

## Việc của Hùng (đầu-cuối, nối tiếp TASK-83)
- **H1 (P1, 0 USD): chấm lại TASK-83.** Thêm Answer Recall và Gold-in-answer vào `experiments/rag/eval_rag_e2e.py`, tính lại từ `per_question.csv`, xuất **2 bảng riêng** Qasper / MLQA (bỏ hàng gộp). Đây là mốc "TASK-83 chấm lại" để so với các bảng mới. Kiểm tay 10 câu.
- **H2 (P1, khoảng 0,5 USD): chẩn đoán bằng ngữ cảnh chuẩn.** Dùng đoạn bằng chứng chuẩn làm ngữ cảnh, 100 câu dev mỗi bộ. A1 prompt sản phẩm + datamarking (hiện tại); A2 bỏ datamarking, giữ câu nhắc sau ngữ cảnh; A3 hợp đồng trả lời nới lỏng; A4 chế độ benchmark (trả lời cụm ngắn, để có EM/F1 chuẩn). Viết luật giữ/bỏ **trước khi chạy**. Nếu áp vào `ReferenceContext.java`, chạy lại `AnswerContractTest`, `RagPromptInjectionTest`, `ReferenceContextHardenedTest` và `run_task77.py` (kiểm chống injection).
- **H3 (P1): script đánh giá đi qua backend thật** (`experiments/rag/eval_rag_product.py`), dùng lại `Embedder`, `paired_bootstrap`, `write_csv`, `budget_recall`, luật `resolve_answer`. Chạy **bảng B** cho 3 bộ. Thử 5 câu mỗi bộ rồi so với kết quả script cũ trên cùng câu trước khi chạy đủ.
- **H4 (P2): module `rerank`** (giữa `retrieve` và `filter_relevance`): lấy 30 đoạn, gpt-4o-mini chấm độ liên quan một lượt cho cả danh sách, giữ trong ngân sách ký tự. Đăng ký bằng bean `PipelineStepHandler` (tự hiện trong pipeline editor). Chạy **bảng C**.

## Việc của Khoa (dữ liệu, truy hồi, case study)
- **K1 (P1, làm đầu tiên vì H3 và K3 cần):** chuẩn bị tập test mới cho 3 bộ.
  - Tách dev/test; tải tập train của ConditionalQA để bốc câu test mới (tập dev đã dùng chọn tham số).
  - Qasper: ghép tên bài báo vào câu hỏi (khoảng 48% câu dùng từ chỉ trỏ như "they", "the dataset", người gán nhãn đã thấy tên bài khi viết); ghi rõ cách này trong báo cáo.
  - MLQA: dựng câu không trả lời được (câu hỏi mà bài gốc không có trong kho). ConditionalQA có nhãn not-answerable; Qasper có sẵn.
  - Nạp mỗi bộ vào **một agent** qua API knowledge base.
- **K2 (P1):** (a) `auto` lùi về `recursive` thay vì `fixed` ở `ai-service/chunking.py` (bằng chứng: TASK-76b, cỡ 1000 recursive không kém fixed ở cả 3 bộ), cập nhật `tests/test_chunking.py`. (b) **Hybrid BM25 + vector:** Flyway thêm cột `tsvector` (config `simple`) và GIN index trên `kb_chunks`, truy vấn có lọc `agent_id`, gộp bằng `RrfFusion` có sẵn, thêm lựa chọn trong `RagConfigOptions` và `rag-config-form.tsx`. Bằng chứng: MLQA BM25 0,85 so với dense 0,74. Kèm test cách ly tenant.
- **K3 (P1): bảng A**, lưới đầy đủ trên 3 bộ, chỉ đo truy hồi. Nạp graph là phần đắt (khoảng 0,0003 USD mỗi đoạn; đủ 12 cách cắt trên 3 kho khoảng 60-80 USD, chủ yếu do Qasper cỡ 300). Chạy `--mode count` trước; phương án rẻ hơn là graph chỉ chạy cỡ 500 và 1000 (khoảng 30-40 USD), thêm cỡ 300 nếu graph cạnh tranh được. **Xin Hùng xác nhận chi phí trước khi nạp graph.**
- **K4 (P1): case study Luật Đất đai.** Chạy qua sản phẩm bằng cấu hình mặc định và cấu hình tốt nhất từ bảng A/B, cùng bộ chỉ số. Ghi nguồn dữ liệu, cách tạo câu hỏi và đáp án, và vì sao đây là domain đáng làm case study (văn bản pháp lý có cấu trúc Chương/Điều, tiếng Việt).
- **K5 (P2, sau cùng):** trực quan hóa vector (PCA 2D các đoạn của agent + điểm câu hỏi, tô màu đoạn được lấy, hiện khoảng cách cosine; endpoint tính ở ai-service). Sau đó mới tới canvas kéo thả đơn giản kiểu n8n bằng `@xyflow/react` trong `frontend/components/pipeline-editor.tsx`: chuỗi nút, không rẽ nhánh, lưu về danh sách `pipeline` như hiện nay, giữ luật thứ tự `AgentRagConfigService.mustPrecede`.
- **K6 (P1, độc lập, làm song song): review độc lập RAG.** Nhờ Claude của Khoa đánh giá toàn bộ RAG **chỉ từ mã nguồn** (xem prompt trong tin nhắn gửi kèm), ghi kết luận vào cuối `log-khoa.md`, mục "Review độc lập RAG". Mục đích: đối chiếu với đánh giá của Hùng trước buổi họp thầy.

## Phụ thuộc và mốc (đề xuất, Hùng chỉnh)
| Ngày | Mốc |
|---|---|
| 22/12 | K1 xong (dữ liệu test), H1 xong (bảng TASK-83 chấm lại), K6 xong |
| 23/12 | H2 xong (chẩn đoán), K2 xong (auto + BM25) |
| 24/12 | K3 xong (bảng A), Hùng chọn cấu hình cho bảng B |
| 25/12 | H3 xong (bảng B), K4 xong (case study) |
| 26/12 | H4 và bảng C, tổng hợp bảng "hướng dẫn chọn" |
| 27/12 | Gửi thầy; K5 (trực quan hóa) nếu kịp |

H3, K3 cần K1. Bảng B cần kết quả K3 để chọn cấu hình. K4 cần cấu hình tốt nhất từ A/B nhưng có thể chạy cấu hình mặc định trước.

## Review chéo
- Hùng review K2, K3. Khoa review H2, H3: chạy lại test và đối chiếu số, ghi vào cuối `log-*.md` của người kia.

## "Chạy xong có tốt hơn TASK-83 không?" (ghi trung thực)
- **Không đảm bảo trước.** Hứa trước rồi chỉnh cho ra số đẹp là trái luật đăng ký trước. Cái đảm bảo được là so công bằng: mỗi bảng B có hàng "cấu hình TASK-83" chạy trên **cùng câu hỏi mới**, nên "tốt hơn hay không" đo trực tiếp được.
- **Số sẽ cao hơn nhưng KHÔNG phải cải tiến:** Answer Recall và Gold-in-answer trên chính các câu trả lời cũ (MLQA: khoảng 75% câu được trả lời đã chứa nguyên đáp án, F1 chỉ 0,31). Đó là thước đo khác; phải đặt cạnh F1, không được viết là "cải thiện".
- **Có bằng chứng nên có khả năng cải thiện thật:** (1) từ chối nhầm: ở MLQA, 32-39 câu bị từ chối dù ngữ cảnh đã đủ bằng chứng; (2) truy hồi tiếng Việt với BM25 (+0,11 recall); (3) Qasper ghép tên bài làm hết câu hỏi mơ hồ.
- **Khó cải thiện nhiều:** F1 tuyệt đối của Qasper (đáp án tự do, khó cả với người); graph vượt vector (HotpotQA: 0,29 so với 0,91).
- Mọi thay đổi chỉ được áp sau khi qua luật đã đăng ký trên tập dev.
