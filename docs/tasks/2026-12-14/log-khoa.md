# Nhật ký Khoa - tuần 14/12

| Việc | Kết quả | File | Hùng cần làm |
|---|---|---|---|
| 19/12: bốc tập test cuối cho RAG evolve (`RAG_evolve.md` mục 7) | Qasper có đáp án 200 câu, MLQA tiếng Việt 200 câu, Qasper không có đáp án 100 câu. Chưa ai xem kết quả trên tập này. 0 USD | `experiments/rag/prepare_final.py`, `prepare_data.py` (thêm tham số `path` cho `load_qasper`), `data/README.md` | Đọc mục "Tập test cuối" bên dưới, nhất là câu không có đáp án lấy từ dev/train |
| 19/12: script đánh giá đầu-cuối qua backend Java | Viết xong, 18 test offline đạt (cùng 16 test cũ của `eval_rag_e2e.py`). **Chưa chạy với backend**, chưa gọi API trả phí | `experiments/rag/eval_backend_e2e.py`, `test_eval_backend_e2e.py`, `configs/final-default.json` | Duyệt lần chạy thử và chốt 3 điểm ở "Cần bàn cùng nhau" |

## Tập test cuối (đăng ký trước khi chạy)

- Lệnh: `experiments/rag/.venv/Scripts/python -I experiments/rag/prepare_final.py` -> `data/prepared-final/` (gitignore, sinh lại được). Chạy hai lần, mã băm trùng nhau.
- **Loại câu đã dùng:** mọi qid trong cột `qid` của `results/*/*.csv` đã commit (TASK-76, 76b, 81, 82, 83, cổng liên quan, truy hồi lai), `data/task81_qasper.jsonl`, và câu trùng nguyên văn với câu hỏi trong `results/probe-answer-contract-*/answers.jsonl`. Tổng 1.950 qid. Chỉ dựa vào file đã commit nên máy nào chạy cũng ra cùng mẫu. Mẫu cũ có trên máy (`prepared`, `prepared-76b`) được kiểm là nằm trọn trong tập loại.
- **Câu có đáp án:** giống `prepare_task83.py`. Random(42) trên danh sách câu chưa dùng (sắp theo qid), pool 10 tài liệu (tài liệu của câu + 9 tài liệu khác của mẫu).
  - Qasper test v0.3: còn 544 câu, bốc 200.
  - MLQA vi-vi test: còn 1.576 câu, bốc 200.
- **Câu không có đáp án (mọi người gán nhãn đều ghi unanswerable): tập test Qasper đã hết.** TASK-83 dùng cả 79 câu. Lấy từ gói train-dev v0.3 cùng nguồn chính thức, theo thứ tự chất lượng nhãn:
  - Toàn bộ dev: 57 câu (60 câu, bỏ 3 câu trùng nguyên văn câu probe "Do they report results only on English data?").
  - Thêm 43 câu từ train, Random(42), cho đủ 100.
  - Chỉ **23/100 câu có >= 2 người cùng ghi unanswerable**; còn lại do 1 người gán, nên nhãn yếu hơn tập test. Mỗi câu ghi `split` và `n_annotators`; script đánh giá báo thêm dòng `qasper_unanswerable_ge2`.
  - Dự án không huấn luyện gì nên dùng câu của tập train để đánh giá vẫn hợp lệ.

| Bộ | Câu | Tài liệu | SHA-256 `questions.jsonl` | SHA-256 `docs.jsonl` |
|---|---|---|---|---|
| qasper | 200 | 162 | `23ce11fd4d097a3ce2864bd31f368a39a38e948fe15f0dd222cacd8850cdc291` | `151706b43ef98a9595c7f1fdd04e925dc25ed2bdfa2cceb13c4eb031ccf8a10b` |
| qasper_unanswerable | 100 | 90 | `6d2541aa6e704e90e3043c4b0cb5b65b46186744e9382d231adcdb92d07bdd63` | `b170c4f5df118f7ca39c2d82daf2fe9edf26fb7dd68bd32d738a4b08db5a36c7` |
| mlqa | 200 | 133 | `334edb08f25a4a164a983b5e279f2a32fc2316d394d0c69a0880f638e3fc44f4` | `2b9bf682e45944345c276cb589b53981298aaf1b7481f2ee7df3744591aaeba9` |

## Script đánh giá qua backend (`eval_backend_e2e.py`)

Mỗi câu đi đúng vòng của người dùng: creator tạo agent, cấu hình RAG, nạp tài liệu; admin duyệt; buyer mua; mở hội thoại mới rồi chat SSE. Cách chấm giữ nguyên TASK-83 (gọi lại hàm của `eval_rag_e2e.py`).

- **Lấy số từ đâu:**
  - Câu trả lời, `answer_status`, `grounded`, credit, `latency_ms`: SSE của `POST /conversations/{id}/messages`.
  - Đoạn đã truy hồi (Context Recall/Precision): `POST /agents/{id}/rag-config/retrieval-test`, vì chat không trả văn bản đoạn. Khi câu không bị từ chối, script đối chiếu với nguồn trích của chat (cột `sources_match`).
  - Vị trí ký tự của đoạn: backend không lưu. Tính lại bằng chunker của ai-service, rồi **đối chiếu MD5 từng đoạn với `kb_chunks`** sau khi nạp; lệch một đoạn là dừng.
  - Token: bảng `usage_logs` (API không trả).
- **Phát hiện khi đọc code:** `structure-500` và ngân sách 5.000 ký tự **chỉ là mặc định của form frontend**. Backend không có `rag_config` thì vẫn chạy đường cũ (top-4, `fixed-1000`, không lọc). Script PUT đầy đủ `rag_config` trước khi nạp.
- **`instructions`:** agent đã duyệt không sửa được qua API (chỉ draft/rejected), nên script đặt bằng SQL cho mọi agent, cùng cách các script cũ đổi role.
- **An toàn chi phí:** `count` (0 USD) chạy trước để xin duyệt; `--max-usd` dừng khi chạm trần; `--max-errors` dừng khi lỗi liên tiếp; `--resume` chạy tiếp mà không gọi lại câu đã có; `--no-chat` chỉ kiểm truy hồi.
- **`compare`:** áp luật giữ/bỏ của `RAG_evolve.md` mục 6 (bootstrap ghép cặp 10.000 lần, seed 42). "Kém có ý nghĩa" = CI95 nằm hẳn về phía xấu.

**Ước tính chi phí (lệnh `count`, chưa gọi API):**

| Khoản | Lượt | USD |
|---|---|---|
| Nạp tài liệu, mỗi câu một agent pool 10 tài liệu | 500 agent, 5.000 file, 23,8 triệu token embedding | 0,476 |
| Chat cấu hình mặc định | 500 lượt gpt-4o-mini, ~4.150 token vào/câu (ước rộng tay; TASK-83 đo 3.206) | 0,323 |
| Chat Chain-of-Note (giả định 300 token ra/câu) | 500 lượt | 0,401 |
| Judge, 100 câu đầu mỗi bộ có đáp án, mỗi cấu hình | 2 × 200 lượt | 0,144 |
| **Tổng test cuối, 2 cấu hình** | | **~1,34** |

Nạp tài liệu chỉ làm một lần, dùng chung cho mọi cấu hình không đổi chunking (Chain-of-Note và RankGPT không đổi chunking).

## Phát hiện quan trọng
- Tập test Qasper v0.3 không còn câu không có đáp án nào chưa dùng; phải lấy từ dev/train với nhãn yếu hơn (23/100 câu có >= 2 người gán).
- Sản phẩm chỉ có cấu hình `structure-500` + ngân sách 5.000 ký tự khi creator lưu form. Agent chưa lưu cấu hình RAG vẫn chạy `fixed-1000` top-4.

## Cần bàn cùng nhau
1. **Bố trí kho tài liệu cho test cuối:** đề xuất **pool 10 tài liệu mỗi câu** (0,48 USD embedding, so được với số dev). Phương án rẻ là một agent cho cả bộ (0,04 USD), nhưng Qasper hỏi "they ..." trên 162 bài thì gần như không truy hồi được, và số không so được với dev.
2. **Ngân sách:** test cuối khoảng 1,34 USD cho 2 cấu hình, hơi trên mức 1,2 USD của `RAG_evolve.md` mục 11.
3. **Duyệt chạy thử 5 câu/bộ** (`setup --max-q 5` + `run --max-q 5`):
   - 15 agent, 150 file, khoảng 0,014 USD embedding.
   - 15 lượt chat gpt-4o-mini, khoảng 0,01 USD.
   - Tổng dưới 0,03 USD, nhưng trên 10 lượt gọi nên cần Hùng xác nhận theo D1.
   - Chạy thử trên **tập dev `prepared-83`** để không chạm tập test. Khoa đã sinh lại tập này bằng `prepare_task83.py`: trùng đúng 479 câu của TASK-83 (lệnh `count`: 0,0135 USD embedding + 0,009 USD chat).
   - Lệnh chạy thử: `setup --data data/prepared-83 --config configs/final-default.json --max-q 5`, rồi `run --config configs/final-default.json --max-q 5 --max-usd 0.05`.
