#!/usr/bin/env python3
"""Prueba aislada del reranker, sin escritura en PostgreSQL.

Uso en el contenedor FastAPI:
    python /tmp/test_reranking.py --mock
    python /tmp/test_reranking.py --live --model qwen3.5:9b

--mock comprueba el algoritmo con respuestas LLM simuladas.
--live solicita puntuaciones al LLM real configurado en LLM_URL.
"""

import argparse
import asyncio
import json
import os
import sys
import types
from pathlib import Path
from unittest.mock import patch


PREGUNTA = "Como se accede a los elementos de un array bidimensional en C++?"

# Filas con el formato real de hybrid_search():
# (document_id, filename, chunk_index, content, similarity, text_rank, rrf_score)
FILAS = [
    (91, "introduccion_cpp.txt", 0,
     "C++ es un lenguaje de programacion compilado, utilizado en aplicaciones diversas.",
     0.82, None, 0.0328),
    (92, "arrays_cpp.txt", 10,
     "Una matriz se declara con int m[2][3]. Para acceder a un elemento "
     "se utiliza m[fila][columna], por ejemplo m[1][2]. Los indices empiezan en cero.",
     0.71, 0.2, 0.0320),
    (93, "postgresql.txt", 0,
     "PostgreSQL guarda filas y columnas en tablas relacionales y permite consultas SQL.",
     0.76, None, 0.0161),
    (92, "arrays_cpp.txt", 11,
     "Para recorrer una matriz bidimensional se utilizan dos bucles for anidados: "
     "el exterior recorre las filas y el interior las columnas.",
     0.69, 0.1, 0.0156),
]


def cargar_modulo(mock: bool):
    """Importa la funcion real en el contenedor; simula solo LLM en modo mock."""
    base = Path(__file__).resolve().parent
    candidatos = (base / "api", base, Path("/app"))
    ruta = next((p for p in candidatos if (p / "rag_service.py").is_file()), None)
    if ruta is None:
        raise SystemExit(
            "No encuentro rag_service.py. Pon esta prueba en la raiz del proyecto "
            "(con api/rag_service.py), o copiala a /tmp del contenedor con /app/rag_service.py."
        )
    sys.path.insert(0, str(ruta))

    if mock:
        # Sustituimos el servicio de Ollama durante la importacion para no necesitar
        # conectividad externa ni configuracion de base de datos en modo --mock.
        servicio = types.ModuleType("llm_service")

        async def placeholder(*args, **kwargs):
            raise AssertionError("El modelo LLM no debe ejecutarse sin un mock.")

        servicio.generate_response = placeholder
        servicio.generate_embedding = placeholder
        sys.modules["llm_service"] = servicio

    import rag_service
    return rag_service


def registrar(nombre: str, ok: bool):
    print(f"[{'OK' if ok else 'ERROR'}] {nombre}")
    if not ok:
        raise AssertionError(nombre)


async def test_mock(rag):
    # El score mas alto lo damos al candidato 1, seguido del 3.
    respuesta_valida = json.dumps({"ranking": [
        {"candidate_id": 0, "score": 1, "reason": "Solo habla del lenguaje"},
        {"candidate_id": 1, "score": 10, "reason": "Responde directamente"},
        {"candidate_id": 2, "score": 0, "reason": "Trata sobre SQL"},
        {"candidate_id": 3, "score": 8, "reason": "Explica el recorrido"},
    ]})

    async def respuesta_correcta(prompt, *, model=None):
        assert "candidate_id" in prompt
        assert PREGUNTA in prompt
        return "```json\n" + respuesta_valida + "\n```"

    with patch.object(rag, "generate_response", respuesta_correcta):
        elegidos, ranking, estado = await rag.rerank_chunks(
            PREGUNTA, FILAS, top_k=2, chat_model="qwen3.5:9b"
        )
    registrar("JSON valido y orden correcto", estado == "ok")
    registrar("Se eligen los candidatos 1 y 3", elegidos == [FILAS[1], FILAS[3]])
    registrar("Se evaluan todos los candidatos", len(ranking) == len(FILAS))
    registrar("Score y selected son coherentes",
             ranking[0]["score"] == 10 and
             sum(item["selected"] for item in ranking) == 2)

    async def respuesta_invalida(prompt, *, model=None):
        return "Este texto no es JSON"

    with patch.object(rag, "generate_response", respuesta_invalida):
        elegidos, ranking, estado = await rag.rerank_chunks(
            PREGUNTA, FILAS, top_k=2, chat_model="qwen3.5:9b"
        )
    registrar("JSON invalido activa fallback", estado == "fallback")
    registrar("Fallback conserva el orden original de los primeros 2",
             elegidos == FILAS[:2] and all(x["score"] is None for x in ranking))

    async def respuesta_incompleta(prompt, *, model=None):
        return json.dumps({"ranking": [
            {"candidate_id": 1, "score": 10, "reason": "Unico candidato"}
        ]})

    with patch.object(rag, "generate_response", respuesta_incompleta):
        _, _, estado = await rag.rerank_chunks(
            PREGUNTA, FILAS, top_k=2, chat_model="qwen3.5:9b"
        )
    registrar("Ranking incompleto activa fallback", estado == "fallback")

    async def respuesta_lenta(prompt, *, model=None):
        await asyncio.sleep(0.1)
        return respuesta_valida

    with patch.object(rag, "generate_response", respuesta_lenta), \
         patch.object(rag, "RERANK_TIMEOUT", 0.001):
        _, _, estado = await rag.rerank_chunks(
            PREGUNTA, FILAS, top_k=2, chat_model="qwen3.5:9b"
        )
    registrar("Timeout activa fallback", estado == "fallback")

    _, _, estado = await rag.rerank_chunks(PREGUNTA, [], top_k=2)
    registrar("Lista vacia no falla", estado == "empty")
    print("\nRESULTADO: pruebas de logica superadas (LLM simulado).")


async def test_live(rag, modelo: str):
    if not os.getenv("LLM_URL"):
        raise SystemExit("No existe LLM_URL en el entorno del contenedor.")
    print(f"Modelo: {modelo}")
    print(f"Candidatos: {len(FILAS)}; top_k: 2")
    elegidos, ranking, estado = await rag.rerank_chunks(
        PREGUNTA, FILAS, top_k=2, chat_model=modelo
    )
    print("Estado:", estado)
    print("Ranking:")
    for r in ranking:
        print(f"  {r['position']}. candidato {r['chunk_index']} "
              f"({r['filename']}): score={r['score']}, "
              f"selected={r['selected']}, reason={r['reason']}")
    print("Seleccionados:", [(r[1], r[2]) for r in elegidos])
    if estado != "ok":
        print("\nRESULTADO: FALLO. El reranker no pudo procesar la respuesta del LLM.")
        print("Consulta los logs del contenedor API: docker compose logs --tail=100 api")
        raise SystemExit(2)
    if set((r[1], r[2]) for r in elegidos) == {
        ("arrays_cpp.txt", 10), ("arrays_cpp.txt", 11)
    }:
        print("\nRESULTADO: funcion y seleccion semantica correctas en esta prueba.")
    else:
        print("\nRESULTADO: la funcion se ha ejecutado, pero conviene revisar "
              "la calidad de la seleccion (se esperaban los dos fragmentos de arrays).")


def main():
    parser = argparse.ArgumentParser(description="Pruebas de rerank_chunks")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--mock", action="store_true", help="Prueba sin Ollama")
    group.add_argument("--live", action="store_true", help="Prueba con Ollama real")
    parser.add_argument("--model", default=os.getenv("CHAT_MODEL") or "qwen3.5:9b")
    args = parser.parse_args()
    rag = cargar_modulo(mock=args.mock)
    if args.mock:
        asyncio.run(test_mock(rag))
    else:
        asyncio.run(test_live(rag, args.model))


if __name__ == "__main__":
    main()
