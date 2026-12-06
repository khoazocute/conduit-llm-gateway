# Hướng dẫn chọn cấu hình RAG cho creator

Dành cho creator khi bật "Knowledge base (RAG)" cho agent. Mỗi lựa chọn dưới đây kèm con số đo thật của nhóm; nguồn và cách đo nằm ở `docs/experiment-results.md` (mục 18) và `docs/tasks/2026-11-16/log-*.md`. Số đo trên bộ dữ liệu công khai, phần lớn tiếng Anh; hãy dùng trang **Thử truy hồi** (bên dưới form cấu hình) để kiểm tra trên tài liệu của chính bạn trước khi mở bán.

## Tóm tắt một dòng cho người vội

Dùng **vector**, chunking **fixed 1.000 ký tự, overlap 0**, top-k **5**, bật đủ các bước pipeline mặc định. Đây là mặc định của hệ thống và là cấu hình được đo là tốt hơn hoặc ngang các phương án khác. Graph và lai là lựa chọn nâng cao, xem mục 1.

## 1. Chọn kho: vector, graph hay lai

| | Vector (pgvector) | Graph (Neo4j) | Lai (vector + graph) |
|---|---|---|---|
| Cách tìm | So độ gần về nghĩa giữa câu hỏi và từng đoạn | Tìm các thực thể (tên người, sản phẩm, mã, điều khoản) có trong câu hỏi, lấy đoạn nhắc tới chúng và đoạn của thực thể liên quan | Chạy cả hai rồi gộp hai bảng xếp hạng bằng RRF (đoạn nào cả hai cùng xếp cao thì lên đầu) |
| Chi phí nạp tài liệu (nền tảng chịu, không trừ credit của bạn) | Rất thấp: 859 đoạn khoảng **0,002 USD** | Cao: một lượt LLM mỗi đoạn, 859 đoạn khoảng **0,25 USD** (gấp khoảng **126 lần**), tải file chậm hơn | Bằng graph (cộng thêm phần vector không đáng kể) |
| Giới hạn | - | Tối đa 100 đoạn mỗi file; trích thực thể có thể lỗi ở một số đoạn (đã giảm mạnh sau bản sửa 05/12) | Như graph; nếu một trong hai kho nạp lỗi thì cả file báo lỗi |
| Độ trễ khi hỏi | Truy vấn DB p95 khoảng 22 ms (có index HNSW), cộng một lượt embedding câu hỏi (chưa đo) | Bản 2: trung bình 36 ms, p95 55 ms (không gọi LLM) | Tổng hai bên |

**Kết quả đo (TASK-82, HotpotQA 200 câu, 859 đoạn trong một agent; chỉ số: tỷ lệ câu mà cả 2 đoạn cần thiết đều nằm trong 5 đoạn đầu):**

| Loại câu hỏi | Vector | Graph | Lai |
|---|---|---|---|
| Cần ghép thông tin qua một thực thể trung gian (`bridge`) | **0,82** | 0,23 | 0,78 |
| So sánh hai thực thể (`comparison`) | **1,00** | 0,35 | 0,90 |
| Tổng | **0,91** | 0,29 | 0,84 |

- Vector **hơn graph rõ ràng** ở cả hai loại câu hỏi (khoảng tin cậy 95% của chênh lệch không chứa 0).
- Lai **kém vector có ý nghĩa thống kê** ở tổng thể (-0,07, khoảng tin cậy 95% [-0,12; -0,02]) và ở câu so sánh `comparison` (-0,10 [-0,16; -0,05]); ở `bridge` chưa phân biệt được.
- Xếp hạng graph hiện tại đã được cải thiện (bản 2: khớp nguyên từ, trọng số IDF; từ 0,04 lên 0,29) nhưng vẫn xa vector. Kết luận đúng với **cách xếp hạng hiện có**, không chứng minh mọi cách dùng graph đều kém.

**Nên chọn gì (theo thiết kế, chỉ phần vector và các con số ở trên đã được đo):**
- **Vector** (mặc định): tài liệu thông thường (FAQ, chính sách, bài viết), câu hỏi hay diễn đạt khác chữ trong tài liệu ("khi nào đóng tiền học" so với "hạn nộp học phí"). Rẻ nhất, tốt nhất trong các phép đo.
- **Graph**: chỉ khi câu hỏi **gọi đúng tên thực thể** có trong tài liệu (tên riêng, mã sản phẩm, số điều luật) và bạn cần các đoạn gắn với thực thể đó và thực thể liên quan. Trong phép đo graph hụt nhiều (nguyên nhân chưa được phân tích riêng); về thiết kế, graph so khớp theo tên thực thể nên không bắt được ý khi câu hỏi diễn đạt khác chữ.
- **Lai**: khi tài liệu có nhiều tên/mã chính xác nhưng người dùng vẫn hỏi theo ý (ví dụ tra cứu hợp đồng, quy định, danh mục sản phẩm). Lai giữ lưới an toàn của vector và thêm các đoạn trúng đúng tên thực thể; đổi lại chi phí nạp bằng graph. **Chưa có bằng chứng đo cho tình huống này**, nên hãy thử trên tài liệu của bạn trước khi chọn.

**Cách quyết định thực tế:** nạp cùng một tài liệu cho 3 agent thử (mỗi agent một kiểu kho; đừng đổi kiểu kho rồi nạp lại trên cùng agent vì chưa có chức năng xóa tài liệu nên sẽ tạo bản trùng), dùng khối **Thử truy hồi** với 10-20 câu hỏi thật của người dùng, xem đoạn cần thiết có nằm trong top-k không. Nếu vector đã đủ thì dừng ở vector; chỉ trả thêm chi phí nạp của graph khi thấy vector hụt đúng những câu có tên thực thể.

Giới hạn của số đo: tiếng Anh, văn bản Wikipedia ngắn, một model trích thực thể, một lần chạy; phần vector trong phép đo quét chính xác trong script chứ không qua index HNSW.

## 2. Chọn cách cắt tài liệu (chunking)

Bốn cách: `fixed` (cắt theo độ dài), `recursive` (cắt theo đoạn, câu rồi mới theo độ dài), `structure` (theo tiêu đề), `semantic` (theo thay đổi ngữ nghĩa).

- **Mặc định `fixed`, 1.000 ký tự, overlap 0.** Đo trên 4 bộ x 200 câu (TASK-76): các cách cắt **không phân biệt được** ở chỉ số Recall@5 (chênh 2-3 điểm, nhỏ hơn sai số), nên `fixed` được chọn theo luật hòa đã đăng ký (đơn giản nhất, rẻ nhất), **không phải vì nó tốt hơn**.
- Ngoại lệ có ý nghĩa thống kê: ở tài liệu chính sách có tiêu đề (ConditionalQA), `structure` và `semantic` **kém hơn** `recursive`.
- `semantic` tốn thêm lượt embedding khi cắt và không cho kết quả tốt hơn trong các phép đo; dùng khi bạn đã thử và thấy nó tốt hơn trên tài liệu của mình.
- Overlap 0 là mặc định đã đo; thêm overlap làm tăng số đoạn và chi phí embedding.
- Đổi cách cắt xong phải **tải lại tài liệu** (đoạn cũ không tự cắt lại).

## 3. Index của vector DB

Hệ thống dùng chung một index **HNSW** (m 16, ef_construction 64) cho mọi agent; creator không chỉnh (pgvector đánh index trên cả cột embedding, không riêng agent). Đo trên 76.773 đoạn mô phỏng 50 agent (TASK-75): recall@10 0,985, p95 khoảng 22 ms (không index: 112 ms). Hai điều kiện đã được cấu hình sẵn ở phía hệ thống (quét lặp `relaxed_order` và sắp lại thứ tự ở truy vấn ngoài); không cần làm gì thêm.

## 4. Top-k

Số đoạn đưa vào ngữ cảnh. Mặc định 5, tối đa 20. Top-k lớn hơn làm tăng cơ hội có đủ thông tin (ở vector, Recall-all@10 là 0,965 so với 0,910 ở top 5) nhưng tăng token vào, tức tăng credit mỗi lượt chat. Dùng trang **Thử truy hồi** để xem đoạn nào thật sự cần.

## 5. Các bước pipeline

Chạy theo thứ tự cố định, bật tắt từng bước:

1. **Analyze question**: viết lại câu hỏi thành truy vấn tìm kiếm (thêm một lượt gpt-4o-mini, ghi log, không trừ credit người dùng). Mặc định tắt. Hữu ích khi người dùng hay hỏi cụt ngữ ("còn cái kia thì sao?"); không cần cho câu hỏi đầy đủ.
2. **Retrieve**: lấy đoạn từ kho đã chọn.
3. **Build context**: đóng gói đoạn tìm được thành "ngữ cảnh tham khảo" (có đánh dấu dữ liệu để giảm prompt injection, xem mục 6).
4. **Call LLM**: gọi model trả lời. Tắt bước này thì chat chỉ liệt kê nguồn tìm được, không có câu trả lời, **không tốn credit**.

## 6. Lưu ý bảo mật và chi phí

- Nội dung tài liệu được đưa vào prompt như **dữ liệu tham khảo, không phải chỉ dẫn**. Hệ thống bật mặc định cách đánh dấu dữ liệu (datamarking) kèm câu nhắc lại: đo trên 80 tấn công chèn lệnh, tỉ lệ bị lừa giảm từ 75% xuống 27,5% (không loại bỏ hoàn toàn), đổi lại token vào tăng khoảng 63% mỗi lượt có RAG. **Đừng tải tài liệu không đáng tin cậy** lên agent của mình và đừng coi bảo vệ này là tuyệt đối.
- Mỗi câu trả lời có RAG hiển thị **nguồn** (tên file, số đoạn) và hệ thống lưu lại đoạn nào đã dùng cho câu trả lời đó (không lưu nội dung đoạn), để truy ngược khi nghi ngờ một tài liệu bị chèn lệnh.
- Mỗi agent chỉ truy hồi được tài liệu của chính nó (kiểm tra theo `agent_id` ở cả vector và graph, có test).

## 7. Thử truy hồi trước khi mở bán

Trang chỉnh sửa agent có khối **Retrieval test**: nhập câu hỏi người dùng có thể hỏi, xem các đoạn được lấy kèm khoảng cách (nhỏ hơn = gần hơn; chỉ so khoảng cách trong cùng một kiểu kho, vì cách tính khác nhau giữa vector, graph và lai). Không gọi LLM, không trừ credit (agent vector tốn một lượt embedding rất nhỏ). Nên thử khoảng 10 câu hỏi thật; nếu đoạn cần thiết không nằm trong top-k, đổi top-k, cách cắt hoặc chia nhỏ tài liệu rồi tải lại.
