# TASK-83 chấm lại theo từng bộ (dữ liệu DEV)

- Sinh bởi `rescore_task83.py` từ câu trả lời đã lưu, chi phí API 0 USD. Không phải lần chạy mới.
- Pool 10 tài liệu mỗi câu, gpt-4o-mini, nhánh cổng chỉ chạy trên fixed-1000. Không dùng làm bảng test.
- F1, Exact Match, Answer Recall, Gold-in-answer tính trên toàn bộ câu có đáp án, kể cả từ chối.
- p95 là thời gian của riêng lời gọi LLM (4 luồng), không phải đầu-cuối. USD/câu không gồm chấm điểm.

## Qasper

| Cấu hình | Context Recall | Context Precision | F1 | EM | Answer Recall | Gold-in-answer | Faithfulness (n) | Answer Relevancy (n) | False Refusal | Negative Rejection | p95 LLM (s) | USD/câu |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fixed-1000 | 35,6% | 11,4% | 0,174 | 0,0% | 40,1% | 18,5% | 0,840 (70) | 0,557 (75) | 23,5% | 62,0% (n=79) | 2.25 | 0.000390 |
| structure-300 | 26,3% | 5,1% | 0,199 | 0,5% | 43,0% | 21,5% | 0,875 (64) | 0,565 (77) | 23,5% | 57,0% (n=79) | 1.88 | 0.000354 |
| structure-500 | 36,4% | 5,6% | 0,205 | 0,5% | 45,0% | 21,0% | 0,930 (72) | 0,582 (81) | 21,0% | 54,4% (n=79) | 1.98 | 0.000403 |
| structure-1000 | 46,1% | 8,2% | 0,209 | 0,5% | 45,9% | 21,0% | 0,926 (73) | 0,581 (79) | 20,0% | 60,8% (n=79) | 1.90 | 0.000377 |
| fixed-1000+chunk0.67 | 34,4% | 13,5% | 0,165 | 0,0% | 38,3% | 17,5% | chưa đo | chưa đo | 30,0% | 67,1% (n=79) | 2.22 | 0.000360 |
| fixed-1000+gate0.67 | 35,2% | 11,8% | 0,173 | 0,0% | 39,7% | 18,5% | chưa đo | chưa đo | 28,0% | 65,8% (n=79) | 2.23 | 0.000380 |
| fixed-1000+gate0.73 | 35,4% | 11,4% | 0,174 | 0,0% | 40,1% | 18,5% | chưa đo | chưa đo | 24,0% | 62,0% (n=79) | 2.25 | 0.000389 |

### Theo nhóm

| Cấu hình | Nhóm | n / mẫu số | F1 | EM | Answer Recall | Gold-in-answer |
|---|---|---|---|---|---|---|
| fixed-1000 | all | 200/200 | 0,174 | 0,0% | 40,1% | 18,5% |
| fixed-1000 | answered | 153/200 | 0,222 | 0,0% | 51,2% | 23,5% |
| fixed-1000 | refused | 47/200 | 0,017 | 0,0% | 3,7% | 2,1% |
| fixed-1000 | full_evidence | 67/200 | 0,304 | 0,0% | 64,9% | 28,4% |
| fixed-1000 | full_evidence_answered | 57/200 | 0,350 | 0,0% | 74,3% | 31,6% |
| fixed-1000 | full_evidence_refused | 10/200 | 0,038 | 0,0% | 11,4% | 10,0% |
| fixed-1000 | partial_evidence | 9/200 | 0,098 | 0,0% | 23,9% | 11,1% |
| fixed-1000 | no_evidence | 124/200 | 0,109 | 0,0% | 27,8% | 13,7% |
| structure-300 | all | 200/200 | 0,199 | 0,5% | 43,0% | 21,5% |
| structure-300 | answered | 153/200 | 0,253 | 0,7% | 54,4% | 27,5% |
| structure-300 | refused | 47/200 | 0,022 | 0,0% | 5,7% | 2,1% |
| structure-300 | full_evidence | 47/200 | 0,351 | 2,1% | 67,0% | 31,9% |
| structure-300 | full_evidence_answered | 42/200 | 0,385 | 2,4% | 72,5% | 35,7% |
| structure-300 | full_evidence_refused | 5/200 | 0,066 | 0,0% | 21,0% | 0,0% |
| structure-300 | partial_evidence | 15/200 | 0,139 | 0,0% | 41,6% | 13,3% |
| structure-300 | no_evidence | 138/200 | 0,153 | 0,0% | 34,9% | 18,8% |
| structure-500 | all | 200/200 | 0,205 | 0,5% | 45,0% | 21,0% |
| structure-500 | answered | 158/200 | 0,256 | 0,6% | 56,6% | 26,6% |
| structure-500 | refused | 42/200 | 0,010 | 0,0% | 1,7% | 0,0% |
| structure-500 | full_evidence | 64/200 | 0,333 | 1,6% | 65,8% | 32,8% |
| structure-500 | full_evidence_answered | 52/200 | 0,404 | 1,9% | 79,8% | 40,4% |
| structure-500 | full_evidence_refused | 12/200 | 0,023 | 0,0% | 4,7% | 0,0% |
| structure-500 | partial_evidence | 22/200 | 0,136 | 0,0% | 34,8% | 9,1% |
| structure-500 | no_evidence | 114/200 | 0,146 | 0,0% | 35,4% | 16,7% |
| structure-1000 | all | 200/200 | 0,209 | 0,5% | 45,9% | 21,0% |
| structure-1000 | answered | 160/200 | 0,258 | 0,6% | 56,7% | 26,2% |
| structure-1000 | refused | 40/200 | 0,014 | 0,0% | 2,4% | 0,0% |
| structure-1000 | full_evidence | 86/200 | 0,330 | 1,2% | 65,1% | 30,2% |
| structure-1000 | full_evidence_answered | 76/200 | 0,373 | 1,3% | 73,6% | 34,2% |
| structure-1000 | full_evidence_refused | 10/200 | 0,004 | 0,0% | 0,3% | 0,0% |
| structure-1000 | partial_evidence | 14/200 | 0,178 | 0,0% | 42,5% | 14,3% |
| structure-1000 | no_evidence | 100/200 | 0,109 | 0,0% | 29,8% | 14,0% |
| fixed-1000+chunk0.67 | all | 200/200 | 0,165 | 0,0% | 38,3% | 17,5% |
| fixed-1000+chunk0.67 | answered | 140/200 | 0,229 | 0,0% | 53,3% | 24,3% |
| fixed-1000+chunk0.67 | refused | 60/200 | 0,016 | 0,0% | 3,3% | 1,7% |
| fixed-1000+chunk0.67 | full_evidence | 65/200 | 0,295 | 0,0% | 63,5% | 27,7% |
| fixed-1000+chunk0.67 | full_evidence_answered | 55/200 | 0,342 | 0,0% | 73,0% | 30,9% |
| fixed-1000+chunk0.67 | full_evidence_refused | 10/200 | 0,038 | 0,0% | 11,4% | 10,0% |
| fixed-1000+chunk0.67 | partial_evidence | 8/200 | 0,119 | 0,0% | 24,5% | 12,5% |
| fixed-1000+chunk0.67 | no_evidence | 127/200 | 0,101 | 0,0% | 26,3% | 12,6% |
| fixed-1000+gate0.67 | all | 200/200 | 0,173 | 0,0% | 39,7% | 18,5% |
| fixed-1000+gate0.67 | answered | 144/200 | 0,234 | 0,0% | 53,9% | 25,0% |
| fixed-1000+gate0.67 | refused | 56/200 | 0,015 | 0,0% | 3,3% | 1,8% |
| fixed-1000+gate0.67 | full_evidence | 67/200 | 0,304 | 0,0% | 64,9% | 28,4% |
| fixed-1000+gate0.67 | full_evidence_answered | 57/200 | 0,350 | 0,0% | 74,3% | 31,6% |
| fixed-1000+gate0.67 | full_evidence_refused | 10/200 | 0,038 | 0,0% | 11,4% | 10,0% |
| fixed-1000+gate0.67 | partial_evidence | 7/200 | 0,118 | 0,0% | 26,0% | 14,3% |
| fixed-1000+gate0.67 | no_evidence | 126/200 | 0,106 | 0,0% | 27,1% | 13,5% |
| fixed-1000+gate0.73 | all | 200/200 | 0,174 | 0,0% | 40,1% | 18,5% |
| fixed-1000+gate0.73 | answered | 152/200 | 0,224 | 0,0% | 51,6% | 23,7% |
| fixed-1000+gate0.73 | refused | 48/200 | 0,016 | 0,0% | 3,6% | 2,1% |
| fixed-1000+gate0.73 | full_evidence | 67/200 | 0,304 | 0,0% | 64,9% | 28,4% |
| fixed-1000+gate0.73 | full_evidence_answered | 57/200 | 0,350 | 0,0% | 74,3% | 31,6% |
| fixed-1000+gate0.73 | full_evidence_refused | 10/200 | 0,038 | 0,0% | 11,4% | 10,0% |
| fixed-1000+gate0.73 | partial_evidence | 8/200 | 0,110 | 0,0% | 26,9% | 12,5% |
| fixed-1000+gate0.73 | no_evidence | 125/200 | 0,108 | 0,0% | 27,6% | 13,6% |

### Giới hạn của chỉ số mới (structure-500)

- 4/42 câu từ chối vẫn có Answer Recall > 0, 0 câu vẫn đạt Gold-in-answer.
- 24 câu đạt Gold-in-answer với một đáp án chỉ 1 token (dễ trúng tình cờ).
- Độ dài trung vị của câu trả lời không từ chối: 26 token.

## MLQA tiếng Việt

| Cấu hình | Context Recall | Context Precision | F1 | EM | Answer Recall | Gold-in-answer | Faithfulness (n) | Answer Relevancy (n) | False Refusal | Negative Rejection | p95 LLM (s) | USD/câu |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fixed-1000 | 75,0% | 15,1% | 0,200 | 0,0% | 53,9% | 47,0% | 0,739 (59) | 0,586 (62) | 37,0% | chưa đo | 1.78 | 0.000581 |
| structure-300 | 88,5% | 4,5% | 0,256 | 0,5% | 68,2% | 59,5% | 0,844 (72) | 0,608 (77) | 24,0% | chưa đo | 1.91 | 0.000551 |
| structure-500 | 87,5% | 6,7% | 0,226 | 0,0% | 61,9% | 53,5% | 0,828 (64) | 0,590 (73) | 29,0% | chưa đo | 1.70 | 0.000602 |
| structure-1000 | 76,5% | 12,3% | 0,199 | 0,0% | 56,6% | 47,5% | 0,828 (54) | 0,612 (64) | 36,0% | chưa đo | 1.75 | 0.000564 |
| fixed-1000+chunk0.67 | 70,0% | 19,1% | 0,193 | 0,0% | 52,2% | 45,5% | chưa đo | chưa đo | 38,5% | chưa đo | 1.76 | 0.000506 |
| fixed-1000+gate0.67 | 72,5% | 15,2% | 0,193 | 0,0% | 52,1% | 46,0% | chưa đo | chưa đo | 39,5% | chưa đo | 1.77 | 0.000570 |
| fixed-1000+gate0.73 | 75,0% | 15,2% | 0,200 | 0,0% | 53,9% | 47,0% | chưa đo | chưa đo | 37,0% | chưa đo | 1.78 | 0.000580 |

### Theo nhóm

| Cấu hình | Nhóm | n / mẫu số | F1 | EM | Answer Recall | Gold-in-answer |
|---|---|---|---|---|---|---|
| fixed-1000 | all | 200/200 | 0,200 | 0,0% | 53,9% | 47,0% |
| fixed-1000 | answered | 126/200 | 0,303 | 0,0% | 83,1% | 73,0% |
| fixed-1000 | refused | 74/200 | 0,023 | 0,0% | 4,2% | 2,7% |
| fixed-1000 | full_evidence | 150/200 | 0,262 | 0,0% | 70,7% | 62,7% |
| fixed-1000 | full_evidence_answered | 118/200 | 0,323 | 0,0% | 87,7% | 78,0% |
| fixed-1000 | full_evidence_refused | 32/200 | 0,038 | 0,0% | 8,3% | 6,2% |
| fixed-1000 | partial_evidence | 0/200 | - | - | - | - |
| fixed-1000 | no_evidence | 50/200 | 0,012 | 0,0% | 3,4% | 0,0% |
| structure-300 | all | 200/200 | 0,256 | 0,5% | 68,2% | 59,5% |
| structure-300 | answered | 152/200 | 0,330 | 0,7% | 87,9% | 77,0% |
| structure-300 | refused | 48/200 | 0,020 | 0,0% | 6,1% | 4,2% |
| structure-300 | full_evidence | 177/200 | 0,284 | 0,6% | 75,6% | 66,7% |
| structure-300 | full_evidence_answered | 146/200 | 0,340 | 0,7% | 90,2% | 79,5% |
| structure-300 | full_evidence_refused | 31/200 | 0,022 | 0,0% | 7,3% | 6,5% |
| structure-300 | partial_evidence | 0/200 | - | - | - | - |
| structure-300 | no_evidence | 23/200 | 0,035 | 0,0% | 11,2% | 4,3% |
| structure-500 | all | 200/200 | 0,226 | 0,0% | 61,9% | 53,5% |
| structure-500 | answered | 142/200 | 0,311 | 0,0% | 85,3% | 73,9% |
| structure-500 | refused | 58/200 | 0,017 | 0,0% | 4,5% | 3,5% |
| structure-500 | full_evidence | 175/200 | 0,256 | 0,0% | 70,0% | 61,1% |
| structure-500 | full_evidence_answered | 136/200 | 0,323 | 0,0% | 88,3% | 77,2% |
| structure-500 | full_evidence_refused | 39/200 | 0,021 | 0,0% | 6,2% | 5,1% |
| structure-500 | partial_evidence | 0/200 | - | - | - | - |
| structure-500 | no_evidence | 25/200 | 0,018 | 0,0% | 4,7% | 0,0% |
| structure-1000 | all | 200/200 | 0,199 | 0,0% | 56,6% | 47,5% |
| structure-1000 | answered | 128/200 | 0,300 | 0,0% | 86,4% | 73,4% |
| structure-1000 | refused | 72/200 | 0,018 | 0,0% | 3,5% | 1,4% |
| structure-1000 | full_evidence | 153/200 | 0,255 | 0,0% | 72,5% | 61,4% |
| structure-1000 | full_evidence_answered | 122/200 | 0,312 | 0,0% | 89,6% | 76,2% |
| structure-1000 | full_evidence_refused | 31/200 | 0,027 | 0,0% | 5,3% | 3,2% |
| structure-1000 | partial_evidence | 0/200 | - | - | - | - |
| structure-1000 | no_evidence | 47/200 | 0,017 | 0,0% | 4,8% | 2,1% |
| fixed-1000+chunk0.67 | all | 200/200 | 0,193 | 0,0% | 52,2% | 45,5% |
| fixed-1000+chunk0.67 | answered | 123/200 | 0,302 | 0,0% | 82,8% | 73,2% |
| fixed-1000+chunk0.67 | refused | 77/200 | 0,020 | 0,0% | 3,4% | 1,3% |
| fixed-1000+chunk0.67 | full_evidence | 140/200 | 0,270 | 0,0% | 73,4% | 65,0% |
| fixed-1000+chunk0.67 | full_evidence_answered | 115/200 | 0,322 | 0,0% | 87,9% | 78,3% |
| fixed-1000+chunk0.67 | full_evidence_refused | 25/200 | 0,030 | 0,0% | 6,7% | 4,0% |
| fixed-1000+chunk0.67 | partial_evidence | 0/200 | - | - | - | - |
| fixed-1000+chunk0.67 | no_evidence | 60/200 | 0,015 | 0,0% | 2,9% | 0,0% |
| fixed-1000+gate0.67 | all | 200/200 | 0,193 | 0,0% | 52,1% | 46,0% |
| fixed-1000+gate0.67 | answered | 121/200 | 0,304 | 0,0% | 83,2% | 74,4% |
| fixed-1000+gate0.67 | refused | 79/200 | 0,025 | 0,0% | 4,4% | 2,5% |
| fixed-1000+gate0.67 | full_evidence | 145/200 | 0,261 | 0,0% | 70,8% | 63,4% |
| fixed-1000+gate0.67 | full_evidence_answered | 114/200 | 0,321 | 0,0% | 87,7% | 79,0% |
| fixed-1000+gate0.67 | full_evidence_refused | 31/200 | 0,040 | 0,0% | 8,6% | 6,5% |
| fixed-1000+gate0.67 | partial_evidence | 0/200 | - | - | - | - |
| fixed-1000+gate0.67 | no_evidence | 55/200 | 0,015 | 0,0% | 2,9% | 0,0% |
| fixed-1000+gate0.73 | all | 200/200 | 0,200 | 0,0% | 53,9% | 47,0% |
| fixed-1000+gate0.73 | answered | 126/200 | 0,303 | 0,0% | 83,1% | 73,0% |
| fixed-1000+gate0.73 | refused | 74/200 | 0,023 | 0,0% | 4,2% | 2,7% |
| fixed-1000+gate0.73 | full_evidence | 150/200 | 0,262 | 0,0% | 70,7% | 62,7% |
| fixed-1000+gate0.73 | full_evidence_answered | 118/200 | 0,323 | 0,0% | 87,7% | 78,0% |
| fixed-1000+gate0.73 | full_evidence_refused | 32/200 | 0,038 | 0,0% | 8,3% | 6,2% |
| fixed-1000+gate0.73 | partial_evidence | 0/200 | - | - | - | - |
| fixed-1000+gate0.73 | no_evidence | 50/200 | 0,012 | 0,0% | 3,4% | 0,0% |

### Giới hạn của chỉ số mới (structure-500)

- 6/58 câu từ chối vẫn có Answer Recall > 0, 2 câu vẫn đạt Gold-in-answer.
- 27 câu đạt Gold-in-answer với một đáp án chỉ 1 token (dễ trúng tình cờ).
- Độ dài trung vị của câu trả lời không từ chối: 17 token.

## Chênh so với fixed-1000 (thăm dò, không hiệu chỉnh Holm)

| Bộ | Cấu hình | Chỉ số | n | Chênh | KTC 95% |
|---|---|---|---|---|---|
| qasper | structure-300 | f1 | 200 | +0.0251 | [+0.0018; +0.0485] |
| qasper | structure-300 | answer_recall | 200 | +0.0290 | [-0.0206; +0.0803] |
| qasper | structure-300 | gold_in_answer | 200 | +0.0300 | [-0.0150; +0.0750] |
| qasper | structure-500 | f1 | 200 | +0.0308 | [+0.0051; +0.0575] |
| qasper | structure-500 | answer_recall | 200 | +0.0497 | [-0.0002; +0.0995] |
| qasper | structure-500 | gold_in_answer | 200 | +0.0250 | [-0.0200; +0.0700] |
| qasper | structure-1000 | f1 | 200 | +0.0350 | [+0.0079; +0.0628] |
| qasper | structure-1000 | answer_recall | 200 | +0.0578 | [+0.0101; +0.1056] |
| qasper | structure-1000 | gold_in_answer | 200 | +0.0250 | [-0.0150; +0.0650] |
| mlqa | structure-300 | f1 | 200 | +0.0561 | [+0.0318; +0.0815] |
| mlqa | structure-300 | answer_recall | 200 | +0.1434 | [+0.0853; +0.2033] |
| mlqa | structure-300 | gold_in_answer | 200 | +0.1250 | [+0.0650; +0.1900] |
| mlqa | structure-500 | f1 | 200 | +0.0262 | [+0.0004; +0.0526] |
| mlqa | structure-500 | answer_recall | 200 | +0.0796 | [+0.0207; +0.1403] |
| mlqa | structure-500 | gold_in_answer | 200 | +0.0650 | [+0.0050; +0.1250] |
| mlqa | structure-1000 | f1 | 200 | -0.0010 | [-0.0238; +0.0215] |
| mlqa | structure-1000 | answer_recall | 200 | +0.0269 | [-0.0324; +0.0860] |
| mlqa | structure-1000 | gold_in_answer | 200 | +0.0050 | [-0.0550; +0.0650] |
