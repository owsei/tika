# Docling Serve

Servicio independiente de Tika basado en la imagen oficial de Docling Serve
para CPU. La imagen ocupa aproximadamente 4,4 GB y su primera descarga puede
tardar. No modifica la API RAG, que sigue utilizando Tika.

Desde la carpeta del proyecto:

```powershell
docker compose up -d --build docling
```

- API y documentación: http://localhost:5001/docs
- Interfaz web: http://localhost:5001/ui
- Desde otros contenedores de la red: `http://docling:5001`

Ejemplo de conversión de un archivo local a Markdown desde PowerShell:

```powershell
curl.exe -X POST http://localhost:5001/v1/convert/file `
  -H "accept: application/json" `
  -F "files=@DOC_RAG\Construir sistema RAG2.pdf" `
  -F "to_formats=md"
```

La respuesta JSON incluye el resultado en `document.md_content` y el estado en
`status`. Docling Serve tiene su propia API y no es compatible directamente
con los endpoints de Tika.

## Generar y guardar embeddings

El endpoint `POST /docling/embeddings` de la API del proyecto recibe un archivo,
lo convierte con Docling, divide el Markdown en fragmentos y genera vectores con
Ollama y `nomic-embed-text`. Guarda todo en las tablas independientes
`docling_documents` y `docling_document_chunks`; no modifica las tablas ni las
búsquedas existentes de Tika.

Antes de usarlo, configura `EMBED_MODEL=nomic-embed-text`, comprueba que ese
modelo está disponible en Ollama y arranca PostgreSQL y Docling:

```powershell
docker compose up -d postgres docling
```

Cuando PostgreSQL esté listo, crea las tablas una vez:

```powershell
Get-Content -Raw docling\schema.sql | docker compose exec -T postgres sh -c 'exec psql -v ON_ERROR_STOP=1 -U $POSTGRES_USER -d $POSTGRES_DB'
```

Inicia Ollama y reconstruye la API con la configuración actual del proyecto:

```powershell
docker compose up -d ollama
docker compose up -d --build api
curl.exe -X POST http://localhost:8000/docling/embeddings `
  -F "file=@DOC_RAG\Construir sistema RAG2.pdf"
```

La respuesta contiene el identificador, el modelo y el número de fragmentos
almacenados. Cada petición crea un documento nuevo; las búsquedas RAG actuales
no consultan las tablas de Docling.

El puerto se publica solo en localhost. El servicio no tiene autenticación
configurada; no lo expongas a redes no confiables sin protección adicional.
