import os
import httpx

async def generate_response(prompt: str) -> str:
    """Genera una respuesta mediante el modelo Qwen."""
    print(f"Generating response for prompt: {prompt}")
    print(f"Using OLLAMA_URL: {os.getenv('OLLAMA_URL')}")
    print(f"Using CHAT_MODEL: {os.getenv('CHAT_MODEL')}")
    print(f"Using EMBED_MODEL: {os.getenv('EMBED_MODEL')}")
    print(f"Prompt length: {len(prompt)}")
    print(f"Prompt preview: {prompt[:100]}")  # Muestra los primeros 100 caracteres del prompt
    async with httpx.AsyncClient(timeout=180) as client:
        response = await client.post(
            f"{os.getenv('OLLAMA_URL')}/api/generate",
            json={
                "model": os.getenv("CHAT_MODEL"),
                "prompt": prompt,
                "stream": False
            }
        )

        response.raise_for_status()

        return response.json()["response"]

async def generate_embedding(text: str) -> list[float]:
    """Genera un vector mediante Nomic Embed Text."""

    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.post(
            f"{os.getenv('OLLAMA_URL')}/api/embed",
            json={
                "model": os.getenv("EMBED_MODEL"),
                "input": text
            }
        )

        response.raise_for_status()

        return response.json()["embeddings"][0]
