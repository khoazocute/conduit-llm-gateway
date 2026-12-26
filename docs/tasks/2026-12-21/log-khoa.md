# Nhật ký Khoa - tuần 21/12/2026

Kế hoạch: [tasks.md](tasks.md). Chẩn đoán: [review-rag.md](review-rag.md). Runner của Hùng: [h3-integration-checklist.md](h3-integration-checklist.md).

## 26/12 - K1 (dữ liệu ba bộ)

**Chi phí API: 0 USD.** Không gọi LLM hay embedding. Tải thêm `train.json` của ConditionalQA (dữ liệu công khai).

| Việc | Kết quả | File | Hùng cần làm |
|---|---|---|---|
| K1 - ba kho cố định, dev/test | Xong, chạy offline, runner `eval_rag_product.load_dataset` và `check_knowledge_base` đọc được cả 6 tập | [prepare_k1.py](../../../experiments/rag/prepare_k1.py) | Đối chiếu số câu, SHA bên dưới; xem quyết định cỡ test |
| ConditionalQA giữ scenario, đáp án, điều kiện, câu not_answerable | `load_conditionalqa(path, full=True)`; mặc định cũ giữ nguyên để không đổi dữ liệu 76b | [prepare_data.py](../../../experiments/rag/prepare_data.py) | - |
| Câu hỏi dài hơn 500 ký tự | Nâng giới hạn retrieval-test 500 -> 2000 ở backend, form và openapi; test mới 3 ca | [RetrievalTestRequest.java](../../../backend-gateway/src/main/java/com/conduit/backendgateway/dto/agent/RetrievalTestRequest.java), [RetrievalTestRequestTest.java](../../../backend-gateway/src/test/java/com/conduit/backendgateway/dto/agent/RetrievalTestRequestTest.java) | Không cần ghi lỗi "câu dài" trong runner nữa |
| `eval_backend_e2e.py` (tuần 14/12) | Dừng, trùng việc với `eval_rag_product.py` (H3). Giữ trong lịch sử, không phát triển tiếp | - | - |

Test: `RetrievalTestRequestTest` 3/3, `RagRetrievalTestServiceTest` 7/7.

### Thiết kế dữ liệu

- **Mỗi bộ một kho cố định** = tài liệu của mọi câu dev và test (trừ bài nguồn của câu âm MLQA tự tạo). Dev và test dùng chung kho, nên mỗi cấu hình chỉ mục chỉ nạp một lần cho cả hai. Kho chỉ gồm tài liệu có câu hỏi, cùng một luật cho cả ba bộ.
- **Dev** = câu đã dùng (chỉ để chọn cấu hình). **Test** = câu chưa dùng, loại theo qid và câu chuẩn hóa (NFC, chữ thường, bỏ dấu câu) so với mọi qid trong `results/*/*.csv` đã commit (1.950 qid), task81, câu probe-answer-contract và câu dev. Với ConditionalQA so trên câu gốc, trước khi ghép tình huống.
- **Cỡ test 150 câu có đáp án + 50 câu không có đáp án mỗi bộ** (seed 42). Lý do: Hùng đề nghị tối đa 200 câu mỗi bộ cho H3; 50 câu âm đồng đều để Negative Rejection ba bộ có cùng cỡ mẫu. Đổi được bằng hằng số `N_TEST_ANS`, `N_TEST_UNANS`, `N_NEG`.
- Qasper giữ câu gốc; runner tự ghép tên bài (dòng `# ...` đầu tài liệu) khi `question_mode = "title+question"`. ConditionalQA: `question` = scenario + câu gốc, giữ `original_question`, `scenario`, `answers` và `conditions` cùng thứ tự.
- File nạp là `.txt` (backend chỉ nhận .pdf/.txt). Tên file: Qasper `<mã arXiv>.txt`, ConditionalQA `<đường dẫn gov.uk>.txt`, MLQA `<tên bài Wikipedia>.txt`. Ánh xạ tên file -> doc_id ở `files.json`, khai vào manifest mục `files`.

### Số liệu (đầu ra `experiments/rag/data/prepared-k1/<bộ>/`, gitignore, sinh lại bằng script)

| Bộ | Kho | Tài liệu dùng chung dev/test | Token kho (cl100k) | USD/lần lập chỉ mục | Dev | Test |
|---|---:|---:|---:|---:|---|---|
| Qasper | 375 bài | 97 | 1.820.766 | 0,036 | 400 có đáp án (76b) + 79 không (83) | 150 có đáp án + 50 không (unanswerable dev v0.3) |
| ConditionalQA | 219 trang | 0 | 358.902 | 0,007 | 271 có đáp án + 14 not_answerable (toàn bộ dev.json) | 150 + 50 (train.json) |
| MLQA tiếng Việt | 243 bài | 73 | 940.913 | 0,019 | 400 (76b) + 50 câu âm tự tạo | 150 + 50 câu âm tự tạo |

USD/lần lập chỉ mục là chi phí embedding nội dung gốc với text-embedding-3-small; K2b thêm tiền tố metadata sẽ tăng nhẹ. Ba bộ một lần lập chỉ mục khoảng 0,063 USD.

| Bộ | SHA-256 docs.jsonl | SHA-256 dev/questions.jsonl | SHA-256 test/questions.jsonl |
|---|---|---|---|
| Qasper | `f84c4eb654c30a55…` | `517b8273858ca6ba…` | `6bd28db30eadcf08…` |
| ConditionalQA | `3cbd06bc4c5de53d…` | `6f59609dbe9b7b34…` | `0d7ecf77c34e10f9…` |
| MLQA | `eab1db822bd45f06…` | `99ac5169a72b67db…` | `6ebbfe06cace0bb0…` |

SHA đầy đủ, nguồn, số câu bị loại theo lý do: `report.json` của từng bộ.

### Phát hiện quan trọng

- **ConditionalQA dev và train không chung tài liệu nào** (dev 59 trang, train 436 trang). Kho ConditionalQA vì vậy gồm hai nhóm tách biệt: câu test không bao giờ có bằng chứng ở tài liệu của dev và ngược lại. Câu dev vẫn tìm trên toàn kho (nhiều nhiễu hơn kho 59 trang của TASK-76b), nên Recall dev qua sản phẩm sẽ không bằng số offline trong review-rag.
- **8 câu dev ConditionalQA dài hơn 500 ký tự** (dài nhất 697). Review-rag ghi 7; khác 1 câu vì tôi gộp khoảng trắng trong tình huống. Test dài nhất 476. Đã nâng giới hạn lên 2000.
- `prepare_data.py` cũ không chỉ bỏ `scenario` mà còn bỏ `answers`, điều kiện và **loại hẳn câu not_answerable**. Bản mới giữ đủ.
- **Câu âm MLQA:** 321 câu chưa dùng có bài nguồn nằm ngoài kho, 207 câu qua sàng lọc (chuỗi đáp án chuẩn hóa không xuất hiện trong tài liệu nào của kho), lấy 100 (50 dev, 50 test). Sàng lọc chuỗi không bắt được căn cứ diễn đạt khác; **chưa kiểm tay**. Một số câu khá mơ hồ (vd. "Loại địa hình nào có nhiều trong đồi núi?") nên có thể có bài khác trả lời được theo nghĩa rộng.
- Kho Qasper lớn hơn tập offline của review-rag (375 so với 266 bài) vì thêm bài của câu test và câu không đáp án. Số offline cũ chỉ để đặt giả thuyết, cần đo lại trên kho này.

### Cần bàn cùng nhau

1. **Cỡ test 150 + 50 mỗi bộ**: đồng ý không? Tăng lên 200 + 50 thì Qasper vẫn còn 521 câu ứng viên, ConditionalQA 2.246, MLQA 1.576.
2. **Câu âm MLQA**: đề nghị Hùng hoặc tôi kiểm tay 50 câu test trước khi khóa (đọc câu, tìm bằng từ khóa trong kho). Dev để nguyên nhãn tự động.
3. Ba mục "Cần bàn" trong [log-khoa tuần 14/12](../2026-12-14/log-khoa.md) coi như đã đóng theo kế hoạch mới: dùng kho chung theo bộ thay pool 10 tài liệu; ngân sách theo bảng tasks.md mục 6; chạy thử 5 câu theo H3.

### Còn lại

- K2a, K2b, K3, K4, K5 chưa bắt đầu.
- Kiểm tay 50 câu âm MLQA của test.
