"""Test offline cho phân tích phụ, module chấm, preflight và các sửa đổi của runner H3. Không mạng.
Chạy: python -m unittest test_h3_quality"""
import csv
import json
import unittest
from unittest import mock

import eval_rag_product as p
import h3_preflight as pre
import rag_judge as j
import rag_secondary as s
from test_eval_rag_product import Fixture


class SecondaryTest(unittest.TestCase):
    def test_content_refusal_looks_at_the_first_clause_only(self):
        for text in ("Tài liệu không có thông tin này.", "The excerpts do not provide a definition. However, x.",
                     "Tài liệu không nêu rõ hai bộ tộc.", ""):
            self.assertTrue(s.content_refused(text), text)
        for text in ("Không, con đực khác không tham gia.", "Không có khóa quốc hội nào làm được việc đó.",
                     "Tài liệu chỉ nêu rằng có ảnh hưởng, nhưng không cung cấp chi tiết.", "405,5 kg."):
            self.assertFalse(s.content_refused(text), text)

    def test_mismatch_and_failures_are_separate(self):
        got = s.answer_metrics(True, 1, "Khổng lồ.", 1.0)
        self.assertEqual((1, 1, 0, 0), (got["status_content_mismatch"], got["generation_failure"],
                                        got["retrieval_failure"], got["suspected_unsupported_answer"]))
        self.assertEqual(1, s.answer_metrics(True, 0, "x", 0.0)["suspected_unsupported_answer"])
        self.assertEqual(0, s.answer_metrics(False, 0, "Tài liệu không có thông tin này.", None)
                         ["suspected_unsupported_answer"])
        self.assertNotIn("generation_failure", s.answer_metrics(True, 0, "x", None))

    def test_ranks_and_document_hits(self):
        q = {"doc_id": "d", "evidence": [{"start": 10, "end": 20}]}
        spans = [("x", 0, 10, 10), ("d", 0, 10, 10), ("d", 10, 20, 10)]
        got = s.retrieval_metrics(q, spans, spans)
        self.assertEqual((0, 1, 3, 0.6667), (got["gold_document_hit_at_1"], got["gold_document_hit_at_5"],
                                             got["evidence_rank"], got["gold_doc_share"]))
        self.assertEqual({}, s.retrieval_metrics(q, [None], []))


class RunnerChangesTest(Fixture):
    def test_original_config_is_restored_even_when_the_run_stops(self):
        backend = self.backend()
        backend.configs["a1"] = {"mine": True}
        self.run_mock(backend, p.Store(":memory:"), codes=("R0", "R1"), guard=p.Guard(4, 1.0))
        self.assertEqual({"a1": {"mine": True}}, backend.configs)    # a0 không có cấu hình -> xóa lại

    def test_pre_gate_is_asked_again_only_for_gated_questions(self):
        backend, calls = self.backend(), []
        real = backend.retrieval_test

        def gated(agent, question):
            on = any(x["step"] == "filter_relevance" and x["enabled"] for x in backend.configs[agent]["pipeline"])
            calls.append((question, on))
            return [] if on and "library" in question else real(agent, question)

        with mock.patch.object(backend, "retrieval_test", gated), \
                mock.patch.object(backend, "send", side_effect=p.ApiError(200, "x")):
            self.run_mock(backend, p.Store(":memory:"), codes=("R1",))
        self.assertEqual([("When is the library?", False)], [c for c in calls if not c[1]])
        self.assertEqual(4, len(calls))

    def test_empty_retrieval_is_an_error_not_a_refusal(self):
        backend = self.backend()
        with mock.patch.object(backend, "retrieval_test", return_value=[]):
            _, rows, _ = self.run_mock(backend, p.Store(":memory:"), codes=("R1",))
        self.assertEqual({"empty_retrieval"}, {r["error"] for r in rows})
        self.assertEqual(0, backend.sent)

    def test_title_mode_keeps_the_original_question(self):
        with open(self.dir / "docs.jsonl", "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"doc_id": "d1", "text": "# Fees Paper\ntext"}) + "\n")
        q = p.load_dataset({"data": [str(self.dir)], "question_mode": "title+question"})["questions"][0]
        self.assertEqual(("Fees Paper How much is tuition per term?", "How much is tuition per term?"),
                         (q["question"], q["original_question"]))

    def test_r5_short_form(self):
        cfg = p.rag_config_for({"rag_config": {"R5": {"mlqa": {"chunk_size": 300}}}}, "mlqa", "R5")
        self.assertEqual(300, cfg["chunking"]["params"]["chunk_size"])
        self.assertEqual({"gate_only": True}, p.enabled(cfg, "filter_relevance")["params"])
        off = p.r5_config({"chunk_size": 1000, "disable": ["filter_relevance"]})
        self.assertIsNone(p.enabled(off, "web_search"))
        for bad in ({"chunk_size": 700}, {"chunk_size": 500, "top_n": 1}):
            with self.assertRaises(p.Stop):
                p.r5_config(bad)

    def test_secondary_table_is_written_and_main_columns_unchanged(self):
        _, rows, _ = self.run_mock(self.backend(), p.Store(":memory:"))
        self.assertEqual(1, rows[0]["gold_document_hit_at_1"])
        self.assertIn("status_content_mismatch", rows[0])
        p.write_outputs(self.dir, "mock", {})
        text = (self.dir / "tables.md").read_text(encoding="utf-8")
        self.assertIn("Phân tích phụ", text)
        self.assertEqual(9, len(p.COLUMNS))


class JudgeTest(Fixture):
    def setUp(self):
        super().setUp()
        self.run_mock(self.backend(), p.Store(":memory:"))

    def test_correctness_sees_golds_not_evidence_and_faithfulness_the_reverse(self):
        items = j.load_items(self.dir)
        jobs = {(k, i): m[0]["content"] for i, k, m in j.jobs_for(items)}
        self.assertIn("ten million", jobs["correctness", 0].split("<references>")[1])
        self.assertNotIn("<evidence>", jobs["correctness", 0])
        self.assertNotIn("<references>", jobs["faithfulness", 0])
        self.assertNotIn(("correctness", 2), jobs)    # câu không có đáp án

    def test_same_questions_are_sampled_for_every_config(self):
        picked = j.sample(j.load_items(self.dir), 2)
        by = {c: {i["qid"] for i in picked if i["config"] == c} for c in ("R0", "R1")}
        self.assertEqual(by["R0"], by["R1"])
        self.assertEqual(2, len(by["R0"]))

    def test_mock_and_count_never_call_and_template_is_blind(self):
        with mock.patch.object(j.e.urllib.request, "urlopen", side_effect=AssertionError("network")):
            j.main(["count", "--run", str(self.dir), "--cache", str(self.dir / "c.sqlite")])
            j.main(["mock", "--run", str(self.dir)])
        with open(self.dir / "judge-mock" / "validation_template.csv", encoding="utf-8") as fh:
            header = next(csv.reader(fh))
        self.assertNotIn("config", header)
        with self.assertRaises(SystemExit):
            j.main(["real", "--run", str(self.dir)])

    def test_kappa(self):
        self.assertAlmostEqual(1.0, j.cohen_kappa(list("aabb"), list("aabb")))
        self.assertAlmostEqual(0.0, j.cohen_kappa(list("aabb"), list("abab")))
        self.assertIsNone(j.cohen_kappa(["a"], ["a"]))


class PreflightTest(Fixture):
    config = "  - model_name: gpt-4o-mini\n  fallbacks:\n    - conduit-pool: [\"claude-haiku\"]\n"

    def test_static_flags_bad_url_qasper_mode_and_missing_agent(self):
        self.manifest["api"] = "http://localhost:8080"
        failed = {n for st, n, _ in pre.static_checks(self.manifest, ["qasper"], ["R1"], self.config) if st == pre.FAIL}
        self.assertEqual({"URL backend", "Giao thức Qasper", "qasper R1: agent"}, failed)

    def test_live_checks_only_read(self):
        backend, mock_backend = mock.MagicMock(), self.backend()
        seen = []

        def call(role, method, path, *a):
            seen.append(method)
            if path.startswith("/purchases"):
                return json.dumps({"items": [{"agent": {"id": "a1"}}]}).encode()
            if path == "/wallet":
                return json.dumps({"balance": 10 ** 9}).encode()
            return json.dumps({"status": "published", "items": []}).encode()

        backend._call.side_effect = call
        mock_backend.configs["a1"] = p.default_rag_config("R1")
        backend.knowledge_base.side_effect = mock_backend.knowledge_base
        backend.get_config.side_effect = mock_backend.get_config
        out = pre.live_checks(self.manifest, ["qasper"], ["R1"], backend, fetch=lambda url, token=None: {"status": "ok"})
        self.assertEqual([], [x for x in out if x[0] == pre.FAIL])
        self.assertEqual({"GET"}, set(seen))
        backend.retrieval_test.assert_not_called()
        backend.send.assert_not_called()
        backend.put_config.assert_not_called()


if __name__ == "__main__":
    unittest.main()
