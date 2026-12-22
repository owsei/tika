import os
from urllib import response
import httpx
if __package__:
    from .model_config import get_global_chat_model
else:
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
        "messages": [{"role": "user", "content": prompt}]
    }
    print(f"Payload: {payload}")
    url_completions = f"{os.getenv('LLM_URL')}/chat/completions"
    print(f"URL completions: {url_completions}")
    print(f"LLM_URL: {os.getenv('LLM_URL')}")
    print(f"EMBED_MODEL: {os.getenv('EMBED_MODEL')}")
    print(f"Prompt: {prompt}")
    print(f"Payload: {payload}")

    
    url_completions = f"{os.getenv('LLM_URL')}/chat/completions"
    print(f"URL completions: {url_completions}")
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            response = await client.post(
                url_completions,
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
    except httpx.HTTPError as e:
        print(f"HTTP error occurred: {e}")
        raise
    except Exception as e:
        print(f"An error occurred: {e}")
        raise

async def generate_embedding(text: str) -> list[float]:
    """Genera un vector mediante Nomic Embed Text."""

    payload = {
        "model": os.getenv("EMBED_MODEL"),
        "input": text
    }
    print(f"Generating embedding for text: {text}")
    print(f"Payload: {payload}")
    try:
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
    except httpx.HTTPError as e:
        print(f"HTTP error occurred: {e}")
        raise
    except Exception as e:
        print(f"An error occurred: {e}")
        raise