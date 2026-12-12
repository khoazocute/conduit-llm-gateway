# RAG Debate - phản biện các đề xuất cải tiến

- Ngày: 12/12/2026. Bằng chứng nội bộ: [RAG_AUDIT.md](RAG_AUDIT.md).
- "Paper báo cáo" = số đo của tác giả trên dữ liệu và model của họ. **Không phải** lời hứa cho Conduit.
- "Giả thuyết" = kỳ vọng của mình, chưa kiểm.
- Độ phức tạp: S (dưới 1 ngày), M (vài ngày), L (trên một tuần hoặc thêm hạ tầng).

## 0. Đề xuất ngoài danh sách: sửa bộ lọc liên quan

Danh sách gốc toàn là thêm thành phần. Lỗi đo được lớn nhất lại nằm ở một thành phần đã có (audit F1), nên tôi đưa lên đầu.

- **Ủng hộ:** -0,182 Evidence Recall trên MLQA đúng tài liệu, lớn hơn mức tăng thăm dò của BM25 (+0,102, đo ở chế độ pool). Sửa bằng một hằng số hoặc vài dòng code.
- **Phản đối:** bộ lọc là thứ giữ hành vi "không trả lời ngoài tài liệu". Nới ra là tăng rủi ro trả lời bằng đoạn không liên quan. Chọn 0,73 sau khi đã nhìn dữ liệu là chỉnh theo dev.
- **Trả lời:** có hai cách nới khác nhau.
  - **Cổng top-1:** dùng ngưỡng chỉ để quyết định từ chối hay không, còn đã qua thì giữ đủ top-k. Tập câu bị từ chối **giống hệt** hiện tại. Đo được: MLQA đúng tài liệu 0,708 → 0,750; pool 0,672 → 0,703.
  - **Nâng ngưỡng:** giảm từ chối oan. Đo trên câu lạc chủ đề đã lưu:

| Ngưỡng | Loại câu lạc chủ đề khác ngôn ngữ | Cùng ngôn ngữ |
|---|---|---|
| 0,67 | 99,8% | 99,1% |
| 0,69 | 99,5% | 98,8% |
| 0,71 | 99,3% | 97,9% |
| 0,73 | 98,7% | 97,2% |
| 0,75 | 97,5% | 94,0% |

- **Phản biện tiếp:** câu lạc chủ đề ở đây lạc hẳn sang bộ dữ liệu khác. Câu **cùng chủ đề nhưng không có đáp án** thì ngưỡng nào cũng không bắt được; phải dựa vào prompt. Đúng, và điều đó cũng có nghĩa giữ 0,67 chặt không bảo vệ được trường hợp đó.
- **Đo cả hai cách ở 0,73** (dev, top 5, Evidence Recall):

| Phương án | MLQA đúng tài liệu | MLQA từ chối oan | Qasper đúng tài liệu | ConditionalQA đúng tài liệu |
|---|---|---|---|---|
| Không lọc | 0,890 | 0% | 0,623 | 0,907 |
| Từng đoạn 0,67 (hiện tại) | 0,708 | 15,5% | 0,495 | 0,835 |
| Cổng top-1 0,67 | 0,750 | 15,5% | 0,551 | 0,853 |
| Từng đoạn 0,73 | 0,820 | 5,5% | 0,572 | 0,875 |
| Cổng top-1 0,73 | 0,840 | 5,5% | 0,598 | 0,889 |

  Ứng viên hợp lý nhất là cổng top-1 0,73 (còn loại 98,7% / 97,2% câu lạc chủ đề), nhưng phải xác nhận trên test.
- **Lợi ích kỳ vọng:** đo được trên dev (ở trên); trên test là giả thuyết.
- **Độ phức tạp:** S. **Chi phí chạy:** thêm vài trăm token ngữ cảnh ở lượt trước đây bị cắt đoạn.
- **Cách hỏng:** trả lời bằng đoạn yếu; tăng bề mặt injection; ngưỡng lệch khi đổi cách cắt.
- **Chỉ số:** tỷ lệ từ chối oan và Evidence Recall (cả hai chế độ), tỷ lệ loại câu lạc chủ đề, Negative Rejection đầu-cuối.
- **Kill criterion:** loại câu lạc chủ đề dưới 97% ở bất kỳ mức nào, hoặc Negative Rejection đầu-cuối giảm quá 5 điểm.
- **Phán quyết: làm ngay** (thí nghiệm 0 USD rồi sửa).

## 1. Đánh giá đầu-cuối (câu trả lời, nguồn, faithfulness)

- **Ủng hộ:** mọi quyết định hiện dựa trên recall. Người dùng thấy câu trả lời, không thấy recall. Đã có bản đăng ký trước (TASK-83).
- **Phản đối:** tốn khoảng 1,85 USD; một model, một lần chạy; F1 token trên câu trả lời tự do rất thấp và nhiễu; faithfulness do LLM cùng họ chấm là thiên vị; script hiện không giống sản phẩm (audit F4).
- **Trả lời:** các hạn chế đúng nhưng không thay thế được việc không có số. Sửa script trước; thêm kiểm tay 30 câu cho faithfulness.
- **Phản biện tiếp:** sửa prompt sau khi đăng ký là đổi thiết kế. Được phép nếu ghi sửa đổi **trước** khi chạy, đúng như cách làm với Design Y.
- **Lợi ích:** có số cho báo cáo và lưới chặn hồi quy. Không làm hệ thống tốt lên.
- **Bằng chứng:** RAGAS (Es và cộng sự, EACL 2024 demo), RGB (Chen và cộng sự, AAAI 2024).
- **Độ phức tạp:** S-M. **Chi phí:** khoảng 1,85 USD, trần 2,50.
- **Cách hỏng:** đo sai đường đi; giám khảo LLM dễ dãi; so chênh lệch nhỏ với cỡ mẫu 400.
- **Chỉ số:** Answer F1 (quyết định), Negative Rejection, từ chối oan, faithfulness.
- **Kill criterion:** không áp dụng. Nếu chi phí đếm trước vượt trần thì dừng.
- **Phán quyết: làm ngay.**

## 2. Hybrid dense + BM25 + RRF

- **Ủng hộ:** thăm dò MLQA +0,102 [0,065; 0,140]. Bắt được tên riêng, mã số, từ hiếm. BEIR (Thakur và cộng sự, NeurIPS 2021) báo BM25 là baseline bền và dense có thể thua rõ. `RrfFusion` đã có sẵn. Không tốn LLM.
- **Phản đối:**
  - Ở hai bộ tiếng Anh, khoảng tin cậy chứa 0; BM25 đơn lẻ còn thua dense.
  - MLQA thiên lệch trùng từ, nên +0,10 có thể là thổi phồng.
  - Riêng đổi cách cắt (structure-300) đã đưa MLQA lên 0,89. Chưa biết BM25 còn thêm gì.
  - **PostgreSQL không có BM25 sẵn.** Tài liệu chính thức ghi hàm xếp hạng "do not use any global information", tức không có IDF toàn cục ([textsearch-controls](https://www.postgresql.org/docs/current/textsearch-controls.html)). `pg_search` của ParadeDB là AGPL ([PGXN](https://pgxn.org/dist/pg_search/)).
  - Cấu hình `simple` tách theo khoảng trắng, không ghép từ tiếng Việt.
- **Trả lời:** RRF không thua dense có ý nghĩa ở bộ nào, nên rủi ro thấp. Cái cần kiểm là bản cài **thật** trên PostgreSQL có giữ được mức tăng của BM25 thật không.
- **Phản biện tiếp:** nếu chỉ BM25 thật mới hiệu quả thì phải thêm extension vào image database, đổi độ phức tạp từ S-M lên L. Khi đó không đáng trong phạm vi khóa luận.
- **Lợi ích:** đo được trên dev cho MLQA; giả thuyết với bản PostgreSQL.
- **Bằng chứng ngoài:** RRF của Cormack, Clarke, Büttcher ([SIGIR 2009](https://research.google/pubs/pub36196/)). Lựa chọn BM25 khác: `pg_textsearch` ([thông báo](https://www.postgresql.org/about/news/pg_textsearch-v10-3264)), chưa kiểm khả năng cài.
- **Độ phức tạp:** M. **Chi phí chạy:** một truy vấn SQL thêm; chỉ mục GIN tốn đĩa.
- **Cách hỏng:** đoạn chỉ khớp từ chen chỗ đoạn đúng nghĩa; truy vấn AND mặc định (`plainto_tsquery`) không khớp gì với câu hỏi dài, phải dùng OR; xung đột với `filter_relevance` nếu đoạn lexical không có cosine; nhánh mới quên lọc tenant.
- **Chỉ số:** Evidence Recall@2000c và @5000c, MRR@10, p95.
- **Kill criterion:** cận dưới chênh lệch trên MLQA test ≤ 0 với cấu hình cắt tốt nhất, hoặc bất kỳ bộ nào kém có ý nghĩa, hoặc p95 truy hồi tăng quá 50 ms.
- **Phán quyết: thí nghiệm sau** (ưu tiên đầu trong nhóm thí nghiệm).

## 3. Cross-encoder reranking

- **Ủng hộ:** BEIR báo reranking cho kết quả zero-shot tốt nhất trung bình. `bge-reranker-v2-m3` đa ngôn ngữ, Apache-2.0 ([thẻ model](https://huggingface.co/BAAI/bge-reranker-v2-m3)).
- **Phản đối:**
  - Khoảng 568 triệu tham số, file khoảng 2,27 GB. Máy dev lúc đo chỉ còn khoảng 750 MB RAM trống.
  - Cùng nguồn BEIR: chi phí tính toán cao.
  - Chưa có số nào cho tiếng Việt trên dữ liệu của mình.
  - Chỉ xếp lại ứng viên đã lấy; câu hỏi không nhắc tên tài liệu thì vẫn chịu.
  - Thêm một dịch vụ phải deploy, trong khi chi phí hosting còn chưa chốt (D17).
- **Trả lời:** có thể đo offline trên GPU thuê hoặc Colab mà không deploy.
- **Phản biện tiếp:** đo được offline nhưng không đưa vào sản phẩm được thì không phục vụ đóng góp nào. API reranker trả phí thì thêm nhà cung cấp và phải quy đổi credit.
- **Lợi ích:** giả thuyết hoàn toàn.
- **Độ phức tạp:** L. **Chi phí chạy:** CPU/RAM hoặc phí API mỗi lượt; độ trễ tăng theo số ứng viên.
- **Cách hỏng:** quá thời gian chờ, hết RAM, điểm số khác thang làm hỏng ngưỡng.
- **Chỉ số:** nDCG không tính được (không có nhãn phân mức); dùng MRR@10, Recall@2000c, p95.
- **Kill criterion:** tăng Recall@2000c dưới 0,03 sau khi đã có E1 và E3, hoặc p95 thêm quá 500 ms trên phần cứng deploy.
- **Phán quyết: hoãn.**

## 4a. Tài liệu dài: tiêu đề mục, parent/child

- **Ủng hộ:** ai-service đã tính `heading_path` và offset rồi bỏ (audit F3). Phần "trong tài liệu" còn dư địa: Qasper đúng tài liệu 0,623. Tiêu đề tài liệu ghép vào đoạn còn nhắm thẳng lỗi nhầm tài liệu (F6). Parent/child cho đoạn tìm nhỏ, đoạn đọc lớn.
- **Phản đối:**
  - PDF qua `pypdf` mất cấu trúc tiêu đề, nên `heading_path` hay rỗng đúng ở loại file người dùng tải lên nhiều nhất.
  - Phải nạp lại toàn bộ tài liệu cũ.
  - Parent/child giảm số tài liệu khác nhau trong ngữ cảnh khi ngân sách cố định.
  - Câu hỏi Qasper thiếu tên bài thì ghép tiêu đề vào đoạn cũng không giúp.
- **Trả lời:** khi không có tiêu đề mục thì tên file vẫn ghép được. Đo offline trước, chưa cần nạp lại gì.
- **Phản biện tiếp:** đo trên văn bản dataset sạch sẽ cho kết quả lạc quan hơn PDF thật. Đúng, phải ghi là hạn chế.
- **Lợi ích:** giả thuyết. **Độ phức tạp:** M. **Chi phí chạy:** thêm token embedding lúc nạp; parent/child thêm cột hoặc bảng.
- **Cách hỏng:** tiêu đề nhiễu kéo mọi đoạn một file lại gần nhau; cửa sổ cha trùng nhau phí ngân sách.
- **Chỉ số:** Evidence Recall cả hai chế độ, tỷ lệ ký tự hữu ích.
- **Kill criterion:** không tăng có ý nghĩa ở chế độ nào, hoặc tỷ lệ ký tự hữu ích giảm quá 20%.
- **Phán quyết: thí nghiệm sau.**

Về LongRAG: có hai paper trùng tên. Bản ở EMNLP 2024 của Zhao và cộng sự ([2024.emnlp-main.1259](https://aclanthology.org/2024.emnlp-main.1259/)) khác bản arXiv 2406.15319 của Jiang. Cả hai đều dựa trên ngữ cảnh dài hơn, tức tốn credit mỗi lượt cao hơn; không lấy làm việc riêng.

## 4b. RAPTOR

- **Ủng hộ:** cây tóm tắt trả lời được câu cần tổng hợp toàn tài liệu; có đánh giá trên QASPER ([arXiv 2401.18059](https://arxiv.org/abs/2401.18059), ICLR 2024).
- **Phản đối:**
  - Paper báo trên QASPER hơn DPR 1,8 / 2,7 / 4,5 điểm F1 (GPT-3 / GPT-4 / UnifiedQA); với bộ truy hồi SBERT gần như không đổi (36,70 so với 36,23).
  - Tốn LLM lúc nạp, creator phải trả.
  - Xóa hoặc sửa file phải dựng lại cây; tóm tắt cũ có thể giữ nội dung đã xóa, vi phạm ràng buộc.
  - Tóm tắt có thể bịa, và không trích dẫn được về đoạn gốc.
- **Trả lời:** hữu ích cho câu "tóm tắt tài liệu này".
- **Phản biện tiếp:** chưa có dữ liệu nào cho thấy đó là lỗi của Conduit, và không bộ đề hiện tại nào đo được.
- **Độ phức tạp:** L. **Kill criterion** nếu có ngày làm: không hơn parent/child ít nhất 0,05 Answer F1.
- **Phán quyết: bác.**

## 5. Tách câu hỏi có điều kiện

- **Ủng hộ:** Self-Ask ([arXiv 2210.03350](https://arxiv.org/abs/2210.03350)) và IRCoT ([arXiv 2212.10509](https://arxiv.org/abs/2212.10509)) báo lợi ích trên câu nhiều bước. (Đã kiểm nội dung, chưa xác nhận venue.)
- **Phản đối:** MLQA 100% câu một bằng chứng, Qasper 71%. HotpotQA vector đã đạt Recall-all@5 0,910 (TASK-82). Thêm ít nhất một lượt LLM mỗi câu, tăng credit và độ trễ. Phân loại "câu nào cần tách" là một nguồn lỗi nữa.
- **Trả lời:** chỉ bật cho câu cần.
- **Phản biện tiếp:** "cần" do ai quyết? Luật từ khóa thì giòn; LLM thì tốn đúng lượt muốn tiết kiệm. Nhu cầu gần thực tế hơn là viết lại câu hỏi nối tiếp (F5d), và module `rewrite_query` đã có.
- **Độ phức tạp:** M. **Chi phí:** 1-3 lượt LLM thêm và nhiều lượt embedding.
- **Cách hỏng:** câu phụ lệch ý, gộp ngữ cảnh vượt ngân sách.
- **Chỉ số:** tỷ lệ phủ đủ bằng chứng trên HotpotQA loại bridge, token mỗi lượt.
- **Kill criterion:** tăng phủ đủ dưới 0,05 hoặc token mỗi lượt tăng quá 50%.
- **Phán quyết: hoãn.**

## 6. Ý tưởng khác đã xét

| Đề xuất | Lý do | Phán quyết |
|---|---|---|
| `text-embedding-3-large` cắt `dimensions=1536` | Không đổi schema; 3072 chiều không lập được HNSW kiểu `vector` (giới hạn 2.000, [pgvector](https://github.com/pgvector/pgvector)). Là đối chứng "đổi model có hơn thêm thành phần không". Đắt hơn khi nạp, phải nạp lại | Thí nghiệm sau |
| Late chunking ([arXiv 2409.04701](https://arxiv.org/abs/2409.04701), preprint) | API embedding đang dùng không trả vector theo token | Bác |
| ColBERTv2 ([NAACL 2022](https://aclanthology.org/2022.naacl-main.272/)) | Đổi cách lưu và chỉ mục | Bác |
| Self-RAG ([arXiv 2310.11511](https://arxiv.org/abs/2310.11511)) | Cần model huấn luyện riêng, trái hướng đề tài | Bác |
| Sắp lại thứ tự ngữ cảnh ([Lost in the Middle](https://aclanthology.org/2024.tacl-1.9/), TACL 2024) | Chỉ có 5 đoạn; paper đo ngữ cảnh dài hơn nhiều | Bác lúc này |
| Tinh chỉnh HNSW | Không phải nút thắt (F7) | Bác |

## Bảng quyết định

| Đề xuất | implement now | experiment later | reject / defer |
|---|---|---|---|
| Sửa bộ lọc liên quan (0) | ✔ | | |
| Đánh giá đầu-cuối (1) | ✔ | | |
| BM25 / full-text + RRF (2) | | ✔ | |
| Tiêu đề mục, parent/child (4a) | | ✔ | |
| Embedding 3-large @1536 | | ✔ | |
| Cross-encoder (3) | | | defer |
| Tách câu hỏi (5) | | | defer |
| RAPTOR (4b) | | | reject |
| Late chunking, ColBERTv2, Self-RAG | | | reject |
| Sắp lại ngữ cảnh, tinh chỉnh HNSW | | | reject |

"Implement now" nghĩa là làm ngay **sau khi Hùng duyệt**; đợt review này không sửa code.
