import os
from urllib import response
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

    payload = {
        "model": selected_model,  # identificador exacto de /v1/models
        "messages": [
            {"role": "system", "content": "Responde de forma breve y clara."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.3,
        "max_tokens": 256,
        "stream": False,

    }
    
    
    async with httpx.AsyncClient(timeout=180) as client:
        response = await client.post(
            f"{os.getenv('LLM_URL')}/chat/completions",
            headers={"Content-Type": "application/json"},
            json=payload
        )

        response.raise_for_status()

        # Formato OpenAI-compatible de LM Studio:
        # {"choices": [{"message": {"content": "..."}}]}
        answer = response.json()["choices"][0]["message"]["content"]
        if not isinstance(answer, str):
            raise ValueError("LM Studio no devolvió texto en choices[0].message.content")
        return answer

async def generate_embedding(text: str) -> list[float]:
    """Genera un vector mediante Nomic Embed Text."""

    payload = {
        "model": os.getenv("EMBED_MODEL"),
        "input": text
    }

    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.post(
            f"{os.getenv('LLM_URL')}/embeddings",
            headers={"Content-Type": "application/json"},
            json=payload
        )

         # Formato OpenAI-compatible de LM Studio:
        # {"data": [{"embedding": [0.1, -0.2, ...]}]}
        vector = response.json()["data"][0]["embedding"]
        if not isinstance(vector, list):
            raise ValueError("LM Studio no devolvió una lista en data[0].embedding")
        return [float(value) for value in vector]