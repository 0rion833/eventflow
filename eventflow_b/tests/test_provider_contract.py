"""Контрактные тесты с реальным HTTP-провайдером (локальный сервер).

В отличие от test_chat.py, здесь `ask_model`/`stream_model` действительно
ходят по сети на 127.0.0.1 и разбирают ответы OpenAI-совместимого API.
Так проверяется весь путь: HTTP → JSON → контракт AssistantAnswer.
"""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.core.config import settings
from app.services import chat_service


class _Provider(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("content-length") or 0)
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw or b"{}")
        except ValueError:
            payload = {}

        if payload.get("stream"):
            text = '{"answer":"Поток","actions":[]}'
            body = ""
            for part in (text[:10], text[10:]):
                body += (
                    "data: "
                    + json.dumps({"choices": [{"delta": {"content": part}}]}, ensure_ascii=False)
                    + "\n\n"
                )
            body += "data: [DONE]\n\n"
            data = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
        else:
            content = '{"answer":"Контракт ок","actions":[],"out_of_scope":false}'
            data = json.dumps(
                {"choices": [{"message": {"content": content}}]}, ensure_ascii=False
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")

        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):  # noqa: ANN002
        pass


@pytest.fixture()
def provider():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Provider)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    old_base, old_model = settings.ai_base_url, settings.ai_model
    settings.ai_base_url = f"http://127.0.0.1:{server.server_port}/v1"
    settings.ai_model = "contract-model"
    try:
        yield server.server_port
    finally:
        settings.ai_base_url, settings.ai_model = old_base, old_model
        server.shutdown()
        server.server_close()


def test_ask_model_over_real_http(provider):
    result = asyncio.run(chat_service.ask_model([{"role": "user", "content": "привет"}]))
    assert result.source == "model"
    assert result.answer is not None
    assert result.answer.answer == "Контракт ок"
    assert result.answer.actions == []


def test_stream_model_over_real_http(provider):
    async def collect() -> str:
        chunks = []
        async for chunk in chat_service.stream_model([{"role": "user", "content": "привет"}]):
            chunks.append(chunk)
        return "".join(chunks)

    text = asyncio.run(collect())
    assert "Поток" in text
    parsed = chat_service.parse_answer(text)
    assert parsed is not None
    assert parsed.answer == "Поток"
