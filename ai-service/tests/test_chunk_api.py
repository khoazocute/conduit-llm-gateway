"""TASK-75: điểm vào chung chunk() và hai endpoint /chunk, /chunk-embed nhận method/params.

Không gọi mạng: `main.embed` (gọi LiteLLM) được thay bằng hàm giả.
"""

import json
import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

import main
from chunking import METHOD_PARAMS, chunk, normalize
from ingest import EMBEDDING_DIMENSIONS

TOKEN = "test-token"

DOC = (
    "# Giới thiệu\n" + "RAG truy hồi tài liệu trước khi trả lời câu hỏi. " * 8 + "\n\n"
    "# Chi phí\n" + "Embedding có giá rất thấp so với gọi mô hình ngôn ngữ. " * 8 + "\n"
)


def fake_embed(texts, **kwargs):
    """Thay ingest.embed: vector 1536 chiều phụ thuộc nội dung, 1 token mỗi đầu vào."""
    vectors = []
    for t in texts:
        v = [0.0] * EMBEDDING_DIMENSIONS
        v[0] = float(t.count("RAG"))
        # Trọng số khác nhau để hai khoảng cách quanh chỗ đổi chủ đề không bằng nhau tuyệt đối
        # (bằng nhau thì ngưỡng phân vị 95 trùng đỉnh và quy tắc "> ngưỡng" không cắt).
        v[1] = 2.0 * t.count("Embedding")
        v[2] = 1.0
        vectors.append(v)
    return vectors, len(texts)


class ChunkDispatchTest(unittest.TestCase):
    def test_each_method_is_dispatched(self):
        for method in METHOD_PARAMS:
            with self.subTest(method=method):
                embed_fn = (lambda texts: fake_embed(texts)[0]) if method == "semantic" else None
                chunks = chunk(DOC, method, {}, embed_fn=embed_fn)
                self.assertTrue(chunks)
                self.assertTrue(all(c.method == method for c in chunks))
                norm = normalize(DOC)
                self.assertTrue(all(norm[c.start_char:c.end_char] == c.text for c in chunks))

    def test_default_is_fixed(self):
        self.assertEqual(chunk("Xin chào.")[0].method, "fixed")

    def test_params_are_passed(self):
        small = chunk(DOC, "recursive", {"size": 200, "overlap": 0})
        self.assertTrue(all(len(c.text) <= 200 for c in small))
        self.assertGreater(len(small), len(chunk(DOC, "recursive", {"size": 1000, "overlap": 0})))

    def test_integral_float_is_accepted(self):
        self.assertTrue(chunk(DOC, "fixed", {"size": 300.0, "overlap": 50}))

    def test_defaults_scale_down_when_only_size_is_given(self):
        # Form của backend cho chunk_size từ 100: chỉ gửi kích thước thì overlap/min_size mặc định
        # phải co theo, không được làm hỏng lúc nạp tài liệu.
        embed_fn = lambda texts: fake_embed(texts)[0]  # noqa: E731
        cases = [("fixed", {"size": 200}, 200), ("recursive", {"size": 100}, 100),
                 ("structure", {"size": 150, "overlap": 0}, 150), ("structure", {"size": 120}, 120),
                 ("semantic", {"max_size": 150}, 150)]
        for method, params, limit in cases:
            with self.subTest(method=method, params=params):
                chunks = chunk(DOC, method, params, embed_fn=embed_fn)
                self.assertTrue(chunks)
                self.assertTrue(all(len(c.text) <= limit for c in chunks))

    def test_scaled_defaults_values_and_untouched_defaults(self):
        from chunking import _scale_defaults
        p = {"size": 200}
        _scale_defaults("fixed", p)
        self.assertEqual(p, {"size": 200, "overlap": 0})  # mặc định overlap 0 (TASK-76)
        p = {"size": 1000}
        _scale_defaults("structure", p)
        self.assertEqual(p, {"size": 1000, "overlap": 0, "min_size": 200})  # kích thước lớn: giữ mặc định
        p = {}
        _scale_defaults("recursive", p)
        self.assertEqual(p, {})  # không gửi kích thước: không đụng gì
        p = {"size": 200, "overlap": 30}
        _scale_defaults("fixed", p)
        self.assertEqual(p["overlap"], 30)  # giá trị tường minh giữ nguyên

    def test_rejected_inputs(self):
        cases = [
            ("agentic", {}),                               # phương pháp không có
            ("fixed", {"min_size": 10}),                   # tham số không thuộc phương pháp
            ("fixed", {"size": "1000"}),                   # sai kiểu
            ("fixed", {"size": True}),                     # bool không phải số
            ("fixed", {"size": 300.5}),                    # không nguyên
            ("recursive", {"size": 9000, "overlap": 100}),  # vượt trần 8.000 ký tự
            ("semantic", {"max_size": 9000}),
            ("fixed", {"size": 100, "overlap": 80}),       # lỗi từ chính chunker
            ("semantic", {}),                              # thiếu embed_fn
        ]
        for method, params in cases:
            with self.subTest(method=method, params=params):
                with self.assertRaises(ValueError):
                    chunk(DOC, method, params)


class EndpointTestBase(unittest.TestCase):
    path = ""

    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"AI_SERVICE_TOKEN": TOKEN, "CHUNK_SIZE": "300",
                                               "CHUNK_OVERLAP": "50", "MAX_CHUNKS": "50"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(main.app)

    def post(self, method=None, params=None, token=TOKEN, name="doc.txt", data=DOC.encode()):
        form = {}
        if method is not None:
            form["method"] = method
        if params is not None:
            form["params"] = params if isinstance(params, str) else json.dumps(params)
        headers = {"X-Internal-Token": token} if token is not None else {}
        return self.client.post(self.path, files={"file": (name, data)}, data=form, headers=headers)


class ChunkEndpointTest(EndpointTestBase):
    path = "/chunk"

    def test_token_required(self):
        with mock.patch.object(main, "embed") as fake:
            self.assertEqual(self.post(token=None).status_code, 401)
            self.assertEqual(self.post(token="wrong").status_code, 401)
            fake.assert_not_called()

    def test_default_is_fixed_with_env_sizes_and_no_embedding(self):
        with mock.patch.object(main, "embed") as fake:
            r = self.post()
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual((body["source"], body["method"], body["params"]),
                         ("doc.txt", "fixed", {"size": 300, "overlap": 50}))
        self.assertEqual(body["chunking_prompt_tokens"], 0)
        self.assertTrue(all(len(c["text"]) <= 300 for c in body["chunks"]))
        self.assertTrue(all("embedding" not in c for c in body["chunks"]))
        fake.assert_not_called()

    def test_structure_returns_offsets_and_headings(self):
        r = self.post("structure", {"size": 1000, "overlap": 100, "min_size": 0})
        self.assertEqual(r.status_code, 200)
        chunks = r.json()["chunks"]
        norm = normalize(DOC)
        self.assertEqual([c["metadata"]["heading"] for c in chunks], ["Giới thiệu", "Chi phí"])
        for c in chunks:
            self.assertEqual(norm[c["start_char"]:c["end_char"]], c["text"])
            self.assertEqual(c["method"], "structure")

    def test_semantic_uses_embedding_and_reports_tokens(self):
        with mock.patch.object(main, "embed", side_effect=fake_embed) as fake:
            r = self.post("semantic", {"min_size": 0})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(fake.call_count, 1)  # một lượt cho mọi cửa sổ câu
        self.assertEqual(body["chunking_prompt_tokens"], 18)  # 16 câu + 2 dòng tiêu đề = 18 cửa sổ
        self.assertEqual(len(body["chunks"]), 2)  # cắt đúng chỗ đổi chủ đề

    def test_semantic_windows_are_sent_in_batches(self):
        with mock.patch.dict(os.environ, {"EMBED_BATCH_SIZE": "5"}):
            with mock.patch.object(main, "embed", side_effect=fake_embed) as fake:
                r = self.post("semantic", {})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(fake.call_count, 4)  # 18 cửa sổ / lô 5 = 4 lượt
        self.assertTrue(all(len(call.args[0]) <= 5 for call in fake.call_args_list))

    def test_invalid_method_or_params_is_422_without_embedding(self):
        with mock.patch.object(main, "embed") as fake:
            for method, params in [("agentic", None), ("fixed", "not json"), ("fixed", "[1, 2]"),
                                   ("fixed", {"size": 100, "overlap": 90}), ("recursive", {"foo": 1})]:
                with self.subTest(method=method, params=params):
                    self.assertEqual(self.post(method, params).status_code, 422)
            fake.assert_not_called()

    def test_text_over_the_character_limit_is_rejected_before_any_embedding(self):
        with mock.patch.dict(os.environ, {"MAX_TEXT_CHARS": "100"}), mock.patch.object(main, "embed") as fake:
            r = self.client.post("/chunk-embed", files={"file": ("a.txt", ("word. " * 100).encode())},
                                 data={"method": "semantic"}, headers={"X-Internal-Token": TOKEN})
            fake.assert_not_called()
        self.assertEqual(r.status_code, 422)
        self.assertIn("characters", r.json()["detail"])

    def test_semantic_file_certain_to_exceed_the_chunk_limit_is_rejected_before_any_embedding(self):
        with mock.patch.dict(os.environ, {"MAX_CHUNKS": "2"}), mock.patch.object(main, "embed") as fake:
            r = self.client.post("/chunk-embed", files={"file": ("a.txt", ("Cau nay dai. " * 100).encode())},
                                 data={"method": "semantic", "params": '{"max_size": 200}'},
                                 headers={"X-Internal-Token": TOKEN})
            fake.assert_not_called()
        self.assertEqual(r.status_code, 422)
        self.assertIn("at least", r.json()["detail"])

    def test_more_than_200_small_chunks_are_accepted_whole(self):
        def fake_embed(texts, **kwargs):
            return [[0.5] * EMBEDDING_DIMENSIONS for _ in texts], 1

        text = "word " * 15000  # 75.000 ký tự, khoảng 250 đoạn 300 ký tự
        # Lớp test đặt MAX_CHUNKS = 50; ở đây kiểm đúng giá trị mặc định mới (1000).
        with mock.patch.dict(os.environ, {"MAX_CHUNKS": "1000"}), \
                mock.patch.object(main, "embed", side_effect=fake_embed):
            r = self.client.post("/chunk-embed", files={"file": ("a.txt", text.encode())},
                                 data={"method": "structure", "params": '{"size": 300}'},
                                 headers={"X-Internal-Token": TOKEN})
        self.assertEqual(r.status_code, 200, r.text)
        chunks = r.json()["chunks"]
        self.assertGreater(len(chunks), 200)
        self.assertGreaterEqual(sum(c["text"].count("word") for c in chunks), 15000)  # không mất chữ nào

    def _post_exact_chunks(self, count, path="/chunk-embed", extra=None):
        """Văn bản không có khoảng trắng bị cắt cứng mỗi 100 ký tự, nên số đoạn đúng bằng `count`."""
        text = "x" * (100 * count)
        params = {"size": 100, "overlap": 0}
        self.assertEqual(len(chunk(text, "fixed", params)), count)
        data = {"method": "fixed", "params": json.dumps(params), **(extra or {})}
        return self.client.post(path, files={"file": ("a.txt", text.encode())}, data=data,
                                headers={"X-Internal-Token": TOKEN})

    def test_default_chunk_limit_accepts_200_and_1000_whole_and_rejects_1001_before_embedding(self):
        def fake_embed(texts, **kwargs):
            return [[0.5] * EMBEDDING_DIMENSIONS for _ in texts], 1

        environment = {k: v for k, v in os.environ.items() if k != "MAX_CHUNKS"}  # dùng đúng giá trị mặc định
        with mock.patch.dict(os.environ, environment, clear=True):
            for count in (200, 1000):
                with mock.patch.object(main, "embed", side_effect=fake_embed):
                    r = self._post_exact_chunks(count)
                self.assertEqual(r.status_code, 200, r.text)
                self.assertEqual(len(r.json()["chunks"]), count)
            with mock.patch.object(main, "embed") as fake:
                r = self._post_exact_chunks(1001)
                fake.assert_not_called()
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"], "File produces 1001 chunks, limit is 1000")

    def test_graph_limit_rejects_101_chunks_before_any_extraction(self):
        # Lớp test đặt MAX_CHUNKS = 50; giới hạn đồ thị là số nhỏ hơn trong hai giá trị, nên đặt lại mặc định.
        with mock.patch.dict(os.environ, {"MAX_CHUNKS": "1000", "MAX_GRAPH_CHUNKS": "100"}), \
                mock.patch.object(main, "extract_graph") as extract:
            r = self._post_exact_chunks(101, path="/graph/ingest", extra={
                "agent_id": "11111111-1111-1111-1111-111111111111",
                "knowledge_base_id": "22222222-2222-2222-2222-222222222222"})
            extract.assert_not_called()
        self.assertEqual(r.status_code, 422)
        self.assertIn("graph limit is 100", r.json()["detail"])

    def test_too_many_chunks_is_422(self):
        with mock.patch.dict(os.environ, {"MAX_CHUNKS": "2"}):
            r = self.post("fixed", {"size": 200, "overlap": 0})
        self.assertEqual(r.status_code, 422)
        self.assertIn("limit is 2", r.json()["detail"])


class ChunkEmbedEndpointMethodTest(EndpointTestBase):
    path = "/chunk-embed"

    def test_backward_compatible_without_method(self):
        with mock.patch.object(main, "embed", side_effect=fake_embed) as fake:
            r = self.post()
        self.assertEqual(r.status_code, 200)
        body = r.json()
        fake.assert_called_once()  # chỉ embedding đoạn
        self.assertEqual(body["method"], "fixed")
        for i, c in enumerate(body["chunks"]):
            # Ba trường backend Java đang đọc (ChunkEmbeddingResult.Chunk) giữ nguyên.
            self.assertEqual(c["index"], i)
            self.assertIsInstance(c["text"], str)
            self.assertEqual(len(c["embedding"]), EMBEDDING_DIMENSIONS)

    def test_method_is_applied_before_embedding(self):
        with mock.patch.object(main, "embed", side_effect=fake_embed) as fake:
            r = self.post("recursive", {"size": 200, "overlap": 0})
        self.assertEqual(r.status_code, 200)
        chunks = r.json()["chunks"]
        self.assertTrue(all(c["method"] == "recursive" and len(c["text"]) <= 200 for c in chunks))
        self.assertEqual(fake.call_args.args[0], [c["text"] for c in chunks])

    def test_semantic_embeds_windows_then_chunks(self):
        with mock.patch.object(main, "embed", side_effect=fake_embed) as fake:
            r = self.post("semantic", {"min_size": 0})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(fake.call_count, 2)  # 1 lượt cửa sổ câu + 1 lượt các đoạn
        self.assertEqual(body["chunking_prompt_tokens"], 18)
        self.assertEqual(body["prompt_tokens"], len(body["chunks"]))

    def test_invalid_method_never_embeds(self):
        with mock.patch.object(main, "embed") as fake:
            self.assertEqual(self.post("agentic").status_code, 422)
            fake.assert_not_called()

    def test_auto_picks_structure_for_document_with_headings(self):
        # K4: 3 tiêu đề phủ gần hết văn bản -> structure; method giữ giá trị yêu cầu, method_used là chunker thật.
        doc = DOC + "# Kết luận\n" + "RAG phù hợp cho tài liệu nội bộ. " * 8
        with mock.patch.object(main, "embed", side_effect=fake_embed):
            r = self.post("auto", {"size": 1000, "overlap": 0}, data=doc.encode())
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual((body["method"], body["method_used"]), ("auto", "structure"))
        self.assertEqual([c["metadata"]["heading"] for c in body["chunks"]], ["Giới thiệu", "Chi phí", "Kết luận"])
        self.assertTrue(all(c["method"] == "structure" for c in body["chunks"]))

    def test_auto_falls_back_to_fixed_with_env_sizes(self):
        # DOC chỉ có 2 tiêu đề -> mặc định fixed; không gửi tham số thì dùng CHUNK_SIZE/CHUNK_OVERLAP như cũ.
        with mock.patch.object(main, "embed", side_effect=fake_embed):
            r = self.post("auto", {})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual((body["method_used"], body["params"]), ("fixed", {"size": 300, "overlap": 50}))
        self.assertTrue(all(c["method"] == "fixed" and len(c["text"]) <= 300 for c in body["chunks"]))

    def test_auto_rejects_params_of_one_method_only(self):
        with mock.patch.object(main, "embed") as fake:
            for params in ({"min_size": 100}, {"breakpoint_percentile": 90}, "not json"):
                with self.subTest(params=params):
                    self.assertEqual(self.post("auto", params).status_code, 422)
            fake.assert_not_called()

    def test_chunks_are_embedded_in_byte_limited_batches(self):
        # Lỗi thật 02/12: gửi mọi đoạn trong 1 request -> OpenAI 400 "max 300000 tokens per request"
        # (OpenAI ước token = byte UTF-8 / 4). Nay chia lô theo byte, giữ đúng thứ tự vector.
        with mock.patch.dict(os.environ, {"EMBED_BATCH_BYTES": "500"}):
            with mock.patch.object(main, "embed", side_effect=fake_embed) as fake:
                r = self.post("recursive", {"size": 200, "overlap": 0})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        sent = [t for call in fake.call_args_list for t in call.args[0]]
        self.assertGreater(fake.call_count, 1)
        self.assertTrue(all(sum(len(t.encode()) for t in call.args[0]) <= 500 for call in fake.call_args_list))
        self.assertEqual(sent, [c["text"] for c in body["chunks"]])
        for c in body["chunks"]:  # vector đúng của đoạn đó (fake_embed: v[0] = số lần "RAG")
            self.assertEqual(c["embedding"][0], float(c["text"].count("RAG")))
        self.assertEqual(body["prompt_tokens"], len(body["chunks"]))

    def test_chunks_are_embedded_in_count_limited_batches(self):
        with mock.patch.dict(os.environ, {"EMBED_BATCH_SIZE": "2"}):
            with mock.patch.object(main, "embed", side_effect=fake_embed) as fake:
                r = self.post("recursive", {"size": 200, "overlap": 0})
        self.assertEqual(r.status_code, 200)
        n = len(r.json()["chunks"])
        self.assertEqual(fake.call_count, (n + 1) // 2)
        self.assertTrue(all(len(call.args[0]) <= 2 for call in fake.call_args_list))

    def test_prompt_tokens_unknown_if_any_batch_lacks_usage(self):
        replies = iter([(None, None), (None, 3)])

        def partial_usage(texts, **kwargs):
            vectors, _ = fake_embed(texts)
            return vectors, next(replies)[1]

        with mock.patch.dict(os.environ, {"EMBED_BATCH_SIZE": "1"}):
            with mock.patch.object(main, "embed", side_effect=partial_usage):
                r = self.post("fixed", {"size": 1000, "overlap": 0},
                              data=("Câu một. " * 100 + "\n\n" + "Câu hai. " * 100).encode())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()["chunks"]), 2)
        self.assertIsNone(r.json()["prompt_tokens"])


class BatchesTest(unittest.TestCase):
    def test_counts_utf8_bytes_not_characters(self):
        text = "ệ" * 100  # 100 ký tự, 300 byte
        with mock.patch.dict(os.environ, {"EMBED_BATCH_BYTES": "500", "EMBED_BATCH_SIZE": "2048"}):
            self.assertEqual([len(b) for b in main._batches([text] * 3)], [1, 1, 1])

    def test_oversized_text_goes_alone_and_order_is_kept(self):
        texts = ["a" * 10, "b" * 900, "c" * 10, "d" * 10]
        with mock.patch.dict(os.environ, {"EMBED_BATCH_BYTES": "500", "EMBED_BATCH_SIZE": "2048"}):
            batches = main._batches(texts)
        self.assertEqual(batches, [["a" * 10], ["b" * 900], ["c" * 10, "d" * 10]])

    def test_default_limits(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("EMBED_BATCH_BYTES", None)
            os.environ.pop("EMBED_BATCH_SIZE", None)
            batches = main._batches(["x" * 1000] * 1500)  # 1,5 MB -> 600.000 byte/lô
        self.assertEqual([len(b) for b in batches], [600, 600, 300])


if __name__ == "__main__":
    unittest.main()
