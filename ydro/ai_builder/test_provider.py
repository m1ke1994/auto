import json
import unittest
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings

from .provider import GenerationError, generate


SPEC = {
    "theme": "modern",
    "brand": "Студия",
    "pages": [
        {"label": "Главная", "eyebrow": "Студия", "heading": "Создаём пространство",
         "intro": "Описание проекта", "items": [
             {"title": "Подход", "text": "Внимание к деталям"},
             {"title": "Проекты", "text": "Избранные работы"},
         ]},
        {"label": "Контакты", "eyebrow": "Связь", "heading": "Обсудим задачу",
         "intro": "Напишите нам", "items": [
             {"title": "Почта", "text": "Укажите адрес"},
             {"title": "Телефон", "text": "Укажите номер"},
         ]},
    ],
}


def api_response(status=200, payload=None, headers=None, raw_content=None):
    response = Mock()
    response.status_code = status
    response.ok = 200 <= status < 400
    response.headers = headers or {}
    response.content = raw_content if raw_content is not None else json.dumps(
        payload if payload is not None else {
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(SPEC, ensure_ascii=False)}}]
        }, ensure_ascii=False
    ).encode("utf-8")
    response.json.return_value = payload if payload is not None else {
        "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(SPEC, ensure_ascii=False)}}]
    }
    return response


@override_settings(
    STUDIO_AI_PROVIDER="deepseek",
    STUDIO_AI_KEY="test-key",
    STUDIO_AI_MODEL="deepseek-chat",
    STUDIO_AI_FOLDER="",
)
class DeepSeekRetryTests(SimpleTestCase):
    @patch("ai_builder.provider.time.sleep")
    @patch("ai_builder.provider.requests.post")
    def test_retries_rate_limit_and_server_error_then_returns_valid_spec(self, post, sleep):
        post.side_effect = [
            api_response(429, {"error": "rate limited"}, {"Retry-After": "0"}),
            api_response(503, {"error": "temporary"}),
            api_response(),
        ]

        result = generate("Студия", "Создай сайт")

        self.assertEqual(result["brand"], "Студия")
        self.assertEqual(post.call_count, 3)
        self.assertEqual(post.call_args.kwargs["timeout"], (8, 90))
        sent = post.call_args.kwargs["json"]
        self.assertEqual(sent["thinking"], {"type": "disabled"})
        self.assertEqual(sent["response_format"], {"type": "json_object"})
        self.assertEqual(sleep.call_args_list[0].args, (0.0,))
        self.assertEqual(sleep.call_args_list[1].args, (2,))

    @patch("ai_builder.provider.time.sleep")
    @patch("ai_builder.provider.requests.post")
    def test_retries_connection_error_then_succeeds(self, post, sleep):
        post.side_effect = [
            __import__("requests").ConnectionError("connection reset"),
            api_response(),
        ]

        result = generate("Студия", "Создай сайт")

        self.assertEqual(result["brand"], "Студия")
        self.assertEqual(post.call_count, 2)
        sleep.assert_called_once_with(1)

    @patch("ai_builder.provider.time.sleep")
    @patch("ai_builder.provider.requests.post")
    def test_retries_malformed_transport_json_then_succeeds(self, post, sleep):
        malformed = api_response()
        malformed.json.side_effect = ValueError("invalid JSON")
        post.side_effect = [malformed, api_response()]

        result = generate("Студия", "Создай сайт")

        self.assertEqual(result["brand"], "Студия")
        self.assertEqual(post.call_count, 2)

    @patch("ai_builder.provider.requests.post")
    def test_does_not_retry_permanent_auth_error(self, post):
        post.return_value = api_response(401, {"error": "unauthorized"})

        with self.assertRaisesRegex(GenerationError, "HTTP 401"):
            generate("Студия", "Создай сайт")

        post.assert_called_once()

    @patch("ai_builder.provider.time.sleep")
    @patch("ai_builder.provider.requests.post")
    def test_stops_after_three_transient_failures_without_losing_previous(self, post, sleep):
        import requests
        post.side_effect = requests.Timeout("read timeout")

        with self.assertRaisesRegex(GenerationError, "трёх попыток"):
            generate("Студия", "Измени главную", previous=SPEC)

        self.assertEqual(post.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    @patch("ai_builder.provider.time.sleep")
    @patch("ai_builder.provider.requests.post")
    def test_retries_malformed_json_at_most_three_times(self, post, sleep):
        malformed = api_response()
        malformed.json.side_effect = ValueError("invalid JSON")
        post.side_effect = [malformed, malformed, malformed]

        with self.assertRaisesRegex(GenerationError, "некорректный JSON"):
            generate("Студия", "Создай сайт")

        self.assertEqual(post.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
