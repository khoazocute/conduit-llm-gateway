# Vẽ lại sơ đồ của bản nháp KLTN bằng draw.io

Mục tiêu: mọi sơ đồ trong báo cáo cùng một phong cách với hình topology, chữ đủ to khi in A4, và còn file `.drawio` để sửa.
Hình mẫu: `docs/figures/hinh-4-x-topology.png` (Hùng gửi kèm trong DM).

## 1. Chia việc

| Người | Hình | Trạng thái |
|---|---|---|
| Hùng | 3.2, 3.3, 4.1, 4.2, 4.3, 4.5, 4.6 (dùng topology), 4.11, 4.13, 5.1 | Đã vẽ |
| Khoa | 2.1, 3.1, 4.4, 4.7, 4.8, 4.9, 4.10, 4.12 | Cần vẽ |

Biểu đồ số liệu (5.9 - 5.12) và ảnh chụp giao diện (5.2 - 5.8) giữ nguyên.

## 2. Công cụ

- VS Code: cài extension **Draw.io Integration** (hediet.vscode-drawio), rồi mở file `.drawio` là vẽ được.
- Hoặc vào https://app.diagrams.net, chọn Open Existing Diagram.
- Cách nhanh nhất: chép một file có sẵn trong `docs/figures/drawio/`, đổi tên, rồi sửa chữ và thêm bớt khối.
  - Sơ đồ khối: chép `hinh-4-2-chuc-nang-admin.drawio`.
  - Lưu đồ: chép `hinh-3-3-quy-tac-quyet-dinh.drawio`.
  - Kiến trúc: chép `hinh-4-x-topology.drawio`.

## 3. Quy ước phong cách

- **Khổ:** rộng 900 - 1000 px (chỉ topology rộng 1200), cao không quá 1,4 lần rộng. Xếp dọc, đừng kéo ngang: trang A4 chỉ rộng 451 pt, hình càng rộng thì chữ càng nhỏ.
- **Chữ:** Helvetica; tiêu đề khối 22 đậm, nội dung 20, ghi chú và nhãn mũi tên tối thiểu 18.
- **Màu (nền / viền):**
  - khối chính `#EEF5F2` / `#B7D3C8`;
  - khối con `#FFFFFF` / `#D5E5DE`;
  - tác nhân, bên ngoài `#F4F2F9` / `#CFC8E3`;
  - dữ liệu `#EFF4F7` / `#C3D3DD`;
  - kết quả `#FFF3E6` / `#F0B27A`;
  - chữ `#1F2A37`, chữ phụ `#4B5563`.
- **Mũi tên:** vuông góc bo góc, màu `#0F766E`; luồng bảo mật hoặc webhook màu `#5B4B8A`.
- **Nét đứt:** ranh giới hạ tầng, hoặc phần chưa hiện thực (ghi chú thích ngay trong hình).
- **Không** đặt tiêu đề "Hình x.y" bên trong ảnh; chú thích đã có trong Doc.
- Mũi tên không đè lên chữ, không chạy xuyên qua khối.
- **Icon:** kéo từ thư viện của draw.io, hoặc chép icon từ file topology.

## 4. Xuất ảnh và thay trong Doc

1. Xuất PNG: File → Export as → PNG, Zoom 200%, Border 10, nền trắng, bỏ chọn Transparent.
2. Lưu `docs/figures/<tên>.png` và `docs/figures/drawio/<tên>.drawio`, cùng tên.
3. Trong Doc: bấm vào hình cũ → Replace image → Upload from computer.
4. Kéo ảnh rộng hết lề trang; hình cao thì giới hạn để chú thích nằm cùng trang.
5. Đọc lại đoạn mô tả hình: nội dung hình và chữ phải khớp.

## 5. Nội dung từng hình của Khoa

Vẽ theo mã nguồn hiện tại, không chép hình cũ nếu hình cũ sai.

- **2.1 - tiêu chí đối chứng nền tảng AI agent** (`hinh-2-1-tieu-chi`): giữ các tiêu chí đang có, xếp thành lưới 2 cột.
- **3.1 - phân loại chiến lược định tuyến** (`hinh-3-1-chien-luoc`): giữ các nhóm đang có, vẽ dạng cây dọc.
- **4.4 - chức năng User** (`hinh-4-4-chuc-nang-user`): theo bố cục Hình 4.2. Nét đứt cho phần chưa hiện thực: VNPay, nạp thêm credit, đánh giá agent.
- **4.7 - tuần tự luồng chat** (`hinh-4-7-tuan-tu-chat`): danh sách thông điệp có sẵn trong hàm `main()` của `experiments/analysis/make_diagrams.py` (Hình 4.7); thêm bước truy hồi RAG trước khi gọi proxy. Dùng shape UML → Lifeline.
- **4.8 - chi tiết Gateway Module** (`hinh-4-8-pipeline-gateway`): 7 bước có sẵn trong cùng script (Hình 4.8), xếp dọc, nhánh lỗi ở bên phải.
- **4.9 - sơ đồ lớp Provider Adapter** (`hinh-4-9-provider-adapter`): lấy tên lớp và phương thức từ code (`ProxyChatClient`, `HttpProxyChatClient` và các lớp liên quan).
- **4.10 - tuần tự webhook idempotent** (`hinh-4-10-tuan-tu-webhook`): danh sách thông điệp trong cùng script (Hình 4.10).
- **4.12 - ERD** (`hinh-4-12-erd`): đối chiếu `docs/erd.dbml` với các file Flyway, gồm cả bảng RAG. Chỉ ghi khóa và 3 - 5 cột chính mỗi bảng để chữ còn đọc được; draw.io có Arrange → Insert → Advanced → SQL.

## Lưu ý

`experiments/analysis/make_drawio.py` là script sinh bản đầu cho các hình của Hùng.
Chạy lại sẽ **ghi đè chỉnh sửa tay**; nếu cần chạy, truyền đúng tên hình muốn sinh lại (vd. `4.2`).
