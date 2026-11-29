from ollama_service import generate_response, generate_embedding


async def ask_question(question: str, get_db_connection):
    """
    Motor RAG con búsqueda híbrida:
    1. Genera el embedding de la pregunta.
    2. Ejecuta búsqueda vectorial y textual.
    3. Combina los resultados mediante RRF.
    4. Construye el contexto.
    5. Genera una respuesta con Qwen.
    """

    # 1. Generar embedding de la pregunta
    question_embedding = await generate_embedding(question)

    # 2. Ejecutar búsqueda híbrida
    results = hybrid_search(
        get_db_connection=get_db_connection,
        question_embedding=question_embedding,
        question=question,
        top_k=5
    )

    # 3. Comprobar si existen resultados
    if not results:
        return {
            "answer": "No he encontrado información relevante en los documentos.",
            "sources": []
        }

    # 4. Construir el contexto y las fuentes
    context_parts = []
    sources = []

    for row in results:

        document_id = row[0]
        filename = row[1]
        chunk_index = row[2]
        content = row[3]
        similarity = row[4]
        text_rank = row[5]
        rrf_score = row[6]

        context_parts.append(
            f"""
            Documento: {filename}
            Identificador: {document_id}
            Fragmento: {chunk_index}
            Contenido:
            {content}
            """
        )

        sources.append({
            "document_id": document_id,
            "filename": filename,
            "chunk_index": chunk_index,
            "similarity": (
                float(similarity)
                if similarity is not None else None
            ),
            "text_rank": (
                float(text_rank)
                if text_rank is not None else None
            ),
            "rrf_score": float(rrf_score),
            "content": content
        })

    context = "\n\n".join(context_parts)

    # 5. Construir el prompt
    prompt = f"""
    Eres un asistente especializado en analizar documentos.

    Debes responder utilizando exclusivamente la información
    proporcionada en el contexto.

    Si el contexto no contiene información suficiente,
    debes indicarlo claramente.

    No inventes información ni completes datos que no aparezcan
    en los documentos.

    CONTEXTO:
    {context}

    PREGUNTA DEL USUARIO:
    {question}

    RESPUESTA:
    """

    # 6. Generar respuesta con Qwen
    answer = await generate_response(prompt)

    return {
        "answer": answer,
        "sources": sources
    }


def expand_context(get_db_connection, filtered_rows, window=1):
    """
    Recupera fragmentos vecinos de los fragmentos relevantes.
    window=1:
        Recupera 1 fragmento anterior y 1 posterior.
    window=2:
        Recupera 2 anteriores y 2 posteriores.
    """
    connection = get_db_connection()
    try:
        cursor = connection.cursor()
        expanded_chunks = {}

        for row in filtered_rows:
            document_id = row[0]
            filename = row[1]
            chunk_index = row[2]

            # Calcular los límites de búsqueda
            start_index = max(0, chunk_index - window)
            end_index = chunk_index + window

            sql = """
                SELECT
                    dc.document_id,
                    d.filename,
                    dc.chunk_index,
                    dc.content
                FROM document_chunks dc
                INNER JOIN documents d
                    ON d.id = dc.document_id
                WHERE dc.document_id = %s
                  AND dc.chunk_index BETWEEN %s AND %s
                ORDER BY dc.chunk_index ASC
            """

            cursor.execute(sql,(document_id, start_index, end_index))

            neighbors = cursor.fetchall()

            # Guardar los fragmentos evitando duplicados
            for neighbor in neighbors:
                key = (
                    neighbor[0],
                    neighbor[2]
                )
                expanded_chunks[key] = neighbor
        cursor.close()

        # Ordenar los fragmentos por documento y posición
        expanded_rows = sorted(
            expanded_chunks.values(),
            key=lambda row: (row[0], row[2])
        )

        return expanded_rows

    finally:
        connection.close()

def hybrid_search(get_db_connection,question_embedding,question,top_k=10):
    """
    Búsqueda híbrida:
    - Búsqueda vectorial
    - Búsqueda textual
    - Fusión mediante RRF
    """

    embedding_vector = "[" + ",".join(
        str(value) for value in question_embedding
    ) + "]"

    connection = get_db_connection()

    try:
        cursor = connection.cursor()

        sql = """
        WITH vector_search AS (
            SELECT
                dc.document_id,
                dc.chunk_index,
                1 - (dc.embedding <=> %s::vector) AS similarity,
                ROW_NUMBER() OVER (
                    ORDER BY dc.embedding <=> %s::vector
                ) AS vector_rank
            FROM document_chunks dc
            WHERE dc.embedding IS NOT NULL
            ORDER BY dc.embedding <=> %s::vector
            LIMIT %s
        ),

        text_search AS (
            SELECT
                dc.document_id,
                dc.chunk_index,

                ts_rank(
                    to_tsvector('spanish', dc.content),
                    plainto_tsquery('spanish', %s)
                ) AS text_rank,

                ROW_NUMBER() OVER (
                    ORDER BY ts_rank(
                        to_tsvector('spanish', dc.content),
                        plainto_tsquery('spanish', %s)
                    ) DESC
                ) AS text_position

            FROM document_chunks dc

            WHERE to_tsvector('spanish', dc.content)
                @@ plainto_tsquery('spanish', %s)

            ORDER BY text_rank DESC
            LIMIT %s
        ),

        combined AS (
            SELECT
                COALESCE(v.document_id, t.document_id)
                    AS document_id,

                COALESCE(v.chunk_index, t.chunk_index)
                    AS chunk_index,

                v.similarity,
                t.text_rank,

                COALESCE(
                    1.0 / (60 + v.vector_rank),
                    0
                )
                +
                COALESCE(
                    1.0 / (60 + t.text_position),
                    0
                ) AS rrf_score

            FROM vector_search v

            FULL OUTER JOIN text_search t
                ON v.document_id = t.document_id
                AND v.chunk_index = t.chunk_index
        )

        SELECT
            c.document_id,
            d.filename,
            c.chunk_index,
            dc.content,
            c.similarity,
            c.text_rank,
            c.rrf_score

        FROM combined c

        INNER JOIN document_chunks dc
            ON dc.document_id = c.document_id
            AND dc.chunk_index = c.chunk_index

        INNER JOIN documents d
            ON d.id = c.document_id

        ORDER BY c.rrf_score DESC

        LIMIT %s;
        """

        cursor.execute(
            sql,
            (
                embedding_vector,
                embedding_vector,
                embedding_vector,
                top_k,
                question,
                question,
                question,
                top_k,
                top_k
            )
        )

        results = cursor.fetchall()

        cursor.close()

        return results

    finally:
        connection.close()
