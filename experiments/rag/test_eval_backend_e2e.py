"""Test offline cho eval_backend_e2e.py (không cần backend, không gọi API).
Chạy: python -m unittest test_eval_backend_e2e"""
import pathlib
import tempfile
import unittest
from unittest import mock

import eval_backend_e2e as be

DOC = ("# Title\n\n## Intro\n\n" + "Alpha beta gamma delta. " * 40 + "\n\n## Method\n\n"
       + "We use the XYZ corpus with 3 layers. " * 30 + "\n\n## Results\n\n" + "Accuracy is 91 percent. " * 30)
CHUNKING = {"method": "structure", "params": {"chunk_size": 500, "overlap": 0}}


class ParamsAndNamesTest(unittest.TestCase):
    def test_chunk_size_is_renamed_like_chunking_params_java(self):
        self.assertEqual(be.ai_params(CHUNKING), ("structure", {"size": 500, "overlap": 0}))
        self.assertEqual(be.ai_params({"method": "semantic", "params": {"chunk_size": 800, "min_size": 100}}),
                         ("semantic", {"max_size": 800, "min_size": 100}))

    def test_file_names_are_ascii_and_unique(self):
        ids = ["Hà Nội", "Ha Noi", "Hà/Nội", "1909.00578", "Thành phố Hồ Chí Minh (thời Pháp)"]
        names = [be.file_name(i) for i in ids]
        self.assertEqual(len(set(names)), len(ids))
        for n in names:
            self.assertTrue(n.isascii() and n.endswith(".txt") and "/" not in n, n)
        self.assertEqual(be.file_name("Hà Nội"), be.file_name("Hà Nội"))

    def test_chunk_map_offsets_point_at_chunk_text(self):
        cmap = be.chunk_map({"d": DOC}, CHUNKING)["d"]
        self.assertGreater(len(cmap), 2)
        for c in cmap:
            self.assertEqual(c["end"] - c["start"] >= c["len"] - 2, True)

    def test_auto_and_semantic_are_refused(self):
        with self.assertRaises(SystemExit):
            be.chunk_map({"d": DOC}, {"method": "auto", "params": {}})


class SseTest(unittest.TestCase):
    def test_events_are_parsed_including_split_chunks_and_done(self):
        lines = [b"event: chunk\n", b'data: {"delta": "Xin "}\n', b"\n",
                 b"event: chunk\n", b'data: {"delta": "ch\xc3\xa0o"}\n', b"\n",
                 b"event: sources\n",
                 b'data: {"sources":[{"source_file":"a.txt","chunk_index":2,"distance":0.4}],'
                 b'"grounded":true,"answer_status":"ANSWERED"}\n', b"\n",
                 b"event: done\n", b'data: {"message":{"id":"m1","content":"Xin ch\xc3\xa0o","credit_charged":7}}\n',
                 b"\n"]
        res = be.parse_sse(lines)
        self.assertEqual(res["answer"], "Xin chào")
        self.assertEqual(res["answer_status"], "ANSWERED")
        self.assertEqual(res["done"]["credit_charged"], 7)
        self.assertIsNone(res["error"])

    def test_error_event(self):
        res = be.parse_sse(["event: error", 'data: {"message":"Insufficient credit balance"}', ""])
        self.assertEqual(res["error"], "Insufficient credit balance")


class ScoreTest(unittest.TestCase):
    def setUp(self):
        self.cmap = be.chunk_map({"d": DOC, "x": DOC.replace("XYZ", "QQQ")}, CHUNKING)
        self.files = {"d.txt": "d", "x.txt": "x"}
        start = DOC.index("We use the XYZ corpus")
        self.q = {"qid": "q1", "doc_id": "d", "question": "Which corpus?", "answers": ["XYZ corpus"],
                  "evidence": [{"start": start, "end": start + 37}]}
        # Đoạn chứa bằng chứng
        self.idx = next(i for i, c in enumerate(self.cmap["d"]) if c["start"] <= start < c["end"])

    def hit(self, f, i, text=None):
        doc = self.files[f]
        c = self.cmap[doc][i]
        return {"source_file": f, "chunk_index": i, "distance": 0.3,
                "text": text if text is not None else (DOC if doc == "d" else DOC.replace("XYZ", "QQQ"))[
                    c["start"]:c["end"]]}

    def done(self, content, status, sources):
        return {"answer": content, "sources": sources, "grounded": status == "ANSWERED", "answer_status": status,
                "error": None, "done": {"id": "m", "content": content, "answer_status": status,
                                        "grounded": status == "ANSWERED", "rag_sources": sources,
                                        "credit_charged": 10, "latency_ms": 900, "model_used": "gpt-4o-mini"}}

    def test_answered_row_has_recall_precision_and_matching_sources(self):
        hits = [self.hit("d.txt", self.idx), self.hit("x.txt", 0)]
        src = [{"source_file": h["source_file"], "chunk_index": h["chunk_index"], "distance": 0.3} for h in hits]
        row, picked = be.score(self.q, "qasper", True, hits, self.done("The XYZ corpus.", "ANSWERED", src), 1.2,
                               self.files, self.cmap, (100, 10), False)
        self.assertEqual(row["ctx_recall"], 1.0)
        self.assertEqual(row["ctx_precision"], 0.5)
        self.assertTrue(row["sources_match"])
        self.assertFalse(row["refused"])
        self.assertGreater(row["f1"], 0.5)
        self.assertEqual(row["n_chunks"], 2)

    def test_refused_and_gated_row(self):
        row, _ = be.score(self.q, "qasper", True, [], self.done(be.e2e.NO_DOC_PHRASE, "INSUFFICIENT_EVIDENCE", []),
                          1.0, self.files, self.cmap, (50, 5), False)
        self.assertTrue(row["refused"])
        self.assertEqual(row["gated"], 1)
        self.assertEqual(row["ctx_recall"], 0.0)
        self.assertIsNone(row["ctx_precision"])
        self.assertIsNone(row["sources_match"])

    def test_text_mismatch_is_counted(self):
        row, _ = be.score(self.q, "qasper", True, [self.hit("d.txt", 0, text="khác")],
                          self.done("x", "ANSWERED", []), 1.0, self.files, self.cmap, (1, 1), False)
        self.assertEqual(row["hit_text_mismatch"], 1)
        self.assertFalse(row["sources_match"])

    def test_unanswerable_row_keeps_split_info(self):
        q = {"qid": "u1", "doc_id": "d", "question": "?", "answers": [], "evidence": [], "split": "dev",
             "n_annotators": 2}
        row, _ = be.score(q, "qasper_unanswerable", False, [], self.done(be.e2e.NO_DOC_PHRASE,
                          "INSUFFICIENT_EVIDENCE", []), 1.0, self.files, self.cmap, (1, 1), False)
        self.assertNotIn("f1", row)
        self.assertEqual((row["split"], row["n_annotators"]), ("dev", 2))


class CompareTest(unittest.TestCase):
    def rows(self, f1s, refused_ans, refused_una):
        out = {}
        for i, (f, r) in enumerate(zip(f1s, refused_ans)):
            out[("qasper" if i % 2 else "mlqa", f"a{i}")] = {"answerable": "True", "f1": str(f), "refused": str(r)}
        for i, r in enumerate(refused_una):
            out[("qasper_unanswerable", f"u{i}")] = {"answerable": "False", "refused": str(r)}
        return out

    def test_clear_f1_gain_is_kept(self):
        base = self.rows([0.2] * 40, [False] * 40, [True] * 10 + [False] * 10)
        new = self.rows([0.4] * 40, [False] * 40, [True] * 10 + [False] * 10)
        self.assertEqual(be.compare(base, new)["verdict"], "giữ")

    def test_more_false_refusals_is_dropped_even_with_nr_gain(self):
        base = self.rows([0.2] * 40, [False] * 40, [False] * 20)
        new = self.rows([0.2] * 40, [True] * 20 + [False] * 20, [True] * 20)
        res = be.compare(base, new)
        self.assertTrue(res["worse_significant"]["false_refusal"])
        self.assertEqual(res["verdict"], "bỏ")

    def test_no_change(self):
        base = self.rows([0.2] * 40, [False] * 40, [False] * 20)
        self.assertEqual(be.compare(base, dict(base))["verdict"], "không đổi (không đạt luật giữ)")

    def test_different_question_sets_stop(self):
        base = self.rows([0.2] * 4, [False] * 4, [False] * 2)
        with self.assertRaises(SystemExit):
            be.compare(base, self.rows([0.2] * 3, [False] * 3, [False] * 2))


class SummariseTest(unittest.TestCase):
    def test_ge2_subset_and_error_rows_are_excluded(self):
        rows = [{"dataset": "qasper_unanswerable", "qid": str(i), "answerable": False, "refused": i < 2,
                 "soft_refusal": False, "status": "INSUFFICIENT_EVIDENCE", "gated": 0, "n_chunks": 3,
                 "context_chars": 100, "prompt_tokens": 10, "completion_tokens": 2, "credit_charged": 1,
                 "latency_ms": 100, "wall_seconds": 1.0, "error": "" if i < 3 else "boom",
                 "n_annotators": 2 if i < 1 else 1} for i in range(4)]
        out = {s["set"]: s for s in be.summarise(rows)}
        self.assertEqual(out["qasper_unanswerable"]["n"], 3)
        self.assertAlmostEqual(out["qasper_unanswerable"]["refusal_rate"], 0.6667, places=3)
        self.assertEqual(out["qasper_unanswerable_ge2"]["n"], 1)


class SqlTest(unittest.TestCase):
    def test_dollar_quote_and_uuid_guard(self):
        q = be.dollar_quote("it's $$ fine")
        self.assertTrue(q.startswith("$q") and q.endswith("$") and "it's $$ fine" in q)
        with self.assertRaises(ValueError):
            be.check_uuid("1'; DROP TABLE users; --")

    def test_verify_chunks_detects_difference(self):
        cmap = be.chunk_map({"d": DOC}, CHUNKING)
        good = [["d.txt", str(i), c["md5"]] for i, c in enumerate(cmap["d"])]
        aid = "00000000-0000-0000-0000-000000000001"
        with mock.patch.object(be, "sql", return_value=good):
            be.verify_chunks(aid, ["d"], {"d": "d.txt"}, cmap)
        with mock.patch.object(be, "sql", return_value=good[:-1]):
            with self.assertRaises(RuntimeError):
                be.verify_chunks(aid, ["d"], {"d": "d.txt"}, cmap)


if __name__ == "__main__":
    unittest.main()
