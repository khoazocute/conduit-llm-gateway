# H2 - tổng hợp A1-A5 (DEV, gpt-4o-mini)

Sinh bởi `h2_report_all.py`. Từng bộ riêng. Nhóm R quyết định. "Đúng" = Gold-in-answer (so chuỗi), không phải Answer Correctness. A2 dùng bằng chứng chuẩn, chỉ chẩn đoán.

## Qasper

### D - đủ bằng chứng, A1 từ chối

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 12 | 100,0% | 4,7% | 0,0% | 0,023 | 100,0% | 2531 | 26 |
| A2 | 12 | 83,3% | 4,5% | 0,0% | 0,026 | 100,0% | 848 | 20 |
| A3 | 12 | 83,3% | 1,8% | 0,0% | 0,015 | 41,7% | 884 | 24 |
| A4 | 12 | 25,0% | 35,9% | 8,3% | 0,181 | 100,0% | 2578 | 39 |
| A5 | 12 | 75,0% | 15,5% | 8,3% | 0,061 | 100,0% | 1659 | 30 |

### C - đủ bằng chứng, A1 trả lời trúng

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 12 | 0,0% | 100,0% | 100,0% | 0,445 | 100,0% | 2479 | 30 |
| A2 | 12 | 16,7% | 77,4% | 75,0% | 0,425 | 100,0% | 804 | 29 |
| A3 | 12 | 33,3% | 58,3% | 58,3% | 0,285 | 37,5% | 870 | 26 |
| A4 | 12 | 0,0% | 100,0% | 100,0% | 0,426 | 100,0% | 2526 | 32 |
| A5 | 12 | 0,0% | 100,0% | 100,0% | 0,432 | 100,0% | 1649 | 29 |

### R - ngẫu nhiên không điều kiện

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 40 | 25,0% | 36,2% | 17,5% | 0,145 | 27,9% | 2542 | 44 |
| A3 | 40 | 42,5% | 20,5% | 7,5% | 0,091 | 7,9% | 819 | 33 |
| A4 | 40 | 15,0% | 39,2% | 15,0% | 0,161 | 27,9% | 2590 | 47 |
| A5 | 40 | 25,0% | 37,7% | 17,5% | 0,140 | 27,9% | 1694 | 46 |

### N - không có đáp án

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 40 | 55,0% | - | - | - | - | 2548 | 28 |
| A3 | 40 | 77,5% | - | - | - | - | 903 | 25 |
| A4 | 40 | 50,0% | - | - | - | - | 2595 | 38 |
| A5 | 40 | 47,5% | - | - | - | - | 1684 | 29 |

### Kiểm định so A1 (Holm trong A3, A4, A5 theo từng nhóm và chỉ số)

| Nhóm | Chỉ số | Nhánh | n | Chênh | KTC 95% | p | p Holm |
|---|---|---|---|---|---|---|---|
| R | answer_recall | A3 | 40 | -0.157 | [-0.263; -0.069] | 0.000 | 0.001 |
| R | answer_recall | A4 | 40 | +0.029 | [-0.018; +0.078] | 0.240 | 0.479 |
| R | answer_recall | A5 | 40 | +0.014 | [-0.082; +0.112] | 0.775 | 0.775 |
| R | refused | A3 | 40 | +0.175 | [+0.025; +0.325] | 0.035 | 0.086 |
| R | refused | A4 | 40 | -0.100 | [-0.200; -0.025] | 0.029 | 0.086 |
| R | refused | A5 | 40 | +0.000 | [-0.075; +0.075] | 1.000 | 1.000 |
| N | refused | A3 | 40 | +0.225 | [+0.100; +0.350] | 0.000 | 0.001 |
| N | refused | A4 | 40 | -0.050 | [-0.125; +0.000] | 0.264 | 0.495 |
| N | refused | A5 | 40 | -0.075 | [-0.200; +0.025] | 0.248 | 0.495 |

### Thay đổi từng câu so A1 - Chỉ nhóm R (quyết định)

| Nhánh | n | hết từ chối, đúng | hết từ chối, sai theo chuỗi | sai -> đúng | đúng -> trả lời sai | đúng -> từ chối | trả lời sai -> từ chối |
|---|---|---|---|---|---|---|---|
| A3 | 40 | 0 | 2 | 1 | 3 | 2 | 7 |
| A4 | 40 | 0 | 4 | 0 | 1 | 0 | 0 |
| A5 | 40 | 1 | 0 | 0 | 1 | 0 | 1 |

### Thay đổi từng câu so A1 - Mọi câu có đáp án đã chạy (mẫu trộn, không đại diện)

| Nhánh | n | hết từ chối, đúng | hết từ chối, sai theo chuỗi | sai -> đúng | đúng -> trả lời sai | đúng -> từ chối | trả lời sai -> từ chối |
|---|---|---|---|---|---|---|---|
| A3 | 59 | 0 | 2 | 1 | 3 | 6 | 7 |
| A4 | 59 | 1 | 9 | 0 | 1 | 0 | 0 |
| A5 | 59 | 1 | 2 | 0 | 1 | 0 | 1 |

### Trả lời khi không có căn cứ (R: ngữ cảnh không có bằng chứng chuẩn; N: không có đáp án)

| Nhánh | R không bằng chứng | Trong đó trả lời | Trả lời, không chứa đáp án | N trả lời |
|---|---|---|---|---|
| A1 | 27/40 | 22 | 17 | 18/40 |
| A3 | 36/40 | 19 | 16 | 9/40 |
| A4 | 27/40 | 22 | 18 | 20/40 |
| A5 | 27/40 | 21 | 17 | 21/40 |

### Phân tích bổ sung trên nhóm R: chuẩn hóa số, ngôn ngữ câu trả lời

| Nhánh | Gold-in-answer | Gold-in-answer sau chuẩn hóa số | Câu trả lời (không từ chối) có chữ tiếng Việt |
|---|---|---|---|
| A1 | 17,5% | 17,5% | 1/30 |
| A3 | 7,5% | 7,5% | 5/23 |
| A4 | 15,0% | 15,0% | 1/34 |
| A5 | 17,5% | 17,5% | 2/30 |

## MLQA tiếng Việt

### D - đủ bằng chứng, A1 từ chối

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 20 | 100,0% | 10,3% | 10,0% | 0,021 | 100,0% | 3910 | 23 |
| A2 | 20 | 75,0% | 20,3% | 20,0% | 0,060 | 100,0% | 778 | 21 |
| A3 | 20 | 90,0% | 10,3% | 10,0% | 0,023 | 60,0% | 1290 | 21 |
| A4 | 20 | 60,0% | 35,3% | 30,0% | 0,083 | 100,0% | 3958 | 32 |
| A5 | 20 | 70,0% | 35,3% | 35,0% | 0,119 | 100,0% | 2067 | 27 |

### X - bổ sung có chủ đích (nhóm A ngoài D)

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 8 | 100,0% | 2,1% | 0,0% | 0,019 | 100,0% | 3885 | 19 |
| A2 | 8 | 50,0% | 50,0% | 50,0% | 0,258 | 100,0% | 772 | 26 |

### C - đủ bằng chứng, A1 trả lời trúng

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 20 | 0,0% | 100,0% | 100,0% | 0,381 | 100,0% | 3874 | 32 |
| A2 | 20 | 0,0% | 99,5% | 95,0% | 0,392 | 100,0% | 763 | 31 |
| A3 | 20 | 5,0% | 90,0% | 90,0% | 0,369 | 90,0% | 1257 | 33 |
| A4 | 20 | 0,0% | 100,0% | 100,0% | 0,390 | 100,0% | 3920 | 31 |
| A5 | 20 | 0,0% | 91,7% | 85,0% | 0,351 | 100,0% | 2048 | 32 |

### R - ngẫu nhiên không điều kiện

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 60 | 26,7% | 65,6% | 53,3% | 0,260 | 86,7% | 3875 | 31 |
| A3 | 60 | 38,3% | 53,5% | 46,7% | 0,206 | 65,0% | 1286 | 29 |
| A4 | 60 | 16,7% | 68,5% | 58,3% | 0,273 | 86,7% | 3922 | 32 |
| A5 | 60 | 23,3% | 65,2% | 55,0% | 0,253 | 86,7% | 2053 | 32 |

### W - truy hồi trượt

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 10 | 80,0% | 2,5% | 0,0% | 0,006 | 0,0% | 3946 | 22 |
| A3 | 10 | 100,0% | 0,0% | 0,0% | 0,000 | 0,0% | 1237 | 20 |
| A4 | 10 | 70,0% | 0,0% | 0,0% | 0,000 | 0,0% | 3993 | 30 |
| A5 | 10 | 90,0% | 2,5% | 0,0% | 0,006 | 0,0% | 2130 | 22 |

### Kiểm định so A1 (Holm trong A3, A4, A5 theo từng nhóm và chỉ số)

| Nhóm | Chỉ số | Nhánh | n | Chênh | KTC 95% | p | p Holm |
|---|---|---|---|---|---|---|---|
| R | answer_recall | A3 | 60 | -0.122 | [-0.206; -0.051] | 0.000 | 0.001 |
| R | answer_recall | A4 | 60 | +0.029 | [-0.002; +0.073] | 0.082 | 0.165 |
| R | answer_recall | A5 | 60 | -0.004 | [-0.068; +0.060] | 0.916 | 0.916 |
| R | refused | A3 | 60 | +0.117 | [+0.017; +0.233] | 0.037 | 0.075 |
| R | refused | A4 | 60 | -0.100 | [-0.183; -0.033] | 0.005 | 0.014 |
| R | refused | A5 | 60 | -0.033 | [-0.100; +0.033] | 0.445 | 0.445 |

### Thay đổi từng câu so A1 - Chỉ nhóm R (quyết định)

| Nhánh | n | hết từ chối, đúng | hết từ chối, sai theo chuỗi | sai -> đúng | đúng -> trả lời sai | đúng -> từ chối | trả lời sai -> từ chối |
|---|---|---|---|---|---|---|---|
| A3 | 60 | 0 | 2 | 1 | 0 | 5 | 4 |
| A4 | 60 | 1 | 5 | 2 | 0 | 0 | 0 |
| A5 | 60 | 2 | 1 | 2 | 3 | 0 | 1 |

### Thay đổi từng câu so A1 - Mọi câu có đáp án đã chạy (mẫu trộn, không đại diện)

| Nhánh | n | hết từ chối, đúng | hết từ chối, sai theo chuỗi | sai -> đúng | đúng -> trả lời sai | đúng -> từ chối | trả lời sai -> từ chối |
|---|---|---|---|---|---|---|---|
| A3 | 90 | 0 | 2 | 1 | 1 | 5 | 5 |
| A4 | 90 | 5 | 5 | 2 | 0 | 0 | 0 |
| A5 | 90 | 5 | 1 | 2 | 4 | 0 | 2 |

### Trả lời khi không có căn cứ (R: ngữ cảnh không có bằng chứng chuẩn; N: không có đáp án)

| Nhánh | R không bằng chứng | Trong đó trả lời | Trả lời, không chứa đáp án | N trả lời |
|---|---|---|---|---|
| A1 | 8/60 | 3 | 3 | - |
| A3 | 21/60 | 3 | 3 | - |
| A4 | 8/60 | 5 | 5 | - |
| A5 | 8/60 | 3 | 3 | - |

### Phân tích bổ sung trên nhóm R: chuẩn hóa số, ngôn ngữ câu trả lời

| Nhánh | Gold-in-answer | Gold-in-answer sau chuẩn hóa số | Câu trả lời (không từ chối) có chữ tiếng Việt |
|---|---|---|---|
| A1 | 53,3% | 53,3% | 44/44 |
| A3 | 46,7% | 46,7% | 37/37 |
| A4 | 58,3% | 58,3% | 50/50 |
| A5 | 55,0% | 55,0% | 46/46 |

## Luật giữ (đăng ký trước)

| Nhánh | Bộ | 1. Answer Recall trên R | 2. Từ chối trên N | 3. Câu C bị mất |
|---|---|---|---|---|
| A3 | Qasper | -0.157 (p Holm 0.001): trượt | giảm -9/40: đạt | 5/12: trượt |
| A3 | MLQA tiếng Việt | -0.122 (p Holm 0.001): trượt | không có nhóm N | 2/20: trượt |
| A4 | Qasper | +0.029 (p Holm 0.479): trượt | giảm 2/40: đạt | 0/12: đạt |
| A4 | MLQA tiếng Việt | +0.029 (p Holm 0.165): trượt | không có nhóm N | 0/20: đạt |
| A5 | Qasper | +0.014 (p Holm 0.775): trượt | giảm 3/40: trượt | 0/12: đạt |
| A5 | MLQA tiếng Việt | -0.004 (p Holm 0.916): trượt | không có nhóm N | 3/20: trượt |

Luật 4 (injection) chưa chạy, cần duyệt chi phí riêng.

## MLQA - theo nhóm người đọc (nhãn AI, chưa kiểm định)

Câu A1 từ chối dù đủ bằng chứng. Mỗi ô: trả lời / trả lời và chứa đáp án.

| Mẫu | Nhóm đọc | n | A2 | A3 | A4 | A5 |
|---|---|---|---|---|---|---|
| D | A | 4 | 1 / 1 | 0 / 0 | 3 / 3 | 2 / 2 |
| D | B | 6 | 1 / 0 | 1 / 0 | 1 / 0 | 2 / 1 |
| D | C | 10 | 3 / 2 | 1 / 0 | 4 / 2 | 2 / 2 |
| X | A | 8 | 4 / 4 | không chạy | không chạy | không chạy |
