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

## Review — Khoa (10/12)

Đã đọc `tasks.md` mục 2–3 (H1–H3) và log này, đọc code, tự chạy lại test. Code đã gồm K1–K5 cắm vào khung M1.

### Chạy lại
- Java: **267/267** (`./mvnw -o test`, DB dev thật). Gồm các test H1–H3 và test K1–K5 chạy trên khung M1.
- `e2e_test.sh` trên backend đang chạy: **120/120**. Có 9 check pipeline của H1:
  - đổi thứ tự hợp lệ → 200 và thứ tự được giữ;
  - `filter_relevance` trước `retrieve` → 400, lỗi nêu rõ luật;
  - `call_llm` không ở cuối → 400;
  - `top_k=99` → 400.
- Frontend: `tsc --noEmit`, `eslint` sạch. Không thử lại giao diện kéo thả trên trình duyệt; dựa vào lượt Playwright 14/14 của Hùng.
- **Hiệu chỉnh ngưỡng (H2): tính lại độc lập** từ `relevance-calibration-real-20261209-173529/distances.csv`, theo đúng luật đăng ký trước (p95 khoảng cách top-1 "đúng tài liệu" gộp 3 bộ, làm tròn lên 0,01). Ra **0,67 / 0,60 / 0,63 / 0,65**, khớp `calibration.json` và `experiment-results.md` mục 20.
  - fixed-1000: giữ 95,1% câu đúng tài liệu, loại 99,6% câu lạc chủ đề (2.142 câu).
  - Không gọi API nào.
- Chạy thật qua backend (log-khoa, mục K5): khung M1 chạy đúng với module của Khoa.
  - `rewrite_query` dùng lịch sử, `recall_memory`, nguồn `RetrievalSource` tệp đính kèm, `build_context` có bộ nhớ.
  - SSE `sources` = `{sources, grounded}` đúng hợp đồng 2.7.

### Đối chiếu từng việc
| Việc | Kết luận |
|---|---|
| H1 `PipelineStep.params`, danh mục 7 module, kiểm tham số | Đạt. `normalizeStepParams` từ chối tham số lạ (nêu danh sách cho phép), sai kiểu, ngoài khoảng; `null` = không đặt |
| H1 luật thứ tự (mục 2.3) | Đạt. Đủ 6 luật, chỉ tính bước đang bật; `call_llm` phải cuối kể cả khi tắt; trùng module → 400; `analyze_query` lưu thành `rewrite_query` |
| H1 cấu hình cũ, bước thiếu | Đạt, có thay đổi so với tasks (xem nhận xét 1) |
| H1 `detect_language` | Đạt. Heuristic chữ có dấu → vi; không dấu cần ≥ 2 từ English thông dụng mới là en, còn lại không đoán (tránh nhầm tiếng Việt không dấu). Câu "Trả lời bằng tiếng X" nối vào system prompt; là chuỗi cố định, không phải dữ liệu người dùng |
| H1 `RagRetrievalTestService` | Đạt. `retrieveOnly` chạy pipeline tới trước `call_llm` |
| H1 frontend | Chưa tự thử trên trình duyệt (xem trên) |
| H2 `filter_relevance` | Đạt. Chỉ áp khoảng cách cosine; graph giữ đoạn khớp thực thể; hybrid dùng cosine phía vector. `relevanceFiltered` chỉ bật khi có ứng viên bị loại hoặc graph rỗng, nên vector rỗng do lỗi truy hồi không bị nói thành "tài liệu không có" |
| H2 `NO_RELEVANT_CONTEXT`, `NO_DOC_PHRASE`, tối đa 2 đoạn "độ liên quan THẤP" có datamark | Đạt (`ReferenceContextHardenedTest`) |
| H2 V8 `messages.grounded`, SSE `grounded`, `hasReadyKnowledgeBase` | Đạt. K3 đã thêm `conversation_id IS NULL` theo lưu ý |
| H2 hiệu chỉnh ngưỡng | Đạt, tái lập được (xem trên); đăng ký trước, ghi trước khi chạy |
| H3 `context_chars` | Đạt. `withinBudget` đúng quy tắc 76b: luôn lấy đoạn đầu, dừng khi đoạn kế vượt ngân sách, tối đa 20; áp sau khi gộp (sau RRF với hybrid) |

### Nhận xét
1. **Bước thiếu mặc định đã đổi so với tasks mục 2.3** ("chèn vào vị trí chuẩn, mặc định tắt").
   - Nay `filter_relevance` thiếu sẽ được chèn **bật** (nếu `retrieve` bật), với ngưỡng 0,67. Mọi agent đã lưu cấu hình trước 09/12 đổi hành vi mà không cần creator lưu lại, kể cả agent graph (graph rỗng → "tài liệu không có thông tin") và agent cắt `structure-*` (ngưỡng hiệu chỉnh 0,60–0,65, dùng 0,67 thì lỏng hơn nên ít từ chối oan hơn, chấp nhận được).
   - Đây là quyết định có chủ ý (log 09/12), tôi đồng ý. Nhưng nên ghi vào `roadmap.md` hoặc báo cáo như một thay đổi hành vi mặc định, và sửa câu trong tasks mục 2.3.
2. **Thứ tự "gộp → lọc ngưỡng → cắt ngân sách" (mục 2.4) thực tế là "gộp → cắt (`top_k`/`context_chars`, trong `retrieve`) → lọc (`filter_relevance`)".**
   - Với vector, kết quả giống hệt: hai phép đều giữ một tiền tố của danh sách đã xếp theo khoảng cách.
   - Với hybrid (xếp theo RRF), một đoạn xa vẫn có thể chiếm ngân sách rồi bị lọc, để trống chỗ mà đoạn gần hơn phía sau không được lấy.
   - Ảnh hưởng nhỏ, không cần sửa trước TASK-83. Chỉ cần mô tả đúng thứ tự trong báo cáo.
3. **Test so với tasks:**
   - `ChatServiceTest` chỉ có tình huống `grounded=false`; hai tình huống `true` và `null` nằm ở `RagPipelineTest`, đủ.
   - `RagPromptInjectionTest` không thêm test cho đường "không có đoạn liên quan". Việc datamark các đoạn liên quan thấp đã có trong `ReferenceContextHardenedTest`, nên chấp nhận được; có thể thêm 1 case khi rảnh.
4. **Tương tác với việc của Khoa, cần chốt cùng nhau** (chi tiết ở log-khoa, mục K5 "Phát hiện cần bàn"):
   - Chế độ "không có đoạn liên quan" và bộ nhớ người dùng: câu trả lời lấy từ `<user_memory>` vẫn bị mở đầu bằng `NO_DOC_PHRASE` và gắn "Ngoài tài liệu:". Đề xuất thêm 1 câu vào `NO_RELEVANT_CONTEXT` khi có khối bộ nhớ, đụng prompt của Hùng.
   - Hội thoại chỉ có tệp người mua cũng bật chế độ này. Đây là lỗi K3 của Khoa (thêm `|| hasExtraContent(state)`), trái lưu ý của Hùng. **Đã sửa 10/12**: bỏ điều kiện đó, kèm 2 test, Java 268/268.
5. Ghi chú vận hành, không phải lỗi H1–H3: MLQA giữ 93,3% < 95% ở 0,67. Phần "từ chối oan tiếng Việt" Hùng đã nêu nên được đưa vào phần hạn chế của báo cáo, vì demo là tiếng Việt.

**Kết luận:** H1, H2, H3 **đạt**. Không có lỗi chặn merge. Nhận xét 1 và 2 cần ghi lại cho đúng tài liệu. Nhận xét 4 cần cả hai chốt trước H4, vì nó ảnh hưởng câu trả lời khi đánh giá TASK-83 có bật bộ nhớ.

**Bổ sung review (10/12, tối), khi test luồng RAG đầy đủ:**
6. Ô **Retrieval test** trên giao diện ghi "No LLM call and no credit charged", nhưng chưa đúng hẳn.
   - Khi pipeline bật `rewrite_query`, mỗi lần bấm Test sẽ gọi gpt-4o-mini một lần (log `RAG rewrite_query`), vì `retrieveOnly` chạy mọi module trước `call_llm`, đúng như tasks H1 yêu cầu.
   - Không trừ credit của ai, nhưng vẫn tốn chi phí thượng nguồn.
   - Đề xuất đổi dòng chữ, ví dụ "No answer generated and no credit charged; Rewrite question, if enabled, makes one gpt-4o-mini call", hoặc bỏ `rewrite_query` khỏi phần thử truy hồi.

## 12/12 - H5: "ngoài tài liệu" kiểu NotebookLM

### Đã làm
| Việc | Kết quả | File |
|---|---|---|
| Bỏ tự trả lời bằng kiến thức chung | Agent chỉ nói tài liệu không có thông tin; chào hỏi và câu trả lời được từ bộ nhớ vẫn bình thường; `grounded` chốt sau khi có câu trả lời | `ReferenceContext.java`, `ChatService.java` |
| Gợi ý dưới câu từ chối | Nút "Tìm trên web" và 2 câu hỏi (ai-service `/suggest-questions`), lưu `messages.suggestions` | `suggestions.py`, `chat/page.tsx` |
| Tìm trên web | Module `web_search`, model group `conduit-web` (claude-haiku) | `config.yaml`, `HttpProxyChatClient.java`, V12, V13 |
| Giao diện, hợp đồng | Chip gợi ý, link nguồn web, module trong pipeline editor, `openapi.json` | `frontend/`, `docs/openapi.json` |

Kiểm: Java 275/275, ai-service 193/193, `e2e_test.sh` 123/123, `e2e_workflow_test.sh` 43/43 (1 lần), `tsc` và `eslint` sạch. Thử trên trình duyệt thật (Playwright, agent tài liệu học phí, sau khi Hùng duyệt): 16/16. 5 lượt chat, 5 lượt rút bộ nhớ, 2 lượt gợi ý (gpt-4o-mini) và 1 lượt tìm web (claude-haiku).

### Phát hiện quan trọng
- **Chọn model tìm web:** `gpt-4o-mini-search-preview` trả 404 (đã ngừng), chỉ còn claude-haiku, nên không có model dự phòng.
- **Một lượt tìm web đắt:** 1 lượt thử có 13.783 token vào, 213 token ra, 0,0148 USD chưa kể phí tìm, tức khoảng 21.000 credit, gấp khoảng 15 lần lượt thường. Lượt thử trên trình duyệt: 14.543 token vào, 22.100 credit, `cost_upstream` 0,0255 USD (gồm phí tìm), so với 700-1.400 credit mỗi lượt thường. Mới đo 2 lượt.
- **Phí tìm (0,01 USD/lượt) không tính cho người dùng**, chỉ ghi vào `usage_logs.cost_upstream`: nền tảng chịu phần này.
- **Thêm ngoài kế hoạch:** phải có ít nhất 20.000 credit mới được tìm web, để không gọi rồi mới báo thiếu credit.
- **Câu hỏi gợi ý có thể lặp câu vừa hỏi:** `/suggest-questions` chỉ nhận câu hiện tại và đoạn gần nhất, không nhận lịch sử. Chưa sửa.
- **Trước khi chạy TASK-83:** `eval_rag_e2e.py` chép riêng khuôn ngữ cảnh (`CLOSING` đã đổi) và dùng system prompt riêng, chưa có `NO_DOC_PHRASE` và `NO_RELEVANT_CONTEXT` của sản phẩm. Cần cập nhật cho khớp bản đăng ký "prompt cuối của sản phẩm".

### Khoa cần biết
- Lỗi bộ nhớ bị gắn "Ngoài tài liệu" (review K1-K5) đã xử lý: bỏ nhãn, câu trả lời từ bộ nhớ có `grounded=null`.
- Trang chat (K5) đã sửa: bỏ badge "Ngoài tài liệu", thêm chip gợi ý và link nguồn web.
- Hợp đồng đổi: `POST .../messages` nhận `web_search`; `Message` có `suggestions`; `RagSource` có `origin: "web"`, `url`, và `chunk_index` có thể null.

### Bổ sung 12/12
- **Gõ "ok" để tìm web:** ngay sau câu từ chối có đề nghị tìm web, câu đồng ý ngắn ("ok", "có", "tìm đi"...) được coi như bấm nút (`WebSearchConsent`, so khớp nguyên câu, không gọi LLM). Java 277/277, `tsc` và `eslint` sạch. Chưa thử lại trên trình duyệt và `e2e_test.sh`.
- **Đổi sang Gemini cho lượt tìm web (Hùng chốt hướng, chưa làm được):** key hiện ở free tier; gọi thường chạy, nhưng tìm web trả 429 trên cả 5 model Gemini đã thử. Cần bật billing cho project của key rồi mới đo được token. Cấu hình vẫn để Claude Haiku.
- `gemini-flash-latest` hiện trỏ tới `gemini-3.8-flash` và có token suy nghĩ tính vào đầu ra; khi đổi phải kiểm lại giá `gemini-flash` trong `model_pricing`.

### 12/12 - Chuyển tìm web sang Tavily (thay phần Claude Haiku và Gemini ở trên)
- **Vì sao:** Haiku tự tìm tốn khoảng 22.000 credit mỗi lượt do đưa gần cả nội dung trang web vào đầu vào; Gemini cần bật billing.
- **Đã làm:** adapter `WebSearchClient` (cài đặt Tavily), đoạn trích được đánh dấu là dữ liệu như đoạn tài liệu, trả lời bằng model chat thường (có fallback). Bỏ model group `conduit-web`.
- **Đo 1 lượt qua backend thật:** 2.823 token vào, 47 token ra, 4.306 credit, `cost_upstream` 0,0085 USD (gồm phí tìm 0,008), 2,3 giây. Trong gói miễn phí 1.000 lượt/tháng thì phí tìm thực trả là 0.
- **Chất lượng:** đoạn trích ngắn có thể cũ hơn. Lượt đo trả giá vàng ngày 10/12, lượt Haiku trước đó trả ngày 12/12. Mới thử 1 câu.
- **Kiểm:** Java 279/279, `e2e_test.sh` 0 fail, `tsc` và `eslint` sạch. Chưa thử lại trên trình duyệt sau khi đổi.
- **Khoa cần làm:** thêm `TAVILY_API_KEY` (lấy miễn phí ở tavily.com) vào `.env` nếu muốn thử tìm web.

## 12/12 - Đăng ký trước: cổng từ chối top-1 và sửa đổi TASK-83 (ghi TRƯỚC khi chạy)

**Bối cảnh:** review RAG (`RAG_AUDIT.md`) thấy `filter_relevance` lọc từng đoạn ở 0,67 làm mất bằng chứng và từ chối oan khi chỉ tìm trong đúng tài liệu (MLQA dev 15,5%). Ứng viên trên dev: **cổng top-1 ở 0,73** (ngưỡng chỉ quyết định từ chối hay không; qua cổng thì giữ đủ top-k). Ngưỡng 0,73 được chọn **sau khi đã xem dev**, nên chỉ kết luận theo tập test.

**A1 - xác nhận truy hồi trên test** (`experiments/rag/validate_relevance_gate.py`)
- Câu đúng tài liệu: `prepared-83` Qasper 200, MLQA 200; fixed-1000; top 5; chế độ pool và chế độ chỉ đúng tài liệu.
- Lạc chủ đề khác ngôn ngữ: câu test Qasper trên pool MLQA test và ngược lại. Cùng ngôn ngữ: câu test Qasper trên pool ConditionalQA (dev). Ghép pool theo thứ tự câu.
- Bổ sung, chỉ mô tả: pool khác cùng bộ không chung tài liệu; 79 câu Qasper không trả lời được (tỷ lệ bị cổng chặn).
- So: không lọc; từng đoạn 0,67 (hiện tại); cổng 0,67; từng đoạn 0,73; cổng 0,73.

**Sửa đổi TASK-83** (bản đăng ký gốc 06/12 ở `docs/tasks/2026-11-16/log-hung.md`; chưa gọi lượt nào)
1. Khuôn ngữ cảnh, câu từ chối và nhánh "không đoạn nào liên quan" đọc thẳng từ `ReferenceContext.java` hiện tại.
2. Lượt system là instructions của agent thí nghiệm, nguyên văn: `Trả lời cùng ngôn ngữ với câu hỏi, ngắn gọn (một cụm từ hoặc một câu). Nếu tài liệu không chứa câu trả lời thì trả lời đúng nguyên văn: "Tài liệu của agent không có thông tin về câu hỏi này."` Từ chối = câu trả lời mở đầu bằng câu đó (như `ReferenceContext.isRefusal`).
3. Bốn cách cắt chạy **không lọc** như cũ; luật chọn cách cắt **không đổi**. Câu "TASK-83 dùng đúng ngưỡng của từng cấu hình" ở `docs/experiment-results.md` mục 20 không còn đúng.
4. Thêm ba nhánh trên fixed-1000: từng đoạn 0,67, cổng 0,67, cổng 0,73 (lọc sau khi cắt ngân sách, đúng thứ tự sản phẩm).
5. Kiểm tay: 30 câu trả lời của nhánh fixed-1000 không lọc (15 Qasper, 15 MLQA, seed 42); Hùng gán nhãn trước, rồi mới mở file phán quyết của LLM.

**Luật quyết định cổng (khóa)** - cổng 0,73 được bật mặc định khi đủ cả bốn:
1. Tỷ lệ loại câu lạc chủ đề trên test ≥ 97% ở cả khác ngôn ngữ và cùng ngôn ngữ.
2. Negative Rejection đầu-cuối không giảm quá 5 điểm phần trăm so với từng đoạn 0,67.
3. Evidence Recall@top5 MLQA, chế độ chỉ đúng tài liệu, hơn từng đoạn 0,67: bootstrap ghép cặp 10.000 lần, seed 42, cận dưới > 0.
4. F1 gộp không kém có ý nghĩa so với từng đoạn 0,67 (cận trên chênh lệch ≥ 0).

Dự phòng: cổng 0,73 trượt điều 1 hoặc 2 thì xét cổng 0,67 theo điều 2, 3, 4 (tập câu bị từ chối giống hiện tại). Không gì đạt: giữ mặc định cũ.

Ghi chú: cổng 0,73 giữ tập đoạn chứa trọn tập của từng đoạn 0,67, nên điều 3 gần như chắc đạt theo cách dựng. Rủi ro thật nằm ở điều 1, 2 và 4.

**Giới hạn biết trước:** dev và test không trùng `qid` nhưng chung nhiều tài liệu (Qasper 101/167 tài liệu test có trong dev, 122/200 câu có tài liệu đáp án nằm trong dev, 10 câu trùng nguyên văn; MLQA 93/141 và 136/200). Báo thêm kết quả trên tập con không chung tài liệu (78 và 64 câu). Test không có ConditionalQA. Cổng chỉ hiệu chỉnh và kiểm cho fixed-1000.

**Chi phí:** embedding test khoảng 0,12 USD; TASK-83 khoảng 1,85 USD; nhánh lọc ≤ 0,25 USD. Trần cứng 2,50 USD (Hùng duyệt plan 12/12). Chạy `--mode count` trước; vượt trần thì dừng.

### 12/12 - Đổi thứ tự (Hùng quyết): sửa retrieval trước, đánh giá đầu-cuối sau
- TASK-83 đã dừng giữa chừng theo yêu cầu (136 lượt, khoảng 0,05 USD, nằm trong cache; chưa xem kết quả nào).
- **Bật cổng top-1 0,73 làm mặc định ngay**, dựa trên A1, không chờ điều 2 và 4 của luật đã đăng ký (Negative Rejection, F1). Đây là sửa đổi so với đăng ký, ghi trước khi thấy kết quả đầu-cuối. Hai điều đó vẫn phải đo khi chạy TASK-83; trượt thì trả về hành vi cũ.
- **A1 trên test** (`experiments/rag/results/relevance-gate-real-20261212-190125/`, 0,0115 USD), chế độ chỉ đúng tài liệu: Evidence Recall@5 MLQA 0,720 -> 0,880, Qasper 0,475 -> 0,570; từ chối oan MLQA 14% -> 4,5%, Qasper 16% -> 4,5%. Loại câu lạc chủ đề 98,75% (khác ngôn ngữ), 97,5% (cùng ngôn ngữ, n = 200, sát mốc 97%).
- **Phải ghi vào báo cáo:** với câu hỏi trên tài liệu khác cùng lĩnh vực, tỷ lệ chặn giảm từ 23,8% xuống 4,75%; với 79 câu không có đáp án (đúng tài liệu) giảm từ 19% xuống 8,9%. Ngưỡng không lọc được hai loại này, phải dựa vào lời dặn trong prompt.

### 12/12 - Đăng ký trước: thí nghiệm cách cắt x cách tìm trên dev (ghi TRƯỚC khi chạy)
- Script `experiments/rag/eval_retrieval_combo.py`, dữ liệu TASK-76b (dev), ngân sách 5.000 ký tự, chế độ pool và chỉ đúng tài liệu.
- Cách cắt: fixed-1000, structure-300/500/1000. Cách tìm: dense, BM25 (IDF trên pool), RRF(dense, BM25).
- Luật: đạt khi cận dưới KTC 95% của chênh Evidence Recall@5000c so với fixed-1000 + dense > 0 trên MLQA (pool) và không (bộ, chế độ) nào kém có ý nghĩa. Trong số đạt, chọn trung bình recall 6 ô cao nhất.
- Đây là chọn trên dev; cấu hình thắng phải xác nhận trên test trước khi kết luận.

### 12/12 - Kết quả cách cắt x cách tìm
- **Dev** (`experiments/rag/results/retrieval-combo-dev-20261212-191209/`, khoảng 0,0002 USD): thắng theo luật là `structure-500` + dense, recall trung bình 6 ô 0,794 so với 0,724 của `fixed-1000` + dense, không ô nào giảm. BM25 đơn lẻ kém hơn ở Qasper và ConditionalQA. RRF giúp `fixed-1000` (0,761) nhưng không thêm gì cho `structure-500` (0,780). **Không làm BM25.**
- **Ngưỡng theo cỡ đoạn (dev):** với `structure-500`, 0,73 chỉ loại 89,4% câu lạc chủ đề cùng ngôn ngữ; ngưỡng phải là 0,67.
- **Test** (`experiments/rag/results/relevance-gate-structure500-test-20261212/`, 0,0063 USD): `structure-500` + ngân sách 5.000 ký tự + cổng 0,67 so với `fixed-1000` + top 5 + cổng 0,73:
  - MLQA pool 0,750 -> 0,855 (+0,105 [+0,045; +0,165]); MLQA đúng tài liệu 0,880 -> 0,910 (+0,030 [-0,020; +0,080]).
  - Qasper pool 0,354 -> 0,364, đúng tài liệu 0,570 -> 0,545 (cả hai không có ý nghĩa). Mức tăng Qasper thấy trên dev **không lặp lại**.
  - Loại câu lạc chủ đề 99,75% và 99,0%; từ chối oan 0-5,5%.
- **Chưa đổi cách cắt mặc định:** luật chọn cách cắt đã đăng ký ở TASK-83 (Answer F1), và TASK-83 đã có nhánh `structure-500`. Để TASK-83 quyết.
- **Ngưỡng theo cách cắt (sửa sau khi đo):** 0,73 chỉ đạt mốc loại lạc chủ đề >= 97% với `fixed` cỡ lớn. Ngưỡng hệ thống nay: đoạn <= 300 ký tự 0,63; <= 500 ký tự 0,67; structure/auto/recursive/semantic cỡ lớn 0,71; fixed cỡ lớn 0,73. `max_distance` creator tự đặt vẫn thắng. Ngưỡng lấy theo cấu hình hiện tại của agent, nên đổi cách cắt mà chưa nạp lại tài liệu thì lệch. recursive và semantic chưa đo.

## 12/12 - Sửa đổi TASK-83 lần 2: hợp đồng trả lời (ghi TRƯỚC khi chạy, chưa gọi lượt nào sau sửa đổi)

Chi tiết ở `PRE_TASK83_IMPLEMENTATION_REPORT.md`. Code lúc đăng ký: commit `7791dab`.

**Đổi so với sửa đổi lần 1**
1. Prompt sản phẩm đổi: thêm khối `ANSWER_CONTRACT` (chỉ dùng đoạn trích, trả lời một phần, dòng cuối `STATUS: ANSWERED | PARTIAL | INSUFFICIENT_EVIDENCE`), bỏ câu "Ưu tiên thông tin trong tài liệu"; nhánh không có đoạn nào cũng yêu cầu dòng STATUS. Script đọc các khối này thẳng từ `ReferenceContext.java`.
2. Lượt system của script (thay mục 2 của lần 1): `Trả lời cùng ngôn ngữ với câu hỏi, ngắn gọn (một cụm từ hoặc một câu).` Không còn ép câu từ chối.
3. `max_tokens` câu trả lời 150 -> 1024 (như sản phẩm).
4. Chấm trên câu đã bỏ dòng STATUS. **Từ chối = trạng thái INSUFFICIENT_EVIDENCE** sau cùng luật kiểm tra với `AnswerContract.java` (câu mở đầu bằng câu từ chối chuẩn cũng tính). `PARTIAL` và `UNKNOWN` **không** tính là từ chối. Negative Rejection, từ chối nhầm và luật cổng (điều 2) dùng định nghĩa này; ngưỡng 5 điểm phần trăm không đổi.
5. Báo thêm `partial_rate`, `unknown_status_rate` (mô tả, không dùng để quyết định).
6. Ký hiệu giả chat template trong đoạn được thay bằng `[tag removed]` như sản phẩm.

Luật chọn cách cắt, ngưỡng, top-k, model, tập câu hỏi: không đổi.

**Khác biệt còn lại giữa đánh giá và sản phẩm (không được nói là "đo trên đúng sản phẩm")**

| Mặt | Sản phẩm | Script |
|---|---|---|
| Đường chạy | `RagPipeline` + `ChatService` (Java) | dựng lại bằng Python; chỉ dùng chung chuỗi prompt và bộ ca kiểm |
| Lượt system | `instructions` riêng của từng agent (mặc định không có), thêm câu ngôn ngữ nếu bật `detect_language` | một câu cố định, có yêu cầu "ngắn gọn" |
| Truy hồi | pgvector HNSW theo `agent_id` | cosine tính đủ trên pool 10 tài liệu mỗi câu |
| Ngữ cảnh | top-k (`rag_config`, mặc định 4) hoặc `context_chars` | ngân sách 5.000 ký tự, tối đa 20 đoạn |
| Lọc | cổng top-1, ngưỡng theo cách cắt | 4 nhánh cách cắt không lọc; 3 nhánh lọc ngưỡng cố định trên fixed-1000 |
| Gọi model | `conduit-pool` (có fallback, retry) | gọi thẳng `gpt-4o-mini` qua LiteLLM |
| Nạp tài liệu | ai-service: đọc PDF/TXT, giới hạn ký tự và số đoạn | văn bản đã chuẩn bị sẵn, gọi thẳng `chunking.py` |
| Nguồn đoạn | tên file | mã tài liệu |
| Hội thoại | lịch sử, bộ nhớ, rewrite, tìm web, gợi ý | câu đơn lượt |

**Chi phí:** ước lượng cũ (khoảng 1,85 USD) không còn đúng vì prompt và `max_tokens` đổi; 136 lượt trong cache không dùng lại được. Chạy `--mode count` trước khi xin duyệt chạy thật.

## 12/12 - Checklist trước TASK-83 (phần không tốn tiền)

Chi tiết: mục 10 của `PRE_TASK83_IMPLEMENTATION_REPORT.md`.

- `answer_status`/`grounded` ghi rõ là model tự báo, chưa kiểm chứng.
- Sửa lỗi: câu trả lời bị cắt giữa dòng STATUS để lộ mảnh dòng này cho người dùng.
- Test: backend 296/296, ai-service 198/198, đánh giá 16/16, `e2e_test.sh` 123/123, `tsc`/`eslint` đạt. Không gọi API tính phí.
- `--mode count`: TASK-83 khoảng 1,88 USD (ước lượng cũ 1,4-1,7). Sau thử nhỏ và TASK-83 còn khoảng 0,50 USD trong trần 2,50.
- Còn lại: thử model thật (khoảng 45 lượt `gpt-4o-mini`, dưới 0,05 USD) và TASK-83, mỗi đợt chờ xác nhận riêng.

## 12/12 - Thử nhỏ bằng model thật (đã đồng ý trước)

Chi tiết: mục 11 của `PRE_TASK83_IMPLEMENTATION_REPORT.md`.

- 44 lượt `gpt-4o-mini` + 8 embedding, khoảng 0,01 USD. Backend thật 6/6 lượt đúng, `e2e_workflow_test.sh` 43/43.
- Sửa lỗi lộ chữ STATUS khi model viết cùng dòng (5/5 câu lạc chủ đề). Prompt không đổi.
- Parser đổi sau commit đăng ký `7791dab`: TASK-83 chạy trên commit có bản sửa này (script đánh giá đã sửa theo).
- `docker logs` đọc cả file bị dừng giữa chừng: không dùng `grep -c` toàn log để đếm lượt gọi.
- Còn lại: TASK-83 (khoảng 1,88 USD), chờ xác nhận riêng.


## 12/12 - Preflight TASK-83 (ghi TRƯỚC khi chạy)

- **Lỗi chặn đường chạy, đã sửa:** bước chấm Answer Relevancy gọi `Embedder` từ nhiều luồng, SQLite báo `ProgrammingError`; chạy thật sẽ sập giữa chừng. Sửa `eval_chunking.py` (mở kết nối cho nhiều luồng, khóa lại), thêm 1 test. Không đổi cách tính, prompt, ngưỡng.
- Tổng duyệt trọn script ở `--mode real` với server giả và bản sao cache: chạy hết, đủ file kết quả, không tốn tiền.
- Cache: 136 mục cũ trong `llm.sqlite` không trùng khóa nào (đếm với cache rỗng ra đúng cùng số lượt). Khóa cache gồm model, toàn bộ messages, temperature, max_tokens.
- Alias `gpt-4o-mini` của LiteLLM chỉ có 1 deployment, không fallback, không cache phản hồi.
- `--mode count`: 2.036 lượt trả lời (1,28 USD), tối đa 1.600 lượt chấm (0,58), embedding 0,02; tổng 1,88 USD.
- Môi trường: Redis tạm ở cổng 36379 (Windows chặn 26379), dùng file override ngoài repo.

## 13/12 - TASK-83 đã chạy, dàn ý báo cáo thầy

| Việc | Kết quả | File | Người kia cần làm |
|---|---|---|---|
| TASK-83 chạy thật (tối 12/12, khoảng 1,14 USD) | Theo luật chọn `structure-500`; cổng 0,73 trượt luật, dự phòng 0,67; mức tuyệt đối còn thấp. Chưa đổi gì ở sản phẩm | `TASK83_FINAL_REPORT.md`, `experiments/rag/results/rag-e2e-real-task83-20261212-230651/` | Đọc trước khi trình bày |
| Báo cáo tiến độ cho thầy | Sửa thẳng bản nháp KLTN trên Google Doc, không làm file riêng; bảng chia việc mới | `docs/tasks/2026-12-14/tasks.md` | Khoa làm phần của Khoa trong bảng chia việc |
| 14/12: vẽ lại Hình 4.6, 4.11 và chụp 4 ảnh UI cho bản nháp (2 lượt chat thật qua gpt-4o-mini trên agent demo) | Xong | `docs/figures/`, `experiments/analysis/make_diagrams.py` | Khoa dùng 4 ảnh `ui-*` ở 5.1.8 |

- Chưa làm: chấm tay 60 câu, phép thử bộ nhớ, TTFT, đưa kết quả vào `experiment-results.md` mục 21 và báo cáo.
