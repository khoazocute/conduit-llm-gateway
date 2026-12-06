# Bản đăng ký trước - TASK-76b: cỡ đoạn và cách cắt, đo theo lượng ngữ cảnh (Hùng soạn 04/12/2026)

**Khóa khi commit, trước khi gọi API có phí.** Giống TASK-76: sau khi thấy kết quả không đổi bộ dữ liệu, tham số, chỉ số hay luật chọn; kết quả báo đúng như ra, kể cả khi giả thuyết sai. Muốn lệch (vd. không tải được dữ liệu) thì ghi rõ lệch gì, vì sao, **trước** khi chạy phần bị ảnh hưởng.

TASK-76b là **nghiên cứu bổ sung**, không sửa TASK-76. Báo cáo trình bày cả hai: TASK-76 giữ nguyên kết quả đã khóa; TASK-76b trả lời câu hỏi mà TASK-76 chưa trả lời được.

## Vì sao làm

TASK-76 cho thấy 4 cách cắt không phân biệt được ở Recall@5 (50-81% số câu cho kết quả giống hệt nhau giữa 4 cách). Nguyên nhân là thiết kế, không phải lỗi:
- Cả 4 cách cùng nhắm khoảng 1.000 ký tự nên ranh giới đoạn gần trùng nhau.
- 200 câu mỗi bộ chỉ phát hiện chênh lệch từ khoảng 5 điểm.
- Recall@5 cố định số đoạn, nên có lợi cho cách tạo đoạn dài (`fixed`); kết quả theo ngân sách 5.000 ký tự đảo lại thứ tự.

Cho sản phẩm, quyết định thật là: **cỡ đoạn bao nhiêu và cắt kiểu nào**, khi lượng chữ đưa cho LLM là cố định (chi phí LLM tính theo lượng chữ).

## Thiết kế

**Yếu tố:** cách cắt {`fixed`, `recursive`, `structure`} × cỡ đoạn {300, 500, 1.000} ký tự = 9 cấu hình. `overlap` = 0 (TASK-76 cho thấy 150 không giúp). `structure` dùng `min_size` = 200. Bỏ `semantic`: tốn phí embedding lúc nạp mà TASK-76 không cho thấy hơn.

**Bộ dữ liệu và cỡ mẫu**

| Bộ | Câu | Lý do |
|---|---|---|
| Qasper | 400 | 200 câu đã dùng ở TASK-76 + 200 câu mới (seed 42, trong 1.147 câu hợp lệ còn lại) |
| ConditionalQA | 271 (tất cả) | Chỉ có 271 câu hợp lệ |
| MLQA-vi | 400 | 200 câu đã dùng + 200 câu mới (seed 42, trong 2.176 câu hợp lệ còn lại) |

- Bỏ Natural Questions: văn bản còn sót dòng mục lục (đã ghi ở TASK-76), nên không so cách cắt theo cấu trúc đúng nghĩa được.
- Bao gồm 200 câu đã dùng để cache embedding cấu hình 1.000 ký tự dùng lại được và so được với TASK-76.
- Chuẩn bị dữ liệu bằng `prepare_data.py` (thêm tham số số câu, giữ seed 42); các câu mới lấy bằng cùng bộ lọc.
- Mỗi câu hỏi tìm trong đoạn của **10 tài liệu** (tài liệu của chính câu hỏi + 9 tài liệu khác lấy từ mẫu, seed 42), truy hồi chính xác bằng cosine, không dùng index. Giống TASK-76.

**Quy tắc liên quan mới (chỉ dùng cho chỉ số theo ngân sách, ghi rõ khi báo cáo):** với ngân sách B ký tự, lấy các đoạn theo thứ hạng cho tới khi **tổng độ dài còn ≤ B** (luôn lấy ít nhất đoạn đầu tiên; dừng ở đoạn đầu tiên làm tổng vượt B). Một bằng chứng được tính là **tìm thấy** nếu **hợp các đoạn đã lấy** (cùng tài liệu) phủ ≥ 50% số ký tự của nó. Lý do thay quy tắc cũ ("một đoạn phải chứa ≥ 50%"): với đoạn 300 ký tự thì bằng chứng dài hơn 600 ký tự không thể trúng bằng một đoạn, làm lệch so sánh giữa các cỡ.

**Chỉ số** (tính từng câu rồi lấy trung bình)
- **Chính: Recall@2.000 ký tự** = tỷ lệ bằng chứng được tìm thấy khi đưa cho LLM tối đa 2.000 ký tự (khoảng 500 token).
- Phụ: Recall@1.000 ký tự, Recall@5.000 ký tự; Recall@5 và MRR@10 theo quy tắc cũ (để so với TASK-76); số đoạn mỗi tài liệu, độ dài đoạn trung bình, chi phí embedding mỗi cấu hình, độ trễ truy hồi (trung bình, p95).
- Nêu rõ khi báo cáo: ngân sách 2.000 ký tự là lượng ngữ cảnh nhỏ; sản phẩm thật có thể dùng nhiều hơn (đã có 5.000 ký tự).

**Phân tích**
1. Với mỗi bộ và mỗi cấu hình, tính chênh lệch Recall@2.000c so với `fixed` 1.000 (cấu hình mặc định hiện tại) bằng **bootstrap ghép cặp theo câu hỏi** (10.000 lần, seed 42), báo khoảng tin cậy 95%.
2. **Ảnh hưởng của cỡ đoạn:** trong từng cách cắt, so 300 và 500 với 1.000. **Ảnh hưởng của cách cắt:** trong từng cỡ, so `recursive` và `structure` với `fixed`.
3. So độ lớn hai ảnh hưởng: chênh lệch lớn nhất theo cỡ (cố định cách cắt) và chênh lệch lớn nhất theo cách cắt (cố định cỡ).
4. Hình: mỗi bộ một hình đường (trục x cỡ đoạn, trục y Recall@2.000c, mỗi cách cắt một đường, có khoảng tin cậy 95%).

**Luật đổi mặc định (chốt trước):** mặc định Conduit (đang là `fixed`, 1.000, overlap 0) chỉ đổi khi có một cấu hình khác `fixed` 1.000 **có Recall@2.000c cao hơn với khoảng tin cậy không chứa 0 ở ít nhất 2 trong 3 bộ** và không kém hơn có ý nghĩa ở bộ còn lại. Nhiều cấu hình đạt: chọn cấu hình có tổng chi phí embedding thấp nhất, rồi đơn giản nhất theo thứ tự `fixed` < `recursive` < `structure`. Không đạt: giữ mặc định hiện tại và báo "không phát hiện khác biệt".

**Giả thuyết** (ghi để kiểm, không đổi luật)
- H1: cỡ đoạn ảnh hưởng lớn hơn cách cắt (mục 3 của phân tích).
- H2: ở cỡ 300, `recursive` và `structure` hơn `fixed` (cắt giữa câu gây hại nhiều hơn khi đoạn nhỏ).
- H3: ở cỡ 1.000, ba cách cắt không khác nhau có ý nghĩa (nhất quán với TASK-76).

## Chi phí (D1) - xin Hùng duyệt sau khi đếm

- Ước thô 0,3-0,5 USD (9 cấu hình × 3 bộ; dùng lại cache embedding cấu hình 1.000 của 200 câu cũ; `recursive` và `structure` giống hệt nhau trên văn bản không có tiêu đề thì cache dùng chung đoạn trùng nội dung).
- **Khoa chạy `--embed count` (tiktoken, miễn phí) trước, gửi Hùng số token và chi phí thật. Chưa có xác nhận của Hùng thì chưa chạy `real`.**
- Tổng TASK-76 (0,454) + index FiQA (khoảng 0,19) + TASK-76b vượt trần 1 USD đã duyệt cho phần A + B, nên cần Hùng duyệt thêm một trần riêng cho TASK-76b.
- Luật giảm chi phí (chốt trước): đếm thật vượt trần được duyệt thì giữ cả 3 bộ và giảm Qasper và MLQA-vi từ 400 xuống 300 câu (200 cũ + 100 mới); vẫn vượt thì bỏ cỡ 500 (còn 300 và 1.000); vẫn vượt thì dừng và hỏi Hùng.
- Vài request đầu mà lỗi nhiều thì dừng ngay. Lưu kết quả thô ngay; lỗi giữa chừng chỉ chạy lại phần lỗi (cache).

## Hạn chế đã biết (ghi vào báo cáo)

- Ba bộ, một mô hình embedding, một lần chạy mỗi cấu hình.
- MLQA-vi: câu hỏi do người dịch từ tiếng Anh; các đoạn trong một bài không liền nhau.
- Ngân sách theo ký tự: 1.000 ký tự tiếng Việt nhiều token hơn 1.000 ký tự tiếng Anh; so giữa hai ngôn ngữ phải lưu ý.
- Recall@ngân sách đo "tìm được bằng chứng", chưa phải "LLM trả lời đúng hơn".
- Quy tắc liên quan mới (hợp các đoạn) khác quy tắc TASK-76; chỉ so giữa các cấu hình trong TASK-76b, không so trực tiếp con số tuyệt đối với TASK-76.

## Đầu ra

`experiments/rag/results/chunking-size-<thời điểm>/` (`summary.csv`, `per_question.csv`, `decision.json`, `run_info.json`), hình đường, và bảng kết quả trong `log-khoa.md` theo cùng khung bảng đã dùng ở TASK-76 (định nghĩa chỉ số, kết quả theo từng bộ, áp luật, giả thuyết, chi phí thực). Số liệu thô là nguồn duy nhất.
