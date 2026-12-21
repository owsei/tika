import logging
import os
from collections.abc import Callable

import psycopg
from fastapi import HTTPException

logger = logging.getLogger(__name__)


def get_global_chat_model(
    connection_factory: Callable[[], psycopg.Connection] | None = None,
    *,
    require_active: bool = True,
) -> str:
    try:
        connection = connection_factory() if connection_factory else psycopg.connect(os.getenv("DATABASE_URL", ""))
        with connection as conn:
            with conn.cursor() as cur:
                logger.info("Consultando el modelo LLM global...")
                cur.execute(
                    """
                    SELECT c.chat_model, m.activo
                    FROM configuracion_rag c
                    JOIN modelos_rag m ON m.modelo = c.chat_model
                    WHERE c.id = 1
                    """
                )
                row = cur.fetchone()
                logger.info("Resultado de la consulta SQL: %s", row)
                print(f"Fetched row: {row}")
    except psycopg.Error as error:
        logger.error("No se pudo consultar el modelo global: %s", type(error).__name__)
        raise HTTPException(status_code=503, detail="No se pudo consultar la configuración global de modelos.") from error
    if row is not None:
        if require_active and not row[1]:
            raise HTTPException(status_code=503, detail="El modelo global está inactivo en modelos_rag. Selecciona otro modelo.")
        return row[0]
    model = os.getenv("CHAT_MODEL", "").strip()
    if not model and require_active:
        raise HTTPException(status_code=503, detail="No hay un modelo de chat global ni CHAT_MODEL configurado.")
    return model
