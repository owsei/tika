const documentId = { name: "document_id", label: "ID del documento", type: "number", location: "path", required: true };
const query = { name: "q", label: "Pregunta o texto", type: "textarea", location: "query", required: true, minLength: 3 };
const file = { name: "file", label: "Documento", type: "file", location: "multipart/form-data", required: true, hint: "Máximo 25 MiB. El documento se almacenará en la base de datos." };
const limit = (value, max) => ({ name: "limit", label: "Máximo de resultados", type: "number", location: "query", min: 1, max, default: value });
const text = (name, label) => ({ name, label, type: "text", location: "query" });

export const endpoints = [
  { id: "rag", path: "/ai/askRAG", method: "POST", group: "Conversación", title: "Chat RAG", description: "Pregunta, conecta ideas y encuentra respuestas en tus documentos.", fields: [{ name: "question", label: "Pregunta", type: "textarea", location: "query", required: true }] },
  { id: "documents", path: "/documents", method: "GET", group: "Documentos", title: "Listar documentos", description: "Consulta los documentos almacenados y sus metadatos.", fields: [] },
  { id: "document-search", path: "/documents/search", method: "GET", group: "Documentos", title: "Buscar documentos", description: "Filtra la biblioteca por texto, nombre de archivo o tipo de contenido.", fields: [text("q", "Texto de búsqueda"), text("filename", "Nombre de archivo"), text("content_type", "Tipo MIME"), limit(20, 100), { name: "offset", label: "Desplazamiento", type: "number", location: "query", min: 0, default: 0 }] },
  { id: "document", path: "/documents/{document_id}", method: "GET", group: "Documentos", title: "Ver documento", description: "Recupera el texto extraído, los metadatos y los detalles de un documento.", fields: [documentId] },
  { id: "extract", path: "/extract", method: "POST", group: "Documentos", title: "Extraer con Tika", description: "Extrae texto y metadatos de un archivo, guárdalo y genera sus embeddings si lo necesitas.", fields: [file, { name: "procesar_embeddings", label: "Generar embeddings", type: "boolean", location: "query", default: true }] },
  { id: "docling", path: "/docling/embeddings", method: "POST", group: "Documentos", title: "Procesar con Docling", description: "Convierte un documento a Markdown y almacena sus fragmentos y embeddings con Docling.", fields: [file] },
  { id: "delete-document", path: "/documents/{document_id}", method: "DELETE", group: "Documentos", title: "Eliminar documento", description: "Elimina un documento de la biblioteca. Esta operación modifica la base de datos.", fields: [documentId], destructive: true },
  { id: "semantic-search", path: "/ai/search", method: "GET", group: "Inteligencia artificial", title: "Búsqueda semántica", description: "Encuentra fragmentos documentales por su significado.", fields: [query, limit(5, 20)] },
  { id: "ask", path: "/ai/ask", method: "GET", group: "Inteligencia artificial", title: "Preguntar a documentos", description: "Consulta el endpoint de preguntas y examina su respuesta completa.", fields: [query, limit(5, 10)] },
  { id: "process-embeddings", path: "/ai/embedding/process/{document_id}", method: "POST", group: "Inteligencia artificial", title: "Generar embeddings", description: "Procesa los fragmentos de un documento ya almacenado.", fields: [documentId] },
  { id: "test-ai", path: "/ai/test", method: "POST", group: "Pruebas", title: "Probar modelo IA", description: "Pide al modelo una explicación breve sobre Apache Tika.", fields: [] },
  { id: "test-embedding", path: "/ai/embedding/test", method: "POST", group: "Pruebas", title: "Probar embedding", description: "Comprueba las dimensiones y una muestra del vector generado.", fields: [] },
  { id: "test-chunk", path: "/ai/chunk/test", method: "POST", group: "Pruebas", title: "Probar fragmentación", description: "Inspecciona cómo se divide un texto de ejemplo en fragmentos.", fields: [] },
  { id: "test-relevance", path: "/ai/relevance/test", method: "GET", group: "Pruebas", title: "Probar relevancia", description: "Compara la evaluación de un fragmento relevante y otro irrelevante.", fields: [] },
  { id: "ollama-models", service: "ollama", path: "/api/tags", method: "GET", group: "Ollama", title: "Modelos disponibles", description: "Lista los modelos instalados en Ollama, con su tamaño y detalles. Este listado es independiente del catálogo modelos_rag.", fields: [] },
  { id: "ollama-show", service: "ollama", path: "/api/show", method: "POST", group: "Ollama", title: "Información del modelo", description: "Consulta los detalles, parámetros y capacidades de un modelo instalado, sin cargarlo para generar respuestas.", fields: [
    { name: "model", label: "Nombre del modelo", type: "text", location: "json", required: true, hint: "Nombre exacto y tag tal como aparecen en «Modelos disponibles»." },
    { name: "verbose", label: "Información ampliada", type: "boolean", location: "json", default: false, hint: "Incluye los metadatos completos; la respuesta puede ser grande." },
  ] },
  { id: "ollama-running", service: "ollama", path: "/api/ps", method: "GET", group: "Ollama", title: "Modelos en ejecución", description: "Muestra los modelos cargados en memoria, su uso de VRAM y su caducidad.", fields: [] },
  { id: "ollama-version", service: "ollama", path: "/api/version", method: "GET", group: "Ollama", title: "Versión de Ollama", description: "Consulta la versión del servidor Ollama configurado para la aplicación.", fields: [] },
  { id: "welcome", path: "/", method: "GET", group: "Sistema", title: "Información de la API", description: "Consulta la información que publica la API. Su respuesta puede incluir configuración sensible; no la compartas.", fields: [] },
  { id: "models", path: "/ai/models", method: "GET", group: "Sistema", title: "Modelos RAG", description: "Consulta los modelos de chat activos en modelos_rag y los modelos configurados por defecto.", fields: [] },
  { id: "set-global-model", path: "/ai/models/default", method: "PUT", group: "Sistema", title: "Cambiar modelo global", description: "Cambia el modelo de chat para todos los usuarios. Deja el parámetro vacío para restablecer CHAT_MODEL del entorno.", fields: [text("chat_model", "Modelo global de chat")] },
  { id: "health", path: "/health", method: "GET", group: "Sistema", title: "Estado del servicio", description: "Comprueba que la API está disponible.", fields: [] },
  { id: "health-tika", path: "/health/tika", method: "GET", group: "Sistema", title: "Estado de Tika", description: "Comprueba la conexión con Apache Tika y consulta su versión.", fields: [] },
  { id: "health-database", path: "/health/database", method: "GET", group: "Sistema", title: "Estado de PostgreSQL", description: "Comprueba la conexión con la base de datos documental.", fields: [] },
];

export function routeFor(endpoint) {
  // GET and DELETE share a path, so the operation is part of the page address.
  return `#/${endpoint.id}`;
}

export function buildRequest(endpoint, values, { preview = false } = {}) {
  let path = endpoint.path;
  const search = new URLSearchParams();
  const params = [];
  const json = {};
  let body;
  for (const field of endpoint.fields) {
    const value = values[field.name] ?? field.default ?? "";
    if (field.type === "file") {
      if (!preview && (!value || value.size === 0)) throw new Error("Selecciona un documento que no esté vacío.");
      if (!preview && value.size > 25 * 1024 * 1024) throw new Error("El archivo supera el límite de 25 MiB.");
      params.push({ name: field.name, location: field.location, value: value.name || "(selecciona un archivo)" });
      if (!preview) {
        body = new FormData();
        body.append(field.name, value);
      }
      continue;
    }
    let normalized = String(value).trim();
    if (field.type === "boolean") {
      if (!preview && ![true, false, "true", "false"].includes(value)) throw new Error(`${field.label}: selecciona true o false.`);
      normalized = String(value);
    }
    if (!preview && field.required && !normalized) throw new Error(`${field.label}: este parámetro es obligatorio.`);
    if (!preview && normalized && field.minLength && normalized.length < field.minLength) throw new Error(`${field.label}: escribe al menos ${field.minLength} caracteres.`);
    if (!preview && normalized && field.type === "number") {
      const number = Number(normalized);
      if (!Number.isSafeInteger(number) || (field.min !== undefined && number < field.min) || (field.max !== undefined && number > field.max)) {
        throw new Error(`${field.label}: introduce un entero${field.min !== undefined ? ` desde ${field.min}` : ""}${field.max !== undefined ? ` hasta ${field.max}` : ""}.`);
      }
    }
    if (field.location === "path") {
      path = path.replace(`{${field.name}}`, normalized ? encodeURIComponent(normalized) : `{${field.name}}`);
    } else if (field.location === "json") {
      json[field.name] = field.type === "boolean" ? normalized === "true" : normalized;
    } else if (normalized !== "") {
      search.set(field.name, normalized);
    }
    params.push({ name: field.name, location: field.location, value: normalized || "(sin especificar)" });
  }
  const suffix = search.size ? `?${search}` : "";
  const hasJson = endpoint.fields.some((field) => field.location === "json");
  if (hasJson) body = JSON.stringify(json);
  const prefix = endpoint.service === "ollama" ? "/ollama" : "/api";
  return {
    url: `${prefix}${path}${suffix}`,
    upstreamPath: `${path}${suffix}`,
    options: { method: endpoint.method, ...(body ? { body } : {}), ...(hasJson ? { headers: { "Content-Type": "application/json" } } : {}) },
    params,
  };
}

export async function readResponse(response) {
  const raw = await response.text();
  let data = raw;
  if (response.headers.get("content-type")?.includes("application/json") && raw) {
    try {
      data = JSON.parse(raw);
    } catch {
      throw new Error(`La API devolvió JSON inválido (HTTP ${response.status}).`);
    }
  }
  return { ok: response.ok, status: response.status, data, text: typeof data === "string" ? data : JSON.stringify(data, null, 2) };
}

export function errorDetail(data) {
  if (data && typeof data === "object" && "detail" in data) {
    return typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail, null, 2);
  }
  return typeof data === "string" ? data : JSON.stringify(data, null, 2);
}

export function validateChatResponse(data) {
  if (!data || data.success !== true || typeof data.answer !== "string" || !Array.isArray(data.sources)) {
    throw new Error("La respuesta de /ai/askRAG no tiene el formato esperado (success, answer y sources).");
  }
  return data;
}
