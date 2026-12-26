# H2 offline - chẩn đoán nhánh structure-500 của TASK-83 (DEV)

- Sinh bởi `h2_diagnose.py`, 0 USD. 479 ngữ cảnh dựng lại trùng khóa băm với yêu cầu đã gửi.
- Nhãn `*_candidate` và `undetermined` cần người đọc mới kết luận được.

## Phân loại tự động

| Nhãn | Qasper | MLQA | Qasper không đáp án |
|---|---:|---:|---:|
| answered_unanswerable | 0 | 0 | 36 |
| false_refusal_full_evidence | 12 | 39 | 0 |
| incorrect_generation_candidate | 3 | 7 | 0 |
| metric_mismatch_candidate | 24 | 54 | 0 |
| missing_evidence_answered_no_overlap | 11 | 3 | 0 |
| missing_evidence_refused | 20 | 14 | 0 |
| negative_rejected | 0 | 0 | 43 |
| partial_evidence_answered_no_overlap | 1 | 0 | 0 |
| partial_evidence_refused | 6 | 0 | 0 |
| undetermined | 115 | 78 | 0 |
| wrong_document_retrieval_answered_no_overlap | 4 | 0 | 0 |
| wrong_document_retrieval_refused | 4 | 5 | 0 |

## Đối chứng: câu đủ bằng chứng, bị từ chối so với được trả lời

| Bộ | Nhóm | n | Đoạn bằng chứng đầu ở top 3 | Hạng trung vị | Cosine distance đoạn bằng chứng (trung vị) | Cosine distance top 1 (trung vị) | Tỷ lệ đoạn sai tài liệu | Số đoạn |
|---|---|---|---|---|---|---|---|---|
| qasper | bị từ chối | 12 | 6/12 | 4 | 0.529 | 0.476 | 0.238 | 14 |
| qasper | được trả lời | 52 | 29/52 | 3 | 0.484 | 0.437 | 0.403 | 15 |
| mlqa | bị từ chối | 39 | 29/39 | 1 | 0.538 | 0.491 | 0.435 | 13 |
| mlqa | được trả lời | 136 | 116/136 | 1 | 0.473 | 0.458 | 0.327 | 13 |

## Cùng câu, cùng prompt, khác cách cắt (đầu ra đã lưu)

| Bộ | Ca từ chối đủ bằng chứng | Trả lời được ở ít nhất 1 cách cắt khác | Có Gold-in-answer ở ít nhất 1 cách cắt khác | Từ chối ở cả 4 cách cắt |
|---|---:|---:|---:|---:|
| qasper | 12 | 6 | 0 | 6 |
| mlqa | 39 | 16 | 9 | 23 |

## Bằng chứng bị bộ lọc bỏ (nhánh lọc, fixed-1000)

- qasper, fixed-1000+chunk0.67: 4 câu mất một phần hoặc toàn bộ bằng chứng so với fixed-1000.
- qasper, fixed-1000+gate0.67: 2 câu mất một phần hoặc toàn bộ bằng chứng so với fixed-1000.
- qasper, fixed-1000+gate0.73: 1 câu mất một phần hoặc toàn bộ bằng chứng so với fixed-1000.
- mlqa, fixed-1000+chunk0.67: 10 câu mất một phần hoặc toàn bộ bằng chứng so với fixed-1000.
- mlqa, fixed-1000+gate0.67: 5 câu mất một phần hoặc toàn bộ bằng chứng so với fixed-1000.
- mlqa, fixed-1000+gate0.73: 0 câu mất một phần hoặc toàn bộ bằng chứng so với fixed-1000.

## Giữ bằng chứng theo top k và ngân sách (chỉ truy hồi, không suy ra chất lượng sinh)

| Bộ | Cắt | Context Recall | Tỷ lệ câu đủ bằng chứng | Ký tự ngữ cảnh | Tỷ lệ ký tự hữu ích | Có đáp án nguyên văn | Ca từ chối còn đủ bằng chứng |
|---|---|---|---|---|---|---|---|
| qasper | top1 | 5.5% | 5.0% | 241 | 13.9% | 10.0% | 3/12 |
| qasper | top3 | 14.1% | 11.5% | 823 | 12.5% | 22.0% | 5/12 |
| qasper | top5 | 19.8% | 17.0% | 1449 | 10.3% | 28.5% | 6/12 |
| qasper | top10 | 32.6% | 29.0% | 3081 | 8.1% | 37.0% | 9/12 |
| qasper | 1000c | 13.3% | 11.5% | 817 | 13.6% | 21.0% | 4/12 |
| qasper | 2000c | 21.6% | 18.5% | 1807 | 9.2% | 30.0% | 6/12 |
| qasper | 3000c | 29.3% | 25.5% | 2814 | 8.0% | 35.0% | 9/12 |
| qasper | 5000c | 36.4% | 32.0% | 4745 | 5.9% | 40.5% | 12/12 |
| mlqa | top1 | 61.0% | 61.0% | 368 | 4.0% | 63.0% | 22/39 |
| mlqa | top3 | 72.5% | 72.5% | 1113 | 1.7% | 75.0% | 29/39 |
| mlqa | top5 | 76.0% | 76.0% | 1846 | 1.0% | 78.0% | 32/39 |
| mlqa | top10 | 84.5% | 84.5% | 3676 | 0.5% | 86.0% | 36/39 |
| mlqa | 1000c | 69.5% | 69.5% | 818 | 2.0% | 71.5% | 29/39 |
| mlqa | 2000c | 75.5% | 75.5% | 1790 | 1.0% | 78.5% | 31/39 |
| mlqa | 3000c | 79.5% | 79.5% | 2802 | 0.7% | 82.5% | 34/39 |
| mlqa | 5000c | 87.5% | 87.5% | 4801 | 0.4% | 90.0% | 39/39 |
