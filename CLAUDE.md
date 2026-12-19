# CLAUDE.md — Conduit: LLM Gateway Portal & AI Agent Marketplace

Khóa luận tốt nghiệp UIT. Sinh viên: Nguyễn Văn Lê Hùng (23520570), Võ Đăng Khoa (23520758). GVHD: TS. Nguyễn Thanh Bình, ThS. Trần Vĩnh Khiêm.

**Đọc file này TRƯỚC khi viết bất kỳ code nào.** Nó thay thế việc phải giải thích lại context mỗi phiên.

---

## 1. Đề tài là gì, và đóng góp chính là gì

Conduit là một LLM Gateway Portal kiêm sàn AI Agent Marketplace cho thị trường Việt Nam.

> ⚠️ **ĐỊNH HƯỚNG ĐỔI NGÀY 2026-11-20 (họp GVHD, D21).** Trước đó (D20) đóng góp duy nhất là đánh giá proxy. Nay đề tài có **3 đóng góp** — biên bản: `docs/meetings/2026-11-20.md`, quyết định: `docs/roadmap.md` D21. Mọi chỗ khác trong file này còn nói "đóng góp duy nhất là đánh giá proxy" là lời cũ, hiểu theo D21.

**Ba đóng góp của khóa luận (D21):**
1. **Mô hình routing và đánh giá mô hình routing ⇒ chọn model.** Chính là phần đánh giá 3 routing proxy mã nguồn mở (LiteLLM, Bifrost, Portkey AI Gateway) bằng thí nghiệm có kiểm soát và luật quyết định khóa trước khi chạy (mục 2). **Đã xong, giữ nguyên, không chọn lại proxy** (kết quả: `litellm`). Trình bày theo bảng chỉ số chuẩn (`docs/experiment-results.md` mục 16).
2. **Nền tảng để người dùng tự tạo RAG trên dữ liệu của họ, cấu hình được trên giao diện.** Thứ tự ưu tiên: **(a) chọn vector DB hoặc graph DB → (b) chọn phương pháp chunking hoặc index → (c) cấu hình pipeline** (vd. câu hỏi → phân tích câu hỏi → tạo truy vấn DB → hỏi LLM → …). (a) và (b) **bắt buộc trước 27/11**; trực quan hóa vector/đồ thị, bộ nhớ ngắn/dài hạn, pipeline kéo thả để sau 27/11. Thầy nhấn mạnh "chunking + pipeline". Kế hoạch: `docs/tasks/2026-11-16/tasks.md`.
3. **Ứng dụng demo triển khai đóng góp 1 và 2**, tức chính hệ thống Conduit (marketplace, ví credit, thanh toán giả lập, chat qua proxy, RAG).

**Nguyên tắc kỷ luật scope:** việc làm ngay phải phục vụ một trong 3 đóng góp trên, hoặc vòng nghiệp vụ khép kín tối thiểu (tạo agent → mua agent → chat qua proxy → trừ credit). Còn lại là Should-have/Could-have.

### Hướng đã bị BỎ — không được làm lại
Đề tài từng có 2 phiên bản trước:
1. V1: Marketplace/SaaS đa nhà cung cấp là đóng góp chính — bị đánh giá là dàn trải, không có điểm nhấn kỹ thuật.
2. V2 (đã bỏ hẳn): Tự nghiên cứu thuật toán routing, train Matrix Factorization + Classifier, so sánh với RouteLLM/RouterBench. **Thầy Bình đã bác bỏ hướng này vì quá sâu so với khóa luận đại học.**

Nếu thấy bất kỳ tài liệu/code cũ nào nhắc đến RouterBench, RouteLLM, Matrix Factorization, "Gap #1/#2", train classifier riêng — đó là tàn dư của hướng đã bỏ, KHÔNG đưa vào code.

---

## 2. Thiết kế thí nghiệm đánh giá proxy (phần quan trọng nhất, làm đúng ngay từ đầu)

> ⚠️ **Thiết kế đã đổi 2026-10-14 (Design Y) — nguồn đúng là `docs/experiment-design.md`.** Lý do: D2 cũ ép cả 3 proxy diễn đạt *cùng một* chính sách nên chúng tất yếu chọn cùng 1 model, làm 3/5 chỉ số đo *model* chứ không đo *proxy*. Nay mỗi proxy dùng cơ chế mạnh nhất mà bản OSS của nó cho phép. **Luật quyết định 4 bước bên dưới KHÔNG sửa** — Phase E chưa chạy nên sửa *thí nghiệm* trước khi chạy là hợp lệ; sửa *luật* sau khi đã thấy kết quả thì mới mất khách quan.

- **3 proxy đánh giá:** LiteLLM (Python, cost/latency/usage-based routing), Bifrost — Maxim AI (Go, load balancing + automatic failover), Portkey AI Gateway bản OSS (TypeScript, conditional/rule-based routing).
- **LiteLLM dùng bản ≥ v1.83.0** (bản v1.82.7, v1.82.8 dính supply chain attack tháng 3/2026, đã bị gỡ). Pin cụ thể `v1.83.14-stable` (tag dạng `vX.Y.Z-stable`, không phải `vX.Y.Z` trần — GHCR không publish tag trần cho các bản gần đây).
- **Pool 5 model, chia 2 tầng chi phí** để tạo tình huống cost-quality thật sự phải đánh đổi (không chỉ dùng model rẻ ngang giá nhau):
  - Tầng rẻ: GPT-4o-mini, Gemini Flash
  - Tầng trung: Claude Haiku
  - Tầng đắt: GPT-4o, Claude Sonnet
- **Bộ đánh giá: 4 bộ benchmark công khai, 0-shot, 10 item/bộ = 40 item** (D10, chốt 2026-10-14): MMLU (accuracy), GSM8K (exact match), HumanEval (**pass@1**, chạy test thật), IFEval (ràng buộc kiểm bằng code). Metric dùng đúng chuẩn của paper gốc — xem `docs/benchmark-survey.md`. **Đã loại MT-Bench** (metric chuẩn của nó là GPT-4 làm trọng tài). Bộ 30 prompt tiếng Việt tự soạn (`docs/eval-prompts.md`) **đổi vai** thành phép thử riêng cho chỗ nhạy ngôn ngữ của Bifrost, không còn là bộ đánh giá chính.
- **Mỗi item chạy 3 lần trên mỗi proxy** → 40 × 3 proxy × 3 lần = 360 lượt gọi API thật. Mục đích: đo tỷ lệ nhất quán (consistency rate) của quyết định routing, không chỉ đo giá trị trung bình. **D14 (2026-10-20) mở rộng lên 20 item/bộ = 80 item = 720 lượt** — đây là bộ số chính thức.
- **Chấm chất lượng:** tự động 100% theo metric chuẩn của từng bộ (D10). ~~Rubric 3 tiêu chí, chấm mù, chấm kép 30%~~ đã bỏ cùng bộ prompt tự soạn — không còn chấm tay.
- **Yêu cầu trình bày của GVHD (2026-11-19): báo kết quả theo bảng chỉ số chuẩn, KHÔNG để con số "accuracy" gộp đứng một mình.** Thầy góp ý "accuracy > 80%" khó hiểu vì nó gộp 4 bộ đề chấm theo 4 kiểu khác nhau. Mọi chỗ báo kết quả (báo cáo, slide, gửi thầy) dùng **bảng 3 proxy × chỉ số có tên chuẩn**: Accuracy (MMLU), Exact Match (GSM8K), Pass@1 (HumanEval), Instruction-following accuracy prompt-level và instruction-level strict (IFEval), Latency trung bình và p95, Cost per query, Error rate, Routing consistency (nhóm tự định nghĩa, phải nói rõ). Mỗi chỉ số phải làm rõ: **đo cái gì, tính thế nào, đơn vị và chiều tốt, nguồn định nghĩa**. Chỉ số chưa đo (TTFT, throughput) ghi "chưa đo", không bỏ trống. Nguồn duy nhất: `docs/experiment-results.md` mục 16. Lưu ý: **benchmark là bộ đề, không phải chỉ số** — đừng viết "chỉ số MMLU". Khi đưa bảng phải chủ động nêu: áp 80% cho từng chỉ số thì LiteLLM trượt Exact Match GSM8K (75%); luật khóa áp cho con số gộp nên kết luận không đổi (mục 16.4).
- **Quy tắc quyết định chọn proxy (khóa trước khi chạy, thứ tự ưu tiên):**
  1. Loại proxy có tỷ lệ đúng closed-QA < 80%.
  2. Trong số còn lại, chọn proxy có chi phí trung bình/prompt thấp nhất.
  3. Nếu chênh lệch chi phí < 5%, ưu tiên proxy có p95 latency thấp hơn.
  4. Nếu vẫn hòa, ưu tiên proxy có consistency rate cao hơn qua 3 lần lặp.
- Mọi lượt gọi phải ghi vào bảng `routing_decisions` (xem ERD ở mục 4) để có dữ liệu phân tích sau này — đây là input trực tiếp cho báo cáo khóa luận, không được bỏ qua logging dù đang ở giai đoạn thử nghiệm nhanh.

### Chính sách chi phí API key (quyết định D1, chốt 2026-09-21)
- **Hùng chịu chi phí API key.** Nguyên tắc: **tối thiểu hóa lượt gọi tính phí — key thật chỉ dùng khi thật sự cần đo/thử thật.**
- **Mặc định KHÔNG gọi API có tính phí.** Khi phát triển/debug dùng: unit test, dữ liệu giả, model miễn phí/rẻ (Gemini Flash), và file kết quả thô đã lưu. Khi lỗi giữa chừng chỉ chạy lại phần lỗi, không chạy lại toàn bộ.
- **Trước khi chạy đợt gọi nào > 10 lượt, hoặc có dùng model tầng đắt (GPT-4o, Claude Sonnet):** nêu số lượt, model và ước lượng token, rồi xin Hùng xác nhận. Claude không tự ý chạy runner bản đầy đủ, và không chạy lặp `e2e_workflow_test.sh` (mỗi lần chạy gọi LLM thật ít nhất 1 lượt khi key hợp lệ).
- **Lịch dùng key thật theo phase** (`docs/roadmap.md`): B smoke test 1 lượt ngắn/model; C–D chạy thử nhỏ (≈27 lượt); E chạy chính thức 360 lượt (đánh giá proxy, **không có RAG** — item benchmark là câu hỏi độc lập, không có bước retrieval).
- **Trước khi chạy 360 lượt chính thức ở phase E, kiểm tra riêng độ ổn định của Gemini Flash bằng vài lượt thử nhỏ** (không đợi chạy hết batch lớn rồi mới phát hiện lỗi hàng loạt, tốn token oan — smoke test 2026-09-23 đã gặp Gemini 503 do quá tải free tier). Nếu tỷ lệ lỗi cao ngay từ bước kiểm tra này, quyết định phương án thay thế **trước khi** chạy 360 lượt: bật billing thật cho Gemini (giữ nguyên pool 5 model), hoặc tăng `num_retries`/thêm khoảng nghỉ giữa lượt, hoặc (chỉ khi các cách trên không đủ) mới cân nhắc đổi model khác trong tầng rẻ — xem lý do nên giữ Gemini Flash ở mục "Rủi ro" của `docs/roadmap.md`.
- **Có 1 nguồn tốn token khác, tách biệt khỏi 360 lượt phase E:** kiểm thử chức năng toàn hệ thống (tuần 14 "Testing" ở mục 8, cộng cả việc test tay/integration test luồng chat trong lúc phát triển) — mỗi lượt chat thật qua Conduit (không phải qua runner thí nghiệm) cũng gọi LLM thật và tốn phí, dù không tính vào 360 lượt. Áp dụng cùng nguyên tắc tối thiểu hóa: ưu tiên model rẻ (GPT-4o-mini/Gemini Flash) khi test chức năng (không cần model đắt để verify luồng nghiệp vụ chạy đúng), nhánh lỗi/logic dùng mock hoặc key giả khi không thực sự cần usage thật, và áp cùng ngưỡng xin xác nhận (>10 lượt hoặc dùng model tầng đắt) như 360 lượt phase E.
- Cùng `max_tokens`/timeout/retry ở cả 3 proxy (vừa công bằng vừa chặn chi phí); lưu kết quả thô ngay khi có; ghi lại chi phí thực của mỗi đợt chạy thử (cả phase E lẫn testing chức năng) và đối chiếu với dashboard của provider để kiểm tra bảng `model_pricing`.
- Key thật chỉ nằm trong `.env` (đã gitignore); dùng key riêng cho thí nghiệm, đặt hạn mức chi tiêu ở console của provider, thu hồi khi xong. Không dán key vào chat, commit hay tài liệu.

---

## 3. Tech stack (đã chốt, không đổi trừ khi có lý do kỹ thuật rõ ràng)

| Thành phần | Công nghệ |
|---|---|
| Frontend Portal | Next.js + React + TailwindCSS |
| Backend Gateway | Spring Boot 3 (`3.5.6` cụ thể — `start.spring.io` đã ngừng hỗ trợ sinh project Boot 3.x, `backend-gateway/pom.xml` viết tay), Spring AI, Spring Security (JWT), Spring WebFlux (streaming SSE) |
| DB Migration | Flyway (`backend-gateway/src/main/resources/db/migration/`) — schema tạo qua migration, KHÔNG dùng `ddl-auto: update`/`create` |
| AI Service (RAG, đóng góp 2 theo D21) | Python + FastAPI — **đề xuất** đặt engine RAG ở đây, backend gọi qua adapter HTTP; **chốt nơi đặt ngày 21/11** cùng bản RAG Khoa đang có (`docs/tasks/2026-11-16/tasks.md`) |
| Database | PostgreSQL + pgvector (vector store của RAG) |
| Graph DB (RAG, D21) | **Neo4j (đề xuất)** cho lựa chọn "graph database" của RAG — chưa có trong `docker-compose.yml` |
| DB UI (dev) | pgAdmin (docker-compose service `pgadmin`, `localhost:5050`) — dùng để xem bảng/query nhanh, không phải thành phần deploy production |
| Cache | Redis (JWT session, rate limit counters) |
| Object Storage | S3-compatible |
| CI/CD | GitHub Actions |
| Containerization | Docker Compose (dev), Railway/Render hoặc AWS/GCP (deploy) |
| Load testing | k6 hoặc Locust |

**LLM providers (Must-have):** OpenAI, Anthropic. Google Gemini chỉ dùng cho fallback (Should-have).
**Payment:** Mock Payment Gateway tự dựng (Must-have, bắt buộc chạy được độc lập). VNPay sandbox (**Could-have từ 2026-11-09, D19** — trước là Should-have; nếu làm thì nâng cấp qua cùng lớp Payment Adapter, không sửa code còn lại). **Không làm MoMo** (ngoài phạm vi — yêu cầu hồ sơ pháp nhân doanh nghiệp).

---

## 4. Data model — quy ước đặt tên (đọc kỹ, đây là chỗ hay lẫn)

**ERD chính thức:** `docs/erd.dbml` (bản gốc từ proposal). **API contract chính thức:** `docs/openapi.json` (OpenAPI 3.0.3, thống nhất giữa 2 người trước khi code — sai số cho phép ±3 endpoint). Bảng liệt kê dưới đây chỉ tóm tắt nhanh, `erd.dbml` mới là nguồn đúng khi có sai khác. JPA entity + repository cho toàn bộ bảng Must-have đã có sẵn ở `backend-gateway/src/main/java/com/conduit/backendgateway/domain/` — đừng viết lại, chỉ thêm service/controller lên trên.

- Đơn vị nội bộ luôn gọi là **`credit`**, KHÔNG bao giờ dùng `token` cho tên bảng/biến/API field. Lý do: tránh nhầm với token nghĩa kỹ thuật (token của LLM). Bảng: `credit_wallets`, `credit_transactions` — không phải `token_wallets`.
- Ba tầng hạch toán, phải giữ tách biệt trong code:
  1. **Usage thượng nguồn**: đơn vị thật nhà cung cấp trả về (token input/output cho text; số lượng+độ phân giải cho ảnh).
  2. **Credit nội bộ**: đơn vị hiển thị cho User trong ví.
  3. **Bảng tỷ giá quy đổi** (`model_pricing`): quy tắc chuyển usage → credit, riêng theo provider/model. Công thức text: `credit = ceil(token_upstream × 1.5)` — markup 50% trên chi phí thượng nguồn, **tương đương lợi nhuận biên 33.3% trên giá bán** (không phải 50% — hai đại lượng khác gốc, đừng viết nhầm trong báo cáo hay comment code).

### Các bảng chính (phạm vi Must-have)
```
users(id, email, password_hash, full_name, role, status, ...)
agents(id, creator_id, title, introduction, agent_type, price_vnd, default_credit_granted, status, ...)
knowledge_bases(id, agent_id, file_name, file_url, status)      -- Should-have (RAG)
kb_chunks(id, knowledge_base_id, agent_id, chunk_text, embedding vector(1536), ...)  -- Should-have
credit_wallets(id, user_id UNIQUE, balance, updated_at)
credit_transactions(id, wallet_id, type, amount, related_message_id, related_purchase_id, ...)
agent_purchases(id, user_id, agent_id, amount_vnd, payment_method, payment_status, transaction_ref UNIQUE, ...)
payment_webhook_logs(id, transaction_ref, result, raw_payload, received_at)
conversations(id, user_id, agent_id, ...)
messages(id, conversation_id, role, content, credit_charged, model_used, latency_ms, ...)
api_keys(id, provider, key_encrypted, status, priority, ...)
usage_logs(id, message_id, api_key_id, provider, model, token_input, token_output, cost_upstream, revenue_credit, latency_ms, status, ...)
model_pricing(id, provider, model, unit_type, price_usd_per_unit, credit_markup_multiplier, effective_from, ...)
routing_decisions(id, message_id, proxy_name, selected_model, predicted_cost, token_input, token_output, response_quality_score, latency_ms, ...)
```

Ràng buộc bắt buộc: `credit_wallets.user_id` UNIQUE; `agent_purchases.transaction_ref` UNIQUE; mọi deduction credit chạy trong transaction với row-level lock hoặc optimistic version (tránh số dư âm khi có concurrent request).

---

## 5. Quyết định kiến trúc đã chốt (đừng tự ý đổi)

- **Không chuyển đổi provider giữa chừng khi đang streaming** (SSE) — rủi ro ghép nội dung lỗi. Nếu provider chính lỗi giữa stream, kết thúc phiên đó là failed/partial theo policy đã định, không cố switch sang provider khác cùng lúc.
- **Mọi LLM API đều stateless** — Gateway phải tự resend toàn bộ mảng `messages` mỗi request; không có state phía provider.
- **Cross-provider fallback bắt buộc qua Provider Adapter** — không gọi thẳng SDK của từng provider trong business logic; mọi lời gọi LLM đi qua lớp adapter chuẩn hóa request/response.
- **Billing chỉ tính khi có usage thật từ provider trả về** — không tính credit cho lượt gọi lỗi/retry không thành công, dù vẫn phát sinh chi phí thượng nguồn (ghi log riêng, không cộng vào giao dịch của User).
- **ABAC, không chỉ RBAC:** mọi request thao tác agent phải kiểm tra đồng thời vai trò + quyền sở hữu (creator_id khớp) + trạng thái ví (đủ credit) khi cần.

---

## 6. Phạm vi (MoSCoW) — bám sát khi ước lượng effort

**Must-have:**
- Sàn agent dạng text (publish/unpublish, tìm kiếm cơ bản)
- Gateway kết nối tối thiểu OpenAI + Anthropic
- Credit wallet (ghi nhận/trừ theo giao dịch)
- **Triển khai + đánh giá 3 proxy theo thiết kế ở mục 2** — đây là việc không được trễ
- Kiểm duyệt agent từ Admin
- Mock Payment Gateway end-to-end (webhook giả lập, idempotent, cộng credit đúng)
- **RAG cấu hình được (đóng góp 2, D21, từ 2026-11-20):** creator chọn **vector DB hoặc graph DB** và chọn **phương pháp chunking hoặc index** trên giao diện; có đánh giá để chọn chunking tối ưu; kèm test bảo mật RAG (mục 7). Pipeline cấu hình được (dạng chuỗi bước tuyến tính) là phần nâng cao, làm nếu kịp trước 27/11.

**Sau 27/11 (bản bảo vệ), theo D21:** pipeline kéo thả, trực quan hóa vector/đồ thị, bộ nhớ ngắn/dài hạn, kết hợp vector + graph.

**Should-have (chỉ làm sau khi Must-have ổn định) — phạm vi chỉnh theo D19 (2026-11-09):**
- ~~RAG cơ bản — cắt khỏi bản nháp nếu chưa xong 14/11~~ → **thay bởi D21**: RAG lên Must-have (xem trên)
- Trang admin hiển thị routing (tỷ lệ model, chi phí, tiết kiệm so với "luôn `gpt-4o`", số lần fallback) — thêm theo D19 để demo thấy được đóng góp chính
- Fallback sang Gemini (đã có trong `fallbacks` của LiteLLM, TASK-60 kiểm lại)
- Image generation (DALL-E 3) — kiến trúc Image Adapter thiết kế song song Text Adapter nhưng triển khai sau
- Widget iframe, dashboard doanh thu, rating/comment

**Could-have:** VNPay sandbox (hạ từ Should-have theo D19, chỉ làm sau 27/11), re-ranking RAG bằng cross-encoder. (BYOK và semantic caching đã bị loại khỏi phạm vi hoàn toàn — không triển khai dưới bất kỳ hình thức nào.)

**Ngoài phạm vi:** video generation, MoMo, production-scale.

---

## 7. Bảo mật — các cơ chế bắt buộc có kèm test, không chỉ thiết kế trên giấy

- API key thượng nguồn: mã hóa AES-GCM, encryption key tách khỏi DB (biến môi trường), không log ra dạng rõ.
- Webhook thanh toán: xác thực chữ ký, idempotency theo `transaction_ref` UNIQUE, audit log mọi lần gọi kể cả bị từ chối.
- Prompt injection: đánh dấu rõ nội dung RAG là "ngữ cảnh tham khảo" trong prompt, không phải chỉ thị hệ thống; có bộ test case cơ bản.
- JWT: access token ngắn hạn (15–30 phút) + refresh token; ưu tiên HttpOnly cookie; kiểm tra thuật toán ký khi verify.
- SQL: chỉ dùng Spring Data JPA parameterized query; native query bắt buộc `@Param`.
- **Security acceptance test tối thiểu cần có:** tenant isolation (creator A không truy hồi được `kb_chunks` của B), webhook chữ ký sai bị từ chối, duplicate callback không cộng credit 2 lần, JWT hết hạn bị chặn.

---

## 8. Kế hoạch 16 tuần (mốc quan trọng nhất: Tuần 9–10 là thực nghiệm proxy — không được trễ)

**Phân công đã đổi so với bản gốc bên dưới:** thay vì chia theo mảng (1 người toàn bộ backend, 1 người toàn bộ frontend — sợ backend quá nặng cho 1 người), chia theo **vertical dọc theo tính năng**, mỗi người tự làm cả backend lẫn frontend cho phần của mình:
- **Hùng — Auth + Agent:** entity `users`/`agents`, JWT, CRUD agent + luồng duyệt draft→pending→published/rejected, admin quản lý user/agent; frontend: login/register, sàn agent, trang creator, trang admin duyệt agent. Tag OpenAPI: `Auth`, `Users`, `Agents`, `Admin - Agents`, `Admin - Users`.
- **Khoa — Credit + Chat + Payment:** entity `credit_wallets`/`credit_transactions`/`agent_purchases`/`payment_webhook_logs`/`conversations`/`messages`/`api_keys`/`model_pricing`, Provider Adapter (OpenAI/Anthropic), credit wallet (optimistic lock), webhook mock; frontend: ví credit, luồng mua agent, chat streaming SSE, admin API key/bảng giá. Tag OpenAPI: `Wallet`, `Purchases & Payment`, `Conversations & Chat`, `Admin - API Keys`, `Admin - Model Pricing`.

Đã dựng xong trước (không tính vào tuần của ai riêng): docker-compose 6 container (Postgres+pgvector, pgAdmin, Redis, 3 proxy) verify chạy được; Flyway migration full schema (`V1`, `V2`) verify Hibernate validate pass; JPA entity + repository cho toàn bộ 12 bảng Must-have (cả 2 vertical) — mỗi người chỉ cần viết service/controller/frontend. Hướng dẫn setup từng bước (bao gồm cách xem bảng qua pgAdmin) nằm ở README.md, không lặp lại ở đây.

**Vertical Auth+Agent (Hùng) — ĐÃ XONG cả backend lẫn frontend, đã push `main` (commit `52b42ff`):**
- Backend: JWT (access + refresh token revocable qua Redis, 1 session/user), `SecurityConfig`/`JwtService`/`JwtAuthenticationFilter`, Auth API, Agent API (ABAC + state machine `draft→pending→published/rejected→unpublished`, **`unpublished` submit lại được về `pending`** — fix gap ban đầu), Admin API. Test tự động: `backend-gateway/scripts/e2e_test.sh` (**66 check** từ Phase F, chạy trong CI) + unit test (`JwtServiceTest`, `AuthServiceTest`, `AgentServiceTest`, `UserServiceTest`).
- Frontend: Next.js 16 (route group `(app)`/`(auth)`), login/register, marketplace, creator dashboard, admin (duyệt agent/user). Style dùng chung: theme dev-console dark, class CSS thuần (không dùng thư viện component nào — tránh lỗi `render`-prop từng gặp với shadcn/Base UI) — **xem `docs/design-system.md` trước khi làm UI mới, kể cả vertical Khoa**, nguồn thật nằm ở `frontend/app/globals.css`.
- Lưu ý hạ tầng: port host của Redis trong `docker-compose.yml` là `26379` (không phải 6379 mặc định, Windows/Hyper-V hay đổi dải cổng bị loại trừ theo thời gian — nếu lại đụng port, đổi sang port khác và cập nhật `application.yml` theo).
- ~~Gap: chưa có API cho user tự nâng cấp role → creator~~ — **đã chốt hướng 2026-10-22 (D8):** chọn role (`user` hoặc `creator`) ngay lúc đăng ký, không có luồng nâng cấp sau; admin vẫn chỉ tạo qua SQL. Việc triển khai: `docs/tasks/2026-10-19/tasks.md` (H1).

**Vertical Credit+Chat+Payment (Khoa) — ĐÃ MERGE vào `main` (PR #1, `e8d2bfd`), Hùng đã pull về và test workflow xuyên 2 vertical (2026-09-19):**
- Có: ví credit + ledger, mua agent qua Mock Payment (webhook HMAC `X-Webhook-Signature`, idempotent), chat SSE qua proxy (`ChatService`/`HttpProxyChatClient`, proxy đang chọn tĩnh `app.chat.active-proxy: litellm` — routing thật là việc tuần 9–10), `AesGcmCipher` cho API key, admin API key + model pricing; frontend: `/wallet`, `/agents/[id]/chat`, `/admin/api-keys`, `/admin/model-pricing`, nút mua agent.
- Test workflow: `backend-gateway/scripts/e2e_workflow_test.sh` (43 check từ TASK-51: creator tạo agent → admin duyệt → user mua → webhook sai/thiếu chữ ký bị 400 → webhook đúng cộng credit → **callback trùng không cộng lần 2** → mở chat → provider lỗi báo qua SSE và **không trừ credit**). Kèm `scripts/e2e_test.sh` (66 check, Auth+Agent) — cả hai phải pass trước khi merge.
- ~~Chưa test được chat thành công thật~~ — **đã chạy thật** (thí nghiệm 720 lượt, TASK-66, demo 31/10): có usage → trừ credit theo `model_pricing` → ghi `usage_logs`/`routing_decisions`.
- Phân vai UI theo role (sau khi test tay 2026-09-19): login/register chuyển về `/dashboard` (creator/admin) hoặc `/library` (buyer) — `homePathForRole()` ở `frontend/lib/roles.ts`; `/dashboard` chỉ cho creator/admin (buyer bị đẩy sang `/library`). **Buyer chỉ thấy agent đã mua** qua trang `/library` ← endpoint mới `GET /purchases` (chỉ `payment_status=paid`, mới nhất trước, có phân trang). `/admin/users` có tìm kiếm `q` (email/họ tên, không phân biệt hoa thường), phân trang, sắp xếp mới nhất trước, đánh dấu tài khoản đang đăng nhập và **chặn admin tự ban chính mình** (403). Contract `docs/openapi.json` đã cập nhật (+`GET /purchases`, +`q`) — báo Khoa vì `/purchases` nằm trong tag của vertical Khoa.
- Logout phải chạy được **kể cả khi access token đã hết hạn** (`/auth/**` là permitAll nên `principal` có thể null → trước đây NPE 500 và cookie refresh còn sống, phiên tự sống lại khi tải lại trang). Nay `AuthService.logout(userId, refreshToken)` nhận diện phiên bằng refresh cookie, luôn thu hồi trên Redis, luôn xoá cookie, trả 204 idempotent; frontend `logout()` không ném lỗi và chuyển về `/login`. Có test hồi quy trong `e2e_test.sh`. `GlobalExceptionHandler.handleUnexpected` giờ log stack trace (trước đây 500 bị nuốt im lặng).
- Quan sát khi chat thật với Gemini (2026-09-19) — **đều đã xử lý**: (1) LiteLLM chưa có `fallbacks` → nay chat thường đi qua `conduit-pool` với `fallbacks: [claude-haiku, gemini-flash]` + `retry_policy` (TASK-51, D16), phục hồi 15/15 khi OpenAI lỗi. (2) `introduction` không được gửi làm system prompt → nay agent có cột `instructions` (D8, Flyway V3), `ChatService` chèn thành lượt `system` đầu tiên (TASK-66).
- 2 lỗi đã sửa khi test (thuộc tầng Auth của Hùng, ảnh hưởng SSE của Khoa): (1) `JwtAuthenticationFilter` phải chạy cả trên ASYNC dispatch (`shouldNotFilterAsyncDispatch()=false`) — nếu không, khi `SseEmitter` kết thúc, stream bị cắt/401; (2) `SecurityConfig` cho phép ERROR dispatch (`dispatcherTypeMatchers(DispatcherType.ERROR).permitAll()`) — nếu không, lỗi validation trên endpoint `text/event-stream` (vd. `content` rỗng) bị che thành 401 thay vì 400.

**Bẫy môi trường khi chạy local (đã gặp thật):**
- Spring Boot **không đọc file `.env`**. Backend chỉ thấy biến môi trường của shell chạy nó. Nếu không export `LITELLM_MASTER_KEY` (giá trị trong `.env`) trước khi `./mvnw spring-boot:run`, backend dùng default `sk-1234` ≠ key của container LiteLLM → chat lỗi `No connected db`. Chạy: `LITELLM_MASTER_KEY=<giá trị trong .env> ./mvnw spring-boot:run`.
- Trên Windows/git-bash, gửi body chứa tiếng Việt bằng `curl -d "..."` làm hỏng encoding → gửi qua file: `curl --data-binary @file.json -H "Content-Type: application/json; charset=utf-8"`.
- Docker Desktop phải chạy trước `docker compose up -d` (lỗi `dockerDesktopLinuxEngine` = chưa bật).
- Khi đổi cấu trúc route Next.js (route group) mà dev server báo 404 sai: `rm -rf frontend/.next` rồi chạy lại.
- Lint frontend có rule React Compiler mới (`react-hooks/set-state-in-effect`, `react-hooks/purity`) — với fetch-on-mount/nhãn theo giờ hiện tại hợp lệ, dùng `eslint-disable-next-line` kèm 1 dòng giải thích lý do.

**Lộ trình còn lại:** chia thành 7 phase A–G, mỗi phase có tiêu chí "đạt" — xem **`docs/roadmap.md`** (phase, bảng quyết định D1–D21, rủi ro). Mỗi hạng mục có 1 người viết + 1 người phản biện. **Phase A–F đã xong (F merge `main` 30/10). Đang ở Phase G, mốc thật duy nhất: nộp bản nháp báo cáo khóa luận ngày 27/11/2026** (D19); ngày bảo vệ chưa có. Đến 27/11: viết báo cáo **và** làm RAG MVP (đóng góp 2, D21); deploy và VNPay để sau.

**Quy ước làm việc theo tuần (đổi từ 2026-09-29 — thay hẳn cách làm cũ, không paste log vào chat nữa):**
mỗi tuần có 1 folder **`docs/tasks/<thứ Hai của tuần>/`**, đã lên repo (không phải `docs-local/`), gồm:
- `tasks.md` — việc được giao trong tuần (mục tiêu, việc chung, việc từng người, review chéo, checklist) — viết ở buổi họp đầu tuần, thường do Hùng soạn vì gắn với `roadmap.md`, rồi commit để Khoa thấy khi pull, không cần gửi riêng.
- `log-hung.md` / `log-khoa.md` — nhật ký làm việc của mỗi người, tự viết dần trong tuần rồi commit kèm code (thay cho việc dán nguyên khối Markdown vào chat) — bảng "việc/kết quả/file/người kia cần làm" + mục "phát hiện quan trọng"/"cần bàn cùng nhau".
- Review: người phản biện đọc `tasks.md` (được giao gì) + `log-*.md` của người kia (báo cáo gì) + tự chạy lại code/test thật để đối chiếu, rồi ghi kết luận thẳng vào cuối chính file `log-*.md` đó, dưới mục `## Review — <người review> (<ngày>)` — không tạo file riêng.

Mỗi phiên Claude Code mới (của Hùng hay Khoa) đọc CLAUDE.md xong thì vào thẳng **tuần hiện tại: `docs/tasks/2026-12-21/`** (đánh giá RAG theo từng bộ dữ liệu: Qasper, ConditionalQA, MLQA-vi, kèm case study Luật Đất đai, sau họp GVHD 19/12; hạn trước cuối tuần để họp thầy lần nữa; tuần trước `docs/tasks/2026-12-14/`: sửa bản nháp KLTN trên Google Doc theo tiến độ RAG và phản biện 24/11; tuần trước nữa `docs/tasks/2026-12-07/`: hoàn thiện RAG: pipeline kéo thả, bộ nhớ ngắn/dài hạn, ưu tiên tài liệu, rồi đánh giá TASK-83 một lần; chia việc Hùng H1-H4 / Khoa K1-K5; tuần trước `docs/tasks/2026-11-16/` là kế hoạch 20–27/11 sau họp GVHD 20/11: RAG cấu hình được theo D21, chia việc Hùng/Khoa độc lập; việc báo cáo và TASK-72/73 trước đó vẫn ở `docs/tasks/2026-11-09/`; tuần `2026-11-02/` không được giao nên không có tiến triển, việc đã chuyển hết sang tuần này; Phase F đóng ở `docs/tasks/2026-10-19/`) (phần đánh giá proxy đã đóng ở `docs/tasks/2026-10-12/`; kết luận và số liệu ở `docs/experiment-results.md`) để biết việc, không cần đọc lại lịch sử chat cũ. Cập nhật dòng "tuần hiện tại" này mỗi thứ Hai khi tạo folder tuần mới. **Kết luận các buổi họp GVHD nằm ở `docs/meetings/<ngày>.md`** — đọc buổi gần nhất trước khi quyết bất cứ việc gì thuộc phần đánh giá proxy hoặc RAG. **Buổi gần nhất: `docs/meetings/2026-12-19.md`** (đánh giá RAG chạy riêng từng bộ dữ liệu, thêm case study; trước đó `2026-11-20.md`: đổi định hướng sang 3 đóng góp, D21). Tuần trước (`docs-local/tasks-2026-09-21.md`) và các file làm việc riêng còn lại của Hùng (`project-status.md`, `notion-tracker.md`) vẫn ở `docs-local/` (chỉ máy Hùng, đã gitignore) — không migrate ngược, không phải nguồn tham chiếu chính nữa.

**Kết quả thực nghiệm (xong 2026-10-20): chọn `litellm`**, quyết ở bước 2 của luật 4 bước trên 720 lượt (83,8% / 87,5% / 92,1%; rẻ hơn Bifrost 4,55×, Portkey 6,43×), **kèm điều kiện bật `fallbacks` khi tích hợp** (D15: LiteLLM phục hồi 0/15 khi OpenAI lỗi, Bifrost 13/15). **Kết luận đổi theo ngưỡng chất lượng** (đặt 85% thì ra Bifrost) nhưng ngưỡng 80% đã khóa từ commit đầu tiên — xem `docs/experiment-results.md` mục 7.6. D10–D15 (bộ đề, thiết kế Y, luật dự phòng, mở rộng cỡ mẫu, tiêm lỗi) ở `docs/roadmap.md` mục 4. **Đã thực hiện điều kiện:** bật `fallbacks` + `retry_policy` (D16), chạy lại phép thử 27/10 → LiteLLM phục hồi 15/15. **Bổ sung sau kết luận (không chọn lại proxy):** baseline một model D18 (mục 14: "chỉ gpt-4o-mini" ≈ LiteLLM, Portkey ngang gpt-4o với 42% chi phí, cận trên 97,5%); LiteLLM lúc bình thường chọn gpt-4o-mini 240/240, chỉ đổi model khi nhà cung cấp lỗi nhờ `fallbacks`, so sánh với phương án tự viết adapter + fallback (mục 15, còn 3 câu hỏi mở chưa chốt cách đóng khung); **bảng chỉ số chuẩn theo yêu cầu GVHD** (mục 16) là bảng kết quả chính khi trình bày.

**Bảng quyết định (chi tiết ở `docs/roadmap.md` mục 4), tóm tắt.** Lưu ý: **D2 cũ đã bị thay bằng Design Y** (2026-10-14), **D4 và D6 hết hiệu lực** vì D10 bỏ chấm tay — giữ dưới đây chỉ để biết lịch sử.
- **D1 (đã chốt 2026-09-21):** Hùng chịu chi phí API key, dùng tối thiểu (xem "Chính sách chi phí API key" ở mục 2).
- **D3 (đã chốt 2026-09-23):** đường ghi log thí nghiệm đi qua app Conduit thật (`POST /agents/{id}/chat`), không gọi thẳng 3 proxy — khớp lời dặn của thầy Bình ("áp dụng proxy đó cho dự án của em").
- **D4 (đã chốt 2026-09-23):** 6 prompt code chấm rubric 3 tiêu chí như prompt mở (không chấm bằng test tự động).
- **D5 (tạm chốt 2026-09-23):** giá Gemini dùng giá niêm yết; Khoa sẽ chốt lại toàn bộ `model_pricing` sau.
- **D6 (đã chốt 2026-09-23):** 30% mẫu chấm kép tính theo lượt output (~49/162), không theo prompt.
- **D2 (đã chốt 2026-09-29):** mục tiêu routing chung = ưu tiên model rẻ nhất + có phương án dự phòng khi lỗi; mỗi proxy biểu đạt bằng cơ chế riêng (LiteLLM `cost-based-routing` tự chọn; Bifrost/Portkey dùng chuỗi/rule tĩnh rẻ→đắt). Không dùng Bifrost Complexity Router. Đây là kỷ luật thiết kế thí nghiệm, **không phải đóng góp kỹ thuật**.
- **D7 (đã chốt 2026-09-29, bổ sung 2026-10-03):** `num_retries=2`, `timeout=45s` giống nhau cả 3 proxy. Lượt lỗi ghi `usage_logs.status=error`, không tính phí, tính là 1 trong 3 lần lặp, **không** tính vào chi phí trung bình ở bước 2 của luật quyết định (nếu tính ở $0 sẽ thưởng cho proxy hay lỗi); `error_rate` báo cáo riêng.
- **D8 (đã chốt 2026-10-22, nhóm tự quyết vì GVHD bận):** (1) role chọn lúc đăng ký (`user`/`creator`, không cho `admin`); (2) system prompt riêng của agent = cột mới `agents.instructions` (Flyway V3), kiểu *Claude Project*, **chỉ trả về cho chủ agent và admin**, `introduction` giữ vai trò mô tả công khai; (3) đính kèm file vào agent = RAG, Should-have, làm sau Phase F. Chi tiết: `docs/roadmap.md` mục 4.
- **D16 (đã chốt 2026-10-28):** LiteLLM chính thức dùng `retry_policy` — lỗi vĩnh viễn retry 0 lần để chuyển ngay sang `fallbacks`, lỗi tạm thời 2 lần. D7 chỉ áp cho thí nghiệm.
- **D17 (chưa chốt):** chi phí hosting khi deploy — chốt trước 28/11.
- **D18 (đã chốt 2026-11-09, đăng ký trước khi chạy):** đo thêm 3 baseline "một model cố định" (`gpt-4o-mini`, `claude-haiku`, `gpt-4o`) × 80 item × 1 lần = 240 lượt (~$0,20), vẽ đường biên Pareto chi phí–chính xác và tính cận trên lý thuyết. **Không dùng để chọn lại proxy**, không phải hướng V2 (không train gì). Hùng xác nhận chi phí trước khi chạy. **Đã chạy 2026-11-10 (TASK-72): 241 lượt tính phí, $0,2553**; kết quả ở `docs/experiment-results.md` mục 14.
- **D19 (đã chốt 2026-11-09):** nộp bản nháp báo cáo **27/11**; VNPay hạ xuống Could-have; thêm trang admin hiển thị routing vào Should-have; ~~RAG cắt khỏi bản nháp nếu phần nạp tài liệu chưa xong 14/11~~ (thay bởi D21: RAG là đóng góp chính); deploy sau 27/11.
- **D20 (đã chốt 2026-11-09, phần "đóng góp duy nhất" bị D21 thay):** báo cáo trình bày phần đánh giá proxy thành 3 phần: quy trình đánh giá tái lập được, kết quả so sánh + baseline, các phát hiện vận hành. Cách chia 3 phần này **vẫn dùng** cho đóng góp 1.
- **D21 (đã chốt 2026-11-20, GVHD):** đề tài có **3 đóng góp**: (1) mô hình routing và đánh giá routing ⇒ chọn model (= phần đánh giá proxy đã xong, giữ nguyên); (2) nền tảng RAG cấu hình được (vector DB hoặc graph DB → chunking hoặc index → pipeline); (3) ứng dụng demo Conduit. Thay D20 (đóng góp duy nhất) và D19 điểm RAG. Giữ hạn 27/11. Chi tiết: `docs/roadmap.md` D21, `docs/meetings/2026-11-20.md`.

**Quy ước làm việc với git:** Hùng làm trên branch **`lhung`**, Khoa trên `dangkhoa`; merge vào `main` qua PR. Không commit thẳng lên `main`. Chỉ push khi Hùng xác nhận. **Không thêm dòng `Co-Authored-By: Claude` (hay bất kỳ attribution/"Generated with Claude Code" nào) vào commit message hoặc mô tả PR** — quy tắc của Hùng, ưu tiên hơn gợi ý mặc định của công cụ.

| Tuần | Việc | Phụ trách |
|---|---|---|
| 1 | ERD (`docs/erd.dbml`) + OpenAPI contract (`docs/openapi.json`) | Hùng & Khoa (joint) — ✅ xong |
| 2–5 | Vertical Auth+Agent (backend + frontend) | Hùng — ✅ xong, đã push `main` |
| 2–5 | Vertical Credit+Chat+Payment (backend + frontend) | Khoa — ✅ đã merge `main`, workflow xuyên 2 vertical đã test, chat thành công thật đã chạy |
| 6–7 | Chuẩn bị thực nghiệm: chốt bộ đánh giá + metric chuẩn | Hùng & Khoa — **thiết kế lại 2026-10-14**: 4 bộ benchmark công khai thay bộ 30 prompt tự soạn, metric chuẩn tự động thay rubric chấm mù (D10/D11, xem `docs/experiment-design.md`) |
| 7–8 | Setup hạ tầng 3 proxy (deploy, cấu hình pool 5 model, logging vào `routing_decisions`) | Hùng (infra Docker đã xong, routing strategy thật + logging còn phụ thuộc backend) |
| **9–10** | **Chạy thực nghiệm: mỗi người 15 prompt × 3 proxy × 3 lần trên phần của mình. Tổng hợp, áp dụng quy tắc quyết định, chọn proxy chính thức.** | **Hùng & Khoa (JOINT)** |
| 11 | Mock Payment Gateway, webhook, dashboard ví credit | Hùng & Khoa |
| 12 | Admin panel (API key, markup, duyệt agent) | Hùng & Khoa |
| 13 | (Should-have nếu kịp) RAG / VNPay / image gen | Khoa |
| 14 | Testing: unit, integration, security acceptance, load test k6 | Hùng & Khoa |
| 15–16 | Deploy, viết báo cáo, demo | Hùng & Khoa |

Bảng trên là **kế hoạch gốc**, giữ để đối chiếu. Lịch đang chạy: `docs/roadmap.md` mục 5 và folder tuần hiện tại.

---

## 9. Thuật ngữ chuẩn (dùng nhất quán trong code, comment, commit message)

| Dùng | Không dùng |
|---|---|
| credit, credit_wallets, credit_transactions | token (cho đơn vị nội bộ), token_wallets |
| Creator | Vendor/Vender |
| gói combo | packet |
| VNPay sandbox / Mock Payment Gateway | MoMo (không triển khai) |
| Proxy: litellm / bifrost / portkey (giá trị cột `proxy_name`) | tên viết hoa/khác không nhất quán |

---

## 10. Khi không chắc, hỏi lại theo thứ tự ưu tiên này
1. Việc này có phục vụ một trong 3 đóng góp (D21: đánh giá routing, RAG cấu hình được, ứng dụng demo) hoặc vòng nghiệp vụ Must-have tối thiểu không? Nếu không → khoan làm.
2. Có ràng buộc kiến trúc nào ở mục 5 bị vi phạm không?
3. Tên bảng/biến có theo đúng quy ước ở mục 9 không?
