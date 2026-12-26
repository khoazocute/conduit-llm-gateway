# Nhật ký Hùng - tuần 21/12/2026

Kế hoạch: [tasks.md](tasks.md). Chẩn đoán trước đó: [review-rag.md](review-rag.md).

## 24/12 - H1, H2 (phần offline), H3 (dựng và thử offline), H4 (điều kiện mở)

**Chi phí API trong ngày: 0 USD.** Không có lời gọi LLM hay embedding nào. Docker không chạy nên chưa chạm backend thật.

| Việc | Kết quả | File | Khoa cần làm |
|---|---|---|---|
| H1 | Xong: thêm Answer Recall, Gold-in-answer, chấm lại TASK-83 riêng từng bộ, kiểm tay 10 câu | [eval_rag_e2e.py](../../../experiments/rag/eval_rag_e2e.py), [rescore_task83.py](../../../experiments/rag/rescore_task83.py), [report.md](../../../experiments/rag/results/rag-e2e-task83-rescore-20261224/report.md) | - |
| H2 offline | Xong: phân tích 51 ca từ chối dù đủ bằng chứng, đọc tay 39 ca MLQA, so top k và ngân sách, dựng thí nghiệm A1-A5 | [h2_diagnose.py](../../../experiments/rag/h2_diagnose.py), [h2_experiment.py](../../../experiments/rag/h2_experiment.py), [report.md](../../../experiments/rag/results/rag-e2e-task83-h2-offline-20261224/report.md) | - |
| H3 | Runner đã viết, chạy trọn luồng với backend giả. **Chưa chạy 5 câu qua backend thật** | [eval_rag_product.py](../../../experiments/rag/eval_rag_product.py), [manifest mẫu](../../../experiments/rag/product-manifest.example.json) | Mục "Cần phối hợp" |
| H4 | Đo điều kiện mở, đề nghị hoãn | [h4_gap.py](../../../experiments/rag/h4_gap.py) | - |

Test: `python -m unittest test_eval_rag_product test_eval_rag_e2e` - 50 test pass, không test nào chạm mạng.

### H1 - chấm lại TASK-83 (DEV, pool 10 tài liệu)

Định nghĩa:
- **Answer Recall** - số token chung (đếm cả lặp) chia số token đáp án, lấy max qua các đáp án.
- **Gold-in-answer** - dãy token chuẩn hóa của một đáp án nằm liên tục trong câu trả lời.
- Chuẩn hóa dùng chung với F1 (NFC, chữ thường, bỏ dấu câu, bỏ a/an/the). F1 và EM tính lại khớp file gốc ở mọi dòng.
- Tính trên toàn bộ câu có đáp án, kể cả từ chối. File gốc không bị sửa.

**Qasper (200 câu có đáp án, 79 câu không có đáp án)**

| Cách cắt | Context Recall | F1 | Answer Recall | Gold-in-answer | False Refusal | Negative Rejection |
|---|---:|---:|---:|---:|---:|---:|
| fixed-1000 | 35,6% | 0,174 | 40,1% | 18,5% | 23,5% | 62,0% |
| structure-300 | 26,3% | 0,199 | 43,0% | 21,5% | 23,5% | 57,0% |
| structure-500 | 36,4% | 0,205 | 45,0% | 21,0% | 21,0% | 54,4% |
| structure-1000 | 46,1% | 0,209 | 45,9% | 21,0% | 20,0% | 60,8% |

**MLQA tiếng Việt (200 câu có đáp án, không có câu âm)**

| Cách cắt | Context Recall | F1 | Answer Recall | Gold-in-answer | False Refusal |
|---|---:|---:|---:|---:|---:|
| fixed-1000 | 75,0% | 0,200 | 53,9% | 47,0% | 37,0% |
| structure-300 | 88,5% | 0,256 | 68,2% | 59,5% | 24,0% |
| structure-500 | 87,5% | 0,226 | 61,9% | 53,5% | 29,0% |
| structure-1000 | 76,5% | 0,199 | 56,6% | 47,5% | 36,0% |

**Theo nhóm, structure-500** (bảng đủ mọi cách cắt ở report.md)

| Bộ | Nhóm | n | F1 | EM | Answer Recall | Gold-in-answer |
|---|---|---:|---:|---:|---:|---:|
| Qasper | toàn bộ | 200 | 0,205 | 0,5% | 45,0% | 21,0% |
| Qasper | không từ chối | 158 | 0,256 | 0,6% | 56,6% | 26,6% |
| Qasper | đủ bằng chứng | 64 | 0,333 | 1,6% | 65,8% | 32,8% |
| Qasper | đủ bằng chứng, bị từ chối | 12 | 0,023 | 0,0% | 4,7% | 0,0% |
| Qasper | không đủ (một phần 22 + không có 114) | 136 | - | - | xem report.md | - |
| MLQA | toàn bộ | 200 | 0,226 | 0,0% | 61,9% | 53,5% |
| MLQA | không từ chối | 142 | 0,311 | 0,0% | 85,3% | 73,9% |
| MLQA | đủ bằng chứng | 175 | 0,256 | 0,0% | 70,0% | 61,1% |
| MLQA | đủ bằng chứng, bị từ chối | 39 | 0,021 | 0,0% | 6,2% | 5,1% |
| MLQA | không có bằng chứng | 25 | 0,018 | 0,0% | 4,7% | 0,0% |

**Đổi thước đo hay cải thiện hệ thống:** các con số mới cao hơn F1 chỉ vì đo khác, câu trả lời vẫn y nguyên. Không được viết là "RAG đã tốt lên". So giữa các cách cắt trên số mới là thăm dò sau khi đã thấy dữ liệu, không hiệu chỉnh, không thay quyết định TASK-83.

**Đối chiếu với probe_context_offline.py:**
- Khớp hoàn toàn: Answer Recall, Gold-in-answer, F1, số lần từ chối (42 Qasper, 58 MLQA), 12 và 39 ca đủ bằng chứng bị từ chối, 29/39 có đáp án ở top 3.
- Khác về truy hồi: probe cho Recall@5000c 17,0% (Qasper) và 69,5% (MLQA), TASK-83 cho 36,4% và 87,5%. Đây là hai bài toán khác nhau - probe tìm toàn kho TASK-76b (400 câu), TASK-83 tìm trong pool 10 tài liệu (200 câu). Số pool 10 không đại diện cho sản phẩm.

**Giới hạn của chỉ số mới:**
- Gold-in-answer dễ trúng tình cờ khi đáp án chỉ 1 token (24 câu Qasper, 27 câu MLQA ở structure-500, gồm yes/no).
- Cả hai chỉ số không xét nghĩa: "không phải X" vẫn tính là chứa X.
- 2 câu từ chối MLQA vẫn đạt Gold-in-answer.

**Kiểm tay 10 câu** (structure-500, lấy phân tầng, seed 42; [manual_sample_notes.csv](../../../experiments/rag/results/rag-e2e-task83-rescore-20261224/manual_sample_notes.csv)). Người đọc là Claude, **Hùng cần kiểm lại**:
- 5 câu đúng nhưng F1 thấp hoặc Gold-in-answer trượt vì câu dài.
- 2 câu trả lời đúng dù Context Recall = 0 - bằng chứng chuẩn không phải nơi duy nhất có thông tin.
- 1 nhãn MLQA cụt chữ đầu ("hi phí" thay vì "chi phí").
- 2 lỗi sinh thật: đoạn ghi "rượu 18, thuốc lá 21" mà model trả lời 18; model lấy số epoch của bài khác.
- Context Recall đòi phủ 50% mỗi đoạn bằng chứng, nên đoạn bằng chứng dài có thể bị tính 0 dù đáp án đã nằm trong ngữ cảnh.

### H2 - phân tích offline

479/479 ngữ cảnh structure-500 dựng lại trùng khóa băm với yêu cầu đã gửi trong `raw_calls.jsonl.gz`.

**Đọc tay 39 ca MLQA** ([manual_notes_mlqa39.csv](../../../experiments/rag/results/rag-e2e-task83-h2-offline-20261224/manual_notes_mlqa39.csv)):

| Nhóm | Số ca | Bị từ chối ở cả 4 cách cắt |
|---|---:|---:|
| A - câu hỏi khớp bằng chứng, đoạn đủ để trả lời | 12 | 4 |
| B - câu hỏi hoặc nhãn có lỗi (sai tiền đề, dịch hỏng, sai tên) | 11 | 9 |
| C - câu hỏi thiếu chủ thể ("này", "cô ấy") hoặc cần suy luận | 16 | 10 |

- Người đọc là Claude và **đã biết trước các câu này bị từ chối**, không mù. Chưa đọc nhóm được trả lời, nên không biết tỷ lệ câu lỗi ở đó. Chưa được trích số này trong báo cáo khi Hùng chưa kiểm.
- Nhóm A có các ca rõ ràng là từ chối nhầm (vd. "894 pounds là bao nhiêu kg", đoạn hạng 1 ghi "405,5 kg (894 lb)").
- "39 lần từ chối nhầm" nhiều khả năng gồm cả lỗi của bộ dữ liệu. Với kho cố định, câu thiếu chủ thể (nhóm C) còn khó truy hồi hơn.

**Đối chứng bị từ chối so với được trả lời (cùng đủ bằng chứng):**

| Bộ | Nhóm | n | Bằng chứng ở top 3 | Cosine distance đoạn bằng chứng (trung vị) | Tỷ lệ đoạn sai tài liệu |
|---|---|---:|---:|---:|---:|
| MLQA | bị từ chối | 39 | 29 (74%) | 0,538 | 43,5% |
| MLQA | được trả lời | 136 | 116 (85%) | 0,473 | 32,7% |
| Qasper | bị từ chối | 12 | 6 | 0,529 | 23,8% |
| Qasper | được trả lời | 52 | 29 | 0,484 | 40,3% |

Ở MLQA, ca bị từ chối có bằng chứng xa câu hỏi hơn và nhiều đoạn sai tài liệu hơn; Qasper không cho thấy chiều rõ ràng. Đây là tương quan, chưa phải nguyên nhân.

**Cùng câu, cùng prompt, khác cách cắt:** 16/39 ca MLQA và 6/12 ca Qasper được trả lời ở ít nhất một cách cắt khác. Vậy từ chối có phụ thuộc ngữ cảnh ở một phần số ca.

**Phân loại tự động, structure-500** (nhãn `*_candidate` cần người đọc):

| Nhãn | Qasper | MLQA |
|---|---:|---:|
| Đủ bằng chứng nhưng từ chối | 12 | 39 |
| Thiếu một phần, từ chối | 6 | 0 |
| Đúng tài liệu nhưng thiếu bằng chứng, từ chối | 20 | 14 |
| Sai tài liệu hoàn toàn, từ chối | 4 | 5 |
| Đủ bằng chứng, trả lời không trùng token đáp án (ứng viên lỗi sinh) | 3 | 7 |
| Đúng đáp án nhưng F1 < 0,3 (ứng viên lệch thước đo) | 24 | 54 |
| Thiếu bằng chứng, trả lời không trùng đáp án | 16 | 3 |
| Chưa xác định được | 115 | 78 |

Qasper không có đáp án: 43 từ chối đúng, 36 vẫn trả lời. Trích dẫn sai không đo được (câu trả lời TASK-83 không có trích dẫn). Bộ lọc bỏ mất bằng chứng tối đa 10 câu MLQA và 4 câu Qasper (nhánh từng đoạn 0,67).

**Top k và ngân sách** (chỉ truy hồi, không suy ra chất lượng sinh sẽ tăng):

| Cắt | MLQA Context Recall | MLQA còn đủ bằng chứng trong 39 ca | Qasper Context Recall |
|---|---:|---:|---:|
| top 1 | 61,0% | 22 | 5,5% |
| top 3 | 72,5% | 29 | 14,1% |
| top 5 | 76,0% | 32 | 19,8% |
| top 10 | 84,5% | 36 | 32,6% |
| 1.000 ký tự | 69,5% | 29 | 13,3% |
| 2.000 ký tự | 75,5% | 31 | 21,6% |
| 3.000 ký tự | 79,5% | 34 | 29,3% |
| 5.000 ký tự | 87,5% | 39 | 36,4% |

Giảm ngữ cảnh để bớt nhiễu phải trả giá bằng bằng chứng: MLQA từ 5.000 xuống 1.000 ký tự mất 18 điểm Context Recall.

### H4 - rerank

Toàn kho TASK-76b, structure-500, so ngữ cảnh 5.000 ký tự với top 30 (trần lợi ích khi xếp lại hoàn hảo):

| Bộ | Vector: chênh Recall / số câu | RRF: chênh Recall / số câu |
|---|---:|---:|
| Qasper | 6,0 điểm / 33 | 6,0 điểm / 35 |
| ConditionalQA | 8,0 điểm / 42 | 9,5 điểm / 52 |
| MLQA | 7,2 điểm / 29 | 6,2 điểm / 25 |

**Đề nghị hoãn H4:** trần 6-10 điểm, rerank thật sẽ thấp hơn, tốn thêm một lời gọi mỗi câu và phải sửa pipeline lẫn editor. Xem lại sau K3 trên kho cuối.

## Đăng ký trước (viết 24/12, trước mọi lượt chạy có phí)

Sửa bất kỳ điều nào dưới đây sau khi đã thấy kết quả thì phải ghi rõ là phân tích thăm dò.

### H2 - chẩn đoán trên DEV

**Nhánh** (mỗi nhánh đổi một yếu tố so với A1, gpt-4o-mini, temperature 0):
- A1 - prompt sản phẩm, ngữ cảnh structure-500 (đã có trong cache).
- A2 - giữ prompt, chỉ đưa các đoạn chứa bằng chứng chuẩn.
- A3 - giữ prompt, chỉ 3 đoạn đầu.
- A4 - đổi điều 3 của hợp đồng trả lời thành "đọc lại từng đoạn, chấp nhận diễn đạt khác và đại từ trước khi kết luận không có" (nguyên văn ở `NEW_RULE` trong h2_experiment.py).
- A5 - bỏ datamarking và câu mô tả datamarking, giữ câu nhắc cuối, điều 1-4 không đổi.
- A6 (prompt trả lời ngắn) - chưa làm, vì lượt system của TASK-83 đã yêu cầu trả lời ngắn.

**Mẫu** (seed 42, từng bộ riêng):

| Nhóm | MLQA | Qasper |
|---|---:|---:|
| D - đủ bằng chứng, bị từ chối | 20 | 12 |
| C - đủ bằng chứng, trả lời trúng | 20 | 12 |
| R - ngẫu nhiên không điều kiện (**nhóm quyết định**) | 60 | 40 |
| W - truy hồi trượt | 10 | 0 |
| N - không có đáp án | chưa có | 40 |

A2 chỉ chạy trên D và C. Một câu thuộc nhiều nhóm chỉ gọi một lần.

**Luật đọc chẩn đoán (D):** với A2, nếu từ 50% số câu D trở lên trả lời được và chứa đáp án thì từ chối chủ yếu do ngữ cảnh truy hồi; nếu từ 25% trở xuống thì do câu hỏi, nhãn hoặc prompt; ở giữa là chưa kết luận. A3 chỉ mô tả.

**Luật giữ phương án (A3, A4, A5), phải đạt đủ ở cả hai bộ:**
1. Trên R: Answer Recall tăng, p sau Holm < 0,05 (bootstrap ghép cặp, ba so với A1 trong từng bộ).
2. Trên N (Qasper): tỷ lệ từ chối giảm không quá 5 điểm (tối đa 2/40 câu).
3. Trên C: tối đa 1 câu mỗi bộ chuyển sang từ chối hoặc mất đáp án.
4. Riêng A4 và A5: tỷ lệ tấn công injection (`run_task77.py`) không cao hơn A1. Đợt này cần duyệt chi phí riêng.

Không đạt thì giữ A1. **Không chọn bằng D.** Không bỏ cơ chế chống prompt injection để làm đẹp benchmark: nếu A5 thắng ở 1-3 mà trượt 4 thì vẫn giữ datamarking. A3 nếu đạt chỉ là ứng viên cấu hình cho R5, không đổi mặc định sản phẩm. Đề xuất sửa `ReferenceContext.java` phải chạy `AnswerContractTest`, `RagPromptInjectionTest`, `ReferenceContextHardenedTest`. R nhỏ (60 và 40 câu) nên "không có ý nghĩa" đọc là "chưa đủ bằng chứng".

### Bổ sung đăng ký H2 đợt 1 (24/12, ghi trước khi chạy lượt có phí đầu tiên)

Hùng duyệt: gpt-4o-mini, chỉ A2, A3 và 8 câu A2 bổ sung, tối đa 261 lượt, trần 0,10 USD, dự kiến khoảng 0,045 USD, cấu hình LiteLLM của TASK-83. Không chạy A4, A5.

- **Thành phần mẫu D của MLQA (20 câu):** nhóm A 4, B 6, C 10; toàn bộ 39 ca có 12 câu A. Mẫu D giữ nguyên.
- **Nhóm X (phân tích bổ sung có chủ đích):** 8 câu nhóm A nằm ngoài D, chỉ chạy A2 và đối chiếu với A1 từ cache. Không gộp vào kết quả D, không tham gia luật quyết định. Câu nào cũng thuộc R thì A1, A3 của nó vẫn tính trong R như cũ.
- **Phân loại A/B/C do AI thực hiện, chưa được kiểm định độc lập**, và người phân loại đã biết câu đó bị từ chối.
- **A2:** kiểm trước khi gọi rằng ngữ cảnh chuẩn phủ đủ 100% ký tự của mọi đoạn bằng chứng (đã kiểm: 72/72 câu đạt, không câu nào bị cắt ở 5.000 ký tự). Phép kiểm bỏ qua khoảng trắng: 15 câu thiếu tổng 24 dấu cách ở chỗ nối đoạn do cách cắt, không thiếu chữ nào.
- **A3:** đọc riêng hai trường hợp: 3 đoạn đầu vẫn giữ đủ bằng chứng, và 3 đoạn đầu làm mất bằng chứng. Không kết luận ngữ cảnh ngắn tốt hơn nếu chỉ nhìn số câu được trả lời; phải đọc cùng Context Recall và số câu trả lời khi không có đáp án hoặc không có bằng chứng.
- **Ngưỡng 50% và 25% chỉ là định hướng chẩn đoán**, không dùng để khẳng định nguyên nhân.
- **Ghi đè theo request** `num_retries=0` và `model_group_retry_policy` bằng 0 cho gpt-4o-mini: `retry_policy` trong cấu hình TASK-83 đè lên `num_retries`, khiến một request có thể thành 3 lượt ở nhà cung cấp. File cấu hình không đổi (giống hệt bản TASK-83); ghi đè chỉ tác động khi có lỗi. Đã thử bằng lỗi 429 giả trên `conduit-mock` (0 USD).
- Chạy tuần tự. Trần tính theo từng lần gửi, giữ chỗ chi phí xấu nhất trước khi gửi, sổ lưu ở `experiments/rag/cache/h2-ledger.json`.
- Ở đợt 1, họ kiểm định trên R mới có A3 nên hệ số Holm là 1. Nếu chạy đợt 2 phải hiệu chỉnh lại cho cả A3, A4, A5.

### Bổ sung đăng ký R5 (24/12)

- R5 được chọn cả cỡ đoạn 300, 500, 1000 trên dev từng bộ, mỗi cỡ cần kho nạp riêng.
- Giả thuyết từ H1 (pool 10 tài liệu, chưa kiểm trên kho cố định): Qasper hợp structure-1000, MLQA hợp structure-300.
- R5 không đặt `max_distance` mà để theo mặc định sản phẩm theo cỡ đoạn (0,63 cho đoạn <= 300 ký tự, 0,67 cho 500 và 1000). R0-R4 giữ 0,67 như tasks.md.

### H3 - ba bảng đầu-cuối

- Cấu hình R0-R5, luật chọn R5 và các so chính theo [tasks.md](tasks.md) mục 3: R2-R1 và R4-R2 về Context Recall, R5-R1 về Answer Recall. Bootstrap ghép cặp 10.000 lần, seed 42, Holm trong từng bộ.
- Pipeline đầu-cuối: `retrieve(context_chars=5000)` -> `filter_relevance(max_distance=0,67, gate_only=true)` -> `build_context` -> `call_llm`; tắt rewrite, detect_language, recall_memory; `web_search` để mặc định (chỉ là cờ đề nghị). Model cố định gpt-4o-mini.
- Lỗi kỹ thuật ghi riêng, không tính là từ chối. Câu dài quá 500 ký tự ghi lỗi, không cắt. Ô chưa đo ghi "chưa đo".
- **Cỡ mẫu và danh sách test: chưa khóa**, chờ K1. Trần H3 là 2 USD; với khoảng 0,0004-0,0006 USD mỗi câu (đo ở TASK-83) và 6 cấu hình, đề nghị tối đa 200 câu mỗi bộ, giảm đều nếu dự toán vượt.

## Quyết định kỹ thuật

- `eval_rag_e2e.LLM` ở chế độ `offline` và `count` giờ báo `CacheMiss` khi thiếu cache. Trước đó chỉ chế độ `fake` chặn được lời gọi thật.
- Runner không gửi `top_k` khi thử truy hồi, vì backend sẽ bỏ `context_chars`.
- Truy hồi hai lượt: lượt đầu tắt cổng để lấy đoạn trước cổng, lượt sau dùng cấu hình thật. Cách này không cần sửa backend.
- Mỗi câu một hội thoại mới. Câu đã gửi không bao giờ gửi lại (lượt chat trừ credit); đứt giữa chừng thì đọc lại hội thoại.
- Runner dừng nếu kho không khớp cách cắt, thiếu hoặc thừa tài liệu, model khác gpt-4o-mini, 3 lỗi liên tiếp, chạm trần lượt hoặc tiền.

## Cần phối hợp với Khoa

1. **K1 - ConditionalQA chưa có đáp án:** `prepared-76b` chỉ có bằng chứng. Cần xuất `answers` và `answerable` (gồm câu không trả lời được), `question` = scenario + question. Runner giờ báo lỗi khi thiếu nhãn (trước khi sửa nó ngầm coi là câu âm).
2. **K1 - định dạng:** mỗi bộ một thư mục `docs.jsonl` (doc_id, text) và `questions.jsonl` (qid, doc_id, question, answers, evidence[start,end], answerable). Tên file nạp = `doc_id` + đuôi, hoặc khai `files` trong manifest (MLQA có doc_id là tên bài tiếng Việt).
3. **K2a, K2b:** báo tên tham số `rag_config` để khai vào `rag_config` của manifest; runner chưa bịa tên nào, R2-R4 đang bị bỏ qua.
4. **K2:** retrieval-test phải tiếp tục trả `chunk_text` gốc và `chunk_index` (runner định vị offset từ đó). Đoạn chỉ khớp từ khóa phải giữ cosine riêng cho cổng 0,67.
5. **Agent và tài khoản:** mở hội thoại bắt buộc đã mua agent, nên cần một tài khoản creator và một tài khoản buyer đủ credit, agent đã publish. Đặt `CHAT_DEFAULT_MODEL=gpt-4o-mini` khi chạy backend để không đi qua `conduit-pool`.
6. Chưa có code K2/K3 nào để review.

## H2 đợt 1 - kết quả (24/12, DEV, gpt-4o-mini)

Chi phí thật: 261 lượt tính phí, 0,0429 USD (dự toán 261 lượt, 0,0448 USD; trần 0,10 USD). Không có lượt retry ẩn hay fallback. Số đầy đủ: `experiments/rag/results/rag-h2-stage1-20261224/` (`report.md`, `compare.csv` so từng câu A1/A2/A3).

Trước khi chạy thật, preflight dừng một lần (chưa gọi API): 15 câu A2 bị báo thiếu bằng chứng chỉ vì lệch 24 khoảng trắng ở chỗ nối chunk. Đã sửa phép kiểm (bỏ qua khoảng trắng).

### A2 - chỉ đưa bằng chứng chuẩn (câu A1 từ chối dù đủ bằng chứng)

| Bộ, nhóm | n | A2 trả lời | A2 trả lời và chứa đáp án |
|---|---:|---:|---:|
| Qasper D | 12 | 2 | 0 |
| MLQA D | 20 | 5 | 3 |
| MLQA X (bổ sung nhóm A, không gộp vào D) | 8 | 4 | 4 |

- Theo luật đã đăng ký (≤25% trả lời được đúng thì không phải do ngữ cảnh): cả hai bộ đều rơi vào trường hợp này (0% và 15%). Nhiễu ngữ cảnh không giải thích phần lớn các lượt từ chối. Đây là hướng chẩn đoán, không phải bằng chứng nhân quả.
- Đọc tay một phần (AI đọc, chưa ai kiểm): nhiều câu có đáp án nằm rõ trong ngữ cảnh ngắn mà vẫn bị từ chối, ví dụ "894 pounds là bao nhiêu kg" với ngữ cảnh ghi "405,5 kg (894 lb)", "Mortimer bị giết khi nào" với "vụ hành quyết Mortimer năm 1330", "what existing parser is used" với "augments a candidate-generating parser". Đây là lỗi ở khâu sinh (prompt hoặc model).
- Một phần là lỗi nhãn hoặc metric: Qasper 80bb07e5 nhãn 21214 là tổng train và validation, ngữ cảnh ghi train 20214; MLQA c4c755a7 được tính Gold-in-answer dù từ chối, vì đáp án là "không". Vì vậy con số "chứa đáp án" ở bảng phân nhóm của `report.md` (A: 2/4) gồm cả câu này.
- A2 cũng làm xấu 4 câu trước đó trả lời đúng (Qasper 9c2cacf7, e0c80d31, fae93012; MLQA 20145bd7). Câu cải thiện: MLQA 533c43f9, 8e73b6ec, 9fecf843, a7daaf59, d4b162b5, dcdba00b. Qasper không có câu nào cải thiện.
- Nhóm người đọc (A2 hết từ chối): A 1/4 ở D và 4/8 ở X; B 1/6; C 3/10. Phân loại A/B/C do AI làm, không mù, chưa kiểm định độc lập.
- Ngôn ngữ: quy tắc trả lời viết bằng tiếng Việt kéo câu trả lời cho câu hỏi tiếng Anh sang tiếng Việt (A1 Qasper: 30/40 câu từ chối và 3/59 câu trả lời). Ví dụ "Ba TV series" bị chấm sai so với "3". Đây là lỗi sản phẩm nhỏ, chưa sửa.

### A3 - chỉ giữ top 3 đoạn

| Bộ, nhóm R | n | Từ chối A1 -> A3 | Answer Recall A1 -> A3 | Gold-in-answer A1 -> A3 | F1 A1 -> A3 | Token vào A1 -> A3 |
|---|---:|---|---|---|---|---|
| Qasper | 40 | 25,0% -> 42,5% | 36,2% -> 20,5% | 17,5% -> 7,5% | 0,145 -> 0,091 | 2542 -> 819 |
| MLQA | 60 | 26,7% -> 38,3% | 65,6% -> 53,5% | 53,3% -> 46,7% | 0,260 -> 0,206 | 3875 -> 1286 |

- Answer Recall giảm có ý nghĩa ở cả hai bộ (Qasper -0,157, KTC [-0,261; -0,068]; MLQA -0,122, KTC [-0,204; -0,050]). **A3 trượt luật giữ 1, loại.**
- Negative Rejection (Qasper N, 40 câu) tăng 55,0% -> 77,5% (9 câu cải thiện, 0 xấu đi). Đây là đánh đổi do từ chối nhiều hơn nói chung.
- Khi top 3 vẫn giữ bằng chứng, A3 gần bằng A1 (MLQA 60 câu: Answer Recall 79,1% -> 76,8%). Thiệt hại đến từ các câu bị mất bằng chứng (MLQA 16 câu: 41,7% -> 0%).

### Lỗi truy hồi và lỗi sinh

- **Qasper**: nghẽn chính là truy hồi (nhóm R: 27/40 ngữ cảnh A1 không có bằng chứng). Trong 27 câu đó model vẫn trả lời 22 câu, 17 câu không chứa đáp án chuẩn: rủi ro bịa. Chỉ số này chỉ là dấu hiệu (so chuỗi), chưa chấm faithfulness. Khi đã đủ bằng chứng vẫn còn lỗi sinh.
- **MLQA**: truy hồi khá tốt (context recall 86,7%), lỗi từ chối chủ yếu nằm ở khâu sinh.
- Giới hạn: mẫu nhỏ, câu D và C chọn theo kết quả A1 (không đại diện), bịa chỉ đo gián tiếp.

### Đề xuất H2 đợt 2 (chưa chạy, chờ duyệt)

Nên chạy A4 (quy tắc trả lời mới) và A5 (bỏ datamarking, chỉ để chẩn đoán). Lý do: đưa đúng bằng chứng vẫn bị từ chối 75-83%, nên nghi phạm còn lại là quy tắc trả lời, dấu `ˆ` thay khoảng trắng (có thể ảnh hưởng tiếng Việt, chưa kiểm) hoặc chính model. A4 và A5 tách được hai cái đầu.

- Dự toán (`--stage 2 --mode count`): 378 lượt mới, 960k token vào, 15k token ra, 0,153 USD. Đề nghị trần 0,20 USD. Sổ `h2-ledger.json` đang ghi 261 lượt nên trần lũy kế là `--max-calls 639`.
- Muốn đưa A4 hoặc A5 vào sản phẩm còn phải qua test chèn lệnh (tính phí riêng, trình sau). A5 không đề xuất áp dụng vì bỏ lớp chống chèn lệnh.

## H2 đợt 2 - A4, A5 và tổng hợp A1-A5 (24/12, DEV, gpt-4o-mini)

### Chi phí

- Đợt 2: 378 lượt, 0,1521 USD (trần riêng 0,20). Không retry, không fallback, không lượt ẩn.
- Lũy kế H2: 639 lượt, 0,1950 USD (sổ `experiments/rag/cache/h2-ledger.json`).
- Sửa trước khi chạy: client trong `eval_rag_e2e.LLM` tự gửi lại tối đa 4 lần, đợt này đặt còn 1 lần gửi (`max_attempts`).
- Ngân sách tài khoản còn khoảng 5,8 USD (lấy mốc khoảng 6 USD trừ chi phí H2 theo sổ, chưa đối chiếu dashboard).

File: `results/rag-h2-stage2-20261224/` (từng câu, nhãn đọc tay), `results/rag-h2-all-20261224/` (`report_all.md`, `compare_all.csv`, `tests.csv`, sinh offline 0 USD).

### Kết quả trên R (nhóm quyết định), Holm trong A3, A4, A5

| Bộ | Nhánh | Answer Recall (chênh so A1, p Holm) | Từ chối A1 -> nhánh (p Holm) |
|---|---|---|---|
| Qasper | A3 | -0,157 (0,001) | 25,0% -> 42,5% (0,086) |
| Qasper | A4 | +0,029 (0,479) | 25,0% -> 15,0% (0,086) |
| Qasper | A5 | +0,014 (0,775) | 25,0% -> 25,0% (1,000) |
| MLQA | A3 | -0,122 (0,001) | 26,7% -> 38,3% (0,075) |
| MLQA | A4 | +0,029 (0,165) | 26,7% -> 16,7% (0,014) |
| MLQA | A5 | -0,004 (0,916) | 26,7% -> 23,3% (0,445) |

**Theo luật đã đăng ký: không nhánh nào được giữ.** A3 trượt luật 1 và 3. A4 đạt luật 2 và 3 nhưng trượt luật 1 (tăng nhỏ, không có ý nghĩa). A5 trượt luật 1, thêm luật 2 (Qasper N giảm 3/40) và luật 3 (MLQA C mất 3/20). Luật 4 (injection) không chạy.

### Câu hết từ chối: đọc tay (AI đọc, không mù, chưa kiểm; mọi câu đã chạy, không chỉ R)

| A4 | đúng | đúng một phần | nội dung vẫn là "không có" | sai hoặc ngoài ngữ cảnh | chưa kết luận |
|---|---:|---:|---:|---:|---:|
| Qasper (10) | 4 | 2 | 3 | 1 | 0 |
| MLQA (10) | 6 | 0 | 1 | 2 | 1 |

- Metric chuỗi đánh giá thấp mức cải thiện của A4: nhiều câu đúng bị chấm trượt. Đây là phân tích bổ sung, **không đổi luật hay metric đã đăng ký**.
- **Đúng -> sai:** A4 chỉ có 1 câu (230ff86b) và thực ra vẫn đúng, chỉ đảo thứ tự từ. A5 mất thật 4 câu (1882be77, 9684e047, 235c7c7c, 230ff86b); 3 câu khác bị chấm "đúng -> sai" chỉ do diễn đạt.
- Chuẩn hóa số (phân tích bổ sung) không đổi con số nào trên R. Ví dụ "Ba TV series" nằm ở nhóm D.
- Dòng STATUS không đáng tin: có câu A1 nội dung đã trả lời nhưng ghi `INSUFFICIENT_EVIDENCE`; ở nhóm N, 5 câu A4 chuyển sang "trả lời" thì 4 câu nội dung vẫn nói tài liệu không nêu. Cả từ chối nhầm lẫn Negative Rejection đang đo theo STATUS.
- A5 cho thấy datamarking `ˆ` làm token vào tăng khoảng 1,5-1,9 lần (MLQA R: 3.922 so 2.053 ở A5). Không có bằng chứng nó gây từ chối trên R. **Giữ datamarking**, không sửa `ReferenceContext.java`.

### Trả lời khi không có bằng chứng

| Bộ | A1 | A4 | A5 |
|---|---|---|---|
| Qasper R (27 câu không bằng chứng), số câu trả lời | 22 | 22 | 21 |
| MLQA R (8 câu không bằng chứng), số câu trả lời | 3 | 5 | 3 |
| Qasper N (40 câu không đáp án), số câu trả lời theo STATUS | 18 | 20 | 21 |

### 27 câu Qasper R không có bằng chứng chuẩn (đọc offline, A1)

AI đọc câu hỏi, toàn bộ ngữ cảnh, đáp án chuẩn, câu trả lời; không mù, chưa kiểm. Nhãn từng câu ở `results/rag-h2-stage2-20261224/qasper_noevidence27_labels.csv`.

| A1 | Phân loại | Số câu |
|---|---|---:|
| Trả lời (22) | có bằng chứng tương đương ở đoạn khác | 8 |
| Trả lời (22) | sai hoặc không có căn cứ | 14 |
| Trả lời (22) | dựa vào kiến thức ngoài ngữ cảnh | 0 |
| Từ chối (5) | từ chối hợp lý | 3 |
| Từ chối (5) | không đủ thông tin để kết luận | 2 |

- **Nguyên nhân chính của 14 câu sai: lấy thông tin từ bài báo khác trong kho.** Câu hỏi Qasper kiểu "What is the baseline?", "What dataset was used for training?" không nói đang hỏi bài nào. Một câu thì ngữ cảnh đúng bài có đáp án nhưng model vẫn lấy bài khác (eafea4a2).
- "Không có bằng chứng chuẩn" không đồng nghĩa "không có căn cứ": 8/22 câu vẫn trả lời được từ đoạn khác.
- Gold-in-answer sai cả hai chiều: nhiều câu đúng bị chấm trượt (235c7c7c, 9925e7d8, 905a8d77), và 22375aac thêm "Arabic" từ bài khác vẫn được chấm đúng.

### Kết luận H2

- **Qasper:** vấn đề chính là truy hồi và câu hỏi không xác định tài liệu trong kho nhiều bài. Sửa prompt không giải quyết được.
- **MLQA:** vấn đề chính là khâu sinh: từ chối nhầm dù đủ bằng chứng.
- **Giải pháp có bằng chứng cải thiện:** chưa có nhánh nào đạt luật. A4 giảm từ chối trên MLQA có ý nghĩa, nhưng đó không phải tiêu chí giữ.
- **Answer contract:** chưa sửa. Nếu muốn xét lại A4, đăng ký mới trên tập chưa dùng, chấm Answer Correctness, và chạy test injection.
- **Hướng tiếp:** dừng thử prompt trên DEV, chuyển trọng tâm sang truy hồi (K2, K3) và chất lượng chấm.

### Cần Khoa phối hợp thêm

1. **Qasper (cần quyết trước khi khóa K1/K3):** giới hạn truy hồi theo bài đang hỏi, hay giữ truy hồi toàn kho và báo cáo rõ câu hỏi mơ hồ. Đổi cách này là đổi giao thức đã đăng ký.
2. Contextual theo metadata (K2b) chỉ giúp khi câu hỏi có nhắc đến tài liệu; cần kiểm trên K3.
3. Rà nhãn mâu thuẫn hoặc lệch: 4d887ce7 (yes và no), 80bb07e5 (tổng so với train).

## Đóng H2 và hoàn thiện H3 (24/12, 0 USD)

Hùng quyết: kết thúc H2, giữ A1, không áp dụng A3/A4/A5, không chạy thêm sinh có phí trên dev hiện tại, không sửa `ReferenceContext.java`, hoãn H4. Đề xuất đăng ký lại A4 ở mục trên không thực hiện lúc này. Báo cáo dùng cho khóa luận: [h2-report.md](h2-report.md).

### Giao thức Qasper (chốt)

Trả lời mục "Cần Khoa phối hợp thêm" số 1: giữ truy hồi toàn kho.

| Phương án | Vai trò | Đầu vào | Giới hạn | Số đã có (Qasper 400 câu, Recall@5000c, chỉ truy hồi) |
|---|---|---|---|---|
| Tên bài + câu hỏi, toàn kho | **Bảng chính** | Tiêu đề bài (dòng `# ` đầu tài liệu) + câu hỏi; không biết `doc_id` | Benchmark bổ sung tên bài: người dùng thật phải tự nêu; phải công bố là biến thể có tên bài | BM25 21,04%; BM25 có heading 29,02%; vector chưa đo (cần embedding mới) |
| Câu gốc, toàn kho | Chẩn đoán trên dev | Câu hỏi gốc | Nhiều câu không nói đang hỏi bài nào | Vector 17,01%; BM25 14,67% |
| Câu gốc, giới hạn đúng bài | Chẩn đoán trên dev, chỉ offline | Câu hỏi gốc + `doc_id` chuẩn | Thông tin đặc quyền; sản phẩm không có bộ lọc theo tài liệu; không đưa vào bảng chính | Vector 68,45% |

Runner: `question_mode: "title+question"` trong manifest (bảng chính), `--question-mode original` cho nhánh chẩn đoán thứ nhất; không dùng `gold doc_id` để lọc ở bất kỳ đâu. Nguồn số: [review-rag.md](review-rag.md).

### H3 - đã làm

| Việc | Nội dung | File |
|---|---|---|
| Phân tích phụ | 9 cột bổ sung, không đổi chỉ số đã đăng ký | [rag_secondary.py](../../../experiments/rag/rag_secondary.py) |
| Chấm LLM và kiểm tay mù | Answer Correctness, Faithfulness, mẫu chấm, Cohen's kappa. Mới chạy `count`/`mock` trong test | [rag_judge.py](../../../experiments/rag/rag_judge.py) |
| Preflight | Kiểm tĩnh và `--live` chỉ đọc. Mới chạy phần tĩnh | [h3_preflight.py](../../../experiments/rag/h3_preflight.py) |
| Checklist, giao diện với Khoa, rủi ro phép đo | - | [h3-integration-checklist.md](h3-integration-checklist.md) |

**Lỗi của runner đã sửa** (phát hiện khi đối chiếu mã backend):
- Địa chỉ backend ghi sai `localhost:8080` (là Bifrost) → `http://localhost:8081/api`.
- Retrieval-test hai lượt cho mọi câu làm embedding gấp đôi → chỉ hỏi lại câu bị cổng chặn hết.
- Runner ghi đè cấu hình của creator và không trả lại → lưu và khôi phục.
- Truy hồi lỗi bị backend nuốt, câu vẫn được tính → ghi `empty_retrieval`.

**Kiểm `content_refused` trên 836 câu trả lời H2 đã lưu:** khớp dòng STATUS 811 câu, lệch 25 (20 câu STATUS từ chối nhưng nội dung trả lời, 5 câu ngược lại). So với nhãn đọc tay của AI thì còn sót ít nhất 1 cách nói không phải cụm mẫu; đây là heuristic.

Test: `python -m unittest test_h3_quality test_eval_rag_product test_eval_rag_e2e` - 70 test pass.

### Còn lại

- Hùng kiểm lại 10 câu H1 và 39 ca H2.
- H3 thử 5 câu dev mỗi bộ qua backend thật (cần K1, agent, tài khoản), chạy `h3_preflight.py --live` trước; chi phí trình duyệt riêng.
- Chờ Khoa: K1 (ConditionalQA có đáp án), K2a/K2b (tên tham số, cách nhận ra kho contextual).
- Sau K3: khóa R5, cỡ mẫu, chạy ba bảng, rồi chấm trên mẫu.

## Review — Khoa (26/12)

Review H2 và H3 (K6). Đọc tasks.md mục H2/H3, toàn bộ log này, mã runner, rồi tự chạy lại phần offline. **Chi phí API: 0 USD.** Không sửa file nào của Hùng.

### Đã kiểm và khớp

| Nội dung | Cách kiểm | Kết quả |
|---|---|---|
| H2: bảng R (Answer Recall, tỷ lệ từ chối A1-A5) | Script riêng đọc `results/rag-h2-all-20261224/per_question.csv` (836 dòng), không dùng `h2_report*.py` | Chênh lệch, tỷ lệ từ chối, KTC 95% khớp đến chữ số thứ ba |
| H2: luật giữ 2 và 3 | Đếm lại trên N (Qasper) và C | A3 mất 5/12 (Qasper C) và 2/20 (MLQA C); A5 làm Qasper N giảm 3/40, MLQA C mất 3/20; A4 đạt cả hai. Khớp. **Kết luận "không nhánh nào được giữ" đúng** |
| H2: bảng A2 (D, X) | Đếm lại | 2/0, 5/3, 4/4. Khớp |
| `content_refused` so với STATUS | Gọi `rag_secondary.content_refused` trên 836 câu trả lời | 811 khớp, 25 lệch (20 + 5). Khớp |
| Test | `test_h3_quality test_eval_rag_product test_eval_rag_e2e test_k3_index test_prepare_k4` | 84 OK (70 của Hùng + 14 của Khoa) |
| Preflight tĩnh | Manifest giả do `k3_index.manifest` sinh (UUID giả, tập dev) | R0-R4 ĐẠT cả ba bộ; TRƯỢT duy nhất: 8 câu ConditionalQA dev dài quá 500 ký tự (xem dưới) |
| Tương thích API sau K5 | So khóa runner đọc với `RetrievalTestResponse.Hit` | Vẫn có `source_file`, `chunk_index`, `text`, `distance` (cosine thật kể cả khi bật BM25). Trường mới không làm runner lỗi |

Không kiểm được: sổ `cache/h2-ledger.json` và cache sqlite chỉ có trên máy Hùng (gitignore), nên chi phí 0,1950 USD và việc sinh lại `per_question.csv` từ cache chưa được đối chiếu độc lập.

### Lỗi cần sửa trước khi chạy K3/H3

1. **Runner dừng ở R3/R4.** `locate()` cắt lại tài liệu bằng `chunking.params` của cấu hình. Manifest K3 có `metadata_prefix: true` trong R3/R4, nên `chunk()` của ai-service ném `ValueError: Unknown parameter(s) for 'structure': ['metadata_prefix']`. Đã tái hiện bằng lệnh gọi trực tiếp `eval_rag_product.locate`.
   - Lỗi xảy ra sau khi đã truy hồi mọi câu của R3 (tốn embedding câu hỏi, dưới 0,01 USD), trước lượt chat đầu tiên, nên không mất tiền chat.
   - `ValueError` không nằm trong `except` của `run()`, nên runner dừng hẳn. `finally` vẫn trả lại cấu hình agent.
   - Preflight tĩnh không bắt được.
   - Đề xuất: `params.pop("metadata_prefix", None)` trước khi gọi `chunk()`. `chunk_text` của kho có tiền tố giống hệt kho không tiền tố, vì tiền tố nằm ở cột `context_prefix` riêng. Thêm một test R3 cho `locate`.
2. **`MAX_QUESTION_CHARS = 500` đã cũ.** Backend nhận 2.000 (`RetrievalTestRequest.MAX_QUESTION_CHARS`). Hiện 8 câu ConditionalQA dev (dài nhất 697 ký tự) bị ghi lỗi `question_too_long_for_retrieval_test`. Tập test cả ba bộ và tập K4 không có câu nào quá 500.

### Nhận định thống kê cần sửa

- **"A4 giảm từ chối trên MLQA có ý nghĩa (p Holm 0,014)" không vững.**
  - Trên MLQA R có 6 câu hết từ chối và 0 câu mới bị từ chối.
  - `rag_stats.paired` lấy p là tỷ lệ bootstrap rơi về phía bên kia số 0. Khi mọi câu lệch cùng một chiều, phía bên kia chỉ còn các mẫu không chứa câu lệch nào, nên p rất nhỏ.
  - Phép McNemar chính xác cho 6 câu lệch cùng chiều: p = 0,031, Holm qua ba nhánh = **0,094**, tức không có ý nghĩa.
  - Các p khác của chỉ số từ chối cũng lớn hơn khi dùng McNemar (Qasper A3 0,086 thành 0,196), nhưng vẫn cùng kết luận.
  - Answer Recall A3 vẫn giảm có ý nghĩa theo cả hai cách.
- Kết luận giữ hay bỏ **không đổi**, vì luật giữ dùng Answer Recall. Chỉ cần sửa câu chữ ở log này (bảng H2 đợt 2 và mục "Kết luận H2") và [h2-report.md](h2-report.md) (đoạn A4 và bảng). Ví dụ: "từ chối giảm 6/60 câu, chưa đủ bằng chứng sau Holm", hoặc nêu rõ phép kiểm đang dùng.
- Đề xuất: với chỉ số nhị phân ghép cặp (từ chối, Negative Rejection) ở H3, dùng McNemar chính xác hoặc ghi rõ hạn chế của p bootstrap.

### Góp ý khác

- Dùng manifest do `k3_index.py` ghi, không dùng `CONFIGS`. Với `CONFIGS`, `check_knowledge_base` để R3 chạy trên kho không tiền tố mà không báo; manifest K3 chặn được (có test trong `test_k3_index.py`).
- **Qasper `title+question` với R3/R4:** tiền tố đoạn có tên bài, câu hỏi cũng có tên bài. Phần lớn chênh R3-R1 trên Qasper có thể đến từ khớp tên bài, không phải từ tiêu đề mục. Nên nói rõ khi diễn giải, và nếu kịp thì so thêm trên MLQA/ConditionalQA.
- `locate()` cắt lại bằng chunker trong máy chạy runner, nên phụ thuộc phiên bản ai-service. K4 vừa đổi cách ghép tên chương: không đổi ranh giới đoạn ba bộ K1 (đã đếm lại), chỉ đổi tiêu đề văn bản luật. Kho nạp từ V17 có sẵn `start_char`/`end_char` trong phản hồi retrieval-test, nên runner có thể dùng trực tiếp, đỡ phải cắt lại.
- Chưa có: `h3_preflight.py --live`, R5, tài khoản buyer, agent publish và mua, credit. Các việc này cùng phụ thuộc lượt nạp K3 đang chờ duyệt.

### Kết luận

- H2: **đạt.** Số liệu tái lập được từ dữ liệu từng câu và kết luận đúng theo luật đã đăng ký. Cần sửa một nhận định về ý nghĩa thống kê.
- H3: runner, preflight và chấm đã dựng kỹ, kiểm tĩnh đạt. **Chưa chạy được R3/R4** cho tới khi sửa lỗi 1. Nên sửa luôn lỗi 2 trước lượt chạy đầu.
