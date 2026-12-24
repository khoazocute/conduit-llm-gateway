# H3 - Checklist tích hợp, giao diện với Khoa và độ tin cậy của phép đo

Viết 24/12 từ việc đọc mã nguồn và chạy offline. **Chưa mục nào được xác nhận trên backend thật.**

## 1. Giao diện cần chốt với Khoa

| Hạng mục | Runner đang giả định | Khoa cần xác nhận hoặc cung cấp |
|---|---|---|
| Dataset schema | Mỗi bộ có `docs.jsonl` (`doc_id`, `text`) và `questions.jsonl` (`qid`, `doc_id`, `question`, `answers`, `evidence[start,end]`, `answerable`) | ConditionalQA cần thêm `answers`, `answerable`; `question` = scenario + question |
| Knowledge base và agent | Một agent cho mỗi (bộ, cấu hình chỉ mục). `GET /agents/{id}/knowledge-base` phải trả đúng danh sách tài liệu, `status=ready`, `chunking_used={method, params}` | UUID agent khai vào manifest; tên file = `doc_id` + đuôi hoặc khai `files` |
| Số tài liệu | Qasper = hợp của `qasper` và `qasper_unanswerable` (209 tài liệu), MLQA 141 | Số của K1 nếu đổi kho |
| Chunk metadata | Định vị đoạn bằng `source_file`, `chunk_index`, `chunk_text` gốc | K2b: retrieval-test vẫn trả `chunk_text` gốc, không trả `index_text`; `chunking_used` ghi có bật contextual hay không |
| Retrieval configuration | `PUT /agents/{id}/rag-config`, rồi retrieval-test **không** gửi `top_k` | K2a, K2b: tên tham số thật. Runner chưa đặt tên nào, R2-R4 đang bỏ qua |
| Contextual retrieval | Đổi nội dung embedding thì phải nạp lại. Runner hiện chỉ so `method` và `params` | K2b: khóa nào trong `chunking_used` phân biệt kho contextual, để runner kiểm (nếu không, R3 có thể chạy nhầm trên kho R1 mà không báo) |
| Hybrid BM25 | Đoạn chỉ khớp từ khóa vẫn có `distance` cosine | Cách cổng 0,67 xử lý đoạn chỉ khớp từ khóa |
| Context budget | `retrieve(context_chars=5000)`, tối đa 20 đoạn | BM25/RRF phải tôn trọng cùng ngân sách |
| Relevance gate | `filter_relevance(max_distance=0,67, gate_only=true)` | Giữ nguyên; không dùng điểm RRF làm khoảng cách |
| Citation | `rag_sources[{source_file, chunk_index, distance}]` của tin nhắn; câu bị từ chối thì backend bỏ nguồn | Citation Accuracy của case study luật do người kiểm, runner không đo |

## 2. Trước khi chạy

Kiểm tự động (0 USD, không gọi retrieval-test, không chat):

```
python h3_preflight.py --manifest product-manifest.json            # chỉ đọc file
python h3_preflight.py --manifest product-manifest.json --live     # thêm health, đăng nhập, GET
```

`--live` kiểm: ai-service `/health`, LiteLLM `/health/liveliness`, tài khoản creator và buyer, credit (ước dư 7.000 mỗi câu mỗi cấu hình, chưa đo thật), agent `published` và buyer đã mua, kho `ready` đúng tài liệu và cách cắt, đọc được `rag-config`.

Kiểm tay (script không chứng minh được):

- [ ] Backend chạy với `CHAT_DEFAULT_MODEL=gpt-4o-mini`. Để trống thì đi qua `conduit-pool`, có fallback sang model khác.
- [ ] Không đặt `RAG_HARDENED_CONTEXT=false`.
- [ ] Sau mỗi đợt xem `docker logs conduit-litellm`: `retry_policy` vẫn thử lại lỗi tạm thời, backend không biết số lần thử.
- [ ] Không ai dùng các agent thí nghiệm trong lúc chạy (runner đổi cấu hình agent rồi trả lại).
- [ ] Bật `rewrite_query` chỉ khi chấp nhận thêm một lời gọi LLM mỗi lượt (xem mục 3).

Chạy thử (có phí, cần duyệt riêng): `count` trước, rồi 5 câu dev mỗi bộ; đối chiếu `sources_match`, số đoạn, token, chi phí với log nhà cung cấp.

## 3. Phép đo có đúng pipeline thật không

Đoạn trước khi vào prompt lấy bằng retrieval-test, câu trả lời lấy bằng lượt chat: **hai request riêng**.

| Rủi ro | Mức | Đã xử lý | Còn lại |
|---|---|---|---|
| Đoạn của retrieval-test khác đoạn chat thật dùng | Trung bình. retrieval-test không có history, userId | Mỗi câu một hội thoại mới, tắt memory; so `rag_sources` với đoạn sau cổng (`sources_match`); module chấm bỏ qua Faithfulness khi lệch | Câu bị từ chối không có `rag_sources` nên không đối chiếu được (`sources_unverified`) |
| `rewrite_query` không tất định: hai lần viết lại khác nhau | Cao nếu bật | R0-R4 tắt | R5 nếu bật rewrite thì số truy hồi chỉ là xấp xỉ |
| Đổi cấu hình agent khi đo | Trung bình | Lưu cấu hình gốc một lần (còn cả khi tiến trình bị giết), trả lại trong `finally` | Bị giết thì agent giữ cấu hình thí nghiệm tới lần chạy sau |
| Embedding câu hỏi lặp lại (retrieval-test + chat) | Thấp về tiền | Chỉ hỏi lại lượt "trước cổng" cho câu bị cổng chặn hết | Vẫn 2 lần mỗi câu; chi phí này là của phép đo, không tính vào USD/câu của sản phẩm |
| Truy hồi lỗi bị backend nuốt, chat trả lời không có ngữ cảnh | Cao | Truy hồi trước cổng rỗng thì ghi lỗi `empty_retrieval`, không gửi chat | Lỗi chỉ xảy ra ở lượt chat thì chỉ lộ qua `sources_match` (nếu câu không bị từ chối) |
| Retry ẩn của LiteLLM | Thấp | Không | Đối chiếu log sau đợt chạy |
| Model gợi ý câu hỏi khi từ chối | Chi phí phụ | Đếm trong `count` | Token của lời gọi này không nằm trong tin nhắn |
| Kho bị đổi giữa chừng | Thấp | Kiểm lại dấu vân tay kho sau lượt chat | - |

**Giải pháp đề xuất (chưa làm, cần sửa backend):** lưu danh sách đoạn thực sự đưa vào prompt cho mọi tin nhắn, kể cả khi từ chối (vd. cột hoặc log riêng cho chế độ đánh giá, không hiển thị cho người dùng). Khi đó truy hồi và câu trả lời đến từ cùng một request, không cần retrieval-test cho cột sau cổng. Việc này chạm `ChatService` (phần chat), nên cần thống nhất với Khoa trước.

## 4. Chỉ số phụ và chấm bằng LLM

- `secondary.csv` và bảng "Phân tích phụ" trong `tables.md`: `status_refused`, `content_refused`, `status_content_mismatch`, `gold_document_hit_at_1/5`, `evidence_rank`, `retrieval_failure`, `generation_failure`, `suspected_unsupported_answer`. Không thay chỉ số đã đăng ký.
- `content_refused` là so cụm từ ở câu đầu; `suspected_unsupported_answer` là **ứng viên cần đọc**, không phải kết luận hallucination.
- `rag_judge.py count|mock|offline|real --run <thư mục kết quả>`: Answer Correctness (không thấy ngữ cảnh) và Faithfulness (không thấy đáp án); `real` cần `--confirm-cost --max-calls --max-usd`. Judge là gpt-4o-mini, **cùng model với câu trả lời** - phải ghi trong hạn chế.
- Kiểm tay: điền `validation_template.csv` (không có tên cấu hình; không mở `validation_key.csv` và `judge.csv` trước khi chấm), rồi `python rag_judge.py kappa --template ... --key ...`.
