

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
