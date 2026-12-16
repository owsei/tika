import asyncio
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import psycopg
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import llm_service
import main
import rag_service


class RagModelEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.cursor = MagicMock()
        self.connection = MagicMock()
        self.connection.__enter__.return_value = self.connection
        self.connection.cursor.return_value.__enter__.return_value = self.cursor
        for item in [
            patch.object(main, "CHAT_MODEL", "default-chat"),
            patch.object(main, "EMBED_MODEL", "fixed-embedding"),
            patch.object(main, "get_db_connection", return_value=self.connection),
            patch.object(main, "ask_question", new_callable=AsyncMock, return_value={"answer": "Respuesta", "sources": []}),
        ]:
            item.start()
            self.addCleanup(item.stop)

    def test_catalog_lists_active_models_and_only_public_configuration(self):
        self.cursor.fetchall.return_value = [(7, "Modelo de prueba", "test-chat:9b")]
        response = self.client.get("/ai/models")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "chat_model": "default-chat",
            "embed_model": "fixed-embedding",
            "modelos": [{"id": 7, "nombre": "Modelo de prueba", "modelo": "test-chat:9b"}],
        })
        self.assertIn("WHERE activo", self.cursor.execute.call_args.args[0])

    def test_selected_model_is_validated_and_passed_without_changing_defaults(self):
        self.cursor.fetchone.return_value = ("test-chat:9b",)
        response = self.client.post("/ai/askRAG", params={"question": "Pregunta de prueba", "chat_model": "test-chat:9b"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["chat_model"], "test-chat:9b")
        self.assertEqual(self.cursor.execute.call_args.args[1], ("test-chat:9b",))
        main.ask_question.assert_awaited_once_with("Pregunta de prueba", main.get_db_connection, chat_model="test-chat:9b")
        self.assertEqual(main.CHAT_MODEL, "default-chat")
        self.assertEqual(main.EMBED_MODEL, "fixed-embedding")

    def test_omitting_model_preserves_configured_default_without_catalog_lookup(self):
        response = self.client.post("/ai/askRAG", params={"question": "Pregunta por defecto"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["chat_model"], "default-chat")
        main.get_db_connection.assert_not_called()
        main.ask_question.assert_awaited_once_with("Pregunta por defecto", main.get_db_connection, chat_model="default-chat")

    def test_inactive_unknown_and_blank_models_are_rejected_before_rag(self):
        self.cursor.fetchone.return_value = None
        for model in ["unknown-model", "inactive-model", "   "]:
            with self.subTest(model=model):
                response = self.client.post("/ai/askRAG", params={"question": "Pregunta", "chat_model": model})
                self.assertEqual(response.status_code, 400)
        main.ask_question.assert_not_awaited()

    def test_database_failure_is_explicit_for_catalog_and_selection(self):
        main.get_db_connection.side_effect = psycopg.OperationalError("database unavailable")
        self.assertEqual(self.client.get("/ai/models").status_code, 503)
        response = self.client.post("/ai/askRAG", params={"question": "Pregunta", "chat_model": "test-chat"})
        self.assertEqual(response.status_code, 503)
        main.ask_question.assert_not_awaited()


class RagModelPropagationTests(unittest.IsolatedAsyncioTestCase):
    async def test_rag_passes_selected_model_to_reranking_and_answer_only(self):
        row = (1, "prueba.txt", 0, "Texto de prueba", 0.9, 0.5, 0.1)
        with (
            patch.object(rag_service, "generate_embedding", new_callable=AsyncMock, return_value=[0.1] * 768) as embedding,
            patch.object(rag_service, "hybrid_search", return_value=[row]),
            patch.object(rag_service, "evaluate_relevance", return_value=([row], [])),
            patch.object(rag_service, "ENABLE_RERANKING", True),
            patch.object(rag_service, "CONTEXT_WINDOW", 0),
            patch.object(rag_service, "rerank_chunks", new_callable=AsyncMock, return_value=([row], [], "success")) as rerank,
            patch.object(rag_service, "generate_response", new_callable=AsyncMock, return_value="Respuesta") as generate,
        ):
            result = await rag_service.ask_question("Pregunta", MagicMock(), chat_model="selected-chat")
            self.assertEqual(result["answer"], "Respuesta")
            embedding.assert_awaited_once_with("Pregunta")
            self.assertEqual(rerank.await_args.kwargs["chat_model"], "selected-chat")
            self.assertEqual(generate.await_args.kwargs["model"], "selected-chat")

    async def test_reranker_uses_selected_model(self):
        row = (1, "prueba.txt", 0, "Texto", 0.9, 0.5, 0.1)
        ranking = '{"ranking": [{"candidate_id": 0, "score": 9, "reason": "Relevante"}]}'
        with patch.object(rag_service, "generate_response", new_callable=AsyncMock, return_value=ranking) as generate:
            selected, _, status = await rag_service.rerank_chunks("Pregunta", [row], chat_model="selected-chat")
            self.assertEqual(selected, [row])
            self.assertEqual(status, "ok")
            self.assertEqual(generate.await_args.kwargs["model"], "selected-chat")

    async def test_concurrent_generations_do_not_mutate_shared_model(self):
        requests = []

        async def handler(request):
            payload = json.loads(request.content)
            requests.append(payload)
            await asyncio.sleep(0)
            return httpx.Response(200, json={"response": payload["model"]})

        client_class = httpx.AsyncClient
        transport = httpx.MockTransport(handler)
        with (
            patch.dict(os.environ, {"CHAT_MODEL": "default-chat", "LLM_URL": "http://ollama.test"}),
            patch.object(llm_service.httpx, "AsyncClient", side_effect=lambda **kwargs: client_class(transport=transport, **kwargs)),
        ):
            responses = await asyncio.gather(
                llm_service.generate_response("Primera", model="chat-a"),
                llm_service.generate_response("Segunda", model="chat-b"),
            )
            self.assertEqual(responses, ["chat-a", "chat-b"])
            self.assertEqual(await llm_service.generate_response("Por defecto"), "default-chat")
            self.assertEqual(os.environ["CHAT_MODEL"], "default-chat")
        self.assertEqual([request["model"] for request in requests], ["chat-a", "chat-b", "default-chat"])


if __name__ == "__main__":
    unittest.main()
