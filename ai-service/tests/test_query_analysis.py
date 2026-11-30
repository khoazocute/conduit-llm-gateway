import json
import os
import unittest

import httpx
from fastapi.testclient import TestClient

import main
from query_analysis import QueryAnalysisError, clean_query, rewrite_query

TOKEN = "dev-only-ai-service-token"


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def _ok(content="hoc phi nganh CNTT", usage=None):
    body = {
        "model": "gpt-4o-mini-2024-07-18",
        "choices": [{"message": {"content": content}}],
        "usage": usage or {"prompt_tokens": 61, "completion_tokens": 7},
    }
    return httpx.Response(200, json=body)


class CleanQueryTests(unittest.TestCase):
    def test_first_line_quotes_and_spaces(self):
        self.assertEqual(clean_query('  "hoc  phi\tCNTT"\nGiai thich them'), "hoc phi CNTT")

    def test_empty_and_overlong(self):
        self.assertEqual(clean_query(""), "")
        self.assertEqual(clean_query("   \n  "), "")
        self.assertEqual(len(clean_query("a" * 1000)), 300)


class RewriteQueryTests(unittest.TestCase):
    def test_sends_question_as_user_turn_with_cheap_deterministic_settings(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["auth"] = request.headers["Authorization"]
            seen["body"] = json.loads(request.content)
            return _ok()

        result = rewrite_query(
            "cho minh hoi hoc phi nganh CNTT bao nhieu a",
            base_url="http://litellm/v1", api_key="k", model="gpt-4o-mini", client=_client(handler),
        )
        self.assertEqual(seen["url"], "http://litellm/v1/chat/completions")
        self.assertEqual(seen["auth"], "Bearer k")
        body = seen["body"]
        self.assertEqual(body["temperature"], 0)
        self.assertEqual(body["max_tokens"], 64)
        self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
        self.assertEqual(body["messages"][1]["content"], "cho minh hoi hoc phi nganh CNTT bao nhieu a")
        self.assertEqual(result["query"], "hoc phi nganh CNTT")
        self.assertEqual(result["prompt_tokens"], 61)
        self.assertEqual(result["completion_tokens"], 7)

    def test_errors_become_query_analysis_error(self):
        for handler in (
            lambda r: httpx.Response(500),
            lambda r: httpx.Response(200, json={"oops": 1}),
            lambda r: _ok(content="   "),
        ):
            with self.assertRaises(QueryAnalysisError):
                rewrite_query("x", base_url="http://l/v1", api_key="k", model="m", client=_client(handler))

        def boom(request):
            raise httpx.ConnectError("down")

        with self.assertRaises(QueryAnalysisError):
            rewrite_query("x", base_url="http://l/v1", api_key="k", model="m", client=_client(boom))

    def test_empty_question_never_calls_the_llm(self):
        def never(request):
            raise AssertionError("must not be called")

        with self.assertRaises(QueryAnalysisError):
            rewrite_query("   ", base_url="http://l/v1", api_key="k", model="m", client=_client(never))


class AnalyzeQueryEndpointTests(unittest.TestCase):
    def setUp(self):
        os.environ["AI_SERVICE_TOKEN"] = TOKEN
        self.client = TestClient(main.app)
        self._orig = main.rewrite_query

    def tearDown(self):
        main.rewrite_query = self._orig

    def test_requires_internal_token(self):
        res = self.client.post("/analyze-query", json={"text": "x"})
        self.assertEqual(res.status_code, 401)

    def test_rejects_missing_text(self):
        res = self.client.post("/analyze-query", json={}, headers={"X-Internal-Token": TOKEN})
        self.assertEqual(res.status_code, 422)

    def test_returns_rewrite(self):
        main.rewrite_query = lambda text, **kw: {
            "query": "hoc phi", "model": "gpt-4o-mini", "prompt_tokens": 5, "completion_tokens": 2}
        res = self.client.post("/analyze-query", json={"text": "hoc phi bao nhieu"},
                               headers={"X-Internal-Token": TOKEN})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["query"], "hoc phi")

    def test_llm_failure_is_502(self):
        def fail(text, **kw):
            raise QueryAnalysisError("down")

        main.rewrite_query = fail
        res = self.client.post("/analyze-query", json={"text": "x"}, headers={"X-Internal-Token": TOKEN})
        self.assertEqual(res.status_code, 502)


if __name__ == "__main__":
    unittest.main()
