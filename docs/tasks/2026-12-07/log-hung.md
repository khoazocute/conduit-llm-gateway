# Nhật ký Hùng - tuần 07/12/2026

## 08/12: M1, H1 và phần lõi H2

| Việc | Kết quả | File chính | Khoa cần làm |
|---|---|---|---|
| **M1** khung pipeline module | Xong, 201 test Java pass | `rag/PipelineStepHandler.java`, `rag/PipelineState.java`, `rag/RetrievalSource.java`, `service/RagPipeline.java` | Cắm K1-K3 vào khung (xem "Cách cắm" bên dưới) |
| **H1** pipeline kéo thả, backend | Xong | `RagConfigOptions` (danh mục 7 module + tham số), `AgentRagConfigService.normalizePipeline` (giữ thứ tự, luật thứ tự, kiểm tham số, 400 nêu rõ luật) | Không |
| **H1** pipeline kéo thả, giao diện | Xong, `tsc` và `eslint` sạch; **chưa thử tay trên trình duyệt** | `frontend/components/pipeline-editor.tsx`, `rag-config-form.tsx`, `globals.css` | Không |
| **H1** test | +17 test Java, +9 check e2e (103/103 pass) | `RagPipelineTest`, `AgentRagConfigServiceTest`, `e2e_test.sh` | Không |
| **H3** `context_chars` | Xong trong H1 (module `retrieve`), theo đúng quy tắc 76b | `RagPipeline.withinBudget` | Không |
| **H2** `filter_relevance`, `NO_DOC_PHRASE`, `grounded` | Xong phần backend, +5 test | `ReferenceContext.noRelevant`, V8, `messages.grounded`, SSE `sources` có `grounded` | K5 hiện nhãn "Ngoài tài liệu" khi `grounded=false` |
| **H2** hiệu chỉnh ngưỡng | **Script xong, chưa có số** (xem "Cần bàn") | `experiments/rag/calibrate_relevance.py` | Chạy script trên máy Khoa (có cache) |

### Cách cắm (cho Khoa)
- **Module mới** (vd. `recall_memory`, `rewrite_query` có lịch sử): khai báo một bean `PipelineStepHandler` với `name()` trùng tên module. Bean ngoài **thay** module dựng sẵn cùng tên. `params` là tham số creator đặt (đã kiểm khoảng). Ghi vào `PipelineState`: `memories()` (danh sách chuỗi), `setQuery`, `setChunks`...
- **Nguồn truy hồi mới** (file buyer đính kèm): một bean `RetrievalSource`. Module `retrieve` gọi mọi nguồn rồi gộp theo khoảng cách tăng dần và cắt theo `top_k` hoặc `context_chars`. **Nguồn tự chịu cô lập tenant** (lọc theo hội thoại của đúng người hỏi). Nguồn lỗi bị bắt và bỏ qua.
- **Lịch sử:** `RagPipeline.run(agentId, config, question, history)`; `ChatService` đã truyền các lượt TRƯỚC câu hỏi hiện tại vào `PipelineState.history()`. Chưa ai dùng: `rewrite_query` dựng sẵn vẫn gọi `analyzeQuery(question)` không có lịch sử. K1 thay bằng bean cùng tên hoặc sửa thẳng handler.
- **`build_context` chưa render `memories`.** K2 cần mở rộng (khối "Thông tin đã biết về người dùng", vẫn là dữ liệu, không phải chỉ dẫn). `build_context` hiện chỉ dựng từ `chunks`.
- **`hasReadyKnowledgeBase(agentId)`** (dùng cho `grounded`) đếm mọi dòng `knowledge_bases` sẵn sàng của agent. Khi K3 thêm `conversation_id` (V9), **phải thêm `AND conversation_id IS NULL`** vào truy vấn này, nếu không file buyer đính kèm làm agent trông như "có tài liệu".
- **Tên cũ `analyze_query`** vẫn được nhận, lưu thành `rewrite_query`.
- Cấu hình đã lưu thiếu module mới vẫn chạy: `RagPipeline` chèn module thiếu vào vị trí chuẩn với mặc định.
- Ngày 08/12 chưa có Flyway V9-V11 của Khoa; V8 (`messages.grounded`) của tôi đã có.

### Hành vi mới của chat
- Agent có `filter_relevance` bật và ngưỡng, nếu **không đoạn nào** qua ngưỡng mà agent có tài liệu: prompt chứa `NO_DOC_PHRASE` ("Tài liệu của agent không có thông tin về câu hỏi này.") và luật nhãn "Ngoài tài liệu:", kèm tối đa 2 đoạn gần nhất gắn "độ liên quan THẤP" (datamark như đoạn thường). `messages.grounded = false`, `rag_sources = null`, SSE `sources` = `{sources: [], grounded: false}`.
- Khung hardened (bản mặc định của sản phẩm, `app.rag.hardened-context=true`) có thêm luật "Ưu tiên thông tin trong tài liệu... ghi 'Ngoài tài liệu:'" ở `CLOSING`. Khung gốc (flag tắt) không đổi.
- **Chỉ khi `filter_relevance` chạy với một ngưỡng** mới kết luận "tài liệu không có thông tin". Nếu không có ngưỡng thì rỗng có thể là lỗi truy hồi, nên không khẳng định.

### Cần bàn / quyết
1. ~~**Ngưỡng `max_distance` chưa có số.**~~ **Đã xong 09/12** (xem mục 09/12 bên dưới): tự sinh lại dữ liệu, nhúng lại, ngưỡng 0,67 cho fixed-1000, `filter_relevance` bật mặc định. Ghi chú gốc: Kế hoạch ghi "0 đồng, dùng cache TASK-76", nhưng máy này chỉ có 1.523 embedding trong cache và không có `data/prepared-76b`. Hai cách:
   - Khoa chạy trên máy cậu (có `prepared-76b` và cache): `python calibrate_relevance.py --config fixed-1000` rồi `--config structure-500`. 0 đồng.
   - Hoặc tôi tải ConditionalQA và nhúng lại: ước tính dưới 0,05 USD, nhưng quá 10 lượt API nên cần Hùng duyệt (D1).
   Đến khi có số: `app.rag.relevance.max-distance` mặc định 0 = không lọc, và `filter_relevance` mặc định **tắt** trong `PIPELINE_DEFAULTS`. Khi có số, bật mặc định và ghi ngưỡng vào `application.yml`.
2. **Câu hỏi đúng chủ đề nhưng không có đáp án** (Negative Rejection, 79 câu Qasper): lọc theo khoảng cách không bắt được chúng (vẫn gần tài liệu). Chỉ prompt `ưu tiên tài liệu` xử lý được; TASK-83 sẽ đo.
3. **`rewrite_query` chưa dùng lịch sử** cho tới khi K1 xong; ô "Use chat history" trên giao diện ghi "takes effect once conversation memory ships".
4. `recall_memory` hiện hiện là "coming soon" trên giao diện (không thêm được) cho tới khi K2 xong.

### Chưa làm
- H4 (đánh giá cuối, TTFT): đợi H1-H3 và K1-K5 merge.
- ~~Thử tay giao diện kéo thả trên trình duyệt.~~ Xong 09/12.
- ~~Chạy `e2e_workflow_test.sh`.~~ Xong 09/12, 43/43.

## 09/12: Đăng ký trước - hiệu chỉnh ngưỡng liên quan (H2), ghi TRƯỚC khi chạy thật

- **Mục đích:** chọn `max_distance` mặc định cho module `filter_relevance` (chế độ "ưu tiên tài liệu").
- **Dữ liệu:** TASK-76b (`data/prepared-76b`), sinh lại trên máy Hùng bằng `prepare_data.py --task76b`.
  - Kiểm tái lập: tập `qid` của cả 3 bộ (qasper 400, conditionalqa 271, mlqa 400) **trùng hẳn** cột `qid` trong `results/chunking-size-real-20261206-142239/per_question.csv` (bản chạy của Khoa).
  - SHA-256 ConditionalQA `dev.json` `a06cfe3e…02fb7c7`, khớp README.
  - Không chồng với TASK-83: `prepare_task83.py` đã loại mọi qid này.
- **Khoảng cách:** cosine distance (1 - cos), đúng toán tử `<=>` của pgvector.
- **"Đúng tài liệu":** câu hỏi hỏi trên pool 10 tài liệu của chính nó; số đo là khoảng cách top-1.
- **"Lạc chủ đề":** câu hỏi bộ X hỏi trên pool của câu cùng thứ tự ở bộ Y. Hai mức:
  - khác ngôn ngữ: qasper/conditionalqa ↔ mlqa;
  - cùng ngôn ngữ: qasper ↔ conditionalqa.
- **Luật (khóa):** mỗi cấu hình TASK-83 (fixed-1000, structure-300, structure-500, structure-1000) một ngưỡng.
  - Ngưỡng = phân vị 95 khoảng cách top-1 "đúng tài liệu" gộp 3 bộ, làm tròn lên 0,01 (giữ ≥ 95% câu đúng tài liệu).
  - Tỷ lệ loại câu lạc chủ đề chỉ báo cáo, **không dùng để chỉnh ngưỡng**.
- **Áp dụng:**
  - Ngưỡng của fixed-1000 (chunking mặc định hiện tại) thành `app.rag.relevance.max-distance`.
  - `filter_relevance` bật mặc định.
  - Nếu TASK-83 đổi chunking mặc định thì đổi ngưỡng theo cấu hình đó.
- **Chi phí (D1):** `--embed count` ra 78.607 đoạn/câu chưa có cache = 8.114.246 token `text-embedding-3-small` ≈ **0,162 USD**.
  - Trần Hùng duyệt trong plan 09/12: 0,30 USD.
  - Không gọi model sinh văn bản.

## 09/12: Kết quả - ngưỡng liên quan, thử giao diện, workflow test

| Việc | Kết quả | File | Khoa cần làm |
|---|---|---|---|
| H2 hiệu chỉnh ngưỡng (theo đăng ký trước ở trên) | fixed-1000 **0,67**, structure-300 0,60, structure-500 0,63, structure-1000 0,65 | `experiments/rag/results/relevance-calibration-real-20261209-173529/`, `docs/experiment-results.md` mục 20 | TASK-83 dùng ngưỡng theo từng cấu hình |
| Áp ngưỡng | `app.rag.relevance.max-distance` = 0,67; `filter_relevance` bật mặc định (chỉ khi `retrieve` bật); chèn module thiếu ngay sau module đứng trước nó theo thứ tự chuẩn | `application.yml`, `RagConfigOptions`, `AgentRagConfigService`, `RagPipeline` | - |
| Ngữ nghĩa ngưỡng | chỉ áp khoảng cách cosine; graph giữ đoạn khớp thực thể; hybrid dùng khoảng cách cosine phía vector (không dùng khoảng cách suy từ RRF); vector/hybrid ra rỗng = lỗi truy hồi (grounded null), graph rỗng = tài liệu không có thông tin | `RagPipeline` | giữ đúng khi cắm `RetrievalSource` mới |
| Thử giao diện kéo thả (Playwright, Chromium thật) | **14/14**: mặc định, coming soon, thêm module chèn đúng chỗ, kéo thả, Call LLM ghim cuối, lỗi 400 nêu luật, nút lên, lưu rồi tải lại giữ thứ tự + tham số, sơ đồ luồng, gỡ module, tắt Call LLM ra "Sources only" | script ngoài repo (scratch) | - |
| Lỗi tìm được khi thử giao diện | ô `max_distance` có `step=0.05` với `min=0.01` nên 0,5 và 0,67 bị trình duyệt coi là không hợp lệ, **chặn Save im lặng** → đổi `step="any"` | `frontend/components/pipeline-editor.tsx` | - |
| `e2e_workflow_test.sh` (1 lần) | **43/43**; chat thật 1 lượt gpt-4o-mini, trừ 49 credit, `grounded: null` với agent không RAG | `backend-gateway/scripts/` | - |
| Test | Java 206/206, `e2e_test.sh` 103/103, `tsc`, `eslint` sạch | | |

**Chi phí thực 09/12:** embedding 8.114.246 token ≈ **0,162 USD** (khớp số đếm trước), 1 lượt chat gpt-4o-mini (dưới 0,001 USD). Hai lần chạy do Docker Desktop khởi động lại giữa chừng; lần 2 dùng cache nên không tính phí hai lần.

**Phát hiện quan trọng:**
- **Tiếng Việt bị từ chối oan nhiều hơn:** MLQA giữ 91,8-93,3% câu đúng tài liệu, thấp hơn 95% gộp. Nếu người dùng thấy agent tiếng Việt hay nói "tài liệu không có thông tin", nới ngưỡng của agent đó trên giao diện (tham số `max_distance` của module).
- Câu lạc chủ đề bị loại ≥ 99% ở mọi cấu hình. Câu đúng chủ đề nhưng không có đáp án thì ngưỡng không bắt được, để TASK-83 đo.
- Ngưỡng đi theo cỡ đoạn (đoạn ngắn khoảng cách nhỏ hơn), nên đổi chunking mặc định thì phải đổi ngưỡng theo.
