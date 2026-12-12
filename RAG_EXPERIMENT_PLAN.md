# RAG Experiment Plan

- Ngày: 12/12/2026. Đây là bản kế hoạch; chưa thí nghiệm nào dưới đây được chạy chính thức.
- Số đã có trong [RAG_AUDIT.md](RAG_AUDIT.md) là **thăm dò trên dev**, không dùng làm kết quả.
- Trước mỗi thí nghiệm: ghi đăng ký (cấu hình, chỉ số, luật) vào log tuần **trước khi** chạy.

## 1. Dữ liệu

| Tập | Thư mục | Cỡ | Vai trò |
|---|---|---|---|
| dev | `experiments/rag/data/prepared-76b` | Qasper 400, ConditionalQA 271, MLQA 400 | Chỉnh mọi tham số |
| test | `experiments/rag/data/prepared-83` | Qasper 200, MLQA 200, không trả lời được 79 | Chạy **một lần** cho mỗi quyết định đã đăng ký |

Hạn chế:
- ConditionalQA không có trong test.
- Tập test được dùng cho cả truy hồi và TASK-83. Phải đăng ký hết các nhánh trước lần chạy đầu.
- Chưa kiểm tài liệu MLQA có trùng giữa dev và test không; kiểm trước khi chạy.
- Không có bộ đề nào lấy từ PDF người dùng thật.

Hai chế độ bắt buộc cho mọi số truy hồi: **pool** (10 tài liệu) và **own** (chỉ tài liệu chứa đáp án).

## 2. Ma trận

Đổi **một** biến mỗi nhánh. Nền: fixed-1000, `text-embedding-3-small`, ngân sách 5.000 ký tự.

| Mã | Biến đổi | So với | Điều kiện chạy | Chi phí |
|---|---|---|---|---|
| E0 | Dense (baseline) | - | ngay | 0 |
| E0f | Cách lọc: không lọc / từng đoạn 0,67 (hiện tại) / cổng top-1 0,67 / cổng 0,73 / từng đoạn 0,73. Dùng top 5 đúng như sản phẩm | hiện tại | ngay, chạy đầu tiên | 0 |
| E1 | + BM25 Okapi + RRF | E0 | ngay | 0 |
| E1b | + full-text PostgreSQL `simple` (truy vấn OR) + RRF, chạy trên DB thật | E0, E1 | sau E1 | 0 |
| E2 | + cross-encoder trên 20 ứng viên | nhánh tốt nhất | chỉ khi có phần cứng và E1, E3 đã xong | phần cứng |
| E3a | Ghép tên tài liệu và tiêu đề mục vào văn bản đem embed | E0 | ngay | dưới 0,20 USD |
| E3b | Parent/child: tìm trên con 300 ký tự, trả cửa sổ cha khoảng 1.000 | E0 | sau E3a | dưới 0,20 USD |
| E4 | Kết hợp các nhánh đã đạt | E0 và từng nhánh | khi có ≥ 2 nhánh đạt | 0 |
| E5 | `text-embedding-3-large`, `dimensions=1536` | E0 | tùy chọn | khoảng 0,1-0,3 USD |
| E6 | Tách câu hỏi, chỉ HotpotQA loại bridge | dense | hoãn | có phí LLM |

E3 đổi độ dài đoạn hoặc văn bản embed, nên ngưỡng 0,67 không còn đúng. Đo truy hồi **không lọc**, rồi hiệu chỉnh lại ngưỡng cho nhánh thắng.

## 3. Chỉ số truy hồi

| Chỉ số | Định nghĩa | Chiều tốt |
|---|---|---|
| Evidence Recall@B | Trung bình theo câu: tỷ lệ bằng chứng được hợp các đoạn lấy (đúng tài liệu) phủ ≥ 50% ký tự. B = 2000c, 5000c, hoặc top 5 | cao |
| Recall@K (hit) | Tỷ lệ câu có ít nhất một bằng chứng được tìm thấy trong K đoạn | cao |
| Phủ đủ nhiều bằng chứng | Trên câu có ≥ 2 bằng chứng: tỷ lệ tìm đủ tất cả | cao |
| Precision@K | Tỷ lệ đoạn trong K giao bằng chứng ≥ 1 ký tự | cao |
| MRR@10 | Trung bình 1/hạng của đoạn đầu tiên giao bằng chứng | cao |
| Tỷ lệ ký tự hữu ích | Ký tự bằng chứng trên ký tự ngữ cảnh | cao |
| Từ chối oan | Tỷ lệ câu có đáp án mà không đoạn nào qua lọc | thấp |
| Loại lạc chủ đề | Tỷ lệ câu lạc chủ đề bị từ chối (khác ngôn ngữ, cùng ngôn ngữ) | cao |
| Token ngữ cảnh | o200k, sau datamark | thấp |
| Độ trễ truy hồi p50/p95 | Đo trên DB thật, gồm embed câu hỏi | thấp |
| Số ứng viên | Số đoạn mỗi nhánh đưa vào gộp | ghi lại |

nDCG không báo cáo vì không có nhãn phân mức.

## 4. Chỉ số sinh câu trả lời (TASK-83)

| Chỉ số | Cách đo |
|---|---|
| Exact Match, Answer F1 theo token | chuẩn hóa như SQuAD; max theo đáp án chuẩn. F1 là chỉ số quyết định |
| Faithfulness | công thức RAGAS, gpt-4o-mini chấm, 100 câu mỗi bộ; **kiểm tay 30 câu** và báo tỷ lệ đồng ý |
| Answer Relevancy | công thức RAGAS, chỉ mô tả |
| Citation precision / recall | Conduit trả danh sách nguồn, không trích trong câu: precision = tỷ lệ nguồn trả về giao bằng chứng; recall = tỷ lệ bằng chứng có nguồn phủ |
| Từ chối đúng (Negative Rejection) | tỷ lệ từ chối trên 79 câu không trả lời được, khớp chuỗi |
| Từ chối oan | tỷ lệ từ chối trên câu có đáp án |

## 5. Chỉ số hệ thống

Thời gian nạp mỗi tài liệu; chi phí nạp lại; độ trễ và TTFT đầu-cuối qua backend (30 lượt, cấu hình được chọn); token vào/ra và credit mỗi lượt; CPU, RAM, dung lượng bảng và chỉ mục; số lỗi.

## 6. Luật quyết định

**Truy hồi**
- Bootstrap ghép cặp theo câu, 10.000 lần, seed 42; hiệu chỉnh Holm cho các nhánh cùng so với E0.
- Áp dụng nhánh khi trên test: cận dưới chênh lệch Evidence Recall@5000c > 0 ở MLQA (chế độ pool hoặc own) **và** không bộ, không chế độ nào kém có ý nghĩa.
- Kill criterion từng nhánh: xem [RAG_DEBATE.md](RAG_DEBATE.md).

**E0f** (luật riêng)
- Trong các phương án giữ tỷ lệ loại lạc chủ đề ≥ 97% ở cả hai mức, chọn phương án có Evidence Recall@top5 chế độ own cao nhất trên dev.
- Xác nhận trên test: từ chối oan giảm, Evidence Recall không giảm. Trên 79 câu không trả lời được báo tỷ lệ bị ngưỡng loại (kỳ vọng thấp ở mọi phương án).

**Đầu-cuối:** giữ nguyên luật TASK-83 đã đăng ký.

## 7. TASK-83 - sửa trước khi chạy

Đăng ký một sửa đổi **trước** lượt gọi đầu tiên:
1. Dùng đúng header, `CLOSING`, `NO_DOC_PHRASE`, `NO_RELEVANT_CONTEXT` hiện tại của `ReferenceContext.java`.
2. Quyết có áp lọc liên quan không, và theo phương án nào của E0f. Script hiện không lọc.
3. Câu từ chối để chấm khớp chuỗi đổi theo (1).
4. Nếu muốn thêm nhánh E1/E1b thì ghi luôn lúc này.

## 8. Phân tích lỗi

Xem tay 30 câu sai của cấu hình được chọn, mỗi câu gắn một nhãn chính:
retrieval miss; chunk boundary; query ambiguity; evidence aggregation; context position; generation hallucination; citation mismatch; refusal error.

## 9. Chi phí và thứ tự

| Thứ tự | Việc | Phí API | Cần duyệt |
|---|---|---|---|
| 1 | E0f, E1 trên dev (cache) | 0 | không |
| 2 | E3a, E3b trên dev | dưới 0,40 USD | có |
| 3 | E1b trên DB thật | 0 | không |
| 4 | Đăng ký sửa đổi, TASK-83 | khoảng 1,85 USD, trần 2,50 | có |
| 5 | Chạy test một lần cho các nhánh đã đăng ký | dưới 0,15 USD (embedding tập test chưa có trong cache) | có |

## Phụ lục - lệnh tái lập số thăm dò

Chạy từ gốc repo. Chỉ đọc `experiments/rag/cache/embeddings.sqlite` và `prepared-76b`; không gọi API, không ghi file. Lưu khối dưới thành `probe.py` ngoài repo rồi chạy:

```bash
experiments/rag/.venv/Scripts/python.exe -I <đường dẫn>/probe.py .
```

Bảng loại lạc chủ đề theo ngưỡng tính từ cột `top1_distance` (hàng `off_topic`, config `fixed-1000`) của `experiments/rag/results/relevance-calibration-real-20261209-173529/distances.csv`.

```python
"""Do tham do cho RAG audit (12/12). Chi DOC cache embedding, khong goi API, khong ghi file.
Chay tu goc repo: experiments/rag/.venv/Scripts/python -I <file nay> ."""
import sys, json, pathlib, sqlite3, hashlib, re, math, numpy as np
from collections import Counter

ROOT = pathlib.Path(sys.argv[1]).resolve()
RAG = ROOT / "experiments/rag"
sys.path.insert(0, str(ROOT / "ai-service"))
from chunking import chunk  # noqa: E402

db = sqlite3.connect(f"file:{(RAG / 'cache/embeddings.sqlite').as_posix()}?mode=ro", uri=True)
TOK = re.compile(r"\w+")


def vecs(texts):
    keys = [hashlib.sha256(f"text-embedding-3-small\0{t}".encode()).hexdigest() for t in texts]
    out = {}
    for i in range(0, len(keys), 500):
        part = keys[i:i + 500]
        sql = f"SELECT key, vec FROM emb WHERE key IN ({','.join('?' * len(part))})"
        out.update({k: np.frombuffer(v, dtype=np.float32) for k, v in db.execute(sql, part)})
    return [out[k] for k in keys]  # KeyError = cache thieu, khong duoc goi API


def recall(taken, q):
    """Evidence recall nhu TASK-76b: bang chung tim thay khi hop cac doan da lay phu >= 50% ky tu."""
    merged = []
    for s, e in sorted((s, e) for d, s, e, _ in taken if d == q["doc_id"]):
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    found = sum(sum(max(0, min(e, ev["end"]) - max(s, ev["start"])) for s, e in merged)
                >= 0.5 * (ev["end"] - ev["start"]) for ev in q["evidence"])
    return found / len(q["evidence"])


def budget(ranked, limit=5000):
    out, total = [], 0
    for m in ranked:
        if out and total + m[3] > limit:
            break
        out.append(m)
        total += m[3]
    return out


def boot(a, b, n=10000, seed=42):
    d = np.array(a) - np.array(b)
    means = d[np.random.default_rng(seed).integers(0, len(d), (n, len(d)))].mean(1)
    return "%+.3f [%+.3f; %+.3f]" % (d.mean(), np.percentile(means, 2.5), np.percentile(means, 97.5))


try:
    import tiktoken
    ENC = tiktoken.get_encoding("o200k_base")
except Exception:  # noqa: BLE001
    ENC = None

for ds in ["qasper", "mlqa", "conditionalqa"]:
    base = RAG / "data/prepared-76b" / ds
    docs = {d["doc_id"]: d["text"] for d in map(json.loads, open(base / "docs.jsonl", encoding="utf-8"))}
    qs = [json.loads(l) for l in open(base / "questions.jsonl", encoding="utf-8")]
    allc = [(d, c) for d, t in docs.items() for c in chunk(t, "fixed", {"size": 1000, "overlap": 0})]
    mat = np.vstack(vecs([c.text for _, c in allc]))
    mat /= np.linalg.norm(mat, axis=1, keepdims=True)
    meta = [(d, c.start_char, c.end_char, len(c.text)) for d, c in allc]
    ctoks = [Counter(TOK.findall(c.text.lower())) for _, c in allc]
    clen = np.array([sum(x.values()) for x in ctoks])
    rows_of = {}
    for i, (d, _) in enumerate(allc):
        rows_of.setdefault(d, []).append(i)
    keys = ["dense", "own_doc", "bm25", "rrf", "top5", "top5_filter", "own_top5", "own_top5_filter", "top5_gate", "own_top5_gate"]
    R = {k: [] for k in keys}
    own_share, top1_own, n_ev, kept, tokens, chars = [], [], [], [], [], []
    own_refused, own_top1 = [], []
    EXTRA = {}
    for q, qv in zip(qs, vecs([q["question"] for q in qs])):
        qv = qv / np.linalg.norm(qv)
        rows = [r for d in q["pool"] for r in rows_of[d]]
        sims = mat[rows] @ qv
        order = np.argsort(-sims, kind="stable")
        dense = [rows[i] for i in order]
        dist = {rows[i]: 1 - float(sims[i]) for i in range(len(rows))}
        own_rows = rows_of[q["doc_id"]]
        own = [own_rows[i] for i in np.argsort(-(mat[own_rows] @ qv), kind="stable")]
        n, avg, terms = len(rows), clen[rows].mean(), set(TOK.findall(q["question"].lower()))
        df = {t: sum(t in ctoks[r] for r in rows) for t in terms}
        score = [sum(math.log(1 + (n - df[t] + .5) / (df[t] + .5)) * ctoks[r][t] * 2.2
                     / (ctoks[r][t] + 1.2 * (.25 + .75 * clen[r] / avg)) for t in terms if ctoks[r][t])
                 for r in rows]
        bm = [rows[i] for i in np.argsort(-np.array(score), kind="stable")]
        rrf = Counter()
        for lst in (dense[:50], bm[:50]):
            for rank, r in enumerate(lst, 1):
                rrf[r] += 1 / (60 + rank)
        fused = [r for r, _ in sorted(rrf.items(), key=lambda x: -x[1])]
        for k, lst in (("dense", dense), ("own_doc", own), ("bm25", bm), ("rrf", fused)):
            R[k].append(recall(budget([meta[r] for r in lst]), q))
        # cau hinh san pham: top_k = 5, roi filter_relevance 0,67 (RagPipeline.filterRelevance)
        top = dense[:5]
        passed = [r for r in top if dist[r] <= 0.67]
        R["top5"].append(recall([meta[r] for r in top], q))
        R["top5_filter"].append(recall([meta[r] for r in passed], q))
        own_top = [r for r in own[:5] if 1 - float(mat[r] @ qv) <= 0.67]
        R["own_top5_filter"].append(recall([meta[r] for r in own_top], q))
        R["own_top5"].append(recall([meta[r] for r in own[:5]], q))
        for nm, lst in (("pool", top), ("own", own[:5])):
            ds = [1 - float(mat[r] @ qv) for r in lst]
            for t in (0.73,):
                EXTRA.setdefault(f"{nm}_chunk{t}", []).append(recall([meta[r] for r, x in zip(lst, ds) if x <= t], q))
                EXTRA.setdefault(f"{nm}_gate{t}", []).append(recall([meta[r] for r in lst], q) if min(ds) <= t else 0.0)
                EXTRA.setdefault(f"{nm}_refused{t}", []).append(float(min(ds) > t))
        kept.append(len(passed))
        own_top1.append(1 - float(mat[own[0]] @ qv))
        own_refused.append(not own_top)
        R["top5_gate"].append(recall([meta[r] for r in top], q) if passed else 0.0)
        R["own_top5_gate"].append(recall([meta[r] for r in own[:5]], q) if own_top else 0.0)
        taken = budget([meta[r] for r in dense])
        own_share.append(sum(m[3] for m in taken if m[0] == q["doc_id"]) / sum(m[3] for m in taken))
        top1_own.append(meta[dense[0]][0] == q["doc_id"])
        n_ev.append(len(q["evidence"]))
        if ENC:
            text = "\n".join(allc[r][1].text for r in top)
            tokens.append(len(ENC.encode(text, disallowed_special=())))
            chars.append(len(text))
    print(f"== {ds}: n={len(qs)} chunks={len(allc)}")
    print("   " + "  ".join(f"{k}={np.mean(v):.3f}" for k, v in R.items()))
    print("   " + "  ".join(f"{k}={np.mean(v):.3f}" for k, v in EXTRA.items()))
    print(f"   rrf-dense {boot(R['rrf'], R['dense'])}   bm25-dense {boot(R['bm25'], R['dense'])}")
    print(f"   filter-top5 {boot(R['top5_filter'], R['top5'])}   own filter {boot(R['own_top5_filter'], R['own_top5'])}")
    print(f"   gate-filter pool {boot(R['top5_gate'], R['top5_filter'])}   own {boot(R['own_top5_gate'], R['own_top5_filter'])}")
    print(f"   refused (top1>0.67): pool={np.mean(np.array(kept) == 0):.3f} own={np.mean(own_refused):.3f}  own top1 p95={np.percentile(own_top1, 95):.3f}")
    print(f"   own-doc share of 5000c={np.mean(own_share):.2f} top1 own doc={np.mean(top1_own):.2f}")
    print(f"   evidence units mean={np.mean(n_ev):.2f} single={np.mean(np.array(n_ev) == 1):.2f}")
    print(f"   kept after 0.67: mean={np.mean(kept):.2f}/5, none kept={np.mean(np.array(kept) == 0):.3f}")
    if ENC:
        print(f"   top5 context: chars={np.mean(chars):.0f} o200k_tokens={np.mean(tokens):.0f} "
              f"chars/token={np.sum(chars) / np.sum(tokens):.2f}")
```
