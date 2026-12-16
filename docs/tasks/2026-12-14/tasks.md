# Tuần 14/12/2026 - Sửa bản nháp KLTN trên Google Doc

Soạn: Hùng, 14/12/2026. Báo cáo tiến độ cho thầy là chính bản nháp trên Google Doc:
https://docs.google.com/document/d/18ky1idkHIBWLbfEenLUjVD6Z5MSEgT7udwrbyw3vrk0/edit

- Sửa mục của mình trực tiếp; sửa mục của người kia thì bật chế độ đề xuất (Suggesting).
- Quy ước viết: dùng "-", liệt kê bằng bullet, không trích mã commit.
- Số liệu RAG lấy từ `docs/experiment-results.md` mục 18-21.
- Nhận xét phản biện 24/11 (mã L, F, A và các Issue) là hai file PDF trong `docs-local/` của Hùng; Khoa chưa có thì xin Hùng gửi.

## Trạng thái ngày 14/12 (Hùng)
- **Đã xong:** mục 21 của experiment-results; phần A của Hùng trên Doc; các mục phần B của Hùng (tiền tệ, đầu đề phụ lục, "Ở đầu rẻ", bỏ nhóm tài liệu tiếng Việt rỗng, "Phụ lục 2"); vẽ Hình 4.6 và 4.11; chụp 4 ảnh UI.
- **Sơ đồ sửa được bằng draw.io:** `docs/figures/drawio/` (topology, Hình 4.6 bản ba tầng, Hình 4.11); ảnh PNG cùng tên ở `docs/figures/`. Bản đầu sinh bằng `experiments/analysis/make_drawio.py`; chạy lại script sẽ ghi đè chỉnh sửa tay.
- **Việc chụp ảnh UI chuyển sang Khoa** (5.1.8). `docs/figures/ui-*.png` là bản chụp nháp.
- **Còn lại của Hùng:** chèn vào Doc hình topology làm Hình 4.6 và Hình 4.11 mới; gán nhãn `manual_review.csv`; quyết đổi mặc định `structure-500` và cổng 0,67; chốt kiểu trích dẫn.
- **Chờ Khoa xong mới làm:** đọc chéo 4.4.4 và 5.4; đánh số lại trích dẫn (nếu đổi); mục lục, danh mục hình và bảng; xuất PDF soát bảng ngắt hàng.

## Bước 0 - Chuẩn bị (Hùng, làm trước vì Khoa cần số)
- Viết `docs/experiment-results.md` mục 21 (TASK-83) từ [TASK83_FINAL_REPORT.md](../../../TASK83_FINAL_REPORT.md). Đây là nguồn số liệu cho 5.4.2.
- Chốt cách viết TASK-83 trong Doc. Khuyến nghị: **báo đúng số** (thực nghiệm đã chạy theo bản đăng ký thì không giấu). Nêu kết quả tương đối, mức tuyệt đối thấp, nguyên nhân đã biết và chưa biết; câu "đang tối ưu" đặt ở 6.3/6.4.
- Quyết 2 việc ở sản phẩm: đổi mặc định sang `structure-500`, và đổi cổng từ 0,73 sang 0,67 theo luật. Doc phải ghi đúng trạng thái sau quyết định.
- Gán nhãn 30 câu `manual_review.csv` (bản đăng ký yêu cầu Hùng làm trước khi mở file judge). Nếu không kịp, Doc ghi "chưa có đánh giá bởi người".
- Gỡ file `docs/tasks/2026-12-07/bao-cao-tien-do-14-12.md` khỏi repo. Tạo `docs/tasks/2026-12-14/tasks.md` chứa bảng chia việc dưới đây, sửa dòng "tuần hiện tại" trong CLAUDE.md.

## Phần A - Cập nhật RAG (ưu tiên 1)

### Hùng (phần mình đã làm: H1-H5, TASK-76b áp dụng, ngưỡng, TASK-83)
- **4.4.4 (mục của Khoa, Hùng viết đoạn pipeline):**
  - Pipeline 8 module: thứ tự, tham số, luật thứ tự, backend trả 400 khi sai luật.
  - Chế độ "ưu tiên tài liệu": cổng liên quan, câu từ chối, gợi ý câu hỏi, module `web_search` (Tavily).
  - Bỏ câu "kéo thả … thuộc giai đoạn sau".
- **Cập nhật Hình 4.11** pipeline RAG theo pipeline module hiện tại.
- **4.3:** sửa "AI Service … hiện mới là khung" (F9). Thống nhất cách gọi Tailwind với Bảng 3.2 và 5.1.4 (F12): "Tailwind CSS 4 đã cài, giao diện chủ yếu dùng lớp CSS tự viết".
- **5.4.2, Hùng viết 2 tiểu mục:**
  - Hiệu chỉnh ngưỡng liên quan (experiment-results mục 20 + cổng top-1).
  - Đánh giá đầu-cuối TASK-83, kèm **bảng chỉ số chuẩn cho RAG** theo yêu cầu thầy: Context Recall, Context Precision, Answer F1, Exact Match, Negative Rejection, False Refusal, Faithfulness, Answer Relevancy. Mỗi chỉ số ghi đo gì, tính thế nào, đơn vị và chiều tốt, nguồn.
- **Tóm tắt (cùng Khoa), 1.5, 6.1 (Bảng 6.1 hàng RAG), 6.2, 6.3, 6.4:**
  - Đổi trạng thái đóng góp 2: đã có pipeline kéo thả, bộ nhớ ngắn hạn và dài hạn; chọn được chunking theo luật.
  - Thay câu "các cách chunking không phân biệt được".
  - Chuyển pipeline kéo thả và bộ nhớ ra khỏi 6.4. Chỉ để lại trực quan hóa vector/đồ thị, xếp hạng lại, các việc tối ưu sau TASK-83.
  - Thêm vào 6.3 các hạn chế TASK-83: từ chối nhầm 24-34%, khoảng 40% câu không có đáp án vẫn được trả lời, script dựng lại pipeline bằng Python, judge cùng họ model.
  - Đổi "dự kiến nộp ngày 27/11/2026" ở 1.5 (F8) thành ngày phiên bản thật.

### Khoa (phần mình đã làm: K1-K5, TASK-75/76/76b)
- **4.4.4 (chủ mục):**
  - Ghép đoạn pipeline của Hùng.
  - Thêm cách cắt `auto`.
  - Bộ nhớ ngắn hạn (cửa sổ + tóm tắt) và dài hạn (`user_agent_memories`).
  - File đính kèm của buyer cách ly theo hội thoại, xóa tài liệu.
- **5.1.6:** cập nhật trạng thái RAG. Cân nhắc tách thành mục "5.1.x Hiện thực nền tảng RAG" đặt cạnh Gateway, thay vì để trong "chức năng còn lại" (F11).
- **5.1.8:** tự chụp và thêm 4-5 hình UI mới (pipeline editor; chat có nguồn trích; chat bị từ chối kèm gợi ý và nút tìm web; file đính kèm và mục "agent nhớ gì về bạn"). Mỗi Hình 5.3-5.x có một câu dẫn riêng (F23). Ảnh chụp để một hình mỗi nửa trang cho dễ đọc (F24).
- **5.4.2 (chủ mục):**
  - Chia tiểu mục theo thứ tự thầy gợi ý: kho tri thức (vector/graph/lai) → index → chunking (TASK-76 rồi 76b) → ngưỡng (Hùng) → đầu-cuối (Hùng) → bảo mật.
  - Sửa câu kết luận chunking theo 76b.
  - Gộp 2 đoạn TASK-77b đang bị lặp.
- **5.4.1:**
  - Cập nhật số test: Java 296, ai-service 198, `e2e_test.sh` 123, workflow 43.
  - Bỏ câu "test cách ly kb_chunks … chưa có", vì 5.4.2 đã nói có. Thêm các test cách ly của bộ nhớ và file đính kèm.
  - Thêm 1-2 kịch bản RAG vào Bảng 5.3.
- **3.1.4:** thêm lý thuyết ngắn về bộ nhớ hội thoại và lọc theo ngưỡng liên quan, nếu chưa có.

## Phần B - Nhận xét phản biện còn tồn (đã kiểm từng cụm trên Doc hiện tại)

### Khoa (theo mục mình giữ)
- **L2 ở Tóm tắt, 1.5, 6.2 - tên đóng góp 1:** giữ cách gọi của thầy, thêm phần giải thích: "Mô hình routing và đánh giá routing để chọn mô hình (đánh giá ba routing proxy và chọn proxy tích hợp)". Hùng sửa 6.2 theo cùng cách viết.
- **L6 ở 1.1.2:** đổi "Không có khả năng …" (2 chỗ) thành "gặp khó khăn …".
- **L12 ở 2.1.1:** đổi "phía client" thành "phía máy khách".
- **L14:** bỏ dấu chấm cuối tiêu đề "2.3.2. Các nền tảng quốc tế."
- **L9 ở 3.6:** đổi "độ chính xác dưới 80%" thành "tỷ lệ đạt gộp dưới 80%". Rà lại cụm "khóa trước", "áp luật" (L10).
- **L17 ở 3.3.2:** viết lại câu "Đúng 3/4 vế, một vế lệch độ lớn". Chuyển phần diễn giải kết quả sang Chương 5 (F32).
- **L19 ở Bảng 3.5:** sửa định nghĩa p95.
- **F21:** sửa chỗ ngắt từ trong Bảng 3.5.
- **L18:** đổi "test qua", "Code viết ra" thành "vượt qua bộ kiểm thử", "mã nguồn sinh ra".
- **L23:** câu "Hệ quả của luật cần nói thẳng" và các chữ "trượt" ở 5.2.2 và 5.2.5.
- **F28:** đổi caption Hình 5.10 thành "Phân bố mô hình được chọn theo proxy trên 240 lượt". Cập nhật cả danh mục hình.
- **L22 ở 5.1.8:** câu "để tách việc ứng dụng với hiệu năng hiển thị".
- **L20 ở 5.4.1:** đổi "vertical".
- **F17-F20:** sửa bảng bị ngắt hàng qua trang. Kiểm ở bản xuất PDF; việc này không làm được qua API.
- **F7:** bổ sung danh mục viết tắt (RAG, RRF, HNSW, MMLU, GSM8K, IFEval, p95, TTFT).
- **Phụ lục A, B:** bỏ dấu chấm cuối tiêu đề nếu có.

### Hùng (theo mục mình giữ)
- **F31:** rút gọn tiêu đề 3.7. Cân nhắc đổi 5.1.2.1-5.1.2.4 thành tiêu đề đoạn in đậm.
- **L24 ở 5.2.6:** đổi "Ở đầu rẻ".
- **L32 toàn văn:** có 48 chỗ "$0,…" → "0,… USD". Thống nhất "VND".
- **L29, L30:** bỏ dấu chấm cuối tiêu đề Phụ lục E và F.
- **F40:** đổi "theo Phụ lục 2" thành tên văn bản quy định của trường.
- **F37:** xóa dòng "[Bổ sung nếu có]", hoặc thêm tài liệu tiếng Việt thật. Kiểm [38], [39].
- **F33:** chốt kiểu trích dẫn của trường. Nếu là IEEE thì đánh số lại theo thứ tự xuất hiện; làm cuối cùng.
- **F5:** giữ dấu chấm trống ở trang hội đồng nếu mẫu trường yêu cầu. Điền ngày ở Lời cảm ơn khi nộp.
- **Cuối cùng:** cập nhật mục lục, danh mục hình và danh mục bảng.

### Đã xử lý, không cần làm lại
L1, L3, L4, L13, L15, L21, L25-L28, F1-F3, F10, F13, F16, F34; ThesisForge #4, #6, #7, #9, #10, #11, #12 đã có câu chữ đúng.

**ThesisForge #2 (credit) và #3 (giữ chỗ credit):** Doc đã ghi rõ là hạn chế ở 4.4.2 và 6.3. Không sửa code trước bảo vệ; giữ nguyên.

## Thứ tự và mốc (đề xuất, Hùng chỉnh ngày)
1. **Hùng làm Bước 0** trong 1 ngày, vì Khoa cần mục 21 và ảnh.
2. **Phần A** làm song song 2 người. Khoa sửa mục của mình trực tiếp; sửa mục của người kia thì bật chế độ đề xuất (Suggesting).
3. **Phần B** làm sau, mỗi người theo danh sách của mình.
4. **Hai người đọc chéo:** Hùng đọc 4.4.4, 5.4; Khoa đọc Tóm tắt, 1.5, Chương 6. Sau đó cập nhật mục lục và danh mục, xuất PDF để soát lỗi ngắt bảng.

## Phần C - Tối ưu RAG (thêm 17/12)
Kế hoạch, chia việc và kết quả ở [RAG_evolve.md](../../../RAG_evolve.md): áp dụng Chain-of-Note, đo lại trên tập test mới. Phần A và B vẫn được ưu tiên trong tuần này.
