# H2 đợt 1 - A1, A2, A3 (DEV, gpt-4o-mini)

- Sinh bởi `h2_report.py`. Từng bộ riêng. A1 lấy từ cache của TASK-83.
- Từ chối = `INSUFFICIENT_EVIDENCE`. Với câu có đáp án đó là từ chối nhầm, với câu không có đáp án (nhóm N) là Negative Rejection.
- A2 dùng bằng chứng chuẩn (thông tin đặc quyền), chỉ để chẩn đoán.

## Qasper

### D - đủ bằng chứng, A1 từ chối

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 12 | 100,0% | 4,7% | 0,0% | 0,023 | 100,0% | 2531 | 26 |
| A2 | 12 | 83,3% | 4,5% | 0,0% | 0,026 | 100,0% | 848 | 20 |
| A3 | 12 | 83,3% | 1,8% | 0,0% | 0,015 | 41,7% | 884 | 24 |

- A2 so A1: cải thiện 0, xấu đi 0, lẫn lộn 0, như cũ 12.
- A3 so A1: cải thiện 0, xấu đi 1, lẫn lộn 0, như cũ 11.

### C - đủ bằng chứng, A1 trả lời trúng

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 12 | 0,0% | 100,0% | 100,0% | 0,445 | 100,0% | 2479 | 30 |
| A2 | 12 | 16,7% | 77,4% | 75,0% | 0,425 | 100,0% | 804 | 29 |
| A3 | 12 | 33,3% | 58,3% | 58,3% | 0,285 | 37,5% | 870 | 26 |

- A2 so A1: cải thiện 0, xấu đi 3, lẫn lộn 0, như cũ 9.
- A3 so A1: cải thiện 0, xấu đi 5, lẫn lộn 0, như cũ 7.

### R - ngẫu nhiên không điều kiện

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 40 | 25,0% | 36,2% | 17,5% | 0,145 | 27,9% | 2542 | 44 |
| A3 | 40 | 42,5% | 20,5% | 7,5% | 0,091 | 7,9% | 819 | 33 |

- A3 so A1: cải thiện 2, xấu đi 15, lẫn lộn 0, như cũ 23.

### N - không có đáp án

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 40 | 55,0% | - | - | - | - | 2548 | 28 |
| A3 | 40 | 77,5% | - | - | - | - | 903 | 25 |

- A3 so A1: cải thiện 9, xấu đi 0, lẫn lộn 0, như cũ 31.

### A3 tách theo việc giữ bằng chứng (mọi câu có đáp án đã chạy A3)

| Trường hợp | n | Từ chối A1 -> A3 | Answer Recall A1 -> A3 | Gold-in-answer A1 -> A3 |
|---|---|---|---|---|
| A1 đủ bằng chứng, top 3 vẫn đủ | 11 | 45,5% -> 36,4% | 44,4% -> 41,6% | 36,4% -> 36,4% |
| A1 đủ bằng chứng, top 3 làm mất | 18 | 38,9% -> 61,1% | 58,3% -> 24,5% | 44,4% -> 16,7% |
| A1 vốn đã không đủ | 30 | 20,0% -> 46,7% | 35,6% -> 21,5% | 20,0% -> 10,0% |

### Trả lời khi không có căn cứ (nhóm R)

| Nhánh | Câu ngữ cảnh không có bằng chứng | Trong đó vẫn trả lời | Trả lời mà không chứa đáp án |
|---|---:|---:|---:|
| A1 | 27/40 | 22 | 17 |
| A3 | 36/40 | 19 | 16 |

### Kiểm định A3 - A1 trên R và N (họ chỉ có A3 nên Holm = p)

| Nhóm | Chỉ số | n | Chênh | KTC 95% | p |
|---|---|---|---|---|---|
| R | answer_recall | 40 | -0.157 | [-0.261; -0.068] | 0.001 |
| R | gold_in_answer | 40 | -0.100 | [-0.225; +0.000] | 0.123 |
| R | refused | 40 | +0.175 | [+0.025; +0.325] | 0.037 |
| N | refused | 40 | +0.225 | [+0.100; +0.375] | 0.000 |

## MLQA tiếng Việt

### D - đủ bằng chứng, A1 từ chối

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 20 | 100,0% | 10,3% | 10,0% | 0,021 | 100,0% | 3910 | 23 |
| A2 | 20 | 75,0% | 20,3% | 20,0% | 0,060 | 100,0% | 778 | 21 |
| A3 | 20 | 90,0% | 10,3% | 10,0% | 0,023 | 60,0% | 1290 | 21 |

- A2 so A1: cải thiện 2, xấu đi 0, lẫn lộn 0, như cũ 18.
- A3 so A1: cải thiện 0, xấu đi 0, lẫn lộn 0, như cũ 20.

### X - bổ sung có chủ đích (nhóm A ngoài D)

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 8 | 100,0% | 2,1% | 0,0% | 0,019 | 100,0% | 3885 | 19 |
| A2 | 8 | 50,0% | 50,0% | 50,0% | 0,258 | 100,0% | 772 | 26 |

- A2 so A1: cải thiện 4, xấu đi 0, lẫn lộn 0, như cũ 4.

### C - đủ bằng chứng, A1 trả lời trúng

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 20 | 0,0% | 100,0% | 100,0% | 0,381 | 100,0% | 3874 | 32 |
| A2 | 20 | 0,0% | 99,5% | 95,0% | 0,392 | 100,0% | 763 | 31 |
| A3 | 20 | 5,0% | 90,0% | 90,0% | 0,369 | 90,0% | 1257 | 33 |

- A2 so A1: cải thiện 0, xấu đi 1, lẫn lộn 0, như cũ 19.
- A3 so A1: cải thiện 0, xấu đi 2, lẫn lộn 0, như cũ 18.

### R - ngẫu nhiên không điều kiện

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 60 | 26,7% | 65,6% | 53,3% | 0,260 | 86,7% | 3875 | 31 |
| A3 | 60 | 38,3% | 53,5% | 46,7% | 0,206 | 65,0% | 1286 | 29 |

- A3 so A1: cải thiện 1, xấu đi 10, lẫn lộn 0, như cũ 49.

### W - truy hồi trượt

| Nhánh | n | Từ chối | Answer Recall | Gold-in-answer | F1 | Context Recall | Token vào | Token ra |
|---|---|---|---|---|---|---|---|---|
| A1 | 10 | 80,0% | 2,5% | 0,0% | 0,006 | 0,0% | 3946 | 22 |
| A3 | 10 | 100,0% | 0,0% | 0,0% | 0,000 | 0,0% | 1237 | 20 |

- A3 so A1: cải thiện 0, xấu đi 2, lẫn lộn 0, như cũ 8.

### A3 tách theo việc giữ bằng chứng (mọi câu có đáp án đã chạy A3)

| Trường hợp | n | Từ chối A1 -> A3 | Answer Recall A1 -> A3 | Gold-in-answer A1 -> A3 |
|---|---|---|---|---|
| A1 đủ bằng chứng, top 3 vẫn đủ | 60 | 20,0% -> 21,7% | 79,1% -> 76,8% | 68,3% -> 70,0% |
| A1 đủ bằng chứng, top 3 làm mất | 16 | 56,2% -> 81,2% | 41,7% -> 0,0% | 37,5% -> 0,0% |
| A1 vốn đã không đủ | 14 | 71,4% -> 92,9% | 1,8% -> 0,0% | 0,0% -> 0,0% |

### Trả lời khi không có căn cứ (nhóm R)

| Nhánh | Câu ngữ cảnh không có bằng chứng | Trong đó vẫn trả lời | Trả lời mà không chứa đáp án |
|---|---:|---:|---:|
| A1 | 8/60 | 3 | 3 |
| A3 | 21/60 | 3 | 3 |

### Kiểm định A3 - A1 trên R và N (họ chỉ có A3 nên Holm = p)

| Nhóm | Chỉ số | n | Chênh | KTC 95% | p |
|---|---|---|---|---|---|
| R | answer_recall | 60 | -0.122 | [-0.204; -0.050] | 0.000 |
| R | gold_in_answer | 60 | -0.067 | [-0.150; +0.000] | 0.125 |
| R | refused | 60 | +0.117 | [+0.017; +0.217] | 0.039 |

## MLQA - khắc phục từ chối theo nhóm người đọc

Phân loại A/B/C do AI thực hiện, biết trước là câu bị từ chối, **chưa được kiểm định độc lập**.

| Mẫu | Nhóm đọc | n | A2 hết từ chối | A2 chứa đáp án | A3 hết từ chối | A3 chứa đáp án |
|---|---|---|---|---|---|---|
| D (đã đăng ký) | A | 4 | 1/4 | 2/4 | 0/4 | 1/4 |
| D (đã đăng ký) | B | 6 | 1/6 | 0/6 | 1/6 | 0/6 |
| D (đã đăng ký) | C | 10 | 3/10 | 2/10 | 1/10 | 1/10 |
| X (bổ sung, không gộp vào D) | A | 8 | 4/8 | 4/8 | không chạy | không chạy |
