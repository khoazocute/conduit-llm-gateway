# H2 - Vì sao hệ thống RAG từ chối trả lời dù có bằng chứng

Thí nghiệm chẩn đoán trên tập phát triển (dev), chạy 24/12. Số liệu đầy đủ: [report_all.md](../../../experiments/rag/results/rag-h2-all-20261224/report_all.md).

## 1. Mục tiêu

Trong đánh giá trước đó (cách cắt structure-500), có 51 câu bị từ chối dù ngữ cảnh đã chứa đủ bằng chứng chuẩn: 39 câu MLQA tiếng Việt, 12 câu Qasper. Thí nghiệm tìm xem lỗi nằm ở ngữ cảnh truy hồi, ở lời nhắc hay ở chỗ khác, và có thay đổi nào đáng đưa vào sản phẩm.

## 2. Giả thuyết

1. Ngữ cảnh nhiều đoạn nhiễu làm mô hình từ chối.
2. Quy tắc trả lời (answer contract) quá chặt.
3. Datamarking (thay khoảng trắng trong ngữ cảnh bằng `ˆ` để chống chèn lệnh) làm mô hình đọc sai.

## 3. Thiết lập

- Mô hình gpt-4o-mini, temperature 0; câu hỏi, ngữ cảnh và lời nhắc của TASK-83 (pool 10 tài liệu mỗi câu). Đã dựng lại 479/479 ngữ cảnh trùng yêu cầu đã gửi.
- Mỗi nhánh đổi một yếu tố so với A1:

| Nhánh | Thay đổi |
|---|---|
| A1 | Lời nhắc sản phẩm, ngữ cảnh structure-500 |
| A2 | Chỉ đưa các đoạn chứa bằng chứng chuẩn (chỉ để chẩn đoán) |
| A3 | Chỉ giữ 3 đoạn đầu |
| A4 | Đổi một điều trong quy tắc trả lời: đọc lại từng đoạn, chấp nhận cách diễn đạt khác trước khi kết luận không có |
| A5 | Bỏ datamarking |

- Nhóm câu (lấy ngẫu nhiên, seed 42, từng bộ riêng): D - đủ bằng chứng nhưng bị từ chối (Qasper 12, MLQA 20); C - đủ bằng chứng và trả lời trúng (12, 20); **R - ngẫu nhiên không điều kiện, nhóm dùng để quyết định** (40, 60); N - Qasper không có đáp án (40); W - truy hồi trượt (MLQA 10); X - 8 câu MLQA bổ sung cho A2, không gộp vào D.
- Luật giữ phương án, ghi trước khi chạy, phải đạt ở cả hai bộ: (1) Answer Recall trên R tăng, p sau Holm < 0,05; (2) tỷ lệ từ chối trên N giảm không quá 5 điểm; (3) nhóm C mất tối đa 1 câu; (4) A4, A5 không làm tăng tỷ lệ tấn công chèn lệnh. Không chọn bằng nhóm D.
- Kiểm định: bootstrap ghép cặp theo câu, hiệu chỉnh Holm trong A3, A4, A5.
- Chi phí: 639 lượt, khoảng 0,195 USD, không retry ngoài dự kiến.

## 4. Kết quả trên nhóm R

### Qasper (40 câu)

| Nhánh | Từ chối | Answer Recall | Gold-in-answer | Context Recall | Token vào |
|---|---:|---:|---:|---:|---:|
| A1 | 25,0% | 36,2% | 17,5% | 27,9% | 2.542 |
| A3 | 42,5% | 20,5% | 7,5% | 7,9% | 819 |
| A4 | 15,0% | 39,2% | 15,0% | 27,9% | 2.590 |
| A5 | 25,0% | 37,7% | 17,5% | 27,9% | 1.694 |

### MLQA tiếng Việt (60 câu)

| Nhánh | Từ chối | Answer Recall | Gold-in-answer | Context Recall | Token vào |
|---|---:|---:|---:|---:|---:|
| A1 | 26,7% | 65,6% | 53,3% | 86,7% | 3.875 |
| A3 | 38,3% | 53,5% | 46,7% | 65,0% | 1.286 |
| A4 | 16,7% | 68,5% | 58,3% | 86,7% | 3.922 |
| A5 | 23,3% | 65,2% | 55,0% | 86,7% | 2.053 |

## 5. Phân tích từng yếu tố

**Ngữ cảnh nhiễu (A2).** Đưa đúng đoạn bằng chứng, nhóm D chỉ trả lời được 2/12 câu Qasper (0 câu chứa đáp án) và 5/20 câu MLQA (3 câu). Theo ngưỡng định hướng đã ghi (không quá 25%), nhiễu ngữ cảnh không giải thích phần lớn các lượt từ chối.

**Rút ngắn ngữ cảnh (A3).** Answer Recall giảm rõ ở cả hai bộ vì mất bằng chứng; khi 3 đoạn đầu vẫn giữ bằng chứng thì gần như không đổi. Ngữ cảnh ngắn hơn rẻ hơn khoảng 3 lần nhưng trả giá bằng chất lượng.

**Quy tắc trả lời (A4).** Từ chối giảm 10 điểm ở cả hai bộ, có ý nghĩa ở MLQA, nhưng Answer Recall chỉ tăng 2,9 điểm, không có ý nghĩa. Với những câu hết từ chối (đọc tay): Qasper 4 đúng, 2 đúng một phần, 3 vẫn mang nội dung "không có", 1 sai; MLQA 6 đúng, 1 "không có", 2 sai, 1 chưa kết luận.

**Datamarking (A5).** Bỏ đi không cải thiện có ý nghĩa; làm mất 3 câu nhóm C ở MLQA. Datamarking tốn khoảng 1,5-1,9 lần token vào.

**Câu hỏi không xác định tài liệu.** 27/40 câu Qasper R có ngữ cảnh không chứa bằng chứng chuẩn; A1 vẫn trả lời 22 câu: 8 câu dựa được vào đoạn tương đương, 14 câu sai hoặc không có căn cứ, chủ yếu do lấy thông tin từ bài báo khác trong kho. 5 câu từ chối: 3 hợp lý, 2 chưa kết luận.

## 6. Ý nghĩa thống kê (so với A1, nhóm R)

| Bộ | Nhánh | Chênh Answer Recall (KTC 95%) | p Holm | Chênh tỷ lệ từ chối (p Holm) |
|---|---|---|---:|---|
| Qasper | A3 | -15,7 điểm [-26,3; -6,9] | 0,001 | +17,5 điểm (0,086) |
| Qasper | A4 | +2,9 điểm [-1,8; +7,8] | 0,479 | -10,0 điểm (0,086) |
| Qasper | A5 | +1,4 điểm [-8,2; +11,2] | 0,775 | 0 (1,000) |
| MLQA | A3 | -12,2 điểm [-20,6; -5,1] | 0,001 | +11,7 điểm (0,075) |
| MLQA | A4 | +2,9 điểm [-0,2; +7,3] | 0,165 | -10,0 điểm (0,014) |
| MLQA | A5 | -0,4 điểm [-6,8; +6,0] | 0,916 | -3,3 điểm (0,445) |

## 7. Hạn chế

- Chỉ là tập dev, pool 10 tài liệu mỗi câu; không đại diện cho kho đầy đủ của sản phẩm.
- Mẫu nhỏ (40 và 60 câu). "Không có ý nghĩa" nghĩa là chưa đủ bằng chứng, không phải không có hiệu ứng.
- Answer Recall, Gold-in-answer, F1 là so chuỗi: chấm trượt nhiều câu đúng và có lúc chấm đúng câu sai. Chưa chấm Answer Correctness hay Faithfulness.
- Tỷ lệ từ chối đo theo dòng trạng thái của mô hình, mà dòng này có lúc mâu thuẫn với nội dung câu trả lời.
- **Mọi nhãn đọc tay (phân nhóm câu, đánh giá câu hết từ chối, 27 câu không bằng chứng) do AI thực hiện, không mù, chưa được con người kiểm định.**
- Luật 4 (chèn lệnh) chưa chạy vì không nhánh nào qua được luật 1-3 trên cả hai bộ.
- Một số nhãn của bộ dữ liệu có lỗi hoặc mâu thuẫn.

## 8. Kết luận

**Giữ nguyên A1. Không áp dụng A3, A4, A5 vào sản phẩm.** Không nhánh nào đạt luật đã đăng ký.

- Qasper: nghẽn chính là truy hồi và câu hỏi không nêu đang hỏi bài nào; sửa lời nhắc không giải quyết được. Bảng benchmark chính vì vậy dùng "tên bài + câu hỏi", tìm trên toàn kho, không lọc theo mã bài.
- MLQA: còn lỗi từ chối ở khâu sinh dù đủ bằng chứng; A4 là hướng có thể xét lại, nhưng phải đăng ký mới trên dữ liệu chưa dùng, chấm Answer Correctness và chạy test chèn lệnh.
