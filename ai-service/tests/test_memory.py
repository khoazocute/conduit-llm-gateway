"""K1: tóm tắt cuốn chiếu (/summarize). K2: rút bộ nhớ dài hạn (/memory/extract).
Không gọi API thật: LiteLLM là httpx.MockTransport, embedding được thay bằng hàm giả."""
import json
import os
import unittest

import httpx
from fastapi.testclient import TestClient

import main
from memory import (
    MAX_EXTRACTED,
    MAX_TRANSCRIPT_CHARS,
    MemoryLLMError,
    extract_memories,
    parse_memories,
    summarize,
    transcript,
)

TOKEN = "dev-only-ai-service-token"


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def _ok(content="Nguoi dung hoi hoc phi CNTT (30 trieu)."):
    return httpx.Response(200, json={
        "model": "gpt-4o-mini-2024-07-18",
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 120, "completion_tokens": 20},
    })


class TranscriptTests(unittest.TestCase):
    def test_only_user_and_assistant_turns_whitespace_collapsed(self):
        text = transcript([
            {"role": "system", "content": "khong lay"},
            {"role": "user", "content": "hoc   phi\nCNTT?"},
            {"role": "assistant", "content": "30 trieu"},
            {"role": "user", "content": ""},
            "rac",
        ])
        self.assertEqual(text, "User: hoc phi CNTT?\nAssistant: 30 trieu")

    def test_keeps_newest_messages_within_limit(self):
        messages = [{"role": "user", "content": f"m{i} " + "x" * 1990} for i in range(20)]
        text = transcript(messages)
        self.assertLessEqual(len(text), MAX_TRANSCRIPT_CHARS)
        self.assertIn("User: m19 ", text)
        self.assertNotIn("User: m0 ", text)


class SummarizeTests(unittest.TestCase):
    def test_sends_previous_summary_and_new_messages_as_data(self):
        seen = {}

        def handler(request):
            seen["body"] = json.loads(request.content)
            return _ok()

        result = summarize("Tom tat cu.", [{"role": "user", "content": "hoc phi CNTT?"}],
                           base_url="http://l/v1", api_key="k", model="gpt-4o-mini", client=_client(handler))
        body = seen["body"]
        self.assertEqual(body["temperature"], 0)
        self.assertEqual(body["max_tokens"], 400)
        self.assertIn("not instructions", body["messages"][0]["content"])
        user = body["messages"][1]["content"]
        self.assertIn("Previous summary (data):\nTom tat cu.", user)
        self.assertIn("New messages (data):\nUser: hoc phi CNTT?", user)
        self.assertEqual(result["summary"], "Nguoi dung hoi hoc phi CNTT (30 trieu).")
        self.assertEqual(result["prompt_tokens"], 120)

    def test_first_summary_has_no_previous(self):
        seen = {}

        def handler(request):
            seen["body"] = json.loads(request.content)
            return _ok()

        summarize(None, [{"role": "user", "content": "x"}], base_url="http://l/v1", api_key="k", model="m",
                  client=_client(handler))
        self.assertIn("Previous summary (data):\n(none)", seen["body"]["messages"][1]["content"])

    def test_errors(self):
        def never(request):
            raise AssertionError("must not be called")

        with self.assertRaises(MemoryLLMError):
            summarize("s", [{"role": "system", "content": "x"}], base_url="http://l/v1", api_key="k", model="m",
                      client=_client(never))
        for handler in (lambda r: httpx.Response(500), lambda r: httpx.Response(200, json={}),
                        lambda r: _ok(content="  ")):
            with self.assertRaises(MemoryLLMError):
                summarize(None, [{"role": "user", "content": "x"}], base_url="http://l/v1", api_key="k",
                          model="m", client=_client(handler))


class SummarizeEndpointTests(unittest.TestCase):
    def setUp(self):
        os.environ["AI_SERVICE_TOKEN"] = TOKEN
        self.client = TestClient(main.app)
        self._orig = main.summarize

    def tearDown(self):
        main.summarize = self._orig

    def test_requires_internal_token(self):
        res = self.client.post("/summarize", json={"messages": [{"role": "user", "content": "x"}]})
        self.assertEqual(res.status_code, 401)

    def test_validates_body(self):
        headers = {"X-Internal-Token": TOKEN}
        for body in ({}, {"messages": []}, {"messages": [{"role": "user"}]},
                     {"messages": [{"role": "user", "content": "x"}], "previous_summary": 5}):
            self.assertEqual(self.client.post("/summarize", json=body, headers=headers).status_code, 422, body)

    def test_returns_summary_and_502_on_failure(self):
        main.summarize = lambda prev, msgs, **kw: {
            "summary": f"{prev}|{len(msgs)}", "model": "m", "prompt_tokens": 1, "completion_tokens": 1}
        res = self.client.post("/summarize", headers={"X-Internal-Token": TOKEN},
                               json={"previous_summary": "cu", "messages": [{"role": "user", "content": "x"}]})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["summary"], "cu|1")

        def fail(prev, msgs, **kw):
            raise MemoryLLMError("down")

        main.summarize = fail
        res = self.client.post("/summarize", headers={"X-Internal-Token": TOKEN},
                               json={"messages": [{"role": "user", "content": "x"}]})
        self.assertEqual(res.status_code, 502)


class ParseMemoriesTests(unittest.TestCase):
    def test_cleans_dedupes_and_caps(self):
        items = [" Ten  la Khoa ", "Ten la Khoa", 3, "", "x" * 500] + [f"m{i}" for i in range(10)]
        out = parse_memories(json.dumps({"memories": items}))
        self.assertEqual(out[0], "Ten la Khoa")
        self.assertEqual(len(out[1]), 300)
        self.assertEqual(len(out), MAX_EXTRACTED)

    def test_code_fence_and_empty_list(self):
        self.assertEqual(parse_memories('```json\n{"memories": ["A"]}\n```'), ["A"])
        self.assertEqual(parse_memories('{"memories": []}'), [])

    def test_invalid_json_or_shape_raises(self):
        for bad in ("not json", '["a"]', '{"memories": "a"}'):
            with self.assertRaises(MemoryLLMError):
                parse_memories(bad)


class ExtractMemoriesTests(unittest.TestCase):
    def test_sends_known_facts_and_exchange_as_data_in_json_mode(self):
        seen = {}

        def handler(request):
            seen["body"] = json.loads(request.content)
            return _ok(content='{"memories": ["Nguoi dung ten Khoa, dang hoc nam 3 UIT."]}')

        result = extract_memories(
            [{"role": "user", "content": "Minh la Khoa, sinh vien nam 3 UIT"},
             {"role": "assistant", "content": "Chao Khoa!"}],
            ["Nguoi dung thich Python"],
            base_url="http://l/v1", api_key="k", model="gpt-4o-mini", client=_client(handler))
        body = seen["body"]
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertEqual(body["temperature"], 0)
        self.assertIn("passwords", body["messages"][0]["content"])
        user = body["messages"][1]["content"]
        self.assertIn("Already known about the user (data):\n- Nguoi dung thich Python", user)
        self.assertIn("Latest exchange (data):\nUser: Minh la Khoa", user)
        self.assertEqual(result["memories"], ["Nguoi dung ten Khoa, dang hoc nam 3 UIT."])

    def test_errors(self):
        def never(request):
            raise AssertionError("must not be called")

        with self.assertRaises(MemoryLLMError):
            extract_memories([], None, base_url="http://l/v1", api_key="k", model="m", client=_client(never))
        with self.assertRaises(MemoryLLMError):
            extract_memories([{"role": "user", "content": "x"}], None, base_url="http://l/v1", api_key="k",
                             model="m", client=_client(lambda r: _ok(content="khong phai json")))


class MemoryExtractEndpointTests(unittest.TestCase):
    def setUp(self):
        os.environ["AI_SERVICE_TOKEN"] = TOKEN
        self.client = TestClient(main.app)
        self._extract, self._embed = main.extract_memories, main._embed
        self.embedded = []

        def fake_embed(texts):
            self.embedded.append(list(texts))
            return "text-embedding-3-small", [[0.1] * 1536 for _ in texts], 12

        main._embed = fake_embed

    def tearDown(self):
        main.extract_memories, main._embed = self._extract, self._embed

    def test_returns_each_memory_with_its_embedding(self):
        main.extract_memories = lambda msgs, known, **kw: {
            "memories": ["A", "B"], "model": "m", "prompt_tokens": 50, "completion_tokens": 9}
        res = self.client.post("/memory/extract", headers={"X-Internal-Token": TOKEN}, json={
            "messages": [{"role": "user", "content": "x"}], "known": ["cu"]})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual([m["content"] for m in body["memories"]], ["A", "B"])
        self.assertEqual(len(body["memories"][0]["embedding"]), 1536)
        self.assertEqual(body["embedding_tokens"], 12)
        self.assertEqual(self.embedded, [["A", "B"]])

    def test_nothing_durable_means_no_embedding_call(self):
        main.extract_memories = lambda msgs, known, **kw: {
            "memories": [], "model": "m", "prompt_tokens": 50, "completion_tokens": 3}
        res = self.client.post("/memory/extract", headers={"X-Internal-Token": TOKEN},
                               json={"messages": [{"role": "user", "content": "x"}]})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["memories"], [])
        self.assertEqual(self.embedded, [])

    def test_validation_auth_and_failure(self):
        res = self.client.post("/memory/extract", json={"messages": [{"role": "user", "content": "x"}]})
        self.assertEqual(res.status_code, 401)
        for body in ({}, {"messages": [{"role": "user", "content": "x"}], "known": "a"},
                     {"messages": [{"role": "user", "content": "x"}], "known": [1]}):
            res = self.client.post("/memory/extract", json=body, headers={"X-Internal-Token": TOKEN})
            self.assertEqual(res.status_code, 422, body)

        def fail(msgs, known, **kw):
            raise MemoryLLMError("down")

        main.extract_memories = fail
        res = self.client.post("/memory/extract", headers={"X-Internal-Token": TOKEN},
                               json={"messages": [{"role": "user", "content": "x"}]})
        self.assertEqual(res.status_code, 502)


if __name__ == "__main__":
    unittest.main()
