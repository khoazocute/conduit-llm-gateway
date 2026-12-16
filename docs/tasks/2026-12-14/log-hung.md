# Nhật ký Hùng - tuần 14/12

| Việc | Kết quả | File | Khoa cần làm |
|---|---|---|---|
| 16/12: áp kết quả TASK-83 vào mặc định sản phẩm | Ngưỡng 0,73 → 0,67; form mặc định structure-500, ngân sách 5.000 ký tự; `mvn test` 297/297, `tsc` và lint đạt | `application.yml`, `rag-config-form.tsx`, `pipeline-editor.tsx`, `RagPipelineTest.java`, `experiment-results.md` mục 21 | Đọc lại 4.4.4, câu cuối 5.4.2.5 và 6.3 trong Doc |
| 16/12: thống nhất cách gọi Tailwind | Đã sửa Bảng 3.2 và mục 4.3 | Google Doc | - |

## Phát hiện quan trọng
- Với kho đồ thị và kho lai, đoạn 500 ký tự làm số lượt gọi trích đồ thị tăng khoảng gấp đôi và giới hạn 100 đoạn mỗi file chứa được ít chữ hơn. TASK-83 chỉ đo kho vector.

## Cần bàn cùng nhau
- Bảng kiểm thử chấp nhận ở Chương 5 ghi `e2e_test.sh` 66 kiểm tra, mục 5.4.1 ghi 123.
