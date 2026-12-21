import os
import httpx
from model_config import get_global_chat_model

async def generate_response(prompt: str, *, model: str | None = None) -> str:
    """Genera una respuesta con el modelo indicado o el predeterminado global."""
    selected_model = model if model is not None else get_global_chat_model()
    print(f"Generating response for prompt: {prompt}")
    print(f"Using LLM_URL: {os.getenv('LLM_URL')}")
    print(f"Using CHAT_MODEL: {selected_model}")
    print(f"Using EMBED_MODEL: {os.getenv('EMBED_MODEL')}")
    print(f"Prompt length: {len(prompt)}")
    print(f"Prompt preview: {prompt[:100]}")  # Muestra los primeros 100 caracteres del prompt
    async with httpx.AsyncClient(timeout=180) as client:
        response = await client.post(
            f"{os.getenv('LLM_URL')}/api/generate",
            json={
                "model": selected_model,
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
            f"{os.getenv('LLM_URL')}/api/embed",
            json={
                "model": os.getenv("EMBED_MODEL"),
                "input": text
            }
        )

        response.raise_for_status()

        return response.json()["embeddings"][0]
