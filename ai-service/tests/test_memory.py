"""K1: tóm tắt cuốn chiếu (/summarize). Không gọi API thật: LiteLLM là httpx.MockTransport."""
import json
import os
import unittest

import httpx
from fastapi.testclient import TestClient

import main
from memory import MAX_TRANSCRIPT_CHARS, MemoryLLMError, summarize, transcript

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


if __name__ == "__main__":
    unittest.main()
