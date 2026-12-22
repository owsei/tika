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
import model_config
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
            patch.object(main, "get_global_chat_model", return_value="default-chat"),
            patch.object(main, "ask_question", new_callable=AsyncMock, return_value={"answer": "Respuesta", "sources": []}),
        ]:
            item.start()
            self.addCleanup(item.stop)

    def test_catalog_lists_provider_models_and_only_public_configuration(self):
        with patch.object(main, "get_available_chat_models", new_callable=AsyncMock, return_value=["test-chat:9b", "other"]):
            response = self.client.get("/ai/models")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "chat_model": "default-chat",
            "embed_model": "fixed-embedding",
            "modelos": [
                {"id": 1, "nombre": "test-chat:9b", "modelo": "test-chat:9b"},
                {"id": 2, "nombre": "other", "modelo": "other"},
            ],
        })
        main.get_db_connection.assert_not_called()

    def test_provider_catalog_uses_openai_models_endpoint_and_reports_failures(self):
        def handler(request):
            self.assertEqual(str(request.url), "http://llm.test/v1/models")
            return httpx.Response(200, json={"data": [{"id": "test-chat:9b"}, {"id": "other"}]})

        client_class = httpx.AsyncClient
        with (
            patch.object(main, "LLM_URL", "http://llm.test/v1/"),
            patch.object(main.httpx, "AsyncClient", side_effect=lambda **kwargs: client_class(transport=httpx.MockTransport(handler), **kwargs)),
        ):
            response = self.client.get("/ai/models")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([model["modelo"] for model in response.json()["modelos"]], ["test-chat:9b", "other"])

        for data in [{"data": [{"name": "missing-id"}]}, {"data": "invalid"}]:
            with (
                self.subTest(data=data),
                patch.object(main, "LLM_URL", "http://llm.test/v1"),
                patch.object(main.httpx, "AsyncClient", side_effect=lambda **kwargs: client_class(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=data)), **kwargs)),
            ):
                self.assertEqual(self.client.get("/ai/models").status_code, 502)
        with (
            patch.object(main, "LLM_URL", "http://llm.test/v1"),
            patch.object(main.httpx, "AsyncClient", side_effect=lambda **kwargs: client_class(transport=httpx.MockTransport(lambda request: httpx.Response(503)), **kwargs)),
        ):
            self.assertEqual(self.client.get("/ai/models").status_code, 503)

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
        main.get_global_chat_model.assert_called_once_with(main.get_db_connection)
        main.ask_question.assert_awaited_once_with("Pregunta por defecto", main.get_db_connection, chat_model="default-chat")

    def test_inactive_unknown_and_blank_models_are_rejected_before_rag(self):
        self.cursor.fetchone.return_value = None
        for model in ["unknown-model", "inactive-model", "   "]:
            with self.subTest(model=model):
                response = self.client.post("/ai/askRAG", params={"question": "Pregunta", "chat_model": model})
                self.assertEqual(response.status_code, 400)
        main.ask_question.assert_not_awaited()

    def test_global_selection_is_validated_and_saved_atomically(self):
        with patch.object(main, "get_available_chat_models", new_callable=AsyncMock, return_value=["test-chat:9b"]):
            response = self.client.put("/ai/models/default", params={"chat_model": "test-chat:9b"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"chat_model": "test-chat:9b", "embed_model": "fixed-embedding"})
        self.assertIn("ON CONFLICT", self.cursor.execute.call_args.args[0])
        self.assertEqual(self.cursor.execute.call_args.args[1], ("test-chat:9b",))
        main.ask_question.assert_not_awaited()

    def test_global_selection_rejects_unknown_inactive_and_blank_names(self):
        with patch.object(main, "get_available_chat_models", new_callable=AsyncMock, return_value=["test-chat:9b"]):
            for value in ["unknown-model", "inactive-model", "   "]:
                with self.subTest(value=value):
                    response = self.client.put("/ai/models/default", params={"chat_model": value})
                    self.assertEqual(response.status_code, 400)
        self.assertFalse(any("INSERT INTO" in call.args[0] for call in self.cursor.execute.call_args_list))

    def test_global_selection_does_not_save_when_provider_is_unavailable(self):
        with patch.object(main, "get_available_chat_models", new_callable=AsyncMock, side_effect=main.HTTPException(status_code=503, detail="Proveedor no disponible")):
            response = self.client.put("/ai/models/default", params={"chat_model": "test-chat"})
        self.assertEqual(response.status_code, 503)
        main.get_db_connection.assert_not_called()

    def test_global_reset_restores_environment_and_database_errors_are_explicit(self):
        response = self.client.put("/ai/models/default", params={"chat_model": ""})
        self.assertEqual(response.json()["chat_model"], "default-chat")
        self.cursor.execute.assert_called_once_with("DELETE FROM configuracion_rag WHERE id = 1")
        main.get_db_connection.side_effect = psycopg.OperationalError("database unavailable")
        with patch.object(main, "get_available_chat_models", new_callable=AsyncMock, return_value=["test-chat"]):
            self.assertEqual(self.client.put("/ai/models/default", params={"chat_model": "test-chat"}).status_code, 503)

    def test_database_failure_is_explicit_for_catalog_and_selection(self):
        main.get_db_connection.side_effect = psycopg.OperationalError("database unavailable")
        response = self.client.post("/ai/askRAG", params={"question": "Pregunta", "chat_model": "test-chat"})
        self.assertEqual(response.status_code, 503)
        main.ask_question.assert_not_awaited()


class GlobalChatModelTests(unittest.IsolatedAsyncioTestCase):
    async def test_global_model_reaches_ollama_from_rag_other_clients_and_test_endpoint(self):
        state = {"model": None, "row": None}
        cursor = MagicMock()
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor

        def execute(sql, params=None):
            if "INSERT INTO configuracion_rag" in sql:
                state["model"] = params[0]
            elif "DELETE FROM configuracion_rag" in sql:
                state["model"] = None
            elif "SELECT chat_model" in sql:
                state["row"] = (state["model"],) if state["model"] else None

        cursor.execute.side_effect = execute
        cursor.fetchone.side_effect = lambda: state["row"]
        requests = []

        async def ollama(request):
            self.assertEqual(request.url.path, "/v1/chat/completions")
            payload = json.loads(request.content)
            requests.append(payload["model"])
            return httpx.Response(200, json={"choices": [{"message": {"content": payload["model"]}}]})

        client_class = httpx.AsyncClient
        row = (1, "prueba.txt", 0, "Texto de prueba", 0.9, 0.5, 0.1)
        with (
            patch.dict(os.environ, {"CHAT_MODEL": "environment-chat", "LLM_URL": "http://ollama.test/v1"}),
            patch.object(main, "CHAT_MODEL", "environment-chat"),
            patch.object(main, "get_available_chat_models", new_callable=AsyncMock, return_value=["global-a", "global-b"]),
            patch.object(main, "get_db_connection", return_value=connection),
            patch.object(model_config.psycopg, "connect", return_value=connection),
            patch.object(llm_service.httpx, "AsyncClient", side_effect=lambda **kwargs: client_class(transport=httpx.MockTransport(ollama), **kwargs)),
            patch.object(rag_service, "generate_embedding", new_callable=AsyncMock, return_value=[0.1] * 768),
            patch.object(rag_service, "hybrid_search", return_value=[row]),
            patch.object(rag_service, "evaluate_relevance", return_value=([row], [])),
            patch.object(rag_service, "ENABLE_RERANKING", False),
            patch.object(rag_service, "CONTEXT_WINDOW", 0),
        ):
            async with client_class(transport=httpx.ASGITransport(app=main.app), base_url="http://api.test") as first:
                self.assertEqual((await first.put("/ai/models/default", params={"chat_model": "global-a"})).status_code, 200)
                self.assertEqual((await first.get("/")).json()["chat_model"], "global-a")
                response = await first.post("/ai/askRAG", params={"question": "Pregunta global"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["chat_model"], "global-a")
                self.assertEqual(response.json()["answer"], "global-a")
                async with client_class(transport=httpx.ASGITransport(app=main.app), base_url="http://api.test") as second:
                    self.assertEqual((await second.post("/ai/test")).json()["model"], "global-a")
                    await second.put("/ai/models/default", params={"chat_model": "global-b"})
                self.assertEqual((await first.post("/ai/test")).json()["response"], "global-b")
                await first.put("/ai/models/default", params={"chat_model": ""})
                self.assertEqual(await llm_service.generate_response("Restablecido"), "environment-chat")
        self.assertEqual(requests, ["global-a", "global-a", "global-b", "environment-chat"])

    async def test_global_model_does_not_depend_on_rag_catalog(self):
        cursor = MagicMock()
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.cursor.return_value.__enter__.return_value = cursor
        cursor.fetchone.return_value = ("provider-chat",)
        with patch.object(model_config.psycopg, "connect", return_value=connection):
            self.assertEqual(model_config.get_global_chat_model(), "provider-chat")
        self.assertNotIn("modelos_rag", cursor.execute.call_args.args[0])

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
            patch.object(llm_service, "get_global_chat_model", return_value="default-chat"),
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
