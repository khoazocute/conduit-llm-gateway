"""K3: kiểm k3_index.py không mạng (backend giả). Chạy: python -m unittest test_k3_index"""
import unittest

import eval_rag_product as runner
import k3_index as k


def step(config, name):
    return next(s for s in config["pipeline"] if s["step"] == name)


class ConfigTest(unittest.TestCase):
    def test_codes_share_indexes_and_only_differ_where_intended(self):
        c = k.code_configs()
        self.assertEqual(c["R1"]["chunking"], c["R2"]["chunking"])
        self.assertEqual(c["R3"]["chunking"], c["R4"]["chunking"])
        self.assertTrue(c["R3"]["chunking"]["params"]["metadata_prefix"])
        self.assertNotIn("metadata_prefix", c["R1"]["chunking"]["params"])
        self.assertEqual(step(c["R1"], "retrieve")["params"], {"context_chars": 5000})
        self.assertEqual(step(c["R2"], "retrieve")["params"], {"context_chars": 5000, "bm25": True})
        self.assertEqual(step(c["R4"], "retrieve")["params"],
                         {"context_chars": 5000, "bm25": True, "bm25_metadata": True})
        # Cùng pipeline và chunking với cấu hình mặc định của runner.
        self.assertEqual(c["R1"], runner.default_rag_config("R1") | {"pipeline": c["R1"]["pipeline"]})
        self.assertEqual([s["step"] for s in c["R1"]["pipeline"]],
                         [s["step"] for s in runner.default_rag_config("R1")["pipeline"]])
        for code in c:
            runner.check_config(c[code])

    def test_manifest_points_codes_to_the_agent_of_their_index(self):
        m = k.manifest("http://x/api", {("qasper", "plain"): "A", ("qasper", "meta"): "B", ("mlqa", "plain"): "C"},
                       {"qasper": {"1.txt": "1"}, "mlqa": {"Adele.txt": "Adele"}}, ["plain", "meta"], "dev")
        self.assertEqual(m["datasets"]["qasper"]["agents"], {"R1": "A", "R2": "A", "R3": "B", "R4": "B"})
        self.assertEqual(m["datasets"]["qasper"]["question_mode"], "title+question")
        self.assertEqual(m["datasets"]["mlqa"]["agents"], {"R1": "C", "R2": "C"})
        self.assertNotIn("question_mode", m["datasets"]["mlqa"])
        self.assertEqual(m["datasets"]["mlqa"]["data"], ["data/prepared-k1/mlqa/dev"])
        self.assertEqual(sorted(m["rag_config"]), ["R1", "R2", "R3", "R4"])

    def test_runner_refuses_r3_on_a_plain_index(self):
        docs = {"1": "text"}
        spec = {"files": {"1.txt": "1"}}

        def kb(params):
            return [{"file_name": "1.txt", "status": "ready", "created_at": "t",
                     "chunking_used": {"kb_type": "vector", "requested_method": "structure", "method": "structure",
                                       "params": params}}]

        c = k.code_configs()
        runner.check_knowledge_base(kb(k.INDEXES["meta"]["params"]), spec, docs, c["R3"])
        runner.check_knowledge_base(kb(k.INDEXES["plain"]["params"]), spec, docs, c["R2"])
        with self.assertRaises(runner.Stop):
            runner.check_knowledge_base(kb(k.INDEXES["plain"]["params"]), spec, docs, c["R3"])


class FakeBackend:
    """Kho giả: tệp tải lên ở processing, mỗi lần GET danh sách thì 2 tệp đầu chuyển ready (giống 2 luồng nạp).
    Tệp trong `fail_once` lỗi ở lần nạp đầu."""

    def __init__(self, fail_once=()):
        self.items, self.uploads, self.deleted, self.max_processing = {}, [], [], 0
        self.fail_once = set(fail_once)

    def json(self, method, path, payload=None):
        if method == "GET":
            done = 0
            for item in self.items.values():
                if item["status"] == "processing" and done < 2:
                    failed = item["file_name"] in self.fail_once
                    self.fail_once.discard(item["file_name"])
                    item["status"] = "failed" if failed else "ready"
                    done += 1
            return [dict(i) for i in self.items.values()]
        if method == "DELETE":
            kb_id = path.rsplit("/", 1)[1]
            self.deleted.append(self.items.pop(kb_id)["file_name"])
            return None
        raise AssertionError(method)

    def upload(self, agent_id, path):
        kb_id = f"kb{len(self.uploads)}"
        self.uploads.append(path.name)
        self.items[kb_id] = {"id": kb_id, "file_name": path.name, "status": "processing",
                             "chunking_used": {"requested_method": "structure",
                                               "params": dict(k.INDEXES["plain"]["params"])}}
        self.max_processing = max(self.max_processing,
                                  sum(1 for i in self.items.values() if i["status"] == "processing"))
        return self.items[kb_id]


class IndexFilesTest(unittest.TestCase):
    def setUp(self):
        self.files = {f"{n}.txt": str(n) for n in range(9)}

    def test_uploads_are_throttled_and_failed_files_are_uploaded_again(self):
        fake = FakeBackend(fail_once={"3.txt"})
        k.index_files(fake, "A", "qasper", "plain", self.files, in_flight=4, retries=2, poll=0)
        self.assertLessEqual(fake.max_processing, 4)
        self.assertEqual(fake.deleted, ["3.txt"])
        self.assertEqual(sorted(fake.uploads), sorted(list(self.files) + ["3.txt"]))
        self.assertTrue(all(i["status"] == "ready" for i in fake.items.values()))

    def test_a_file_outside_the_corpus_or_indexed_differently_stops_the_run(self):
        fake = FakeBackend()
        fake.items["x"] = {"id": "x", "file_name": "other.txt", "status": "ready", "chunking_used": {}}
        with self.assertRaises(k.Stop):
            k.index_files(fake, "A", "qasper", "plain", self.files, 4, 2, 0)
        fake = FakeBackend()
        fake.items["y"] = {"id": "y", "file_name": "1.txt", "status": "ready",
                           "chunking_used": {"requested_method": "structure", "params": {"chunk_size": 1000}}}
        with self.assertRaises(k.Stop):
            k.index_files(fake, "A", "qasper", "plain", self.files, 4, 2, 0)

    def test_a_file_that_keeps_failing_stops_the_run(self):
        class AlwaysFail(FakeBackend):
            def json(self, method, path, payload=None):
                if method == "GET":
                    for item in self.items.values():
                        item["status"] = "failed"
                    return [dict(i) for i in self.items.values()]
                return super().json(method, path, payload)

        with self.assertRaises(k.Stop):
            k.index_files(AlwaysFail(), "A", "qasper", "plain", {"1.txt": "1"}, 4, 1, 0)


if __name__ == "__main__":
    unittest.main()
