import logging
import os
import psycopg
from fastapi import HTTPException

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL")


def get_global_chat_model() -> str:
    try:
        with psycopg.connect(DATABASE_URL) as conn:
            with conn.cursor() as cur:
                logger.info("Consultando el modelo LLM global...")
                cur.execute(
                    """
                    SELECT chat_model
                    FROM configuracion_rag
                    WHERE id = 1
                    """
                )
                row = cur.fetchone()
                logger.info("Resultado de la consulta SQL: %s", row)
                print(f"Fetched row: {row}")
    except psycopg.Error as error:
        logger.error("No se pudo consultar el modelo global: %s", type(error).__name__)
        raise HTTPException(status_code=503, detail="No se pudo consultar la configuración global de modelos.") from error
    if row is not None:
        return row[0]
    model = os.getenv("CHAT_MODEL", "").strip()
    if not model:
        raise HTTPException(status_code=503, detail="No hay un modelo de chat global ni CHAT_MODEL configurado.")
    return model        