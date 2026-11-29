
from ollama_service import generate_response, generate_embedding


async def ask_question(question: str, get_db_connection):
    """
    Motor RAG:
    1. Genera el embedding de la pregunta.
    2. Busca los fragmentos más similares.
    3. Construye el contexto.
    4. Genera una respuesta con Qwen.
    """

    # 1. Convertir la pregunta en un vector
    question_embedding = await generate_embedding(question)

    # Convertir la lista de números al formato vectorial de pgvector
    embedding_vector = "[" + ",".join(
        str(value) for value in question_embedding
    ) + "]"

    # 2. Buscar los 5 fragmentos más similares
    connection = get_db_connection()

    try:
        cursor = connection.cursor()

        sql = """
            SELECT
                document_id,
                chunk_index,
                content,
                1 - (embedding <=> %s::vector) AS similarity
            FROM document_chunks
            WHERE embedding IS NOT NULL
            ORDER BY embedding <=> %s::vector
            LIMIT %s
        """

        cursor.execute(
            sql,
            (embedding_vector, embedding_vector, 5)
        )

        results = cursor.fetchall()
        cursor.close()

    finally:
        connection.close()

    # 3. Comprobar si existen resultados
    if not results:
        return {
            "answer": "No he encontrado información relevante en los documentos.",
            "sources": []
        }

    # 4. Construir el contexto con los fragmentos encontrados
    context_parts = []

    sources = []

    for row in results:
        document_id, chunk_index, content, similarity = row

        context_parts.append(
            f"""
            Documento: {document_id}
            Fragmento: {chunk_index}
            Contenido:
            {content}
            """
        )

        sources.append({
            "document_id": document_id,
            "chunk_index": chunk_index,
            "similarity": float(similarity),
            "content": content
        })

    context = "\n\n".join(context_parts)

    # 5. Construir el prompt para Qwen
    prompt = f"""
    Eres un asistente especializado en analizar documentos.

    Debes responder a la pregunta del usuario utilizando
    exclusivamente la información proporcionada en el contexto.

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

    # 6. Generar la respuesta mediante Qwen
    answer = await generate_response(prompt)

    return {
        "answer": answer,
        "sources": sources
    }