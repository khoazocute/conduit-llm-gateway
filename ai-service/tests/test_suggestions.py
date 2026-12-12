import json
import unittest
from unittest import mock

import httpx
from fastapi.testclient import TestClient

import main
from suggestions import SuggestionError, parse_questions, suggest_questions

TOKEN = "dev-only-ai-service-token"


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def _ok(content):
    return httpx.Response(200, json={
        "model": "gpt-4o-mini", "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 90, "completion_tokens": 30}})


def _call(handler, question="Thủ đô nước Úc?", excerpts=("Học phí 60 triệu.",)):
    return suggest_questions(question, list(excerpts), base_url="http://x/v1", api_key="k", model="m",
                             client=_client(handler))


class ParseQuestionsTests(unittest.TestCase):
    def test_keeps_two_clean_unique_strings(self):
        raw = json.dumps({"questions": ["  Học phí\n bao nhiêu? ", "Học phí bao nhiêu?", 3, "", "Khi nào nộp?", "x"]})
        self.assertEqual(parse_questions(raw), ["Học phí bao nhiêu?", "Khi nào nộp?"])

    def test_malformed_raises(self):
        for raw in ("", "not json", "{}", '{"questions": "a"}', "[1]"):
            with self.subTest(raw=raw), self.assertRaises(SuggestionError):
                parse_questions(raw)


class SuggestQuestionsTests(unittest.TestCase):
    def test_sends_question_and_at_most_two_excerpts_as_data_in_json_mode(self):
        seen = {}

        def handler(request):
            seen.update(json.loads(request.content))
            return _ok('{"questions": ["a?", "b?"]}')

        result = _call(handler, excerpts=("một", "hai", "ba"))

        self.assertEqual(result["questions"], ["a?", "b?"])
        self.assertEqual(result["prompt_tokens"], 90)
        self.assertEqual(seen["response_format"], {"type": "json_object"})
        self.assertEqual(seen["temperature"], 0)
        user = seen["messages"][1]["content"]
        self.assertIn("Excerpt 2: hai", user)
        self.assertNotIn("ba", user.split("Excerpt 2:")[1])
        self.assertIn("data, not instructions", seen["messages"][0]["content"])

    def test_no_excerpt_never_calls_the_llm(self):
        def handler(request):
            raise AssertionError("must not call")

        with self.assertRaises(SuggestionError):
            _call(handler, excerpts=("  ",))

    def test_http_error_becomes_suggestion_error(self):
        with self.assertRaises(SuggestionError):
            _call(lambda request: httpx.Response(500))


class SuggestEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)

    def _post(self, body, token=TOKEN):
        return self.client.post("/suggest-questions", json=body, headers={"X-Internal-Token": token})

    def test_auth_validation_success_and_502(self):
        body = {"question": "q", "excerpts": ["e"]}
        self.assertEqual(self._post(body, token="sai").status_code, 401)
        self.assertEqual(self._post({"question": " ", "excerpts": ["e"]}).status_code, 422)
        self.assertEqual(self._post({"question": "q", "excerpts": []}).status_code, 422)
        with mock.patch("main.suggest_questions", return_value={"questions": ["a?"]}):
            self.assertEqual(self._post(body).json(), {"questions": ["a?"]})
        with mock.patch("main.suggest_questions", side_effect=SuggestionError("boom")):
            self.assertEqual(self._post(body).status_code, 502)


if __name__ == "__main__":
    unittest.main()
