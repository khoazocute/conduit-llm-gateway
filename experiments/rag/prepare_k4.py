"""K4: case study Luật Đất đai 47/2026/QH16 - dựng kho và bộ câu hỏi theo định dạng runner (eval_rag_product.py).

Đầu vào (ngoài repo, ghim bằng SHA-256):
  --law     bản .docx Luật Đất đai số 47/2026/QH16 (thông qua 21/11/2026), tải 19/12/2026.
  --golden  golden_dataset_luat_dat_dai_2026.jsonl (120 câu, nhóm soạn với trợ giúp AI ngày 08/12/2026, CHƯA kiểm tay).

Đầu ra data/prepared-k4/luat-dat-dai/ (gitignore, sinh lại bằng script):
  upload/<tên>.txt      tệp nạp vào agent: văn bản luật (giữ nguyên chữ, bỏ dòng gạch "____", gộp dòng trống thừa)
  files.json            tên tệp -> doc_id
  questions_all.jsonl   mọi câu dùng được (xem luật chọn), có evidence theo khoản/điểm được dẫn
  test/                 docs.jsonl + questions.jsonl: 50 câu, phân tầng theo nhóm câu, seed 42 (đúng cỡ tasks.md),
                        toàn bộ câu âm. Không dùng để chỉnh pipeline.
  dev/                  docs.jsonl + questions.jsonl: các câu có đáp án còn lại, câu thử để chọn cấu hình.
  (cùng dạng thư mục với prepared-k1, runner nạp bằng datasets.<bộ>.data = [".../test"])
  report.json           SHA, số câu theo nhóm, câu bị loại và lý do, câu có trích dẫn không tìm thấy

Luật chọn câu:
  - Có đáp án (answerable): expected_behavior = answer, không cần văn bản ngoài, mọi căn cứ thuộc Luật 47/2026/QH16.
  - Câu âm (answerable = false): out_of_scope và insufficient_legal_source - sản phẩm đúng là phải từ chối.
  - Loại: clarify (sản phẩm chưa có hành vi hỏi lại), reject_false_premise (đúng là sửa tiền đề, không phải từ chối;
    chấm tay riêng), câu cần nghị định/luật khác (kho chỉ có Luật 47).
Evidence: đoạn [start, end) của khoản hoặc điểm được dẫn ("điểm a, b khoản 1 Điều 54", "khoản 2, 3 Điều 54",
"điểm đ khoản 1 và khoản 4 Điều 66"); dẫn điểm thì thêm dòng mở đầu của khoản chứa nó; chỉ dẫn "Điều N" thì lấy
cả điều.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import random
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "data" / "prepared-k4" / "luat-dat-dai"
LAW_NAME = "Luật Đất đai 47/2026/QH16"
DOC_ID = "luat-dat-dai-47-2026-qh16"
FILE_NAME = "Luật Đất đai 47-2026-QH16.txt"
LAW_SHA256 = "008eec73a82596cc8ab95996ba4d02d3b4712ec59ea15dcf2ff907b564956bf7"
GOLDEN_SHA256 = "fcc0b8e49ad13ccfe1c964249d7ebd29a0107a191576af86808717d4a2312468"
NEGATIVE = {"out_of_scope", "insufficient_legal_source"}
SUBSET_ANSWERABLE, SEED = 43, 42          # 43 câu có đáp án + 7 câu âm = 50
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class Stop(Exception):
    pass


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---- văn bản luật ----------------------------------------------------------------------------------------------------

def docx_text(path: pathlib.Path) -> str:
    root = ET.fromstring(zipfile.ZipFile(path).read("word/document.xml"))
    lines = []
    for p in root.iter(WORD + "p"):
        parts = []
        for node in p.iter():
            if node.tag == WORD + "t":
                parts.append(node.text or "")
            elif node.tag == WORD + "tab":
                parts.append("\t")
            elif node.tag == WORD + "br":
                parts.append("\n")
        lines.append("".join(parts).strip())
    text = "\n".join(line for line in lines if not re.fullmatch(r"_+", line))
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


_ARTICLE = re.compile(r"(?m)^Điều (\d+)\.")
_STRUCTURE_LINE = re.compile(r"(?m)^(Chương [IVXLC]+|Mục \d+)\s*$")


def articles(text: str) -> dict[int, tuple[int, int]]:
    """Điều N -> [đầu dòng "Điều N.", đầu điều/chương/mục kế tiếp)."""
    marks = [(m.start(), int(m.group(1))) for m in _ARTICLE.finditer(text)]
    stops = sorted([s for s, _ in marks] + [m.start() for m in _STRUCTURE_LINE.finditer(text)] + [len(text)])
    out = {}
    for start, number in marks:
        if number in out:
            raise Stop(f"Điều {number} xuất hiện hai lần")
        out[number] = (start, next(s for s in stops if s > start))
    return out


def _numbered(text: str, start: int, end: int, label: str, following: str) -> tuple[int, int] | None:
    """Khoản ("3.") hoặc điểm ("a)") trong [start, end): từ đầu dòng đó đến đầu dòng của khoản/điểm kế tiếp."""
    body = text[start:end]
    m = re.search(rf"(?m)^{re.escape(label)}\s", body)
    if not m:
        return None
    nxt = re.search(rf"(?m)^{re.escape(following)}\s", body[m.end():]) if following else None
    stop = m.end() + nxt.start() if nxt else len(body)
    return start + m.start(), start + stop


POINTS = "abcdđeghiklmnopqrstuvxy"


def _point_after(letter: str) -> str:
    i = POINTS.find(letter)
    return POINTS[i + 1] + ")" if 0 <= i < len(POINTS) - 1 else ""


def evidence_spans(text: str, provision: str, arts: dict) -> list[tuple[int, int]]:
    """'điểm đ khoản 1 và khoản 4 Điều 66' -> các đoạn [start, end). Không tìm thấy -> Stop."""
    m = re.fullmatch(r"\s*(.*?)\s*Điều (\d+)\s*", provision)
    if not m or int(m.group(2)) not in arts:
        raise Stop(f"không tìm thấy điều: {provision!r}")
    a_start, a_end = arts[int(m.group(2))]
    # "khoản 1, 3, 4 và 5", "điểm a và b": "và" trong danh sách số/chữ là dấu phẩy.
    head = re.sub(r"(?<=\d)\s+và\s+(?=\d)", ", ", m.group(1))
    head = re.sub(r"(?<=\b[a-zđ])\s+và\s+(?=[a-zđ]\b)", ", ", head)
    if not head:
        return [(a_start, a_end)]
    spans = []
    for part in re.split(r"\s+và\s+", head):
        pm = re.fullmatch(r"(?:điểm ([a-zđ](?:\s*,\s*[a-zđ])*)\s+)?khoản (\d+(?:\s*,\s*\d+)*)", part.strip())
        if not pm:
            raise Stop(f"không đọc được: {provision!r}")
        clauses = [int(x) for x in re.split(r"\s*,\s*", pm.group(2))]
        for clause in clauses:
            c = _numbered(text, a_start, a_end, f"{clause}.", f"{clause + 1}.")
            if not c:
                raise Stop(f"không có khoản {clause}: {provision!r}")
            if not pm.group(1):
                spans.append(c)
                continue
            # Dẫn điểm thì dòng mở đầu của khoản cũng là căn cứ: "3. Ủy ban nhân dân cấp xã có quyền hạn sau:" mang
            # chủ thể mà điểm a, b... không nhắc lại.
            lead_end = text.find("\n", c[0], c[1])
            spans.append((c[0], c[1] if lead_end < 0 else lead_end + 1))
            for letter in re.split(r"\s*,\s*", pm.group(1)):
                p = _numbered(text, c[0], c[1], f"{letter})", _point_after(letter))
                if not p:
                    raise Stop(f"không có điểm {letter} khoản {clause}: {provision!r}")
                spans.append(p)
    return spans


# ---- câu hỏi ---------------------------------------------------------------------------------------------------------

def classify(row: dict) -> str | None:
    """None = dùng được; ngược lại là lý do loại."""
    behavior = row["expected_behavior"]
    if behavior in NEGATIVE:
        return None
    if behavior != "answer":
        return f"behavior:{behavior}"
    if row.get("requires_external_sources"):
        return "needs_external_sources"
    if any(ref["document"] != LAW_NAME for ref in row["legal_references"]):
        return "cites_other_documents"
    return None


def to_question(row: dict, text: str, arts: dict) -> dict:
    answerable = row["expected_behavior"] == "answer"
    evidence = []
    if answerable:
        for ref in row["legal_references"]:
            for provision in ref["provisions"]:
                evidence += [{"start": s, "end": e} for s, e in evidence_spans(text, provision, arts)]
    return {
        "qid": row["id"], "doc_id": DOC_ID, "question": row["question"],
        "answers": [row["expected_answer"]] if answerable else [], "answerable": answerable,
        "evidence": evidence,
        "category": row["category"], "topic": row["topic"], "expected_behavior": row["expected_behavior"],
        "required_points": row.get("required_points", []), "critical_error": row.get("critical_error"),
        "provisions": [p for ref in row["legal_references"] for p in ref["provisions"]],
        "date_mode": row.get("date_mode"), "reference_date": row.get("reference_date"),
        "manual_check": "pending",
    }


def subset(questions: list[dict]) -> list[dict]:
    """Câu âm giữ hết; câu có đáp án lấy SUBSET_ANSWERABLE câu, chia theo tỷ lệ từng nhóm (làm tròn theo phần dư lớn)."""
    answerable = [q for q in questions if q["answerable"]]
    groups: dict[str, list[dict]] = {}
    for q in answerable:
        groups.setdefault(q["category"], []).append(q)
    n = min(SUBSET_ANSWERABLE, len(answerable))
    quota = {c: n * len(g) / len(answerable) for c, g in groups.items()}
    take = {c: int(v) for c, v in quota.items()}
    for c in sorted(quota, key=lambda c: quota[c] - take[c], reverse=True)[: n - sum(take.values())]:
        take[c] += 1
    rng = random.Random(SEED)
    picked = {q["qid"] for c, g in sorted(groups.items()) for q in rng.sample(sorted(g, key=lambda q: q["qid"]), take[c])}
    return [q for q in questions if not q["answerable"] or q["qid"] in picked]


def write_jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--law", required=True, type=pathlib.Path)
    ap.add_argument("--golden", required=True, type=pathlib.Path)
    ap.add_argument("--out", type=pathlib.Path, default=OUT)
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        for path, want in ((args.law, LAW_SHA256), (args.golden, GOLDEN_SHA256)):
            if sha256(path) != want:
                raise Stop(f"{path.name}: SHA-256 khác bản đã ghim ({want[:16]}...)")
        text = docx_text(args.law)
        arts = articles(text)
        if sorted(arts) != list(range(1, len(arts) + 1)):
            raise Stop("Số điều không liên tục")
        rows = [json.loads(line) for line in args.golden.read_text(encoding="utf-8").splitlines() if line.strip()]
        questions, excluded = [], {}
        for row in rows:
            reason = classify(row)
            if reason:
                excluded.setdefault(reason, []).append(row["id"])
            else:
                questions.append(to_question(row, text, arts))
        chosen = subset(questions)
        chosen_ids = {q["qid"] for q in chosen}
        dev = [q for q in questions if q["qid"] not in chosen_ids]

        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "upload").mkdir(exist_ok=True)
        (args.out / "upload" / FILE_NAME).write_text(text, encoding="utf-8")
        (args.out / "files.json").write_text(json.dumps({FILE_NAME: DOC_ID}, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        write_jsonl(args.out / "questions_all.jsonl", questions)
        for split, qs in (("test", chosen), ("dev", dev)):
            (args.out / split).mkdir(exist_ok=True)
            write_jsonl(args.out / split / "docs.jsonl", [{"doc_id": DOC_ID, "text": text}])
            write_jsonl(args.out / split / "questions.jsonl", qs)

        def counts(qs):
            out = {}
            for q in qs:
                key = q["category"] if q["answerable"] else f"negative:{q['expected_behavior']}"
                out[key] = out.get(key, 0) + 1
            return dict(sorted(out.items()))

        report = {
            "law": {"name": LAW_NAME, "file": args.law.name, "sha256": LAW_SHA256, "articles": len(arts),
                    "characters": len(text)},
            "golden": {"file": args.golden.name, "sha256": GOLDEN_SHA256, "rows": len(rows)},
            "questions_all": {"n": len(questions), "by_group": counts(questions)},
            "test": {"n": len(chosen), "by_group": counts(chosen), "seed": SEED,
                          "multi_provision": sum(len(q["provisions"]) > 1 for q in chosen if q["answerable"])},
            "dev": {"n": len(dev), "by_group": counts(dev)},
            "excluded": {k: {"n": len(v), "ids": v} for k, v in sorted(excluded.items())},
            "evidence_chars": {"min": min(e["end"] - e["start"] for q in questions for e in q["evidence"]),
                               "max": max(e["end"] - e["start"] for q in questions for e in q["evidence"])},
            "sha256": {name: sha256(args.out / name) for name in ("test/docs.jsonl", "questions_all.jsonl",
                                                                  "test/questions.jsonl", "dev/questions.jsonl")},
        }
        (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({k: report[k] for k in ("law", "questions_all", "test", "dev",
                                                            "evidence_chars")},
                         ensure_ascii=False, indent=1))
        print("excluded:", {k: v["n"] for k, v in report["excluded"].items()})
    except Stop as exc:
        sys.exit(f"DỪNG: {exc}")


if __name__ == "__main__":
    main()
