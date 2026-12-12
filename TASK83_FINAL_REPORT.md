# TASK-83 - Kết quả đánh giá RAG đầu-cuối (chạy thật)

## 0. Tóm tắt

- **Cách cắt:** theo luật đã khóa, chọn **`structure-500`**. F1 gộp 0,215 so với 0,187 của `fixed-1000`, chênh 0,0285 [0,0106; 0,0467].
- **Đánh đổi:** `structure-500` từ chối câu không có đáp án ít hơn: 54,4% so với 62,0%. Luật chọn cách cắt không xét chỉ số này.
- **Cổng 0,73 không đạt luật đã khóa** (trượt điều 2, sát mốc). Phương án dự phòng là **cổng 0,67**. Sản phẩm hiện đang bật cổng 0,73.
- **Mức tuyệt đối thấp:** F1 khoảng 0,19-0,23, Exact Match gần 0, từ chối nhầm 24-34%.
- Chưa thay đổi gì ở sản phẩm.

## 1. Thông tin thí nghiệm

- Commit: `03e9755` (nhánh `lhung`, đã push). Bản đăng ký: `docs/tasks/2026-11-16/log-hung.md` (06/12), sửa đổi 1 và 2 trong `docs/tasks/2026-12-07/log-hung.md` (12/12).
- Thời gian: 12/12/2026, 23:07:01 - 23:31:36. Một lần chạy, 4 luồng.
- Model: `gpt-4o-mini` qua LiteLLM (một deployment, không fallback), temperature 0, `max_tokens` 1024 (trả lời), 400 và 200 (chấm). Embedding `text-embedding-3-small`.
- Prompt đọc trực tiếp từ `ReferenceContext.java`. Ngữ cảnh: ngân sách 5.000 ký tự, tối đa 20 đoạn.
- Dữ liệu: Qasper 200 câu, MLQA tiếng Việt 200 câu, Qasper không có đáp án 79 câu. Mỗi câu truy hồi trong pool 10 tài liệu.
- Nhánh: 4 cách cắt không lọc; 3 nhánh lọc trên `fixed-1000` (từng đoạn 0,67, cổng 0,67, cổng 0,73).
- Script chạy qua một lớp bọc (`run83_wrapper.py`) chỉ để ghi log từng lượt và dừng khi chi phí đạt 2,30 USD. Không đổi prompt, tham số hay cách chấm.

## 2. Retrieval và Generation

| Bộ | Cấu hình | Answer F1 | Exact Match | Context Recall | Context Precision | Số đoạn | Ký tự ngữ cảnh |
|---|---|---|---|---|---|---|---|
| Qasper | fixed-1000 | 0,174 | 0,0% | 0,356 | 0,114 | 5,0 | 4908 |
| Qasper | structure-300 | 0,199 | 0,5% | 0,263 | 0,051 | 20,0 | 3719 |
| Qasper | structure-500 | 0,205 | 0,5% | 0,364 | 0,056 | 15,3 | 4745 |
| Qasper | structure-1000 | 0,209 | 0,5% | 0,461 | 0,082 | 7,5 | 4583 |
| Qasper | fixed-1000+chunk0.67 | 0,165 | 0,0% | 0,344 | 0,135 | 4,4 | 4310 |
| Qasper | fixed-1000+gate0.67 | 0,173 | 0,0% | 0,352 | 0,117 | 4,7 | 4639 |
| Qasper | fixed-1000+gate0.73 | 0,174 | 0,0% | 0,354 | 0,114 | 5,0 | 4883 |
| MLQA | fixed-1000 | 0,200 | 0,0% | 0,750 | 0,151 | 5,1 | 4797 |
| MLQA | structure-300 | 0,256 | 0,5% | 0,885 | 0,045 | 20,0 | 4116 |
| MLQA | structure-500 | 0,226 | 0,0% | 0,875 | 0,067 | 13,2 | 4801 |
| MLQA | structure-1000 | 0,199 | 0,0% | 0,765 | 0,123 | 6,3 | 4593 |
| MLQA | fixed-1000+chunk0.67 | 0,193 | 0,0% | 0,700 | 0,191 | 4,2 | 3974 |
| MLQA | fixed-1000+gate0.67 | 0,193 | 0,0% | 0,725 | 0,152 | 4,9 | 4606 |
| MLQA | fixed-1000+gate0.73 | 0,200 | 0,0% | 0,750 | 0,152 | 5,0 | 4777 |
| Gộp 400 | fixed-1000 | 0,187 | 0,0% | 0,553 | 0,133 | 5,0 | 4852 |
| Gộp 400 | structure-300 | 0,227 | 0,5% | 0,574 | 0,048 | 20,0 | 3918 |
| Gộp 400 | structure-500 | 0,215 | 0,2% | 0,620 | 0,061 | 14,3 | 4773 |
| Gộp 400 | structure-1000 | 0,204 | 0,2% | 0,613 | 0,103 | 6,9 | 4588 |
| Gộp 400 | fixed-1000+chunk0.67 | 0,179 | 0,0% | 0,522 | 0,163 | 4,3 | 4142 |
| Gộp 400 | fixed-1000+gate0.67 | 0,183 | 0,0% | 0,539 | 0,135 | 4,8 | 4623 |
| Gộp 400 | fixed-1000+gate0.73 | 0,187 | 0,0% | 0,552 | 0,133 | 5,0 | 4830 |

- **F1 và EM thấp một phần do cách chấm:** câu trả lời của model dài hơn đáp án chuẩn nhiều lần (trung vị ở `fixed-1000`: 17 so với 3 từ trên MLQA, 28 so với 6 trên Qasper). Chỉ nên so giữa các cấu hình, không đọc là "đúng 20%".
- `structure-300` chạm trần 20 đoạn trước khi đầy 5.000 ký tự nên dùng ít ngữ cảnh hơn.
- Context Precision tính theo số đoạn nên không so được giữa các cỡ đoạn khác nhau.

## 3. Filtering

Negative Rejection: tỷ lệ từ chối ở 79 câu không có đáp án (cao là tốt). False Refusal: tỷ lệ từ chối ở câu có đáp án (thấp là tốt). Partial, Unknown, Bị cổng chặn: tính trên 400 câu có đáp án.

| Cấu hình | Negative Rejection | False Refusal (gộp) | FR Qasper | FR MLQA | Partial | Unknown | Bị cổng chặn |
|---|---|---|---|---|---|---|---|
| fixed-1000 | 62,0% | 30,2% | 23,5% | 37,0% | 4,5% | 0,0% | 0,0% |
| structure-300 | 57,0% | 23,8% | 23,5% | 24,0% | 6,2% | 0,0% | 0,0% |
| structure-500 | 54,4% | 25,0% | 21,0% | 29,0% | 5,5% | 0,0% | 0,0% |
| structure-1000 | 60,8% | 28,0% | 20,0% | 36,0% | 4,8% | 0,0% | 0,0% |
| fixed-1000+chunk0.67 | 67,1% | 34,2% | 30,0% | 38,5% | 5,0% | 0,0% | 4,8% |
| fixed-1000+gate0.67 | 65,8% | 33,8% | 28,0% | 39,5% | 4,2% | 0,0% | 4,8% |
| fixed-1000+gate0.73 | 62,0% | 30,5% | 24,0% | 37,0% | 4,5% | 0,0% | 0,5% |

**Luật cổng (khóa 12/12), so với từng đoạn 0,67:**

| Điều | Nội dung | Cổng 0,73 | Cổng 0,67 |
|---|---|---|---|
| 1 | Loại câu lạc chủ đề >= 97% (đo truy hồi trước đó) | đạt (98,75% và 97,5%) | đạt |
| 2 | Negative Rejection giảm không quá 5 điểm | **trượt**: 67,1% -> 62,0% (giảm 5,06 điểm, tức 4 trên 79 câu) | đạt: 65,8% |
| 3 | Evidence Recall@5 MLQA tăng, cận dưới > 0 (đo truy hồi trước đó) | đạt (+0,160 [0,110; 0,215]) | đạt (+0,065 [0,035; 0,100]) |
| 4 | F1 gộp không kém có ý nghĩa | đạt (0,0076 [-0,0001; 0,0168]) | đạt (0,0040 [-0,0030; 0,0123]) |

Theo luật, cổng được chọn là **0,67**. Cổng 0,73 trượt chỉ 0,06 điểm so với mốc; luật đã khóa nên tôi không nới.

## 4. Chất lượng câu trả lời

Chỉ để mô tả, không dùng để quyết định. Do `gpt-4o-mini` chấm câu của chính họ model đó, trên tối đa 100 câu đầu mỗi bộ, bỏ câu bị từ chối.

| Bộ | Cấu hình | Faithfulness | n | Answer Relevancy | n  |
|---|---|---|---|---|---|
| Qasper | fixed-1000 | 0,840 | 70 | 0,557 | 75 |
| Qasper | structure-300 | 0,875 | 64 | 0,565 | 77 |
| Qasper | structure-500 | 0,930 | 72 | 0,582 | 81 |
| Qasper | structure-1000 | 0,926 | 73 | 0,581 | 79 |
| MLQA | fixed-1000 | 0,739 | 59 | 0,586 | 62 |
| MLQA | structure-300 | 0,844 | 72 | 0,608 | 77 |
| MLQA | structure-500 | 0,828 | 64 | 0,590 | 73 |
| MLQA | structure-1000 | 0,828 | 54 | 0,612 | 64 |
| Gộp 400 | fixed-1000 | 0,794 | 129 | 0,570 | 137 |
| Gộp 400 | structure-300 | 0,859 | 136 | 0,586 | 154 |
| Gộp 400 | structure-500 | 0,882 | 136 | 0,586 | 154 |
| Gộp 400 | structure-1000 | 0,884 | 127 | 0,595 | 143 |

**Faithfulness thiếu dữ liệu:** 60/588 lượt chấm bị cắt ở `max_tokens` 400 nên JSON hỏng và bị bỏ. Câu trả lời dài, nhiều mệnh đề dễ bị cắt hơn, nên trung bình có thể lệch. Tôi không chấm lại vì đó là đổi cách chấm giữa chừng.

## 5. Phân tích thống kê

Bootstrap ghép cặp 10.000 lần, seed 42, so với `fixed-1000`. Đạt khi cận dưới KTC 95% của chênh F1 gộp > 0.

| Cấu hình | F1 gộp | Chênh gộp | KTC 95% | Chênh Qasper | Chênh MLQA | Kết quả |
|---|---|---|---|---|---|---|
| structure-300 | 0,227 | 0,0406 | [0,0241; 0,0577] | 0,0251 [0,0018; 0,0485] | 0,0561 [0,0318; 0,0815] | đạt |
| structure-500 | 0,215 | 0,0285 | [0,0106; 0,0467] | 0,0308 [0,0051; 0,0575] | 0,0262 [0,0004; 0,0526] | đạt |
| structure-1000 | 0,204 | 0,0170 | [-0,0005; 0,0351] | 0,0350 [0,0079; 0,0628] | -0,0010 [-0,0238; 0,0215] | không đạt |

- Hai ứng viên đạt: `structure-300` và `structure-500`. `structure-300` cao nhất nhưng chênh với `structure-500` là +0,0121 [-0,0016; 0,0262], chưa phân biệt được, nên luật chọn đoạn lớn hơn: `structure-500`.
- `structure-500` hơn `fixed-1000` ở cả hai bộ; cận dưới MLQA chỉ 0,0004, rất sát 0.
- `structure-1000` không đạt: hơn trên Qasper, ngang trên MLQA.

## 6. Chi phí và hiệu năng

| Khoản | Lượt trả tiền | Lượt lấy từ cache | Token vào | Token ra | USD |
|---|---|---|---|---|---|
| Trả lời | 2036 | 1317 | 5,855,333 | 70,397 | 0,921 |
| Chấm (judge) | 1030 | 146 | 774,610 | 131,816 | 0,195 |
| Embedding | - | - | 1,011,027 | - | 0,020 |
| **Tổng** | 3066 | 1463 |  |  | **1,136** |

- Chi phí tính từ usage trả về nhân giá niêm yết, **chưa đối chiếu dashboard OpenAI**. Thấp hơn ước lượng 1,88 USD; trần 2,42 USD.
- Cache hit đều là kết quả sinh trong chính lần chạy này (nhiều nhánh có ngữ cảnh giống hệt nhau). 136 mục cũ: không mục nào được dùng.
- Lỗi HTTP: 0. Retry hay rate limit: không thấy. Log: `litellm.log`, `run.log`.

| Cấu hình | Giây/lượt (TB) | p95 | Token vào/câu | USD/1.000 câu |
|---|---|---|---|---|
| fixed-1000 | 1,44 | 2,01 | 3094 | 0,485 |
| structure-300 | 1,36 | 1,89 | 2877 | 0,452 |
| structure-500 | 1,37 | 1,89 | 3206 | 0,503 |
| structure-1000 | 1,39 | 1,87 | 2991 | 0,470 |

Latency đo khi chạy 4 luồng qua LiteLLM trên máy cá nhân, không phải độ trễ của sản phẩm; TTFT chưa đo.

## 7. Review thủ công

Trong [experiments/rag/results/rag-e2e-real-task83-20261212-230651/](experiments/rag/results/rag-e2e-real-task83-20261212-230651/):

- `manual_review.csv`: **30 câu đã đăng ký** (15 Qasper, 15 MLQA, `fixed-1000`, seed 42). Theo đăng ký, **Hùng gán nhãn trước, rồi mới mở `manual_review_judge.csv`**. `per_question.csv` cũng có điểm Faithfulness từng câu nên chưa mở cột đó.
- `manual_review_extra.csv`: **30 câu bổ sung, ngoài đăng ký**, vì 30 câu trên chỉ gồm câu có trả lời nên không chứa được từ chối oan. Gồm ba nhóm: từ chối dù bằng chứng có trong ngữ cảnh, và vẫn trả lời câu không có đáp án (`fixed-1000`, `structure-500`).
- **Chưa có người nào chấm.** Tôi không gán nhãn hộ.
- "Citation không hỗ trợ": thí nghiệm không sinh trích dẫn trong câu trả lời nên không đánh giá được.

## 8. Kết luận

1. **Cấu hình tốt nhất theo tiêu chí đã đăng ký:** `structure-500`.
2. **Cải thiện có ý nghĩa thống kê:** có, về F1, nhưng nhỏ (+0,029).
3. **Regression:** F1 không kém ở bộ nào. Negative Rejection kém hơn 7,6 điểm, tức trả lời nhiều hơn khi tài liệu không có đáp án.
4. **Đổi chunking mặc định?** Luật nói đổi sang `structure-500` kèm ngân sách `context_chars` 5.000. Tôi đề nghị xem `manual_review_extra.csv` (rủi ro bịa) trước khi đổi; đây là ý kiến của tôi, không phải luật. Tài liệu đã nạp phải nạp lại, và ngưỡng cổng đi theo cỡ đoạn (0,67 cho đoạn <= 500).
5. **Giữ cổng 0,73?** Không, nếu theo đúng luật: dùng 0,67. Cổng mới chỉ được thử đầu-cuối trên `fixed-1000`.
6. **Chưa giải quyết:**
   - Từ chối nhầm cao. Ở `fixed-1000` có 121 câu bị từ chối, trong đó 32 câu MLQA và 10 câu Qasper đã có đủ bằng chứng trong ngữ cảnh. Với MLQA, đáp án chuẩn nằm nguyên văn trong ngữ cảnh đã gửi. Nguyên nhân **chưa kiểm**: có thể do đánh dấu `ˆ`, lời dặn trong prompt, hoặc model.
   - 1 câu trả lời chứa nguyên ký tự `ˆ` (model chép lại đánh dấu). Sản phẩm dùng cùng cách đánh dấu nên người dùng có thể thấy.
   - Khoảng 40% câu không có đáp án vẫn được trả lời.

## 9. Giới hạn

- **Không đại diện hoàn toàn cho sản phẩm.** Script Python dựng lại đường chạy, không qua `RagPipeline`/`ChatService` Java; lượt system, truy hồi (cosine đủ, không HNSW), ngân sách ngữ cảnh và đường gọi model khác sản phẩm (bảng đầy đủ ở `log-hung.md`, mục sửa đổi 2).
- Một model, một lần chạy; hai bộ dữ liệu; pool 10 tài liệu.
- Qasper là bài báo khoa học tiếng Anh, đáp án tự do; MLQA là Wikipedia tiếng Việt, đáp án là span.
- Judge cùng họ với model trả lời; chưa có đánh giá bởi người.
- `raw_calls.jsonl` được commit ở dạng nén (`raw_calls.jsonl.gz`); `litellm.log` và `run.log` chỉ có ở máy Hùng (bị gitignore).
