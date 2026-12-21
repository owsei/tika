import os
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import main
from chunking import split_text


class DoclingEmbeddingTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.response = MagicMock()
        self.response.json.return_value = {
            "status": "success",
            "document": {"md_content": "# Documento\nContenido de prueba"},
        }
        self.http_client = MagicMock()
        self.http_client.post = AsyncMock(return_value=self.response)
        self.http_context = MagicMock()
        self.http_context.__aenter__ = AsyncMock(return_value=self.http_client)
        self.http_context.__aexit__ = AsyncMock(return_value=False)
        self.cursor = MagicMock()
        self.cursor.fetchone.return_value = (42,)
        self.connection = MagicMock()
        self.connection.__enter__.return_value = self.connection
        self.connection.cursor.return_value.__enter__.return_value = self.cursor

        self.patches = [
            patch.dict(os.environ, {"EMBED_MODEL": "nomic-embed-text"}),
            patch.object(main.httpx, "AsyncClient", return_value=self.http_context),
            patch.object(main, "generate_embedding", new_callable=AsyncMock, return_value=[0.1] * 768),
            patch.object(main, "get_db_connection", return_value=self.connection),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def post_file(self, content=b"pdf"):
        return self.client.post(
            "/docling/embeddings",
            files={"file": ("sample.pdf", content, "application/pdf")},
        )

    def test_extracts_embeds_and_stores_in_separate_tables(self):
        response = self.post_file()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["document_id"], 42)
        self.assertEqual(response.json()["total_embeddings"], 1)
        self.assertEqual(response.json()["dimensions"], 768)
        self.assertIn("/v1/convert/file", self.http_client.post.call_args.args[0])
        self.assertIn("docling_documents", self.cursor.execute.call_args.args[0])
        self.assertIn("docling_document_chunks", self.cursor.executemany.call_args.args[0])
        main.generate_embedding.assert_awaited_once_with("# Documento Contenido de prueba")

    def test_conversion_failure_does_not_store(self):
        self.response.json.return_value["status"] = "partial_success"
        response = self.post_file()
        self.assertEqual(response.status_code, 502)
        main.generate_embedding.assert_not_awaited()
        main.get_db_connection.assert_not_called()

    def test_incorrect_dimensions_do_not_store(self):
        main.generate_embedding.return_value = [0.1]
        response = self.post_file()
        self.assertEqual(response.status_code, 502)
        main.get_db_connection.assert_not_called()

    def test_empty_file_and_wrong_model_rejected(self):
        self.assertEqual(self.post_file(b"").status_code, 400)
        os.environ["EMBED_MODEL"] = "different-model"
        self.assertEqual(self.post_file().status_code, 500)
        self.http_client.post.assert_not_awaited()

    def test_chunking_advances_when_overlap_exceeds_split(self):
        chunks = split_text("a " + "x" * 30, chunk_size=10, overlap=4)
        self.assertEqual(chunks[0], "a")
        self.assertTrue(chunks[-1].endswith("x"))
        self.assertLess(len(chunks), 10)


if __name__ == "__main__":
    unittest.main()
