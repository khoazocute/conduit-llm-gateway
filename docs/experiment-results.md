# Kết quả thực nghiệm đánh giá 3 routing proxy

**Dữ liệu chính thức: 720/720 lượt gọi API thật** (80 item × 3 proxy × 3 lần), chạy 19–20/10/2026.
**Bài toán, biến, giả thuyết, giới hạn:** xem `docs/experiment-design.md`. File này chỉ báo cáo số.
**Cỡ mẫu:** 20 item/bộ theo **D14** (mở rộng từ 10, đăng ký trước khi chạy — xem mục 7).
**Chi phí toàn bộ thí nghiệm: $0,35354.**

---

## 1. Kết luận

> **Proxy được chọn để tích hợp vào Conduit: `litellm`.**
> Quyết định ở **bước 2** của luật 4 bước đã khóa (chi phí trung bình/prompt thấp nhất), **không**
> dùng luật dự phòng D13, **không** có hòa phải xét bước 3–4.

Cả 3 proxy **qua** cổng chất lượng 80% ở bước 1, nên bước 2 định đoạt. LiteLLM rẻ hơn Bifrost
**4,55 lần** và rẻ hơn Portkey **6,43 lần** — vượt xa ngưỡng 5% của bước 3, nên p95 latency và
consistency rate **không được dùng tới**.

Kết luận này **vững qua mọi phép kiểm độ nhạy** đã làm (mục 7): cả 4 biến thể leave-one-out đều
chọn LiteLLM, và chỉ số "chi phí/câu đạt" cho cùng kết luận kể cả ở tình huống bất lợi nhất.

**Cái giá phải nói rõ:** LiteLLM là proxy có **độ chính xác thấp nhất** (83,8% so với 87,5% và
92,1%), và nó **không hề định tuyến** — chọn `gpt-4o-mini` cho **240/240 lượt** (mục 3).

---

## 2. Bảng tổng hợp — các chỉ số của luật quyết định

| Proxy | Đạt | Độ chính xác | Lỗi | Chi phí TB/lượt | Chi phí/câu đạt | p95 latency | Nhất quán |
|---|---|---|---|---|---|---|---|
| `litellm` | 201/240 | **83,8%** | 0,0% | **$0,0001233** | **$0,000147** | **6348 ms** | **1,00** |
| `bifrost` | 210/240 | 87,5% | 0,8% | $0,0005616 | $0,000636 | 7166 ms | 0,975 |
| `portkey` | 221/240 | **92,1%** | 0,0% | $0,0007929 | $0,000861 | 6887 ms | **1,00** |

### Áp luật 4 bước, từng bước

| Bước | Luật | Kết quả |
|---|---|---|
| 1 | Loại proxy có độ chính xác < 80% | Không loại ai (83,8% / 87,5% / 92,1%) → còn cả 3 |
| 2 | Chọn chi phí TB/prompt thấp nhất | **`litellm` $0,0001233** → **CHỌN** |
| 3 | Nếu chênh chi phí < 5% thì xét p95 | **Không áp dụng** (chênh 355% và 543%) |
| 4 | Nếu vẫn hòa thì xét consistency | **Không áp dụng** |

**Quy ước tính (D7), nhắc lại để đọc đúng bảng:** lượt lỗi **không** tính phí và **không** vào chi
phí trung bình (tính ở $0 sẽ thưởng cho proxy hay lỗi), nhưng **có** tính là 1 trong 3 lần lặp, **có**
vào độ trễ (người gọi vẫn phải chờ hết khoảng đó rồi mới nhận lỗi), và `error_rate` báo riêng.
Consistency coi lượt lỗi là **một lựa chọn riêng biệt** (quyết định của Khoa 03/10: lỗi tự nó là một
dạng mất nhất quán của quyết định routing, không phải trường hợp trung lập) — đó là lý do Bifrost
được 0,975 chứ không phải 1,00.

---

## 3. Tỷ lệ model mỗi proxy đã chọn (bảng BẮT BUỘC)

Không có bảng này thì con số độ chính xác ở mục 2 vô nghĩa — nó đo **cả bó** (proxy + cơ chế định
tuyến + model được chọn), không đo riêng "proxy thông minh" (`docs/experiment-design.md` mục 6.2).

| Proxy | Model | Tầng | Số lượt | Tỷ lệ | Độ chính xác của riêng model đó |
|---|---|---|---|---|---|
| `litellm` | `gpt-4o-mini` | SIMPLE | 240 | **100%** | 84% |
| `bifrost` | `gpt-4o-mini` | SIMPLE | 137 | 57% | 84% |
| `bifrost` | `gpt-4o` | COMPLEX | 57 | 24% | 100% |
| `bifrost` | `claude-haiku` | MEDIUM | 44 | 18% | 86% |
| `bifrost` | *(lượt lỗi)* | — | 2 | 1% | — |
| `portkey` | `claude-haiku` | MEDIUM | 102 | 42% | 94% |
| `portkey` | `gpt-4o-mini` | SIMPLE | 75 | 31% | 92% |
| `portkey` | `gpt-4o` | COMPLEX | 63 | 26% | 89% |

**LiteLLM `cost-based-routing` chọn `gpt-4o-mini` cho 240/240 lượt — không đổi model dù một lần.**
Nó xếp hạng theo **giá**, không có đầu vào chất lượng nào, nên prompt khó cỡ nào cũng ra model rẻ
nhất. Nghĩa là **nhánh LiteLLM trong thí nghiệm này thực chất là đường cơ sở `gpt-4o-mini`**, không
đo được một cơ chế định tuyến đang hoạt động. Đây là phát hiện quan trọng nhất của cả thí nghiệm và
nó **không phụ thuộc** vào cổng 80% hay cỡ mẫu.

---

## 4. Độ chính xác theo từng bộ benchmark

| Proxy | MMLU | GSM8K | HumanEval | IFEval | Tổng |
|---|---|---|---|---|---|
| `litellm` | 48/60 | **45/60** | 57/60 | 51/60 | 201/240 (83,8%) |
| `bifrost` | 54/60 | 51/60 | 57/60 | **48/60** | 210/240 (87,5%) |
| `portkey` | **57/60** | 54/60 | 56/60 | **54/60** | 221/240 (92,1%) |

- **GSM8K là chỗ phân biệt rõ nhất** (45 → 51 → 54) — cơ chế ở mục 5.
- **HumanEval gần bão hòa** (57/57/56): không phân biệt được 3 proxy, nhưng **kéo điểm trung bình
  của cả ba lên**, LiteLLM được lợi nhiều nhất vì nó yếu nhất ở các bộ khác.
- **IFEval là bộ duy nhất Bifrost thua LiteLLM** (48 so với 51) — và cũng là bộ Bifrost đắt nhất.

---

## 5. Cơ chế: vì sao độ chính xác chênh nhau

### Bifrost trả giá đắt nhất cho bộ dễ nhất

| Bifrost | SIMPLE | MEDIUM | COMPLEX |
|---|---|---|---|
| **MMLU** | 3 | 6 | **51** |
| GSM8K | 42 | 18 | — |
| HumanEval | 57 | 3 | — |
| IFEval | 35 | 17 | 6 |

Bifrost Complexity Router đẩy **51/60 lượt MMLU (85%) lên tầng COMPLEX** — `gpt-4o`, model đắt nhất
pool — để đổi lấy 54/60 so với 48/60 của LiteLLM chạy toàn `gpt-4o-mini`. Tức **6 câu đúng thêm, trả
giá model đắt nhất cho 85% một bộ trắc nghiệm 4 đáp án**. Đây là xác nhận thực nghiệm cho phân loại
lệch đã đo ở smoke test 09/10: nó coi câu trắc nghiệm ngắn là "phức tạp".

Ngược lại, HumanEval — bộ **thật sự** cần suy luận — thì Bifrost cho **57/60 lượt vào SIMPLE**.
Phân loại của nó gần như **ngược** với độ khó thật.

### Lợi thế của Portkey một phần là trùng hợp

Portkey định tuyến theo **độ dài prompt**, ngưỡng do **nhóm tự đặt** (<211 ký tự → rẻ, ≥385 → đắt;
suy từ tercile phân bố độ dài 40 item đầu, khóa 14/10 và **giữ nguyên** qua đợt mở rộng theo D14).

Trên GSM8K, **độ dài câu đố chữ tình cờ tỷ lệ với độ khó số học**, nên một ngưỡng độ dài thuần cú
pháp lại hoạt động như một bộ phân loại độ khó — ở 40 item đầu, **cả 4 câu `gpt-4o-mini` làm sai đều
dài ≥ 225 ký tự** còn mọi câu nó làm được mà Portkey để ở SIMPLE đều ≤ 177 ký tự. Đó là **sự trùng
hợp có lợi trên bộ đề này**, không phải năng lực của Portkey, và **không có gì bảo đảm còn đúng trên
dữ liệu người dùng thật của Conduit**.

Trên HumanEval, Portkey không cho **câu nào** vào SIMPLE (30 MEDIUM + 30 COMPLEX) vì prompt code vốn
dài — nên nó trả giá cao nhất ở bộ mà `gpt-4o-mini` vốn đã làm được 57/60.

---

## 6. Chỉ số diễn giải: chi phí trên mỗi câu trả lời đạt

Chỉ số này gộp cả hai vế mục tiêu ("đạt yêu cầu" + "chi phí thấp") vào một số, nên nó là phép thử xem
kết luận ở mục 2 có phải hệ quả của một luật đo lệch hay không.

| Proxy | Chi phí/câu đạt | So với litellm | Bất lợi nhất cho LiteLLM¹ |
|---|---|---|---|
| `litellm` | **$0,000147** | — | **$0,000163** |
| `bifrost` | $0,000636 | đắt gấp **4,3×** | $0,000588 |
| `portkey` | $0,000861 | đắt gấp **5,8×** | $0,000809 |

¹ Phép thử khắt khe nhất: đặt LiteLLM ở **đáy** khoảng tin cậy 95% của nó (độ chính xác thấp nhất có
thể) và hai proxy kia ở **đỉnh** khoảng tin cậy của chúng (cao nhất có thể).

**Kể cả trong tình huống bất lợi nhất đó, LiteLLM vẫn rẻ hơn 3,6× so với Bifrost và 5,0× so với
Portkey** trên mỗi câu trả lời đạt. **Hai cách tính cho cùng một kết luận**, nên không có chỗ nào
phải giải trình thêm: ngay cả khi đã phạt LiteLLM vì 39 câu nó làm sai, nó vẫn rẻ nhất một khoảng
lớn hơn sai số lấy mẫu rất nhiều. Độ chính xác cao hơn của Portkey **không bù được** chi phí.

---

## 7. Độ vững của kết luận

### 7.1. Ổn định khi tăng cỡ mẫu

| Cỡ mẫu | litellm | bifrost | portkey | Proxy được chọn |
|---|---|---|---|---|
| 360 lượt (40 item) | 81,7% | 88,3% | 94,2% | `litellm` |
| 540 lượt (60 item) | 81,1% | 88,9% | 92,8% | `litellm` |
| **720 lượt (80 item)** | **83,8%** | **87,5%** | **92,1%** | **`litellm`** |

Thứ tự 3 proxy **không đổi** qua cả ba mốc, và proxy được chọn **không đổi**. Biên của LiteLLM tới
cổng 80% **rộng ra** khi thêm dữ liệu: dư 2 lượt ở 360 → **dư 9 lượt** ở 720.

### 7.2. Leave-one-out: bỏ lần lượt từng bộ đề

| Bỏ bộ | litellm | bifrost | portkey | Proxy được chọn |
|---|---|---|---|---|
| — (cả 4 bộ) | 83,8% | 87,5% | 92,1% | **`litellm`** |
| MMLU | 85,0% | 86,7% | 91,1% | **`litellm`** |
| GSM8K | 86,7% | 88,3% | 92,8% | **`litellm`** |
| HumanEval | 80,0% | 85,0% | 91,7% | **`litellm`** |
| IFEval | 83,3% | 90,0% | 92,8% | **`litellm`** |

**Cả 4/4 biến thể đều chọn LiteLLM.** Đây là thay đổi quan trọng nhất mà đợt mở rộng mang lại: ở cỡ
mẫu 40 item, **2/4 biến thể đổi hẳn proxy được chọn** (bỏ MMLU → Bifrost, bỏ HumanEval → Portkey).
Ở 80 item, độ nhạy đó **biến mất**.

⚠️ Biến thể "bỏ HumanEval" cho LiteLLM **đúng 80,0%** — qua cổng vì luật là "loại nếu **< 80%**",
nhưng sát sàn. Phải ghi rõ, không làm tròn thành "an toàn".

### 7.3. Chỗ KHÔNG phân giải được: cổng 80% và cỡ mẫu

| Proxy | Độ chính xác | CI95 (theo 80 item) | Phân biệt được với ngưỡng 80%? |
|---|---|---|---|
| `litellm` | 83,8% | [75,7%; 91,8%] | **KHÔNG** — khoảng chứa 80% |
| `bifrost` | 87,5% | [80,3%; 94,7%] | Có |
| `portkey` | 92,1% | [86,2%; 98,0%] | Có |

Khoảng tin cậy lấy **item** làm đơn vị, vì 3 lần lặp trên cùng một item **không độc lập**.

**Nói thẳng:** với 80 item, **không khẳng định được** ở mức tin cậy 95% rằng độ chính xác thật của
LiteLLM ≥ 80%. Và **không thể chữa bằng cách chạy thêm**: để nửa-rộng của khoảng tin cậy xuống dưới
biên 3,8 đpt cần **~400 item ≈ 3.600 lượt**; để phân biệt được một biên 1 đpt cần **~5.000 item ≈
45.000 lượt** — ngoài tầm với ở mọi mức kinh phí của khóa luận.

Vì vậy báo cáo phải **tách rạch ròi hai phát biểu**:

- ✅ **"LiteLLM rẻ nhất trên mỗi câu trả lời đạt"** — **vững**, khoảng cách 3,6–5,0× lớn hơn sai số
  lấy mẫu rất nhiều, và không cần ngưỡng nào để phát biểu.
- ⚠️ **"LiteLLM đạt ≥ 80%"** — **không phân giải được** ở cỡ mẫu này. Điểm ước lượng (83,8%) nằm
  trên ngưỡng và cả 4 biến thể leave-one-out đều giữ nó, nhưng khoảng tin cậy vẫn phủ 80%.

### 7.4. Sàn nhiễu

`temperature=0` **không** cho kết quả lặp lại hoàn toàn (nó chỉ là "nỗ lực tối đa" phía provider).
Đo trên 720 lượt: **7/240 nhóm (proxy, item) đổi đáp án giữa 3 lần lặp = 2,92%**. Tách ra:

- **5/240 = 2,08%** là đổi đáp án thật: cùng một model, cả 3 lượt đều thành công, mà kết quả khác
  nhau → **bất định phía provider**, không phải định tuyến bất ổn.
- **2/240 = 0,83%** là do 2 lượt lỗi của Bifrost (mục 9), không phải đổi đáp án.

Hệ quả: chênh lệch **nhỏ hơn ~2,9 đpt** giữa 2 proxy thì không kết luận được. Các khoảng cách ở mục 2
— litellm↔bifrost 3,7 đpt và bifrost↔portkey 4,6 đpt — đều **lớn hơn** sàn này nên vẫn đọc được,
nhưng **không nhiều**: đây là lý do thứ tự *độ chính xác* giữa 3 proxy nên được phát biểu thận trọng,
trong khi thứ tự *chi phí* (4,6–6,4×) thì không có vấn đề gì.

**6 trong 7 ca rơi vào IFEval** (ca còn lại là HumanEval; MMLU và GSM8K **không có ca nào**). Hợp lý:
IFEval chấm theo ràng buộc định dạng ở mức *prompt-level strict* — đạt chỉ khi **mọi** ràng buộc đều
được tuân thủ — nên chỉ cần model lỡ một ràng buộc là cả item trượt, khiến nó nhạy hơn hẳn với dao
động nhỏ so với các bộ có đáp án đúng/sai rạch ròi. Đáng ghi vào phần giới hạn của bộ đánh giá.

### 7.5. Tái lập độc lập

Hùng chấm lại toàn bộ 180 lượt của Khoa trên máy mình bằng bản `graders.py` mới nhất và ra **đúng
từng con số** Khoa báo (88,3% / 91,7% / 93,3%); khác biệt duy nhất trong file là đường dẫn thư mục
tạm của hai máy. Phép chấm **tái lập được trên máy khác**.

---

### 7.6. Kết luận phụ thuộc vào ngưỡng chất lượng, và vì sao điều đó không phải thiên vị

**Câu hỏi dễ bị đặt ra:** "LiteLLM được chọn vì ngưỡng 80% đặt vừa đúng để nó qua?" Câu này đáng trả
lời bằng số, không bằng lời đảm bảo. Tính lại luật 4 bước (kể cả luật dự phòng khi không proxy nào
qua cổng) trên 720 lượt, với các mức ngưỡng khác nhau:

| Ngưỡng chất lượng (loại nếu thấp hơn) | Proxy qua cổng | Proxy được chọn |
|---|---|---|
| ≤ 83,75% (gồm cả 80%) | cả ba | **`litellm`** |
| trên 83,75% đến 87,5% | bifrost, portkey | `bifrost` |
| trên 87,5% đến 92,1% | chỉ portkey | `portkey` |
| trên 92,1% | không ai | `litellm` (luật dự phòng: rẻ nhất trên mỗi câu đúng) |

Tức là **kết luận đổi theo ngưỡng**: đặt yêu cầu 85% thì chọn Bifrost, đặt 90% thì chọn Portkey. Đây
là thuộc tính của luật đã khóa, không phải lỗi, nhưng phải nói rõ.

**Ngưỡng không được chọn theo kết quả.** Có thể kiểm chứng bằng lịch sử git:

- Luật 4 bước và ngưỡng 80% nằm trong **commit đầu tiên của repo, `9d6dfd7` (11/09/2026)**, ở cả
  `CLAUDE.md` lẫn `experiments/analysis/decision_rule.py` (`0.80`).
- Kết quả 720 lượt được commit ở `b55ed56` (20/10/2026), **hơn 5 tuần sau**. Ngưỡng ra đời trước cả
  bộ đề hiện tại (chốt 14/10) và trước cả thiết kế thí nghiệm hiện tại.
- Bộ chấm (`experiments/analysis/graders.py` và verifier IFEval vendored) **không đổi** từ commit
  `871e756` đến khi chấm xong 720 lượt, nên toàn bộ 720 lượt được chấm bằng một phiên bản duy nhất.
- Khi đứng trước khả năng ngưỡng 80% bất tiện, nhóm đã đăng ký trước luật dự phòng (D13) và ghi rõ
  *"không hạ ngưỡng 80%"* trước khi chạy Phase 3.

**Giới hạn của lập luận trên, nói thẳng:** ngưỡng 80% được đặt cho thiết kế cũ (bộ 30 prompt tự soạn)
rồi giữ nguyên khi chuyển sang 4 bộ benchmark chuẩn. Giữ nguyên là có chủ đích (đổi sau khi thấy số
mới là mất khách quan), nhưng **chưa có ai kiểm chứng rằng 80% là mức yêu cầu đúng cho người dùng của
Conduit**. Đó là câu hỏi về yêu cầu sản phẩm, không phải câu hỏi mà thí nghiệm này trả lời được.

**Cách diễn giải đúng của kết quả:** *"Với yêu cầu chất lượng 80%, mô hình rẻ nhất trong pool đã đủ
đạt, nên trả thêm tiền cho định tuyến thông minh là không đáng."* Muốn chất lượng cao hơn 83,75% thì
phải chấp nhận một proxy đắt hơn, và bảng trên cho biết đổi lấy proxy nào ở mỗi mức.

Một dữ kiện hỗ trợ cách diễn giải này, đo trên cùng 720 lượt (**lưu ý: không so sánh công bằng được**
giữa các model, vì mỗi proxy gửi những câu khác nhau cho từng model): `gpt-4o-mini` đạt 85,2%
(385/452 lượt), `claude-haiku` 91,8% (134/146), `gpt-4o` 94,2% (113/120).

## 8. Đối chiếu 3 giả thuyết đã đăng ký trước

Viết **trước khi** chạy (`docs/experiment-design.md` mục 7), giữ nguyên văn để báo cáo không bị nghi
là giải thích sau khi đã thấy số.

| | Giả thuyết | Kết quả trên 720 lượt | Phán định |
|---|---|---|---|
| **H1** | LiteLLM: chi phí/lượt **thấp nhất**, độ chính xác **thấp nhất**, **ứng viên dễ trượt cổng 80%** | Rẻ nhất ✅ (4,6–6,4×) · thấp nhất ✅ (83,8%) · **qua cổng với dư 9 lượt** ❌ | **Đúng 2/3** |
| **H2** | Bifrost: chính xác hơn LiteLLM ở câu khó nhưng đắt hơn đáng kể; p95 cao hơn ~257 ms; **sẽ xếp sai câu trắc nghiệm tầm thường lên COMPLEX** | Chính xác hơn ✅ (87,5 > 83,8) · đắt hơn 4,55× ✅ · p95 cao hơn **+818 ms** chứ không ~257 ms ⚠️ · **51/60 lượt MMLU lên COMPLEX** ✅ | **Đúng 3/4, 1 lệch độ lớn** |
| **H3** | Portkey: **nằm giữa**; kết quả **phụ thuộc ngưỡng `prompt_len` nhóm đặt** | **Không nằm giữa** ❌ — **chính xác nhất (92,1%) và đắt nhất** · phụ thuộc ngưỡng ✅ (mục 5 chứng minh trực tiếp) | **Đúng 1/2** |

### Về chỗ lệch của H2

Con số ~257 ms đo ở smoke test 09/10 là **chi phí riêng của lượt embedding** (bật/tắt analyzer trên
cùng một model). Còn +818 ms ở đây là **hiệu p95 giữa hai proxy**, trong đó Bifrost còn gửi 42% lượt
sang `claude-haiku`/`gpt-4o` — vốn chậm hơn `gpt-4o-mini` — và có 2 lượt lỗi tính vào độ trễ. Hai con
số **không đo cùng một thứ**; chỗ lệch này không phủ định phép đo cũ, nhưng cũng **không** dùng làm
bằng chứng cho "overhead của Bifrost là 818 ms" được.

---

## 9. Lượt lỗi

**2/720 lượt lỗi, cả hai của Bifrost** (`error_rate` 0,8%; LiteLLM và Portkey 0,0%):

| Item | Lần lặp | Độ trễ | Ghi chú |
|---|---|---|---|
| `ifeval_16` | run1 | 3.904 ms | run2, run3 **thành công và đạt** (`gpt-4o-mini`) |
| `ifeval_17` | run1 | 10.616 ms | run2, run3 **thành công và đạt** (`claude-haiku`) |

Không phải timeout (timeout cấu hình 45s). Cả hai rơi vào **run1 của hai item liền nhau**, ngay sau
khi backend restart sang `active-proxy=bifrost` — nghi là hiện tượng thoáng qua lúc khởi động, nhưng
**chưa xác định được nguyên nhân**: trường `error` trong record **rỗng**, không ghi lại được thông
điệp lỗi. Đây là **một khoảng trống logging cần sửa** trước khi dùng `error_rate` làm căn cứ cho bất
kỳ kết luận nào về độ bền.

---

## 10. Giới hạn

1. **Cổng 80% không phân giải được cho LiteLLM** ở cỡ mẫu này, và không chữa được bằng chạy thêm
   (mục 7.3). Đây là **thuộc tính của thiết kế** (độ chính xác thật của LiteLLM nằm gần ngưỡng), không
   phải thiếu sót thực thi.
2. **Nhánh LiteLLM không đo được cơ chế định tuyến** vì nó chọn cùng một model 240/240 lượt — nhánh
   này thực chất là **đường cơ sở `gpt-4o-mini`**. So sánh "3 cơ chế định tuyến" do đó thực tế là so
   sánh "1 model cố định vs 2 cơ chế".
3. **Lợi thế của Portkey một phần là trùng hợp** giữa độ dài prompt và độ khó trên GSM8K (mục 5), và
   ngưỡng do nhóm đặt — không chuyển giao được sang dữ liệu thật.
4. **Chưa đo ở tải cao.** 720 lượt chạy tuần tự; không đo hành vi khi nghẽn hay khi provider sập —
   mà **failover** lại chính là thứ Bifrost mạnh nhất. Chọn LiteLLM theo chi phí ở tải thấp **không**
   chứng minh nó bền hơn khi có sự cố.
5. **Chỉ 2 lượt lỗi trong cả đợt, và không rõ nguyên nhân** (mục 9) nghĩa là nhánh dự phòng/retry của
   cả 3 proxy **gần như chưa được kích hoạt**. `error_rate` ở đây **không** đủ để so sánh độ bền —
   đã bù bằng **phép thử tiêm lỗi (D15)** ngay dưới, và kết quả cho thấy thứ tự độ bền **ngược** với
   thứ tự chi phí.
6. **HumanEval gần bão hòa** nên đóng góp rất ít vào việc phân biệt 3 proxy, trong khi vẫn kéo điểm
   trung bình của cả ba lên.
7. **Bifrost chạy ở 150 câu mẫu mặc định** (tiếng Anh, miền DevOps); nhóm không tự viết câu mẫu riêng
   để tránh tinh chỉnh bộ phân loại theo chính bộ test của mình. Bộ đề **bắt buộc tiếng Anh** vì
   Bifrost dìm **mọi** prompt tiếng Việt về SIMPLE (đã đo) — ràng buộc này **chỉ do Bifrost**.
8. **0-shot, lệch khỏi protocol gốc** (MMLU chuẩn 5-shot, GSM8K 8-shot CoT), vì few-shot làm prompt
   rất dài và sẽ đẩy mọi câu của nhánh Portkey sang model đắt. Nhóm không so với điểm công bố, chỉ so
   **giữa 3 proxy trên cùng bộ đề**.

### Phép thử tiêm lỗi provider (D15) — đo cái giá của lựa chọn đã chốt

Giới hạn 4–5 ở trên là chỗ yếu thật của thí nghiệm chính: nó chạy ở điều kiện **không có sự cố**, tức
bỏ qua đúng thứ Bifrost mạnh nhất. Nên nhóm đo thêm một phép thử bổ sung, **đăng ký trước khi chạy**
(D15, `docs/roadmap.md` mục 4, commit `417b055`).

⚠️ **Phép thử này KHÔNG dùng để chọn lại proxy.** Luật 4 bước đã khóa, đã áp trên 720 lượt, kết luận
là `litellm` (mục 1). Đây là bằng chứng cho phần giới hạn — nói rõ **cái giá** của lựa chọn đó.

**Thiết kế:** một lỗi duy nhất — `OPENAI_API_KEY` không hợp lệ — tiêm **đồng thời** vào container
`litellm`, container `bifrost`, và **môi trường tiến trình backend** (Portkey OSS nhận cả config lẫn
key từ backend qua header `x-portkey-config`, không đọc env container nó). Key Anthropic và Gemini
**giữ hợp lệ**, nên proxy nào chuyển được sang `claude-haiku`/`gemini-flash` thì thành công. Item: 5
item GSM8K chọn theo luật *"id nhỏ nhất trong số 36 item mà **cả 3 proxy** đều chọn một model OpenAI
và nhất quán 3/3 lần ở 720 lượt"* → `gsm8k_01, 03, 06, 08, 12`, bảo đảm **phơi nhiễm lỗi bằng nhau**.
45 lượt, **$0,00971**.

| Proxy | Phục hồi | Model đã trả lời thay thế | Độ trễ khi phục hồi | Độ trễ khi thất bại |
|---|---|---|---|---|
| `litellm` | **0/15 (0%)** | — | — | **40.488 ms** |
| `bifrost` | **13/15 (87%)** | `claude-haiku` ×12, `gemini-flash` ×1 | **5.932 ms** | 45.046 ms (đụng timeout) |
| `portkey` | **0/15 (0%)** | — | — | **330 ms** |

**Đối chiếu 3 dự đoán đã đăng ký trước: 2 đúng, 1 SAI.**

- **P1 — LiteLLM phục hồi: SAI.** Nhóm dự đoán `conduit-pool` có 4 deployment trong cùng một model
  group nên router sẽ retry sang deployment khác. Thực tế **0/15**, và nó tiêu **40 giây** cho các
  lượt retry rồi vẫn thất bại — tức retry chỉ quay lại các deployment OpenAI, không hề sang
  Anthropic/Gemini. Đây là **chẩn đoán quan trọng nhất của phép thử**: `num_retries=2` ở mức model
  group **không** thay cho `fallbacks`, và nó biến sự cố provider thành **vừa không phục hồi vừa bắt
  người dùng chờ 40 giây** — xấu hơn cả thất bại nhanh.
- **P2 — Bifrost phục hồi: ĐÚNG**, 87%, chuyển sang `claude-haiku` trong ~6 giây. Hai lượt thất bại
  còn lại **không** phải lỗi định tuyến mà là **đụng đúng timeout 45s** (45.076 và 45.016 ms) trong
  lúc đang chuyển; lượt lặp thứ ba của chính item đó phục hồi được qua `gemini-flash` ở 24 giây. Tức
  cơ chế failover của Bifrost **có hoạt động**, chỉ đôi khi chậm hơn ngân sách thời gian đã đặt.
- **P3 — Portkey không phục hồi: ĐÚNG**, 0/15, nhưng nó **thất bại rất nhanh — 330 ms**. Cấu hình
  Design Y dùng `strategy.mode=conditional` với `retry.attempts: 2` trên từng target, **không có**
  `fallback` và **không có** `on_status_codes`, nên nó trả lỗi gần như tức thì thay vì thử provider
  khác.

**Đọc ra một đánh đổi mà thí nghiệm chính không thấy được:** ở điều kiện có sự cố, ba proxy rơi vào ba
chế độ khác nhau — Bifrost **phục hồi** (~6 s), Portkey **thất bại nhanh** (330 ms, trả quyền quyết
định lại cho ứng dụng), còn LiteLLM **thất bại chậm** (40 s, không phục hồi) — tức tệ nhất ở cả hai
chiều. Nói cách khác: **proxy được chọn vì rẻ nhất lại là proxy xử lý sự cố kém nhất trong cấu hình đã
đánh giá.** Điều này **không** đảo kết luận (luật đã khóa, và chi phí ở điều kiện bình thường chênh
4,5–6,4×), nhưng nó biến đề nghị "giữ `fallbacks`" ở dưới từ một lời khuyên thận trọng thành một
**yêu cầu đã được kiểm chứng bằng số**.

**Phép thử cũng xác nhận lại khoảng trống logging ở mục 9 một cách độc lập:** **0/32** lượt lỗi ghi
được bất kỳ thông điệp lỗi nào. Hai lần quan sát riêng biệt cùng chỉ vào một chỗ.

#### Chạy lại sau khi bật `fallbacks` cho LiteLLM (TASK-51, 27/10) — bổ sung, không sửa số ở trên

Cùng script `fault_injection.sh`, cùng 5 item, cùng lỗi tiêm, 45 lượt, **$0,01923**. Thay đổi duy nhất
so với lần chạy 20/10 nằm ở cấu hình tích hợp chính thức của LiteLLM (`proxy-configs/litellm/config.yaml`):

- `fallbacks: conduit-pool → [claude-haiku, gemini-flash]`;
- `retry_policy`: lỗi vĩnh viễn (xác thực, yêu cầu sai) **0 lần**, lỗi tạm thời giữ **2 lần** như D7.
  Không có dòng này thì fallbacks vẫn chạy nhưng **chỉ sau ~46 s** (LiteLLM retry 401 tới hết timeout),
  quá ngân sách 45 s của backend → người dùng vẫn nhận lỗi (đo tay 27/10: 47 s → 3,1 s).

| Proxy | Phục hồi 20/10 | **Phục hồi 27/10** | Model trả lời thay | Độ trễ TB 27/10 |
|---|---|---|---|---|
| `litellm` | 0/15 (0%) | **15/15 (100%)** | `claude-haiku` ×15 | 4.398 ms |
| `bifrost` | 13/15 (87%) | 14/15 (93%) | `claude-haiku` ×14 | 9.907 ms |
| `portkey` | 0/15 (0%) | 0/15 (0%) | — | 486 ms |

- **LiteLLM chuyển từ "thất bại chậm" sang phục hồi hoàn toàn.** Đề nghị "giữ `fallbacks`" ở mục giới
  hạn giờ đã được thực hiện và kiểm chứng. Lưu ý: dự đoán P1 của D15 (đăng ký 20/10, cho cấu hình
  *không* có fallbacks) **vẫn là SAI** — lần chạy này đo một cấu hình khác, không chấm lại P1.
- **Bifrost**: lượt thất bại duy nhất lại là **đụng timeout 45 s** (`gsm8k_01` run 2, 45.015 ms) đúng như
  20/10 — cơ chế failover hoạt động, đôi khi chậm hơn ngân sách thời gian.
- **Portkey**: không đổi (cấu hình Design Y không có fallback), vẫn thất bại nhanh.
- **Khoảng trống logging đã đóng (TASK-67):** **16/16** lượt lỗi lần này có thông điệp đọc được
  (Portkey: `401 … Incorrect API key provided`; Bifrost: `timed out after 45s`), so với 0/32 trước đây.
- Ghi chú D7: `retry_policy` là **lệch khỏi D7** cho cấu hình chính thức (D7 đặt cho thí nghiệm, đã
  đóng); thí nghiệm 720 lượt không bị ảnh hưởng.

Dữ liệu thô: `experiments/results/fault-injection-20261027-224918/`.

**Giới hạn của chính phép thử này** (đăng ký trước, không phải thêm sau khi thấy số):

1. Đây là **lỗi xác thực (401)**, không phải 5xx hay mất kết nối. Một proxy có thể **cố ý** không
   failover khi gặp 401 vì retry một key sai là vô nghĩa — nên kết quả **không** suy ra được hành vi
   khi provider sập thật.
2. Phép thử đo **đúng những cấu hình đã đánh giá**, không đo **trần năng lực** của 3 proxy. Portkey
   OSS *có* hỗ trợ `strategy: fallback`; nhóm không cấu hình vì Design Y dùng `conditional` để biểu
   đạt chính sách định tuyến. LiteLLM cũng *có* `fallbacks`; nhóm **cố ý** chưa bật để không ảnh hưởng
   tính công bằng của thí nghiệm chính.
3. **5 item là cỡ rất nhỏ** — chỉ đủ phân biệt "có/không phục hồi", **không** đủ so sánh định lượng
   thời gian phục hồi.

### Đề nghị cho phần tích hợp vào Conduit

Chọn `litellm` theo đúng luật, **nhưng BẮT BUỘC cấu hình `fallbacks` cho `conduit-pool` trước khi dùng
thật.** Đây không còn là lời khuyên thận trọng mà là **yêu cầu đã kiểm chứng bằng số**: phép thử tiêm
lỗi cho thấy LiteLLM ở cấu hình hiện tại **phục hồi 0/15** khi provider chính không dùng được, và tiêu
**40 giây** mỗi lượt trước khi báo lỗi. `num_retries=2` ở mức model group **không** thay cho
`fallbacks` — retry chỉ quay lại các deployment cùng provider. Log hiện vẫn báo
`Available Model Group Fallbacks=None`; việc này trước đây **cố ý** chưa làm để không ảnh hưởng tính
công bằng của thí nghiệm, giờ thí nghiệm đã xong thì phải làm.

Thêm hai lý do nữa để không bỏ cơ chế dự phòng: (a) LiteLLM **không bao giờ tự nâng model** khi gặp
prompt khó — 240/240 lượt cùng một model, (b) cổng 80% không phân giải được.

**Sau khi bật `fallbacks`, nên chạy lại phép thử tiêm lỗi** (`experiments/scripts/fault_injection.sh`,
45 lượt, ~$0,01) để xác nhận LiteLLM đã phục hồi được — đây là phép kiểm hồi quy rẻ cho đúng khuyết
điểm vừa đo được.

Ngoài ra nên **sửa khoảng trống logging ở mục 9** trước khi dựa vào `error_rate` cho bất cứ quyết định
vận hành nào.

---

## 11. Ghi chú phương pháp: đợt mở rộng cỡ mẫu (D14)

**Phải ghi rõ để người đọc tự đánh giá:** quyết định mở rộng từ 10 lên 20 item/bộ được đưa ra **SAU
khi đã thấy kết quả 360 lượt**, vì kết quả đó cho thấy cổng 80% không phân giải được (LiteLLM 81,7%,
biên 1,7 đpt) và 2/4 biến thể leave-one-out đổi proxy được chọn.

Mở rộng sau khi đã thấy số là chỗ dễ mất khách quan nhất, nên **D14 được đăng ký vào
`docs/roadmap.md` mục 4 và commit TRƯỚC khi gọi lượt API nào** (commit `2eb45ae`), kèm 5 ràng buộc:

1. **Kết luận cuối lấy trên toàn bộ 720 lượt**, áp đúng luật 4 bước không sửa + D13, **bất kể nó nói
   gì** — kể cả nếu đổi proxy được chọn. Không công bố chọn lọc bộ số có lợi. *(Đã giữ: kết quả 720
   là kết luận chính thức ở mục 1; các mốc 360 và 540 vẫn báo cáo đầy đủ ở mục 7.1.)*
2. **Cùng quy trình lấy mẫu**: cùng seed `20261014`, cùng `seed_offset` từng bộ, chỉ đổi `k` từ 10 →
   20. Đã kiểm thực nghiệm: 10 index cũ của **cả 4 bộ** là **tập con thật** của mẫu k=20, nên 360 lượt
   đã chạy **vẫn hợp lệ** và chỉ phải chạy 40 item mới. Đây là *tăng k của cùng một phép lấy mẫu*,
   không phải lấy mẫu mới.
3. **Không gán lại ID item.** 40 item cũ giữ nguyên ID; item mới đánh `*_11..*_20`. Sinh lại thẳng với
   `N_PER_SET=20` sẽ **dịch 36/40 ID** (vd. `mmlu_01` nhảy từ `source_index` 1044 sang 917) và ghép
   360 lượt cũ với đề khác — sai âm thầm, không báo lỗi.
4. **Không tính lại ngưỡng `prompt_len` của Portkey** (giữ 211/385 khóa 14/10): ngưỡng là một phần
   **cấu hình của nhánh Portkey**, tính lại theo phân bố 80 item là đổi nhánh giữa thí nghiệm, khiến 2
   đợt **không gộp được**.
5. Mọi tham số khác giữ y nguyên: `max_tokens=1024`, `temperature=0`, `num_retries=2`, `timeout=45s`,
   0-shot, pool model, cấu hình 3 proxy.

**Đính chính một khẳng định sai khi đề xuất D14:** lúc đề xuất, lý do nêu ra là mở rộng sẽ "đủ để biết
LiteLLM thật sự trên hay dưới 80%". **Sai** — tính lại thì phân biệt được biên đó cần ~5.000 item
(mục 7.3). Mở rộng **thực sự** mang lại một thứ khác và quan trọng hơn: **xóa bỏ độ nhạy
leave-one-out** (2/4 biến thể đổi proxy → 0/4), tức làm kết luận vững trước thành phần bộ đề.

### Ai chạy phần nào

| Đợt | MMLU + GSM8K | HumanEval + IFEval |
|---|---|---|
| 360 lượt đầu (item 01–10) | Hùng | Khoa |
| 360 lượt mở rộng (item 11–20) | Hùng | **Hùng** (máy Khoa không tham gia đợt này) |

Kế hoạch ban đầu là mỗi người chạy phần mình. Ở đợt mở rộng, cả hai nửa chạy trên máy Hùng — **không
ảnh hưởng số liệu** (cùng bộ đề, cùng cấu hình, cùng script) nhưng **mất một lớp kiểm chứng độc lập**.
Bù lại bằng việc Khoa chấm lại dữ liệu trên máy mình (phép chấm đã chứng minh tái lập được — mục 7.5).

---

## 12. Tái lập kết quả

Dữ liệu thô (720 lượt, đã chấm) và bảng đã xuất đều trong repo — **không cần gọi lại API**:

```
experiments/results/run_{litellm,bifrost,portkey}_20261019T13*.json  # 180 lượt, item 01-10, HumanEval+IFEval (Khoa)
experiments/results/run_{litellm,bifrost,portkey}_20261019T16*.json  # 180 lượt, item 01-10, MMLU+GSM8K (Hùng)
experiments/results/run_{litellm,bifrost,portkey}_20261020T0*.json   # 360 lượt, item 11-20 (đợt mở rộng D14)
experiments/results/d14-full-720/merged.json                         # 720 lượt đã gộp
experiments/results/d14-full-720/tables/*.csv                        # 4 bảng CSV
experiments/results/d14-full-720/decision_rule_output.json           # kết quả áp luật
```

```bash
# chấm lại (offline, miễn phí) -> kiểm toàn vẹn -> xuất bảng -> áp luật quyết định
PYTHONIOENCODING=utf-8 python experiments/scripts/grade_results.py experiments/results/run_*_202610{19T1,20T0}*.json
PYTHONIOENCODING=utf-8 python experiments/scripts/verify_results.py experiments/results/d14-full-720/merged.json --expect 720
PYTHONIOENCODING=utf-8 python experiments/analysis/export_tables.py experiments/results/d14-full-720/merged.json -o experiments/results/d14-full-720/tables
PYTHONIOENCODING=utf-8 python experiments/analysis/decision_rule.py experiments/results/d14-full-720/merged.json
```

Tham số cố định cả 3 proxy: `max_tokens=1024` · `temperature=0` · `num_retries=2` · `timeout=45s` ·
0-shot · pool 3 model thực dùng (`gpt-4o-mini` / `claude-haiku` / `gpt-4o`; `claude-sonnet` bị loại
theo D12, `gemini-flash` không nằm trong nhánh nào) · seed lấy mẫu `20261014` · 20 item/bộ (D14).

---

## 13. Danh sách kiểm cuối phần đánh giá (22/10/2026)

Mục này để phiên làm việc sau không phải suy luận lại phần nào đã xong.

**Đã kiểm, đạt:**

| Mục | Kết quả |
|---|---|
| Luật quyết định và ngưỡng 80% khóa trước kết quả | Có từ commit `9d6dfd7` (11/09), kết quả ở `b55ed56` (20/10) |
| Bộ chấm không đổi trong lúc chấm | 0 commit chạm `graders.py` / `vendor/` từ `871e756` đến nay |
| Dữ liệu 720 lượt toàn vẹn | `verify_results.py`: sạch; 240 lượt mỗi proxy; 0 lượt chưa chấm |
| Thứ tự và proxy được chọn ổn định | Không đổi qua 360 / 540 / 720 lượt; 4/4 leave-one-out |
| Hai công cụ phân tích khớp nhau | `decision_rule.py` và `export_tables.py` cùng p95 trên cả 3 proxy |
| Test tự động của phần thí nghiệm | 68/68 pass |
| `routing_decisions` cho mọi lượt chạy trên máy Hùng (TASK-46, 27/10) | **585/585**: đối chiếu từng `message_id` trong file kết quả với DB. Nửa Hùng 19/10: 180/180. Đợt mở rộng D14: 358/360 khớp theo `message_id`; 2 lượt còn lại là 2 lượt lỗi của Bifrost (`ifeval_16`, `ifeval_17` run1) **thiếu `message_id` trong file kết quả** nhưng **có dòng trong DB** (Bifrost 07:00–08:00 UTC ngày 20/10 đủ 120 dòng). Phép thử sự cố D15: 45/45 |
| `routing_decisions` cho 180 lượt nửa Khoa (19/10, chạy trên máy Khoa; 29/10) | **180/180**: đối chiếu từng `message_id` trong 3 file `run_{litellm,bifrost,portkey}_20261019T13*.json` với DB máy Khoa; **60/60/60** theo proxy, 0 lượt thiếu `message_id`, 0 lượt lệch nhãn `proxy_name` |

**Chưa kiểm, cần làm (không chặn kết luận):**

| Mục | Vì sao còn mở | Ai |
|---|---|---|
| Đối chiếu chi phí với dashboard (TASK-68, 30/10) | **OpenAI khớp, Anthropic còn một bước.** Dashboard (cộng dồn từ đầu): OpenAI **$0,25**, Anthropic **$0,37**. Cộng mọi lượt có phí trong file kết quả (cả dry-run, phép thử sự cố, 79 lượt ngoài ý muốn): OpenAI **$0,237** (lệch 5%, khớp — phần dư là smoke test và lượt thử tay không lưu vào file), Anthropic **$0,249** = Haiku $0,207 (191 lượt) + Sonnet $0,041 (9 lượt, trước D12). **Anthropic lệch $0,12 (dashboard cao hơn 49%).** Giá Haiku 4.5 trong `model_pricing` ($1/$5 mỗi triệu token) đúng giá niêm yết. Ứng viên chính: các lượt thử **Sonnet** không lưu vào file (đo D12 ngày 16/10: Sonnet đốt hết `max_tokens` vào phần suy nghĩ, ~$0,02 mỗi lượt; smoke test Bifrost 09/10 có tầng COMPLEX trỏ Sonnet). **Bước còn lại:** lọc dashboard Anthropic theo model. Nếu dòng Haiku ≈ $0,21 thì phần lệch là Sonnet, đóng mục này. Nếu Haiku cao hơn hẳn thì chi phí ghi nhận của Bifrost/Portkey (hai proxy dùng Haiku) đang **thấp hơn thật** — kết luận chọn LiteLLM (chỉ dùng `gpt-4o-mini`) càng vững, không đảo được | Hùng |
| Bật `fallbacks` cho LiteLLM rồi chạy lại phép thử sự cố (D15, 45 lượt, ~$0,01) | **Xong 27/10 (TASK-51)**: bật `fallbacks` + `retry_policy`, chạy lại 45 lượt ($0,019, Hùng đồng ý): LiteLLM phục hồi **15/15** (trước 0/15). Xem "Chạy lại sau khi bật `fallbacks`" ở mục Phép thử tiêm lỗi | Khoa |
| Khoảng trống ghi log lỗi (mục 9): trường `error` rỗng ở 0/32 lượt lỗi | **Đã truy và sửa 27/10 (TASK-67)**: runner dừng đọc ở `event: error`, bỏ qua dòng `data:` mang thông điệp, và record không có trường `error`; backend chỉ gửi thông điệp qua SSE, không log. Không sửa số liệu cũ — 32 lượt đã chạy vẫn không có thông điệp **Còn mở (Hùng ghi 28/10):** 2 lượt lỗi của đợt mở rộng D14 **thiếu cả `message_id`** trong file kết quả — bản sửa TASK-67 chưa xử lý trường hợp lỗi xảy ra ở phía runner trước khi có tin nhắn | Khoa |

Nếu đối chiếu chi phí với dashboard cho thấy chênh lệch, cách xử lý là **tính lại chi phí offline từ
`model_pricing`**, không chạy lại thí nghiệm. Kết luận chỉ đổi nếu giá sai lệch hơn khoảng 4,5 lần
(tỷ lệ giữa chi phí của LiteLLM và Bifrost), điều khó xảy ra với bảng giá lấy từ trang giá chính thức.

**Dữ liệu và công cụ của phần đánh giá được coi là đóng.** Thay đổi sau thời điểm này chỉ nên là
bổ sung (ví dụ kết quả phép thử hồi quy D15), không sửa số liệu hay luật đã áp.

---

## 14. BỔ SUNG (10/11/2026): baseline "một model cố định" (D18, TASK-72)

> **Mục bổ sung, không sửa số liệu nào ở các mục 1–13 và không chọn lại proxy.** Thiết kế đăng ký
> trước ở `docs/roadmap.md` D18 (09/11), chạy đúng như đã ghi. Kết luận `litellm` giữ nguyên: luật 4
> bước đã áp trên 720 lượt. Mục này chỉ trả lời câu hỏi thảo luận "định tuyến có đáng tiền hơn chọn
> cứng một model không".

**Cách chạy.** Qua app như D3, proxy `litellm`, `CHAT_DEFAULT_MODEL` lần lượt `gpt-4o-mini` →
`claude-haiku` → `gpt-4o` (alias riêng lẻ, không qua `conduit-pool` nên không có `fallbacks`), 80 item
của D14 × **1 lần**, `max_tokens=1024`, `temperature=0`, 0-shot. Mỗi nhánh chạy 1 lượt `mmlu_01` để
kiểm `model_selected` rồi chạy tiếp bằng `--resume`. Cả 240 lượt đều do đúng model của nhánh trả lời
(`baseline_report.py` từ chối phân tích nếu có lượt do model khác trả lời). Dữ liệu thô:
`experiments/results/d18-baseline-20261110/<model>/`, bảng và biểu đồ ở `.../tables/`.

**Chi phí thực: $0,2553 cho 241 lượt tính phí** (`gpt-4o-mini` $0,0098 · `claude-haiku` $0,0938 ·
`gpt-4o` $0,1517), khớp `usage_logs`. Ước tính trước khi chạy $0,26, trần đã xác nhận $0,40.
Lượt thứ 241 là `humaneval_12` của nhánh `claude-haiku`: model **đã trả lời và đã tính phí**
($0,000669), nhưng runner lỗi ngay sau đó vì máy chạy hết bộ nhớ ảo (`WinError 1455`). Đây là lỗi phía
máy chạy, không phải lỗi provider hay proxy. Lượt này đã được chạy lại (đạt). File thô giữ cả hai bản
ghi; `baseline_report.py` giữ lượt thành công và báo số lượt bị thay (1). Nếu tính lượt lỗi đó là sai
thì `claude-haiku` còn 72/80 = 90,0%; đường biên và cận trên bên dưới không đổi.

### 14.1. Sáu điểm (D18 mục 6)

| Điểm | Lượt | Đạt | Độ chính xác | Chi phí TB/lượt | Chi phí/câu đạt | Trên đường biên Pareto |
|---|---|---|---|---|---|---|
| `litellm` (720 lượt) | 240 | 201 | 83,8% | $0,0001233 | $0,000147 | **Không**¹ |
| `bifrost` (720 lượt) | 240 | 210 | 87,5% | $0,0005616 | $0,000636 | Có |
| `portkey` (720 lượt) | 240 | 221 | 92,1% | $0,0007929 | $0,000861 | Có |
| Chỉ `gpt-4o-mini` | 80 | 68 | 85,0% | $0,0001221 | $0,000144 | Có |
| Chỉ `claude-haiku` | 80 | 73 | 91,3% | $0,0011644 | $0,001276 | Không (bị `portkey` trội) |
| Chỉ `gpt-4o` | 80 | 73 | 91,3% | $0,0018965 | $0,002078 | Không (bị `portkey` trội) |
| *Cận trên lý thuyết (mục 14.2)* | *80 item* | *78* | *97,5%* | *$0,0003259/item* | *$0,000334* | *không xét* |

Đường biên Pareto theo đúng định nghĩa D18: điểm không bị điểm nào khác **vừa** rẻ hơn **vừa** chính
xác hơn. Biểu đồ: `experiments/results/d18-baseline-20261110/tables/cost_accuracy.png`.

¹ **LiteLLM bị loại khỏi đường biên bởi chính model nó dùng.** Nhánh "chỉ `gpt-4o-mini`" rẻ hơn
$0,0000012/lượt (1%) và đúng hơn 1,25 đpt. Cả hai khoảng chênh đều nằm trong sàn nhiễu (mục 7.4: 2,9
đpt) và lệch từng item chỉ 3/80 (mục 14.3). Hai điểm này thực chất là **một điểm**: LiteLLM gửi 240/240
lượt sang `gpt-4o-mini` (mục 3). Theo D18 mục 8 vẫn ghi đúng như luật đường biên cho ra, không làm tròn
cho đẹp.

Độ chính xác theo từng bộ (`tables/by_category.csv`):

| Điểm | MMLU | GSM8K | HumanEval | IFEval |
|---|---|---|---|---|
| Chỉ `gpt-4o-mini` | 16/20 | 16/20 | 19/20 | 17/20 |
| Chỉ `claude-haiku` | 18/20 | **19/20** | **20/20** | 16/20 |
| Chỉ `gpt-4o` | 18/20 | 18/20 | 18/20 | **19/20** |

### 14.2. Cận trên lý thuyết (D18 mục 7)

Với mỗi item, lấy model **rẻ nhất trả lời đúng** trong 3 baseline (theo chi phí thực trên chính item
đó); item không model nào đúng thì tính chi phí của `gpt-4o-mini`.

- **78/80 = 97,5%**, chi phí **$0,0003259/item**, $0,000334/câu đạt.
- Model được chọn: `gpt-4o-mini` 68 item, `claude-haiku` 9, `gpt-4o` 1 (`ifeval_19`, $0,0081, chiếm
  31% tổng chi phí cận trên). Không model nào đúng: `ifeval_03`, `mmlu_01`.
- Đây là bộ định tuyến "biết trước đáp án" (oracle), **không đạt được trong thực tế**. Nó chỉ đo khoảng
  trống còn lại cho định tuyến trên đúng 3 model này.

### 14.3. Kiểm đo đúng (D18 mục 5)

Nhánh "chỉ `gpt-4o-mini`" so từng item với kết quả đa số 3 lần (đạt ≥ 2/3) của LiteLLM trong 720 lượt:
**lệch 3/80 item, trong ngưỡng 4/80** đã đăng ký.

| Item | LiteLLM (720 lượt) | Chỉ `gpt-4o-mini` (10/11) |
|---|---|---|
| `gsm8k_17` | 0/3 đạt | đạt |
| `ifeval_12` | 1/3 đạt | đạt |
| `ifeval_19` | 3/3 đạt | trượt |

Hai trong ba ca là IFEval, khớp quan sát ở mục 7.4 (IFEval nhạy nhất với dao động nhỏ). Ca `gsm8k_17`
là ca GSM8K đầu tiên đổi kết quả. Trong 720 lượt, GSM8K không có ca nào, nhưng lần này cách 3 tuần
chứ không phải 3 lượt liên tiếp.

### 14.4. Đọc kết quả

1. **Ở mức chính xác cao, định tuyến có đáng tiền.** Portkey đạt 92,1%, ngang "chỉ `gpt-4o`" và "chỉ
   `claude-haiku`" (91,3%; chênh 0,8 đpt, dưới sàn nhiễu) với chi phí bằng **42%** và **68%** hai baseline
   đó. Portkey trội chặt cả hai baseline đắt.
2. **Ở đầu rẻ, chọn cứng `gpt-4o-mini` là đủ.** LiteLLM và "chỉ `gpt-4o-mini`" là cùng một điểm.
   Bifrost hơn "chỉ `gpt-4o-mini`" 2,5 đpt (**dưới** sàn nhiễu 2,9 đpt) với chi phí gấp **4,6 lần**.
   Trên bộ đề này, chưa đo được Bifrost có lợi về độ chính xác so với chọn cứng model rẻ.
3. **Khoảng trống đến cận trên lớn, và không proxy nào tiến gần.** Cận trên 97,5% với chi phí bằng 41%
   của Portkey: chỉ cần chuyển đúng 10/80 item lên model đắt hơn. Portkey gửi 165/240 lượt (69%) sang
   `claude-haiku`/`gpt-4o` mà chỉ đạt 92,1%. Các luật định tuyến tĩnh (theo độ dài câu hỏi, độ khó ước
   lượng) chưa nhắm trúng các item mà model rẻ làm sai.
4. **Không đổi kết luận đã khóa.** Luật 4 bước không có bước "nằm trên đường biên". LiteLLM vẫn qua cổng
   80% và rẻ nhất ở bước 2 (mục 1). Mục này dùng cho phần thảo luận và mục 5.2.6 của báo cáo.

### 14.5. Giới hạn (ghi từ trước khi chạy, D18 mục 9)

- 1 lần/item nên **không đo được độ nhất quán** của baseline. Độ chính xác của baseline có nhiễu cỡ sàn
  ở mục 7.4 (khoảng ±2,9 đpt), lớn hơn độ chính xác trung bình 3 lần của các proxy.
- Cận trên chỉ tính trên 3 model, không phải mọi model có thể có. Nó dùng chi phí thực của một lượt nên
  nhạy với item đắt bất thường (`ifeval_19`).
- Baseline chạy ngày 10/11, sau 720 lượt khoảng 3 tuần. Provider có thể đã đổi model phía sau alias.
  Mức lệch 3/80 ở mục 14.3 cho thấy độ trôi đó nhỏ, nhưng không loại trừ được.

**Tái lập (offline, miễn phí):**

```bash
PYTHONIOENCODING=utf-8 python experiments/scripts/grade_results.py experiments/results/d18-baseline-20261110/*/run_*.json
PYTHONIOENCODING=utf-8 python experiments/analysis/baseline_report.py --baseline-dir experiments/results/d18-baseline-20261110
python -m unittest discover -s experiments/tests   # 83/83, gồm 11 test của baseline_report.py
```

---

## 15. BỔ SUNG (12/11/2026): LiteLLM có thực sự định tuyến không, và vì sao không tự viết

> **Mục thảo luận, không sửa số liệu và không chọn lại proxy.** Ghi lại câu hỏi phát sinh sau D18 (mục 14)
> để làm nguồn cho mục 5.5 (Thảo luận) và phần giới hạn của báo cáo. **Chưa chốt cách trình bày**: nhóm sẽ
> bàn lại, có thể hỏi GVHD (xem 15.5).

### 15.1. LiteLLM chỉ đổi model khi nhà cung cấp lỗi

Đếm `model_selected` của LiteLLM trong dữ liệu đã có (không gọi thêm API):

| Tình huống | Dữ liệu | LiteLLM chọn |
|---|---|---|
| Chạy bình thường | `d14-full-720/merged.json` | `gpt-4o-mini` **240/240** |
| Khóa OpenAI hỏng, **chưa** bật `fallbacks` (20/10) | `fault-injection-20261020-150950/` | **lỗi 15/15**, không sang model nào |
| Khóa OpenAI hỏng, **đã** bật `fallbacks` + `retry_policy` (27/10) | `fault-injection-20261027-224918/` | `claude-haiku` **15/15**, thành công |

- `cost-based-routing` luôn chọn bản triển khai rẻ nhất trong `conduit-pool`. `gpt-4o-mini` luôn rẻ nhất,
  nên lúc bình thường LiteLLM **không định tuyến**: nó tương đương gọi thẳng `gpt-4o-mini`. Đây là đúng thiết
  kế của chiến lược, không phải lỗi cấu hình.
- Chênh lệch giữa LiteLLM (83,8%; $0,0001233) và "chỉ `gpt-4o-mini`" (85,0%; $0,0001221) ở mục 14 là nhiễu
  đo: cùng model, hai thời điểm, lệch 3/80 item.
- LiteLLM chỉ chuyển model khi nhà cung cấp lỗi, và chỉ nhờ `fallbacks` (danh sách tĩnh), không phải nhờ
  chọn theo nội dung câu hỏi. Không có `fallbacks`, retry trong nhóm vẫn quay lại deployment OpenAI đang hỏng.

### 15.2. Vì sao LiteLLM vẫn thắng: hệ quả của luật quyết định

Luật đã khóa: qua cổng 80% thì chọn proxy **rẻ nhất**. Với luật này, một proxy luôn chọn model rẻ nhất sẽ
thắng mỗi khi model rẻ nhất **tự** qua cổng; `gpt-4o-mini` đạt khoảng 84–85% nên qua. Kết luận "chọn
LiteLLM" vì vậy phản ánh việc **ưu tiên chi phí**, không phải bằng chứng LiteLLM định tuyến tốt hơn hai
proxy kia. Mục 7.6 đã ghi kết luận đổi theo ngưỡng (cổng 85% thì ra Bifrost). Luật không sửa (khóa từ commit
`9d6dfd7`), chỉ cần nói rõ hệ quả này trong báo cáo.

### 15.3. Giá trị thật của LiteLLM với Conduit

So với gọi thẳng `gpt-4o-mini`, LiteLLM không thêm chất lượng và không giảm chi phí. Nó thêm hai thứ, cả
hai đều có bằng chứng:

1. **Chịu được sự cố nhà cung cấp**: 15/15 lượt phục hồi qua `claude-haiku` khi OpenAI hỏng. Gọi thẳng một
   nhà cung cấp thì trường hợp này là lỗi 100% (tương đương phép thử 20/10: 0/15).
2. **Một lớp chuẩn hóa nhiều nhà cung cấp**: backend chỉ dùng định dạng OpenAI; đổi model, thêm nhà cung
   cấp hay đổi chiến lược là sửa cấu hình, không sửa code.

### 15.4. Phương án thứ tư chưa được so: tự viết adapter + fallback

Backend đã tách sẵn qua giao diện `ProxyChatClient`. Một bản tự viết sẽ thay `HttpProxyChatClient` bằng ba
adapter (OpenAI, Anthropic, Gemini) và một vòng lặp fallback. Phải tự làm những việc dự án hiện đang dựa
vào LiteLLM: dịch request (vị trí system prompt, `max_tokens` bắt buộc ở Anthropic, `contents/parts` ở
Gemini), chuẩn hóa usage và mã lỗi, retry theo loại lỗi (D16), fallback chéo nhà cung cấp, báo model đã trả
lời để tính tiền. Với chế độ không streaming hiện tại, ước lượng vài trăm dòng Java (**chưa viết thử**);
streaming làm khối lượng tăng đáng kể.

| | Tự viết | LiteLLM |
|---|---|---|
| Chất lượng, chi phí lúc bình thường | như nhau | như nhau |
| Khi API nhà cung cấp đổi | tự sửa | đổi tên model trong config (đã gặp: `claude-3-5-haiku` bị gỡ 23/09; Sonnet 5 từ chối `temperature`, D12) |
| Thêm nhà cung cấp, chiến lược, cân bằng tải nhiều khóa | viết thêm code | sửa config |
| Độ minh bạch | hiểu rõ toàn bộ | có hành vi mờ đã gặp: header trả hash làm cost = 0 không báo lỗi (TASK-51); retry chạy trước fallback, mất ~46 s (D16) |
| Rủi ro phụ thuộc | không | có thật: v1.82.7/v1.82.8 bị tấn công chuỗi cung ứng; phải ghim bản nên không dùng được Auto Router (cần ≥ v1.94) |
| Hạ tầng | không thêm | thêm 1 container |

Ở quy mô hiện tại (3 nhà cung cấp, không streaming, 1 danh sách fallback), tự viết là phương án khả thi.
Lợi thế của proxy rõ hơn khi hệ thống lớn lên (nhiều nhà cung cấp, nhiều khóa, streaming, theo dõi chi phí
tập trung). Đề tài vẫn dùng proxy vì đóng góp của khóa luận là **đánh giá proxy mã nguồn mở để tích hợp**
(CLAUDE.md mục 1, hướng GVHD đã chốt); tự viết router là hướng khác, gần hướng V2 đã bị bác. Các phát hiện
vận hành (D20 phần 3) vẫn đúng nếu sau này đổi sang bản tự viết.

### 15.5. Câu hỏi còn mở (bàn sau)

1. Báo cáo đóng khung kết luận thế nào: "chọn LiteLLM" như kết quả của luật ưu tiên chi phí, kèm giá trị
   thật ở 15.3, thay vì "LiteLLM định tuyến tốt nhất"?
2. Có đưa phương án "tự viết adapter + fallback" (15.4) vào phần thảo luận như phương án thứ tư chưa đo
   không, và có cần hỏi GVHD trước vì nó chạm vào cách đóng khung đóng góp chính?
3. Phần hướng phát triển: định tuyến theo nội dung (khoảng cách tới cận trên 97,5%, mục 14.2) đặt ở mức
   nào để không quay về hướng V2?

**Không đề xuất chạy thêm thí nghiệm nào** cho các câu hỏi trên: đây là phần diễn giải.

---

## 16. BỔ SUNG (20/11/2026): Bảng chỉ số chuẩn cho 3 proxy (theo yêu cầu GVHD)

> **Cách trình bày lại số liệu 720 lượt, không có số mới, không chọn lại proxy.** Lý do: GVHD góp ý
> con số "accuracy > 80%" khó hiểu, vì nó gộp 4 bộ đề chấm theo 4 kiểu khác nhau. Thầy yêu cầu lập
> bảng 3 proxy × các chỉ số có **tên chuẩn** trong đánh giá LLM, và **làm rõ từng chỉ số**. Thầy gửi
> kèm một đoạn chat phân loại các nhóm metric đánh giá LLM thường dùng; đối chiếu ở 16.3.
> **Từ nay báo cáo và slide dùng bảng 16.1 làm bảng kết quả chính**; con số gộp chỉ dùng khi nói về
> bước 1 của luật quyết định, và luôn đặt cạnh bảng này.

### 16.1. Bảng chính

Mỗi ô chất lượng tính trên 60 lượt (20 item × 3 lần) của đúng bộ đề đó; lượt lỗi tính là sai (D7).

| Nhóm | Chỉ số (tên chuẩn) | Bộ đề | LiteLLM | Bifrost | Portkey | Tốt khi |
|---|---|---|---|---|---|---|
| Chất lượng | **Accuracy** | MMLU (kiến thức) | 80,0% | 90,0% | **95,0%** | cao |
| | **Exact Match** | GSM8K (toán đố) | 75,0% | 85,0% | **90,0%** | cao |
| | **Pass@1** | HumanEval (code) | **95,0%** | **95,0%** | 93,3% | cao |
| | **Instruction-following accuracy, prompt-level strict** | IFEval | 85,0% | 80,0% | **90,0%** | cao |
| | **Instruction-following accuracy, instruction-level strict** | IFEval | **90,6%** (87/96) | 87,5% (84/96) | **90,6%** (87/96) | cao |
| Vận hành | **Latency trung bình** | cả 80 item | 2.469 ms | 2.941 ms | **2.278 ms** | thấp |
| | **Latency p95** | cả 80 item | **6.348 ms** | 7.166 ms | 6.887 ms | thấp |
| | **Cost per query** | cả 80 item | **$0,000123** | $0,000562 | $0,000793 | thấp |
| | **Error rate** | cả 80 item | **0%** | 0,8% (2/240) | **0%** | thấp |
| | **Routing consistency** (nhóm tự định nghĩa) | cả 80 item | **1,00** | 0,975 | **1,00** | cao |
| | TTFT, Throughput | — | chưa đo | chưa đo | chưa đo | |

Ghi chú tính toán:
- Latency trung bình và p95 tính trên **mọi** lượt có số đo, kể cả 2 lượt lỗi của Bifrost, để khớp mục 2.
  Chỉ tính lượt thành công thì Bifrost là 2.905 ms và 7.042 ms; thứ tự giữa 3 proxy không đổi.
- Instruction-level: 2 lượt lỗi của Bifrost tính mọi ràng buộc của item đó là không đạt (84/96).
- Nguồn: `d14-full-720/merged.json`; theo bộ đề cũng có ở `d18-baseline-20261110/tables/by_category.csv`.

### 16.2. Làm rõ từng chỉ số

| Chỉ số | Đo cái gì | Tính thế nào | Nguồn định nghĩa |
|---|---|---|---|
| Accuracy (MMLU) | Trả lời đúng câu trắc nghiệm kiến thức | Lấy chữ cái A–D model chốt, so với đáp án; không có đáp án rõ thì tính sai. Tỷ lệ = khớp / 60 | Hendrycks và cộng sự, 2021 |
| Exact Match (GSM8K) | Giải toán đố nhiều bước ra đúng số | Lấy số cuối trong câu trả lời, so với đáp án. Tỷ lệ = khớp / 60 | Cobbe và cộng sự, 2021 (trích số cuối là quy ước 0-shot của nhóm) |
| Pass@1 (HumanEval) | Code viết ra chạy đúng | Ghép code với bộ test gốc, chạy thật; test qua là đạt. 1 mẫu/lượt, temperature 0 | Chen và cộng sự, 2021 |
| Instruction-following, prompt-level strict | Làm đúng **mọi** yêu cầu định dạng của câu hỏi | Verifier chính thức của Google; đạt chỉ khi mọi ràng buộc đều đúng | Zhou và cộng sự, 2023 |
| Instruction-following, instruction-level strict | Tỷ lệ yêu cầu làm đúng | Số ràng buộc đúng / tổng số ràng buộc | Zhou và cộng sự, 2023 |
| Latency trung bình, p95 | Người dùng chờ bao lâu; p95 là mức chờ của 5% lượt chậm nhất | Backend đo từ lúc gửi tới proxy đến lúc nhận đủ câu trả lời (`messages.latency_ms`) | Thực hành vận hành (độ trễ đuôi) |
| Cost per query | Tiền thượng nguồn mỗi câu hỏi | Token vào × đơn giá vào + token ra × đơn giá ra (`model_pricing`), trung bình trên lượt thành công | Nhóm tính theo usage nhà cung cấp |
| Error rate | Tỷ lệ người dùng nhận lỗi thay vì câu trả lời | Lượt lỗi / 240 | Thực hành vận hành |
| Routing consistency | Cùng câu hỏi, proxy có chọn cùng model qua 3 lần không | Số item chọn cùng model cả 3 lần / 80 | **Nhóm tự định nghĩa** |

### 16.3. Đối chiếu với các nhóm metric đánh giá LLM thường dùng

| Nhóm metric | Đề tài | Lý do |
|---|---|---|
| Truyền thống có đáp án chuẩn (Accuracy, EM, F1, Pass@k) | **Dùng**: Accuracy, Exact Match, Pass@1 | Các bộ đề có đáp án hoặc test chuẩn |
| BLEU, ROUGE, METEOR, BERTScore | Không dùng | Không có bài nào cần so độ giống chữ với câu tham chiếu |
| RAG (Context Precision/Recall, Faithfulness, Answer Relevance) | Không dùng cho phần proxy | Thí nghiệm proxy không có bước truy xuất; nhóm này dành cho phần RAG (mục 5.4.2 báo cáo) nếu có |
| LLM-as-a-Judge, đánh giá bởi con người, Elo | Không dùng, **có chủ đích** | Tránh thiên vị của giám khảo, giữ chấm 100% tự động và tái lập được (D10, đã loại MT-Bench) |
| Tuân thủ chỉ dẫn | **Dùng**: IFEval, chấm bằng code thay cho giám khảo | |
| An toàn (toxicity, jailbreak, hallucination) | Không dùng | Không phải trục đánh giá proxy |
| Hiệu năng hệ thống (TTFT, latency, throughput, cost) | **Dùng một phần**: latency, cost, error rate | TTFT chưa đo được vì backend chưa truyền token theo luồng; throughput chưa đo (ứng viên mở rộng đo hiệu năng proxy) |

### 16.4. Điểm phải nói thẳng khi đưa bảng này

**Nếu áp ngưỡng 80% cho từng chỉ số chất lượng thay vì cho con số gộp, LiteLLM trượt Exact Match của
GSM8K (75%), Bifrost vừa chạm ngưỡng ở IFEval prompt-level (80%).** Luật đã khóa áp 80% cho tỷ lệ đạt
gộp của 240 lượt (bước 1), nên kết luận chọn LiteLLM **không đổi**. Nhưng bảng tách theo chỉ số làm lộ
điểm này, nên phải nêu chủ động khi trình bày, cùng với mục 7.6 (kết luận đổi theo ngưỡng) và 15.2
(LiteLLM thắng nhờ ưu tiên chi phí). Diễn đạt lại bước 1 cho người đọc: *proxy phải đạt ít nhất 80% số
bài kiểm tra chuẩn, gộp 4 loại năng lực, mỗi loại 60 lượt*.

## 17. Phân tích bổ sung sau phản biện 24/11 (30/11/2026)

Không dùng để chọn lại proxy. Dữ liệu và script: `experiments/analysis/cluster_bootstrap.py`,
`rq3_paired.py`, `experiments/scripts/fault_matrix.py`.

- **Bootstrap theo cụm câu** (80 câu, 10.000 lần): CI 95% tỷ lệ đạt gộp LiteLLM [75,8; 91,3],
  Bifrost [80,4; 94,2], Portkey [85,8; 97,5]. Hiệu số ghép cặp LiteLLM − Portkey −8,3 điểm
  [−15,8; −1,3] (khác 0); LiteLLM − Bifrost −3,8 [−10,4; 2,1]; Bifrost − Portkey −4,6 [−10,8; 1,3].
- **Ngưỡng:** 80% theo từng bộ đề chỉ Bifrost và Portkey đạt cả bốn; 85% gộp: Bifrost, Portkey; 90%: Portkey.
- **Embedding của Bifrost:** khoảng 0,0000017 USD/lượt (cận trên, 85 token), +0,3% chi phí.
- **RQ3 ghép cặp** (30/11, 100 lượt/đường, 400 lượt có phí, 0 lỗi): proxy OpenAI −23,6 ms [−72,6; 14,0],
  Anthropic −3,2 ms [−16,5; 8,1] (không khác 0); tầng ứng dụng +26,3 ms [23,4; 29,4]. Lần 20 lượt (23/11)
  chủ yếu là nhiễu mạng.
- **Ma trận lỗi** (LiteLLM, nhà cung cấp OpenAI giả, 5 câu × 4 loại, claude-haiku thật ≈ 0,013 USD):
  phục hồi 20/20; thời gian trung vị 500: 1,7 s; 503: 1,7 s (1 lượt 46,8 s); 429: 45,8 s; treo: 136,9 s (> 45 s
  của backend).

---

## 18. Chọn kho vector hay graph theo loại câu hỏi (TASK-82, 05/12/2026)

Bản đăng ký trước và sai lệch khi chạy: `docs/tasks/2026-11-16/log-hung.md` (mục "bản đăng ký trước TASK-82" và "sai lệch").

### Kết quả (chạy thật, 200 câu HotpotQA, 859 đoạn trong một agent)

Nguồn số liệu thô: `experiments/rag/results/hotpot-vg-real-20261205-130515/` (`summary.csv`, `per_question.csv`, `paired.json`, `run_info.json`). Khoảng tin cậy 95% = bootstrap ghép cặp theo câu hỏi, 10.000 lần, seed 42.

**Recall-all@5 (cả 2 đoạn vàng nằm trong 5 đoạn đầu), chỉ số chính**

| Phương án | Tổng (200) | `bridge` (100) | `comparison` (100) |
|---|---|---|---|
| vector | **0,910** | **0,820** | **1,000** |
| graph bản 1 | 0,040 | 0,010 | 0,070 |
| graph bản 2 | 0,290 | 0,230 | 0,350 |
| lai (RRF) | 0,840 | 0,780 | 0,900 |

Chỉ số phụ (tổng): Recall-all@10 vector 0,965, graph v1 0,120, graph v2 0,535, lai 0,945; Recall-any@5 vector 1,000, graph v1 0,250, graph v2 0,750, lai 0,985; MRR@10 vector 0,978, graph v1 0,140, graph v2 0,481, lai 0,843. Không có câu nào graph trả rỗng.

**Chênh lệch Recall-all@5 so với vector (KTC 95%)**
- graph v1 trừ vector: -0,87 [-0,915; -0,82]; graph v2 trừ vector: **-0,62 [-0,69; -0,55]** (`bridge` -0,59 [-0,69; -0,48]; `comparison` -0,65 [-0,74; -0,55]). Vector đúng mà graph v2 sai: 127 câu; chiều ngược lại: 3 câu.
- lai trừ vector: **-0,07 [-0,12; -0,02]** (`bridge` -0,04 [-0,12; +0,04]; `comparison` -0,10 [-0,16; -0,05]). Lai tốt hơn vector 6 câu, kém hơn 20 câu.
- graph v2 trừ graph v1: **+0,25 [+0,185; +0,315]** (`bridge` +0,22 [+0,14; +0,30]; `comparison` +0,28 [+0,18; +0,38]).

**Áp luật hướng dẫn creator (đã đăng ký):** ở cả hai loại câu hỏi, cận trên của (graph v2 trừ vector) < 0 nên ghi "**vector tốt hơn rõ ràng**"; graph v1 tương tự. Lai: cận trên < 0 ở tổng thể và ở `comparison`, chứa 0 ở `bridge` ("chưa phân biệt được"); không có loại nào lai được khuyến nghị. **Hướng dẫn: mặc định vector; graph chỉ nên chọn khi cần xem quan hệ giữa các thực thể, chấp nhận chi phí nạp gấp khoảng 126 lần.**

**Giả thuyết:** H1 đúng (graph v2 hơn v1, KTC chặt trên 0). H2 **sai** (ở `bridge` graph v2 kém vector 0,59). H3 **sai** (lai kém vector, không hơn). H4 đúng (graph 0,252 USD so với vector khoảng 0,002 USD cho 859 đoạn, gấp khoảng 126 lần).

**Chi phí:** nạp graph 0,252 USD (208.248 token vào, 367.860 token ra, 7.484 thực thể, 6.199 quan hệ), vector khoảng 0,002 USD (101.313 token embedding, tính ở lần chạy đầu, lần này lấy từ cache). Tổng 0,254 USD, dưới trần 0,40 USD. Chưa tính token của các lượt trích bị lỗi JSON (nhỏ). Độ trễ truy hồi graph: v1 trung bình 55 ms (p95 71 ms), v2 36 ms (p95 55 ms), không gọi LLM.

**Sai lệch khi chạy (đã ghi trước khi truy hồi, xem mục trên):** 26/798 bài (3,3%) không trích được thực thể (gpt-4o-mini trả JSON không hợp lệ ở bài một đoạn) nên không có trong đồ thị; chấp nhận, cờ `--accept-failed`. **Độ nhạy (phân tích phụ, không dùng áp luật):** bỏ 8 câu có bài vàng không vào đồ thị, còn 192 câu: vector 0,906; graph v1 0,042; graph v2 0,302; lai 0,854. Kết luận không đổi.

**Hạn chế phải ghi vào báo cáo:** HotpotQA tiếng Anh, văn bản Wikipedia ngắn (mỗi bài thường một đoạn); một mô hình trích (`gpt-4o-mini`), một lần chạy; xếp hạng graph chỉ so khớp từ khóa, chưa chuẩn hóa tên thực thể, chưa bỏ dấu; recall đo "tìm được đoạn vàng", chưa đo chất lượng câu trả lời; vector ở đây quét chính xác trong script (không qua index HNSW). Graph v2 là thiết kế đăng ký trước, không tinh chỉnh sau khi xem số; **chưa chứng minh graph không thể tốt hơn** với cách xếp hạng khác, chỉ cho biết với cách xếp hạng hiện có trong sản phẩm thì vector vượt rõ.

### Cập nhật sau khi sửa lỗi trích thực thể (05/12/2026, tối)

Nguyên nhân 26/798 bài không vào được đồ thị đã tìm ra: **23/26 bị cắt cụt ở `max_tokens=700`** (`finish_reason=length`), 3/26 tự qua khi gọi lại. Sau khi sửa (`max_tokens` 1.500, thử lại một lần khi bị cắt), nạp lại đúng 26 bài: **26/26 thành công, 0 đoạn lỗi** (8.021 token vào, 20.451 token ra, 0,0135 USD). **Các số ở bảng trên giữ nguyên** vì đo bằng bản cũ; phân tích độ nhạy (bỏ 8 câu bị ảnh hưởng) cho thấy chênh lệch nhỏ (graph bản 2 0,29 -> 0,30), kết luận không đổi. Chưa nạp lại cả 798 bài để đo lại với bản đã sửa.

## 19. Chọn cỡ đoạn và cách cắt dưới cùng ngân sách ngữ cảnh (TASK-76b, 06/12/2026)

**Câu hỏi:** cách cắt (fixed, recursive, structure) và cỡ đoạn (300, 500, 1000 ký tự) có làm truy hồi tốt hơn khi lượng ngữ cảnh đưa cho model là như nhau không? TASK-76 (so bốn cách cắt ở top_k cố định) không phân biệt được, vì đoạn ngắn thì top_k=5 lấy ít chữ hơn; 76b sửa chỗ đó.

**Thiết kế (đăng ký trước, `docs/tasks/2026-11-16/log-khoa.md`):**
- 3 bộ: Qasper (400 câu, tiếng Anh), ConditionalQA (271 câu, tiếng Anh), MLQA tiếng Việt (400 câu). 9 cấu hình mỗi bộ. Embedding `text-embedding-3-small`, chạy thật.
- Luật lấy đoạn: luôn lấy đoạn đầu, dừng khi đoạn kế vượt ngân sách, tối đa 20 đoạn.
- **Chỉ số chính: Recall@2000c** = tỉ lệ câu hỏi mà đoạn bằng chứng nằm trong phần ngữ cảnh khoảng 2.000 ký tự (đơn vị: tỉ lệ 0-1, càng cao càng tốt; nhóm tự định nghĩa theo cách đo Recall@k của BEIR nhưng cắt theo ký tự thay vì theo số đoạn). Phụ: Recall@1000c, Recall@5000c, Recall@5, MRR@10.
- Luật quyết định khóa trước: một cấu hình qualified khi Recall@2000c **hơn fixed-1000** với khoảng tin cậy 95% (paired bootstrap, 10.000 lần, seed 42) không chứa 0 ở ít nhất 2/3 bộ và không kém có ý nghĩa ở bộ còn lại. Nhiều cấu hình qualified thì chọn chi phí embedding thấp nhất.
- Chi phí chạy thật: 9,6M token embedding, 0,192 USD.

**Kết quả: chênh lệch Recall@2000c so với fixed-1000** (in đậm = khoảng tin cậy không chứa 0)

| Bộ | recursive-1000 | structure-1000 | structure-500 | structure-300 | fixed-500 | fixed-300 |
|---|---|---|---|---|---|---|
| Qasper (fixed-1000 = 0,211) | +0,020 | **+0,049** | +0,039 | -0,018 | -0,001 | **-0,048** (kém) |
| ConditionalQA (0,613) | +0,004 | **+0,085** | **+0,097** | **+0,097** | **+0,065** | +0,028 |
| MLQA (0,555) | **+0,110** | **+0,110** | **+0,203** | **+0,255** | **+0,125** | **+0,170** |

Recursive-500 và recursive-300 chỉ hơn ở MLQA (+0,203 và +0,255). Số đầy đủ: `experiments/rag/results/chunking-size-real-20261206-142239/{summary.csv,decision.json}`.

**Quyết định theo luật:** qualified gồm `structure-1000`, `structure-500`, `structure-300`, `fixed-500`. Tie-break chi phí chọn `structure-300`, nhưng khác biệt chi phí chỉ 0,28% (2.186.258 so với 2.192.134 token) nên **chưa đổi mặc định sản phẩm**; mặc định do đánh giá đầu-cuối (TASK-83, mục 21 khi có kết quả) quyết.

**Đọc kết quả (điều được và không được kết luận):**
- Dưới cùng ngân sách ngữ cảnh, `structure` hơn `fixed` ở hầu hết cặp (bộ, cỡ). Trừ ngoại lệ Qasper ở cỡ 300, nơi không hơn.
- Cỡ đoạn nhỏ có lợi ở tài liệu ngắn (MLQA: 300 hơn 1000 tới +0,255) và trung tính hoặc có hại ở bài báo dài (Qasper: fixed-300 kém hơn fixed-1000 có ý nghĩa). **Không có cấu hình nào thắng ở mọi bộ.**
- Ba cỡ của `structure` gần như ngang nhau ở Qasper và ConditionalQA; chỉ MLQA phân biệt được.
- **Không được viết "cách cắt X là tốt nhất".** Chỉ được viết: nhóm structure-1000/500/300 và fixed-500 vượt fixed-1000 theo luật khóa trước, và chênh lệch giữa chúng không đủ để chọn trên recall.
- structure-500 là lựa chọn an toàn nếu TASK-83 cũng ngang nhau: hơn có ý nghĩa ở ConditionalQA và MLQA, không kém ở Qasper (+0,039, khoảng tin cậy chứa 0).

**Hạn chế phải ghi vào báo cáo:**
- **Ở MLQA, `structure` và `recursive` cho đoạn y hệt** (cùng số đoạn, cùng độ dài): văn bản MLQA không có tiêu đề nên `structure` rơi về cắt đệ quy. Hai cột này ở MLQA không phải hai quan sát độc lập.
- Recall đo "bằng chứng có nằm trong ngữ cảnh", chưa đo chất lượng câu trả lời; recall@5 (cố định 5 đoạn) của cỡ 300 thấp vì 5 đoạn 300 ký tự chỉ là 1.500 ký tự, đó là lý do dùng ngân sách ký tự.
- Sản phẩm hiện lấy top_k đoạn chứ chưa cắt theo ngân sách ký tự (việc H3 tuần 07/12); số ở đây chỉ áp dụng cho sản phẩm sau khi có H3.
- Hai bộ tiếng Anh, một bộ tiếng Việt; một mô hình embedding; một lần chạy.
- **Lỗi gộp nhóm cuối của `structure` (sửa ở K4, 06/12, sau lần chạy này):** nhóm áp chót bị lặp trong 2 đoạn. Trên dữ liệu 76b, phần ký tự lặp tối đa 1,68% (ConditionalQA structure-1000), 0 ở MLQA. Không chạy lại; khó đổi kết luận nhưng chưa chứng minh. TASK-83 chạy trên code đã sửa.

## 20. Hiệu chỉnh ngưỡng liên quan cho chế độ "ưu tiên tài liệu" (H2, 09/12/2026)

**Mục đích:** chọn `max_distance` mặc định cho module `filter_relevance`. Đoạn có khoảng cách cosine tới câu hỏi lớn hơn ngưỡng bị bỏ. Nếu không còn đoạn nào, agent nói tài liệu không có thông tin rồi mới được trả lời bằng kiến thức chung, ghi rõ "Ngoài tài liệu:". (Từ 12/12: agent không còn trả lời bằng kiến thức chung mà đưa gợi ý câu hỏi và nút tìm trên web. Ngưỡng và số liệu ở mục này không đổi.)

**Thiết kế (đăng ký trước khi chạy, `docs/tasks/2026-12-07/log-hung.md` mục 09/12):**
- Dữ liệu TASK-76b (Qasper 400, ConditionalQA 271, MLQA tiếng Việt 400 câu), sinh lại và kiểm tập `qid` trùng bản chạy mục 19. Không chồng với tập TASK-83.
- **Khoảng cách:** cosine distance (1 - cos), đúng toán tử `<=>` của pgvector; embedding `text-embedding-3-small`.
- **Câu đúng tài liệu:** câu hỏi tìm trên pool 10 tài liệu của chính nó; đo khoảng cách top-1.
- **Câu lạc chủ đề:** câu hỏi bộ X tìm trên pool của câu cùng thứ tự ở bộ Y. Tách hai mức: khác ngôn ngữ (Qasper/ConditionalQA ↔ MLQA) và cùng ngôn ngữ (Qasper ↔ ConditionalQA).
- **Luật (khóa trước):** mỗi cấu hình chunking của TASK-83 một ngưỡng = phân vị 95 khoảng cách top-1 của câu đúng tài liệu, gộp 3 bộ, làm tròn lên 0,01. Tỷ lệ loại câu lạc chủ đề chỉ báo cáo, không dùng để chỉnh ngưỡng.
- **Chi phí:** 8.114.246 token embedding ≈ 0,162 USD (đếm trước bằng `--embed count`, trần Hùng duyệt 0,30 USD). Không gọi model sinh văn bản.

**Kết quả** (`experiments/rag/results/relevance-calibration-real-20261209-173529/calibration.json`):

| Cấu hình | Ngưỡng `max_distance` | Giữ câu đúng tài liệu (gộp) | Qasper | ConditionalQA | MLQA (vi) | Loại câu lạc chủ đề, khác ngôn ngữ | Loại câu lạc chủ đề, cùng ngôn ngữ |
|---|---|---|---|---|---|---|---|
| fixed-1000 (mặc định hiện tại) | **0,67** | 95,1% | 96,8% | 95,6% | 93,3% | 99,8% | 99,1% |
| structure-300 | 0,60 | 95,3% | 99,3% | 94,8% | 91,8% | 99,9% | 99,6% |
| structure-500 | 0,63 | 96,1% | 99,5% | 95,2% | 93,3% | 99,8% | 99,6% |
| structure-1000 | 0,65 | 95,2% | 98,5% | 95,6% | 91,8% | 99,9% | 99,7% |

Đơn vị: tỷ lệ câu hỏi. "Giữ" càng cao càng tốt (ít từ chối oan), "loại" càng cao càng tốt (ít trả lời bằng đoạn không liên quan).

**Áp dụng:**
- `app.rag.relevance.max-distance` = 0,67 (ngưỡng của fixed-1000, cách cắt mặc định hiện tại); `filter_relevance` bật mặc định cho mọi agent.
- Nếu TASK-83 đổi cách cắt mặc định thì đổi ngưỡng theo bảng trên.
- TASK-83 (mục 21) dùng đúng ngưỡng của từng cấu hình.

**Đọc kết quả:**
- Khoảng cách của câu lạc chủ đề tách xa câu đúng tài liệu: phân vị 5 của câu lạc chủ đề (0,68-0,77) nằm trên ngưỡng ở mọi cấu hình, nên ngưỡng loại được ≥ 99% câu lạc chủ đề.
- Đoạn càng ngắn thì khoảng cách càng nhỏ (ngưỡng 0,60 ở cỡ 300 so với 0,67 ở cỡ 1000), vì vậy **ngưỡng phải đi theo cấu hình chunking**, không dùng một số cho mọi cấu hình.

**Hạn chế phải ghi vào báo cáo:**
- **Tiếng Việt bị từ chối oan nhiều hơn:** MLQA chỉ giữ 91,8-93,3% câu đúng tài liệu so với 95% gộp, vì khoảng cách của câu tiếng Việt lớn hơn. Ngưỡng gộp thiên về tiếng Anh (2/3 dữ liệu).
- **Câu đúng chủ đề nhưng không có đáp án** (Negative Rejection) không bắt được bằng ngưỡng khoảng cách, vì chúng vẫn gần tài liệu. Phần này dựa vào lời dặn "ưu tiên tài liệu" trong prompt; TASK-83 đo.
- Câu lạc chủ đề ở đây là lạc hẳn sang bộ dữ liệu khác, dễ hơn câu lạc chủ đề thật trong cùng lĩnh vực; tỷ lệ loại 99% là cận trên.
- Một mô hình embedding, một lần chạy; ngưỡng chỉ áp cho khoảng cách cosine phía vector (graph giữ đoạn khớp thực thể, hybrid dùng khoảng cách cosine của phía vector).
- Ngưỡng structure-300/500/1000 tính trên cách cắt `structure` còn lỗi gộp nhóm cuối (xem hạn chế mục 19); ngưỡng fixed-1000 (đang dùng) không bị ảnh hưởng.

## 21. Đánh giá RAG đầu-cuối (TASK-83, 12/12/2026)

Báo cáo đầy đủ: `TASK83_FINAL_REPORT.md`. Số thô: `experiments/rag/results/rag-e2e-real-task83-20261212-230651/`. Bản đăng ký: `docs/tasks/2026-11-16/log-hung.md` (06/12) và hai sửa đổi ở `docs/tasks/2026-12-07/log-hung.md` (12/12).

**Thiết kế:** `gpt-4o-mini` qua LiteLLM, temperature 0; embedding `text-embedding-3-small`; ngữ cảnh tối đa 5.000 ký tự và 20 đoạn. Qasper 200 câu (bài báo tiếng Anh), MLQA tiếng Việt 200 câu, Qasper không có đáp án 79 câu; mỗi câu truy hồi trong pool 10 tài liệu. Bốn cách cắt không lọc và ba nhánh lọc trên fixed-1000. Một lần chạy, 0 lỗi HTTP, khoảng 1,14 USD (chưa đối chiếu dashboard).

### 21.1. Định nghĩa chỉ số

| Chỉ số | Đo cái gì | Tính thế nào | Đơn vị, chiều tốt | Nguồn định nghĩa |
|---|---|---|---|---|
| Context Recall | Ngữ cảnh có chứa bằng chứng không | Tỷ lệ đoạn bằng chứng vàng được các đoạn truy hồi (cùng tài liệu) phủ từ 50% ký tự trở lên | 0-1, cao tốt | Recall truy hồi kiểu BEIR; ngưỡng 50% do nhóm đặt |
| Context Precision | Bao nhiêu đoạn đưa vào là đúng chỗ | Số đoạn có chồng lên bằng chứng / số đoạn đưa vào | 0-1, cao tốt | Nhóm tính theo số đoạn |
| Answer F1 | Câu trả lời trùng đáp án chuẩn tới đâu | F1 trên từ sau chuẩn hóa, lấy đáp án khớp nhất | 0-1, cao tốt | SQuAD (Rajpurkar và cộng sự, 2016) |
| Exact Match | Câu trả lời đúng nguyên văn đáp án | So chuỗi sau chuẩn hóa | %, cao tốt | SQuAD |
| Negative Rejection | Biết từ chối khi tài liệu không có đáp án | Số câu bị từ chối / 79 | %, cao tốt | RGB (Chen và cộng sự, 2024) |
| False Refusal | Từ chối oan câu có đáp án | Số câu bị từ chối / 400 | %, thấp tốt | Nhóm định nghĩa |
| Faithfulness | Câu trả lời có dựa trên ngữ cảnh không | Tỷ lệ mệnh đề suy ra được từ ngữ cảnh, do LLM chấm | 0-1, cao tốt | RAGAS (Es và cộng sự, 2023) |
| Answer Relevancy | Câu trả lời có đúng trọng tâm câu hỏi | Cosine giữa câu hỏi gốc và 3 câu hỏi sinh ngược từ câu trả lời; né tránh tính 0 | 0-1, cao tốt | RAGAS |

### 21.2. Bảng chính (400 câu có đáp án; Negative Rejection trên 79 câu)

| Chỉ số | fixed-1000 | structure-300 | structure-500 | structure-1000 |
|---|---|---|---|---|
| Context Recall | 0,553 | 0,574 | 0,620 | 0,613 |
| Context Precision | 0,133 | 0,048 | 0,061 | 0,103 |
| Answer F1 | 0,187 | 0,227 | 0,215 | 0,204 |
| Exact Match | 0,0% | 0,5% | 0,2% | 0,2% |
| Negative Rejection | 62,0% | 57,0% | 54,4% | 60,8% |
| False Refusal | 30,2% | 23,8% | 25,0% | 28,0% |
| Faithfulness | 0,794 | 0,859 | 0,882 | 0,884 |
| Answer Relevancy | 0,570 | 0,586 | 0,586 | 0,595 |

- Context Recall tách theo bộ (structure-500): MLQA 0,875, Qasper 0,364.
- Context Precision tính theo số đoạn nên không so được giữa các cỡ đoạn.

### 21.3. Quyết định theo luật đã khóa

- **Cách cắt:** chênh F1 gộp so với fixed-1000 (bootstrap ghép cặp 10.000 lần, seed 42): structure-300 +0,041 [0,024; 0,058], structure-500 +0,029 [0,011; 0,047], structure-1000 +0,017 [-0,001; 0,035]. structure-300 và structure-500 chưa phân biệt được (+0,012 [-0,002; 0,026]) nên luật chọn đoạn lớn hơn: **structure-500**.
- **Cổng liên quan (top-1):** cổng 0,73 trượt điều 2 (Negative Rejection giảm 5,06 điểm, mốc là 5); phương án dự phòng là **cổng 0,67** (65,8%). So với từng đoạn 0,67: False Refusal 33,8% so với 34,2%, F1 0,183 so với 0,179.
- **Đã áp vào sản phẩm (16/12):** ngưỡng hệ thống 0,67 (đoạn từ 300 ký tự trở xuống 0,63); form tạo cấu hình RAG mặc định structure, 500 ký tự, ngân sách 5.000 ký tự. Agent chưa lưu cấu hình vẫn cắt fixed-1000, 4 đoạn, không lọc (trừ khi hội thoại có tệp đính kèm: pipeline mặc định, cổng 0,67). Agent đã lưu cấu hình giữ cách cắt cũ. Chưa đo lại đầu-cuối qua backend.

### 21.4. Hạn chế

- Mức tuyệt đối thấp. Câu trả lời dài hơn đáp án chuẩn nhiều lần (trung vị ở fixed-1000: 17 so với 3 từ trên MLQA, 28 so với 6 trên Qasper) làm F1 và Exact Match bị phạt; đây là một phần nguyên nhân, không phải toàn bộ.
- False Refusal cao: ở fixed-1000, 42 trong 121 câu bị từ chối đã có đủ bằng chứng trong ngữ cảnh. Nguyên nhân chưa kiểm.
- Khoảng 38-46% câu không có đáp án vẫn được trả lời.
- Script dựng lại pipeline bằng Python, không chạy qua backend Java; truy hồi quét cosine đủ, không qua HNSW.
- Faithfulness và Answer Relevancy do chính `gpt-4o-mini` chấm; 60/588 lượt chấm Faithfulness hỏng JSON và bị bỏ.
- Chưa có người chấm: 30 câu đã đăng ký trong `manual_review.csv` chưa gán nhãn.
- Chưa đo trong kế hoạch H4: phép thử bộ nhớ, TTFT.
