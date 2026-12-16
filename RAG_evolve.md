# RAG evolve - kế hoạch nâng chất lượng RAG trước ngày bảo vệ

Lập ngày 17/12/2026. Người viết: Hùng. Người cùng làm: Khoa. Đây là tài liệu chính của phase này; kết quả điền dần vào mục 9.

## 1. Mục tiêu

- Ngày bảo vệ (khoảng 2-3 tuần nữa) có bộ chỉ số RAG tốt nhất trong khả năng, đo trên đúng sản phẩm.
- Cách làm: áp dụng phương pháp của **một paper** (Chain-of-Note), đóng gói thành tùy chọn trong pipeline.
- Điểm mới của đề tài vẫn là **creator tự lắp pipeline RAG**. Paper cung cấp thêm một lựa chọn có căn cứ cho pipeline, không thay điểm mới đó.
- Sau phần RAG mới làm giao diện kéo thả kiểu n8n.

## 2. Hiện trạng sau TASK-83

Nguồn: [TASK83_FINAL_REPORT.md](TASK83_FINAL_REPORT.md), chỉ đo kho vector, 400 câu có đáp án và 79 câu không có đáp án.

| Chỉ số (`structure-500`) | Giá trị |
|---|---|
| Answer F1 (gộp) | 0,215 (`fixed-1000`: 0,187) |
| Exact Match (gộp) | 0,2% |
| Context Recall | 0,620 (Qasper 0,364, MLQA 0,875) |
| False Refusal - từ chối nhầm (gộp) | 25,0% (các cấu hình: 23,8-34,2%) |
| Negative Rejection (79 câu) | 54,4% (`fixed-1000`: 62,0%) |
| Faithfulness (judge) | 0,882 |
| Answer Relevancy (judge) | 0,586 |

- **Lỗi lớn nhất là từ chối nhầm.** Ví dụ ở cấu hình `fixed-1000`: 32 câu MLQA và 10 câu Qasper bị từ chối dù ngữ cảnh đã đủ bằng chứng. Lỗi này nằm ở bước sinh câu trả lời. Nguyên nhân chưa kiểm: đánh dấu `ˆ`, lời dặn trong prompt, hoặc model.
- Sản phẩm đã đổi mặc định sang `structure-500`, ngân sách 5.000 ký tự, cổng liên quan 0,67 (commit `922e367`).
- **Cấu hình sản phẩm hiện tại (`structure-500` + cổng 0,67) chưa được đo đầu-cuối.** TASK-83 chỉ thử cổng 0,67 trên `fixed-1000`. Phải đo cấu hình này trước, làm mốc so sánh.

## 3. Vì sao chọn một paper thay vì trộn nhiều

- Mức tăng thường không cộng dồn: hai kỹ thuật cùng sửa một điểm yếu thì phần lợi chồng nhau.
- Có kỹ thuật kéo ngược chiều nhau: ép từ chối nhiều hơn thì Negative Rejection tăng nhưng từ chối nhầm cũng có thể tăng.
- Số trong paper đo trên dữ liệu và model khác, không chuyển thẳng sang đây được. Phải đo lại.
- Tiết kiệm tiền API và thời gian, vì còn phải sửa bản nháp, làm UI và kiểm thử.

Không bảo đảm trước rằng kết quả sẽ tốt hơn. Thứ bảo đảm được: chỉ giữ thay đổi có số chứng minh, và kết luận được xác nhận một lần trên tập test mới.

## 4. Paper chính: Chain-of-Note

- **Trích dẫn:** Wenhao Yu, Hongming Zhang, Xiaoman Pan, Peixin Cao, Kaixin Ma, Jian Li, Hongwei Wang, Dong Yu. "Chain-of-Note: Enhancing Robustness in Retrieval-Augmented Language Models". EMNLP 2024, tr. 14672-14685. [ACL Anthology](https://aclanthology.org/2024.emnlp-main.813), [arXiv:2311.09210](https://arxiv.org/abs/2311.09210).
- **Ý tưởng:** trước khi trả lời, model viết ghi chú ngắn cho từng đoạn trích (có liên quan không, có đáp án không). Sau đó mới trả lời, hoặc từ chối khi không đoạn nào có đáp án.
- **Vì sao chọn:** paper nhắm đúng hai điểm yếu của hệ thống - ngữ cảnh nhiễu và câu hỏi không có đáp án trong tài liệu. Chỉ đổi bước sinh câu trả lời, không cần thêm thư viện hay nạp lại tài liệu.
- **Khác bản gốc:** bản gốc huấn luyện (fine-tune) model để viết ghi chú. Ở đây dùng prompting trên `gpt-4o-mini`. Vì vậy báo cáo ghi "áp dụng phương pháp Chain-of-Note, biến thể prompting", **không ghi "tái hiện"**.
- **Đưa vào sản phẩm:** tham số `answer_style: direct | chain_of_note` của module `call_llm`.
- **Việc phải lo khi làm:**
  - Ghi chú không được hiện cho người dùng: cắt trong `AnswerContract.java` và `resolve_answer` của script Python, có ca kiểm thử chung.
  - Ghi chú làm tăng token đầu ra, tức tăng phí trừ vào credit của người dùng và tăng độ trễ. Đo và báo cả hai.
  - Câu trả lời dài hơn có thể bị cắt ở `max_tokens` và mất dòng `STATUS`. Kiểm trường hợp này.

## 5. Paper dự phòng: RankGPT

- **Trích dẫn:** Weiwei Sun, Lingyong Yan, Xinyu Ma, Shuaiqiang Wang, Pengjie Ren, Zhumin Chen, Dawei Yin, Zhaochun Ren. "Is ChatGPT Good at Search? Investigating Large Language Models as Re-Ranking Agents". EMNLP 2023. [arXiv:2304.09542](https://arxiv.org/abs/2304.09542).
- **Ý tưởng:** dùng LLM sắp lại thứ tự các đoạn truy hồi được.
- **Chỉ làm khi:** Chain-of-Note không đạt luật giữ, hoặc đã đạt và còn thời gian, để nâng Context Recall của Qasper.
- **Cách làm:** lấy 20 đoạn đầu theo dense, `gpt-4o-mini` sắp lại, rồi lấp ngân sách 5.000 ký tự. Đo truy hồi trước (`experiments/rag/eval_retrieval_combo.py`), đạt mới đo đầu-cuối.
- **Đưa vào sản phẩm:** module `rerank` nằm giữa `retrieve` và `filter_relevance`.

## 6. Lộ trình và luật quyết định

Thêm dần từng bước. Mỗi bước **ghi luật vào log trước khi chạy**, so với bước ngay trước nó.

- **Giữ khi:** cận dưới khoảng tin cậy 95% (bootstrap ghép cặp) của chênh Answer F1 lớn hơn 0, hoặc Negative Rejection tăng ít nhất 5 điểm phần trăm.
- **Bỏ khi:** Answer F1, Negative Rejection hoặc False Refusal kém đi có ý nghĩa.
- Sàng lọc trên 100 câu mỗi bộ; qua sàng lọc mới chạy đủ tập dev kèm judge.
- Chuỗi các bước chính là bảng ablation đưa vào báo cáo.

| Bước | Việc | Người | Tiền dự kiến |
|---|---|---|---|
| 0a | Đo mốc đúng sản phẩm: `structure-500` + cổng 0,67 (phần lớn câu trả lời lấy từ cache) | Hùng | nhỏ |
| 0b | Dọn prompt, mỗi lần một thay đổi: bỏ `ˆ`, bỏ "ngắn gọn" ở lượt system, nới `ANSWER_CONTRACT`. Nếu bỏ `ˆ` thì đo lại TASK-77b (prompt injection) | Hùng | ~0,3 USD |
| 1 | Chain-of-Note | Hùng | ~0,6 USD |
| 2 | RankGPT (chỉ khi cần) | Khoa | ~0,6 USD |

## 7. Dữ liệu và test cuối

- **Dev đầu-cuối:** `experiments/rag/data/prepared-83`. Tập này đã xem kết quả nên từ nay chỉ dùng làm dev.
- **Dev truy hồi (RankGPT):** `experiments/rag/data/prepared-76b`.
- **Test cuối, tập mới:** `prepare_final.py` chép logic của `prepare_task83.py`, loại mọi qid đã dùng ở TASK-76, 76b và 83.
  - MLQA tiếng Việt 200 câu, Qasper có đáp án 200 câu, Qasper không có đáp án khoảng 80-100 câu.
  - Thiếu câu Qasper thì tải thêm tập dev v0.3 của Qasper (AllenAI).
  - Chỉ chạy **một lần**. Không dùng để chỉnh bất cứ gì.
- **Cách chạy test cuối:** qua backend Java (tạo agent, nạp tài liệu, chat qua API), để số đo là của sản phẩm, không phải của bản Python dựng lại. Thử 5 câu trước.
- **So 2 cấu hình:** mặc định hiện tại và pipeline mới. Ghi bản đăng ký trước khi chạy.

**Chỉ số báo cáo**

| Chỉ số | Đo cái gì | Chiều tốt |
|---|---|---|
| Context Recall | Bằng chứng chuẩn có nằm trong ngữ cảnh gửi đi không | cao |
| Context Precision | Tỷ lệ đoạn gửi đi có chứa bằng chứng | cao |
| Answer F1 | Độ trùng từ giữa câu trả lời và đáp án chuẩn | cao |
| Exact Match | Câu trả lời khớp hoàn toàn đáp án chuẩn | cao |
| Negative Rejection | Từ chối đúng câu không có đáp án | cao |
| False Refusal | Từ chối nhầm câu có đáp án | thấp |
| Faithfulness | Câu trả lời có dựa trên ngữ cảnh không (LLM chấm) | cao |
| Answer Relevancy | Câu trả lời có đúng trọng tâm câu hỏi không (LLM chấm) | cao |

Nguồn định nghĩa: Faithfulness và Answer Relevancy theo RAGAS (Es, James, Espinosa-Anke, Schockaert, EACL 2024, [arXiv:2309.15217](https://arxiv.org/abs/2309.15217)); Negative Rejection theo RGB (Chen, Lin, Han, Sun, AAAI 2024, [arXiv:2309.01431](https://arxiv.org/abs/2309.01431)). Cách tính cụ thể trong dự án xem `TASK83_FINAL_REPORT.md`.

## 8. Đã cân nhắc, không chọn

| Phương pháp | Paper | Lý do không chọn lúc này |
|---|---|---|
| HyDE - sinh đoạn trả lời giả rồi đem đi tìm | Gao, Ma, Lin, Callan, ACL 2023, [arXiv:2212.10496](https://arxiv.org/abs/2212.10496) | Sửa phần truy hồi, không sửa lỗi lớn nhất (từ chối nhầm) |
| CRAG - chấm ngữ cảnh rồi sửa hoặc tìm web | Yan, Gu, Zhu, Ling, [arXiv:2401.15884](https://arxiv.org/abs/2401.15884) | Bản gốc dùng bộ chấm huấn luyện riêng; không nhắm việc từ chối khi đã có đáp án |
| Contextual Retrieval - thêm ngữ cảnh cho từng đoạn trước khi embed | Anthropic, 09/2024, [bài kỹ thuật](https://www.anthropic.com/engineering/contextual-retrieval) (không bình duyệt) | Tốn tiền khi nạp tài liệu; chỉ sửa phần truy hồi |
| Self-RAG | Asai và cs., ICLR 2024, [arXiv:2310.11511](https://arxiv.org/abs/2310.11511) | Cần model huấn luyện riêng |
| ColBERT | Khattab, Zaharia, SIGIR 2020, [arXiv:2004.12832](https://arxiv.org/abs/2004.12832) | Cần model và hạ tầng chỉ mục riêng |
| RAPTOR - cây tóm tắt | Sarthi và cs., ICLR 2024, [arXiv:2401.18059](https://arxiv.org/abs/2401.18059) | Trả về bản tóm tắt nên không đo được bằng chỉ số truy hồi đang dùng |
| GraphRAG | Edge và cs., [arXiv:2404.16130](https://arxiv.org/abs/2404.16130) | Nhắm câu hỏi tổng hợp toàn kho; tốn nhiều lượt gọi; kho đồ thị hiện tại thua vector xa |
| BM25 + RRF (tìm lai) | Cormack, Clarke, Büttcher, SIGIR 2009 | Đã thử ngày 12/12 trên tập dev: không thêm gì cho `structure-500` |

## 9. Kết quả

Chưa chạy bước nào.

| Bước | Ngày | Thư mục kết quả | Answer F1 | False Refusal | Negative Rejection | Giữ hay bỏ | Chi phí thật |
|---|---|---|---|---|---|---|---|
| 0a | | | | | | | |
| 0b | | | | | | | |
| 1 | | | | | | | |
| 2 | | | | | | | |
| Test cuối | | | | | | | |

## 10. Lịch và chia việc

| Thời gian | Hùng | Khoa |
|---|---|---|
| Tuần 1 | Bước 0a, 0b, sàng lọc Chain-of-Note | Bốc tập test mới; script đánh giá qua backend Java |
| Tuần 2 | Chain-of-Note đủ dev, đưa vào backend | RankGPT nếu cần; kiểm thử module mới |
| Tuần 3 | Test cuối, đưa số vào báo cáo; UI kéo thả | Chạy test cuối qua Java; QC/QA toàn hệ thống |

- **UI kéo thả (Hùng):** dùng `@xyflow/react` thay danh sách trong `frontend/components/pipeline-editor.tsx`; node ghi nguồn paper; bấm node mở bảng tham số; "Chạy thử" hiện kết quả từng node; chỉ chuỗi tuyến tính.
- **QC/QA (Khoa):** kiểm thử module mới; luật thứ tự pipeline trả 400; cách ly tenant; `e2e_test.sh`, `e2e_workflow_test.sh` đạt; kiểm thử tay trên UI; review PR.
- Việc sửa bản nháp khóa luận ở `docs/tasks/2026-12-14/tasks.md` vẫn làm song song và được ưu tiên trong tuần này.

## 11. Ngân sách và ràng buộc

- Tiền API: còn 1,77 USD, nạp thêm 5 USD. Dự kiến cả phase 2,6-3,3 USD, gồm test cuối khoảng 1,2 USD và dự phòng 0,5 USD.
- Đợt gọi trên 10 lượt: đếm số lượt và ước tính chi phí trước, chờ Hùng xác nhận.
- Không dùng tập test mới để chỉnh.
- Không đổi mặc định của sản phẩm khi chưa có kết quả test cuối.
