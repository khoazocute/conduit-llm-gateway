# Nhật ký Hùng - tuần 14/12

| Việc | Kết quả | File | Khoa cần làm |
|---|---|---|---|
| 16/12: áp kết quả TASK-83 vào mặc định sản phẩm | Ngưỡng 0,73 → 0,67; form mặc định structure-500, ngân sách 5.000 ký tự; `mvn test` 297/297, `tsc` và lint đạt | `application.yml`, `rag-config-form.tsx`, `pipeline-editor.tsx`, `RagPipelineTest.java`, `experiment-results.md` mục 21 | Đọc lại 4.4.4, câu cuối 5.4.2.5 và 6.3 trong Doc |
| 16/12: thống nhất cách gọi Tailwind | Đã sửa Bảng 3.2 và mục 4.3 | Google Doc | - |
| 16/12: rà toàn bộ bản nháp và sửa nhật ký webhook sai chữ ký | Sửa câu cũ và số lệch trong Doc, thay Hình 5.13-5.16. Dòng `invalid_signature` trước đây bị rollback, nay được lưu; `mvn test` 299/299 | `PurchaseService.java`, `PurchaseWebhookAuditTest.java`, Google Doc | Chụp lại Hình 5.2, 5.3, 5.6 (lộ Gmail cá nhân, agent thử) |
| 17/12: bổ sung test mã hóa API key theo phản biện | 4 ca cho `AesGcmCipher`, 1 ca cho `AdminApiKeyService`; `mvn test` 304/304 | `AesGcmCipherTest.java`, `AdminApiKeyServiceTest.java` | - |
| 17/12: sửa bản nháp theo cách chấm của 2 bản phản biện | Bỏ "phụ giá 50%", thêm Bảng 5.4 phân quyền (bảng RAG thành 5.5), checksum ở Phụ lục F, trích dẫn số, câu chữ | Google Doc | Đọc lại Doc; cập nhật mục lục và danh mục bảng trước khi xuất PDF |
| 17/12: lập kế hoạch tối ưu RAG sau TASK-83 (áp dụng Chain-of-Note) | Chưa chạy thí nghiệm, chưa sửa code | `RAG_evolve.md` | Đọc và nhận việc ở mục 10 |

## Phát hiện quan trọng
- Với kho đồ thị và kho lai, đoạn 500 ký tự làm số lượt gọi trích đồ thị tăng khoảng gấp đôi và giới hạn 100 đoạn mỗi file chứa được ít chữ hơn. TASK-83 chỉ đo kho vector.

## Cần bàn cùng nhau
- Bảng kiểm thử chấp nhận ở Chương 5 đã sửa thành 123 cho khớp mục 5.4.1.
