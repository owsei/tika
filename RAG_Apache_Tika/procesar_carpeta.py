import argparse
import os
import logging
import httpx
import psycopg

from psycopg.types.json import Jsonb
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi import Query
from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


DATABASE_URL = os.getenv("DATABASE_URL","postgresql://tika_user:tika_pass@localhost:5433/tika_db")

TIKA_URL = os.getenv("TIKA_URL","http://localhost:9998")
MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE", 10485760))  # 10 MB por defecto

def get_db_connection():
    return psycopg.connect(DATABASE_URL)    


def split_text(text: str,chunk_size: int = 1500,overlap: int = 200) -> list[str]:
    """
    Divide un texto en fragmentos con solapamiento.
    Intenta respetar los límites de las palabras.
    """

    if not text or not text.strip():
        return []

    if chunk_size <= 0:
        raise ValueError("chunk_size debe ser positivo")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            "overlap debe ser menor que chunk_size"
        )

    text = " ".join(text.split())

    chunks = []
    start = 0

    while start < len(text):

        end = min(start + chunk_size, len(text))

        if end < len(text):
            # Buscamos un espacio para no cortar palabras.
            space_position = text.rfind(" ", start, end)

            if space_position > start:
                end = space_position

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(text):
            break

        next_start = end - overlap
        start = next_start if next_start > start else end

    return chunks


async def process_document_embeddings(document_id: int):

    try:
        # 1. Recuperar el texto del documento
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT extracted_text
                    FROM documents
                    WHERE id = %s
                    """,
                    (document_id,)
                )

                row = cur.fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Documento no encontrado"
            )

        extracted_text = row[0] or ""

        if not extracted_text.strip():
            raise HTTPException(
                status_code=422,
                detail="El documento no contiene texto para procesar"
            )

        # 2. Dividir el texto en fragmentos
        chunks = split_text(extracted_text)

        # 3. Generar un embedding para cada fragmento
        embeddings = []

        for chunk in chunks:
            vector = await generate_embedding(chunk)

            if len(vector) != 768:
                raise HTTPException(
                    status_code=500,
                    detail=f"Dimensiones incorrectas: {len(vector)}"
                )

            # Convertir la lista Python a formato vector de PostgreSQL
            vector_string = "[" + ",".join(
                str(float(value)) for value in vector
            ) + "]"

            embeddings.append(vector_string)

        # 4. Guardar fragmentos y embeddings
        with get_db_connection() as conn:
            with conn.cursor() as cur:

                # Eliminar los fragmentos anteriores de este documento
                cur.execute(
                    """
                    DELETE FROM document_chunks
                    WHERE document_id = %s
                    """,
                    (document_id,)
                )

                # Insertar los nuevos fragmentos y sus vectores
                cur.executemany(
                    """
                    INSERT INTO document_chunks (
                        document_id,
                        chunk_index,
                        content,
                        embedding
                    )
                    VALUES (%s, %s, %s, %s::vector)
                    """,
                    [
                        (
                            document_id,
                            index,
                            chunk,
                            embeddings[index]
                        )
                        for index, chunk in enumerate(chunks)
                    ]
                )

        # 5. Devolver el resultado
        return {
            "document_id": document_id,
            "total_chunks": len(chunks),
            "total_embeddings": len(embeddings),
            "dimensions": 768,
            "stored": True
        }

    except httpx.HTTPError as error:
        raise HTTPException(
            status_code=502,
            detail=f"Error comunicando con Ollama: {str(error)}"
        )

    except psycopg.Error as error:
        raise HTTPException(
            status_code=500,
            detail=f"Error de PostgreSQL: {str(error)}"
        )


async def extract_document(file: UploadFile = File(...),procesar_embeddings: bool = True):
        content = await file.read()

        if not content:
            raise HTTPException(
                status_code=400,
                detail="El archivo esta vacio"
            )

        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="El archivo supera los 25 MB"
            )

        try:
            async with httpx.AsyncClient(timeout=120) as client:

                # Extraer texto
                text_response = await client.put(
                    f"{TIKA_URL}/tika",
                    content=content,
                    headers={
                        "Content-Type": "application/octet-stream",
                        "Accept": "text/plain"
                    }
                )

                text_response.raise_for_status()

                # Extraer metadatos
                metadata_response = await client.put(
                    f"{TIKA_URL}/meta",
                    content=content,
                    headers={
                        "Content-Type": "application/octet-stream",
                        "Accept": "application/json"
                    }
                )

                metadata_response.raise_for_status()

                extracted_text = text_response.text
                metadata = metadata_response.json()

            # Guardar en PostgreSQL
            with get_db_connection() as conn:
                with conn.cursor() as cur:

                    cur.execute(
                        """
                        INSERT INTO documents (
                            filename,
                            content_type,
                            file_size,
                            extracted_text,
                            metadata
                        )
                        VALUES (%s, %s, %s, %s, %s)
                        RETURNING id
                        """,
                        (
                            file.filename or "documento",
                            file.content_type,
                            len(content),
                            extracted_text,
                            Jsonb(metadata)
                        )
                    )
                    document_id = cur.fetchone()[0]

            if procesar_embeddings:
                embedding=await process_document_embeddings(document_id)
            
            return {
                "id": document_id,
                "filename": file.filename,
                "size": len(content),
                "text": extracted_text,
                "metadata": metadata,
                "embedding": embedding if procesar_embeddings else None,
                "stored": True
            }

        except Exception as e:
            return {
                "error": str(e),
                "stored": False
            }


def main():
    parser = argparse.ArgumentParser(description="Procesar carpeta de documentos")
    parser.add_argument("folder", type=str, help="Ruta de la carpeta a procesar")
    args = parser.parse_args()

    folder_path = args.folder

    if not os.path.isdir(folder_path):
        raise ValueError(f"La ruta {folder_path} no es una carpeta válida")

    for filename in os.listdir(folder_path):
        file_path = os.path.join(folder_path, filename)
        
        if os.path.isfile(file_path):
            extract_document(file_path)