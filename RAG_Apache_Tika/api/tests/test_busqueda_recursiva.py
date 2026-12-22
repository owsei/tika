import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import busqueda_recursiva_carpetas as busqueda
import procesar_carpeta


class BusquedaRecursivaTests(unittest.IsolatedAsyncioTestCase):
    async def test_procesa_archivos_de_todos_los_niveles(self):
        with tempfile.TemporaryDirectory() as carpeta:
            raiz = Path(carpeta)
            (raiz / "subcarpeta").mkdir()
            (raiz / "uno.txt").write_text("uno", encoding="utf-8")
            (raiz / "subcarpeta" / "dos.txt").write_text("dos", encoding="utf-8")
            archivos = {}

            async def extraer(fichero):
                archivos[fichero.filename] = (await fichero.read(), fichero.content_type)
                return {"id": len(archivos), "stored": True}

            with patch.object(busqueda, "extract_document", side_effect=extraer):
                resultado = await busqueda.procesar_archivos(raiz)

        self.assertEqual(resultado, 0)
        self.assertEqual(archivos, {
            "uno.txt": (b"uno", "text/plain"),
            "dos.txt": (b"dos", "text/plain"),
        })

    async def test_continua_tras_errores_y_devuelve_estado_de_error(self):
        with tempfile.TemporaryDirectory() as carpeta:
            raiz = Path(carpeta)
            for nombre in ("uno.txt", "dos.txt", "tres.txt"):
                (raiz / nombre).touch()
            error = io.StringIO()
            with (
                patch.object(busqueda, "extract_document", new_callable=AsyncMock) as extraer,
                contextlib.redirect_stderr(error),
            ):
                extraer.side_effect = [
                    HTTPException(status_code=400, detail="Archivo vacio"),
                    {"stored": False, "error": "Tika no disponible"},
                    {"stored": True, "id": 3},
                ]
                resultado = await busqueda.procesar_archivos(raiz)

        self.assertEqual(resultado, 1)
        self.assertEqual(extraer.await_count, 3)
        self.assertIn("Archivo vacio", error.getvalue())
        self.assertIn("Tika no disponible", error.getvalue())
        self.assertIn("parcialmente", error.getvalue())

    async def test_extrae_y_procesa_embeddings_con_la_funcion_real(self):
        cursor = MagicMock()
        cursor.fetchone.side_effect = [(42,), ("Texto extraido",)]
        conexion = MagicMock()
        conexion.__enter__.return_value = conexion
        conexion.cursor.return_value.__enter__.return_value = cursor
        respuesta_texto = MagicMock(text="Texto extraido")
        respuesta_metadata = MagicMock()
        respuesta_metadata.json.return_value = {"tipo": "texto"}
        cliente = AsyncMock()
        cliente.put.side_effect = [respuesta_texto, respuesta_metadata]
        contexto = MagicMock()
        contexto.__aenter__ = AsyncMock(return_value=cliente)
        contexto.__aexit__ = AsyncMock(return_value=False)
        salida = io.StringIO()

        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "documento.txt"
            ruta.write_text("Contenido", encoding="utf-8")
            with (
                patch.object(procesar_carpeta, "get_db_connection", return_value=conexion),
                patch.object(procesar_carpeta.httpx, "AsyncClient", return_value=contexto),
                patch.object(procesar_carpeta, "generate_embedding", new_callable=AsyncMock, return_value=[0.1] * 768) as embedding,
                contextlib.redirect_stdout(salida),
            ):
                resultado = await busqueda.procesar_archivos(Path(carpeta))

        self.assertEqual(resultado, 0)
        self.assertIn("id: 42", salida.getvalue())
        embedding.assert_awaited_once_with("Texto extraido")
        self.assertEqual(cliente.put.await_count, 2)
        self.assertEqual(cliente.put.await_args_list[0].kwargs["content"], b"Contenido")
        self.assertEqual(cursor.execute.call_args_list[0].args[1][:3], ("documento.txt", "text/plain", 9))
        cursor.executemany.assert_called_once()


if __name__ == "__main__":
    unittest.main()
