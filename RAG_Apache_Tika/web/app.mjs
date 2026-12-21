import { endpoints, routeFor, buildRequest, readResponse, errorDetail, validateChatResponse } from "./api.mjs";
import { renderMarkdown } from "./markdown.mjs";

const $ = (id) => document.getElementById(id);
let current;
let activeRequest;
let messages = [];
const formValues = new Map();
let selectedChatModel = "";
let modelsLoaded = false;
let modelSaving = false;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function loadModels() {
  $("model-info").setAttribute("aria-busy", "true");
  $("retry-models").disabled = true;
  $("models-error").hidden = true;
  $("chat-model").disabled = true;
  $("embed-model").textContent = "Cargando…";
  try {
    const response = await fetch("/app-config", { headers: { Accept: "application/json" }, signal: AbortSignal.timeout(12_000) });
    const result = await readResponse(response);
    if (!result.ok) throw new Error(`No se pudieron consultar los modelos (HTTP ${result.status}).`);
    const data = result.data;
    if (!data || ["chat_model", "embed_model"].some((key) => data[key] !== null && typeof data[key] !== "string") || !Array.isArray(data.modelos)) {
      throw new Error("La información de los modelos tiene un formato incorrecto.");
    }
    const select = $("chat-model");
    select.replaceChildren(new Option("Usar CHAT_MODEL del entorno", ""));
    for (const model of data.modelos) {
      select.add(new Option(model.nombre === model.modelo ? model.modelo : `${model.nombre} · ${model.modelo}`, model.modelo));
    }
    selectedChatModel = data.chat_model || "";
    if (selectedChatModel && !data.modelos.some((model) => model.modelo === selectedChatModel)) {
      const actual = new Option(`Actual · ${selectedChatModel}`, selectedChatModel);
      actual.disabled = true;
      select.add(actual);
    }
    select.value = selectedChatModel;
    if (!selectedChatModel) showModelNotice("No hay un modelo de chat global configurado. Selecciona uno del catálogo.");
    modelsLoaded = true;
    select.disabled = modelSaving || Boolean(activeRequest);
    $("embed-model").textContent = data.embed_model?.trim() || "No configurado";
    $("retry-models").textContent = "Actualizar modelos";
    if (current?.id === "rag") updatePreview();
  } catch (error) {
    console.error("Error al consultar los modelos:", error);
    modelsLoaded = false;
    selectedChatModel = "";
    $("chat-model").replaceChildren(new Option("No disponible", ""));
    $("embed-model").textContent = "No disponible";
    showModelNotice("No se pudo cargar la información de los modelos.");
    $("retry-models").textContent = "Reintentar modelos";
    if (current?.id === "rag") updatePreview();
  } finally {
    $("model-info").setAttribute("aria-busy", "false");
    $("retry-models").hidden = false;
    $("retry-models").disabled = modelSaving || Boolean(activeRequest);
  }
}

function showModelNotice(text) {
  $("models-error").textContent = text;
  $("models-error").hidden = false;
}

async function saveGlobalChatModel() {
  if (modelSaving || activeRequest) return;
  const model = $("chat-model").value;
  modelSaving = true;
  $("chat-model").disabled = true;
  $("retry-models").disabled = true;
  $("send-chat").disabled = true;
  $("execute-button").disabled = true;
  $("model-info").setAttribute("aria-busy", "true");
  showModelNotice("Guardando el modelo global…");
  try {
    const response = await fetch(`/api/ai/models/default?${new URLSearchParams({ chat_model: model })}`, {
      method: "PUT",
      headers: { Accept: "application/json" },
      signal: AbortSignal.timeout(12_000),
    });
    const result = await readResponse(response);
    if (!result.ok) throw new Error(errorDetail(result.data));
    if (!result.data || typeof result.data.chat_model !== "string" || !result.data.chat_model.trim()) {
      throw new Error("La API no confirmó el modelo global.");
    }
    await loadModels();
  } catch (error) {
    console.error("No se pudo confirmar el modelo global:", error);
    $("chat-model").value = selectedChatModel;
    showModelNotice(`No se pudo confirmar el cambio global: ${error.message}. Pulsa «Actualizar modelos» para comprobar el estado del servidor.`);
  } finally {
    modelSaving = false;
    $("model-info").setAttribute("aria-busy", "false");
    setRequestBusy(false);
    setChatBusy(false);
  }
}

$("chat-model").addEventListener("change", saveGlobalChatModel);

function setMenu(open) {
  document.body.classList.toggle("menu-open", open);
  $("sidebar-overlay").hidden = !open;
  $("menu-toggle").setAttribute("aria-expanded", String(open));
}

for (const group of new Set(endpoints.map((endpoint) => endpoint.group))) {
  const section = element("div", "nav-group");
  section.append(element("h2", "nav-group-title", group));
  for (const endpoint of endpoints.filter((item) => item.group === group)) {
    const link = element("a", "endpoint-link");
    link.href = routeFor(endpoint);
    link.dataset.endpoint = endpoint.id;
    link.append(element("span", "nav-method", endpoint.method), element("span", "", endpoint.title));
    link.addEventListener("click", () => setMenu(false));
    section.append(link);
  }
  $("endpoint-count").textContent = endpoints.length;
  $("endpoint-nav").append(section);
}

function valuesForCurrent() {
  if (current.id === "rag") return { question: $("chat-question").value };
  return Object.fromEntries(new FormData($("endpoint-form")));
}

function updatePreview() {
  if (!current) return;
  const request = buildRequest(current, valuesForCurrent(), { preview: true });
  $("request-url").textContent = `${location.origin}${request.url}`;
  const contract = $("request-contract");
  contract.replaceChildren();
  for (const param of request.params) {
    const row = element("div", "contract-row");
    row.append(element("code", "", param.name), element("span", "location", param.location), element("span", "", param.value));
    contract.append(row);
  }
  if (!request.params.length) contract.append(element("p", "contract-note", "Este endpoint no recibe parámetros ni cuerpo."));
  const ollama = current.service === "ollama";
  contract.append(element("p", "contract-note", `Destino en ${ollama ? "Ollama" : "la API"}: ${current.method} ${current.path}. El prefijo ${ollama ? "/ollama" : "/api"} se elimina en el proxy local.`));
  if (current.fields.some((field) => field.type === "file")) {
    contract.append(element("p", "contract-note", "Cuerpo multipart/form-data. El navegador genera Content-Type y su boundary automáticamente."));
  } else if (current.fields.some((field) => field.location === "json")) {
    contract.append(element("p", "contract-note", "Cuerpo JSON (Content-Type: application/json)."), element("pre", "contract-note", request.options.body));
  } else {
    contract.append(element("p", "contract-note", "Sin cuerpo de petición. Los parámetros indicados como query se envían en la URL."));
  }
}

function renderFields(endpoint) {
  const container = $("parameter-fields");
  container.replaceChildren();
  if (endpoint.destructive) container.append(element("p", "warning-note", "Operación irreversible. Se pedirá confirmación antes de eliminar el documento."));
  if (!endpoint.fields.length) {
    container.append(element("p", "empty-parameters", "Todo listo. Este endpoint no necesita parámetros: puedes ejecutar la petición directamente."));
  }
  const saved = formValues.get(endpoint.id) || {};
  for (const field of endpoint.fields) {
    const wrapper = element("div", "field");
    const label = element("label", "form-label", `${field.label}${field.required ? " *" : ""}`);
    const inputId = `field-${field.name}`;
    label.htmlFor = inputId;
    label.append(element("span", "field-location", field.location));
    let input;
    if (field.type === "boolean") {
      input = element("select", "form-select");
      for (const [value, title] of [["true", "Sí · true"], ["false", "No · false"]]) {
        const option = element("option", "", title);
        option.value = value;
        input.append(option);
      }
    } else {
      input = element(field.type === "textarea" ? "textarea" : "input", "form-control");
      if (field.type === "textarea") input.rows = 4;
      else input.type = field.type;
    }
    input.id = inputId;
    input.name = field.name;
    input.required = Boolean(field.required);
    if (field.min !== undefined) input.min = field.min;
    if (field.max !== undefined) input.max = field.max;
    if (field.minLength) input.minLength = field.minLength;
    if (field.type === "number") input.step = "1";
    if (field.type !== "file") input.value = saved[field.name] ?? field.default ?? "";
    wrapper.append(label, input);
    if (field.hint) {
      const hint = element("div", "form-text", field.hint);
      hint.id = `${inputId}-hint`;
      input.setAttribute("aria-describedby", hint.id);
      wrapper.append(hint);
    }
    container.append(wrapper);
  }
}

function setButtonBusy(id, busy, idleLabel, busyLabel) {
  $(id).disabled = busy;
  $(id).setAttribute("aria-busy", String(busy));
  $(`${id}-spinner`).hidden = !busy;
  $(`${id}-label`).textContent = busy ? busyLabel : idleLabel;
  $(`${id}-arrow`).hidden = busy;
}

function setRequestBusy(busy) {
  setButtonBusy("execute-button", busy, "Ejecutar petición", "Procesando…");
  $("execute-button").disabled = busy || modelSaving;
  $("chat-model").disabled = busy || modelSaving || !modelsLoaded;
  $("retry-models").disabled = busy || modelSaving || $("model-info").getAttribute("aria-busy") === "true";
  $("cancel-request").hidden = !busy;
}

function renderPage() {
  if (current && current.id !== "rag") {
    formValues.set(current.id, Object.fromEntries([...new FormData($("endpoint-form"))].filter(([, value]) => typeof value === "string")));
  }
  activeRequest?.abort();
  activeRequest = undefined;
  const route = location.hash.slice(2);
  current = endpoints.find((endpoint) => endpoint.id === route || endpoint.path === `/${route}`);
  if (!route) {
    location.replace(routeFor(endpoints[0]));
    return;
  }
  setMenu(false);
  $("copy-feedback").textContent = "";
  document.querySelectorAll(".endpoint-link").forEach((link) => {
    const selected = link.dataset.endpoint === current?.id;
    link.classList.toggle("active", selected);
    if (selected) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  $("endpoint-view").hidden = !current || current.id === "rag";
  $("chat-view").hidden = current?.id !== "rag";
  document.querySelector(".request-panel").hidden = !current;
  if (!current) {
    $("page-title").textContent = "Página no encontrada.";
    $("page-description").textContent = "Elige un endpoint en el menú lateral.";
    $("breadcrumb").textContent = "No encontrado";
    return;
  }
  document.title = `${current.title} · SNE-NL`;
  $("breadcrumb").textContent = current.title;
  $("page-eyebrow").textContent = current.group.toUpperCase();
  $("page-title").textContent = current.id === "rag" ? "Habla con tus documentos." : current.title;
  $("page-description").textContent = current.description;
  $("page-number").textContent = `${String(endpoints.indexOf(current) + 1).padStart(2, "0")} / ${endpoints.length}`;
  $("request-method").textContent = current.method;
  $("request-method").className = `method ${current.method.toLowerCase()}`;
  $("request-details").open = current.id !== "rag";
  setRequestBusy(false);
  $("response-status").className = "response-status";
  $("response-status").textContent = "Sin ejecutar";
  $("response-meta").textContent = "El resultado aparecerá aquí al enviar la petición.";
  $("response-output").textContent = "Todavía no hay una respuesta. Configura los parámetros y pulsa «Ejecutar petición».";
  if (current.id === "rag") renderChat();
  else renderFields(current);
  setChatBusy(false);
  updatePreview();
}

function requestError(error, controller) {
  if (controller.signal.aborted) {
    return error?.name === "TimeoutError" || controller.signal.reason?.name === "TimeoutError"
      ? "La petición superó los 10 minutos de espera. Comprueba el estado del modelo y vuelve a intentarlo."
      : "Petición cancelada. El servidor podría continuar procesándola.";
  }
  return error instanceof TypeError
    ? `No se pudo completar la conexión con la API. Comprueba que el servicio está activo. ${error.message}`
    : error.message;
}

async function performRequest(endpoint, values, onResponse) {
  const request = buildRequest(endpoint, values);
  const controller = new AbortController();
  activeRequest = controller;
  const timer = setTimeout(() => controller.abort(new DOMException("Tiempo agotado", "TimeoutError")), 600_000);
  const started = performance.now();
  try {
    const response = await fetch(request.url, { ...request.options, signal: controller.signal, headers: { ...request.options.headers, Accept: "application/json" } });
    const result = await readResponse(response);
    onResponse(result, Math.round(performance.now() - started), controller);
  } catch (error) {
    onResponse({ ok: false, status: null, text: requestError(error, controller) }, Math.round(performance.now() - started), controller);
  } finally {
    clearTimeout(timer);
    if (activeRequest === controller) activeRequest = undefined;
  }
}

$("endpoint-form").addEventListener("input", updatePreview);
$("endpoint-form").addEventListener("change", updatePreview);
$("endpoint-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (activeRequest || modelSaving) return;
  const endpoint = current;
  const values = valuesForCurrent();
  try {
    buildRequest(endpoint, values);
  } catch (error) {
    $("response-status").textContent = "Revisa los parámetros";
    $("response-status").className = "response-status error";
    $("response-output").textContent = error.message;
    return;
  }
  if (endpoint.destructive && !confirm(`¿Eliminar definitivamente el documento ${values.document_id}? Esta acción no se puede deshacer.`)) return;
  setRequestBusy(true);
  $("response-status").textContent = "En curso";
  $("response-status").className = "response-status";
  $("response-meta").textContent = "Esperando a la API. Los modelos pueden tardar varios minutos.";
  $("response-output").textContent = "Enviando petición…";
  await performRequest(endpoint, values, (result, elapsed, controller) => {
    if (activeRequest !== controller || current !== endpoint) return;
    $("response-status").className = `response-status ${result.ok ? "success" : "error"}`;
    $("response-status").textContent = result.status ? `HTTP ${result.status}` : "Sin respuesta";
    $("response-output").textContent = result.text || "(Respuesta sin cuerpo)";
    $("response-meta").textContent = `${result.ok ? "Petición completada" : "No se pudo completar la petición"} · ${(elapsed / 1000).toFixed(2)} s`;
    setRequestBusy(false);
    if (result.ok && endpoint.id === "set-global-model") loadModels();
  });
});

function renderWelcome() {
  const welcome = element("div", "chat-welcome");
  welcome.append(element("div", "welcome-symbol", "✳"), element("h2", "", "Tu biblioteca tiene respuestas."), element("p", "", "Haz una pregunta y deja que tus documentos hablen.\nEl motor RAG buscará los fragmentos que puedan ayudarte."));
  const suggestions = element("div", "suggestions");
  for (const [label, question] of [["DESCUBRE", "¿Qué es Apache Tika y para qué sirve?"], ["CONECTA IDEAS", "¿Cómo se utiliza Apache Tika en un sistema RAG?"]]) {
    const button = element("button", "suggestion");
    button.type = "button";
    button.append(element("small", "", label), element("span", "", question));
    button.addEventListener("click", () => {
      $("chat-question").value = question;
      updatePreview();
      $("chat-question").focus();
    });
    suggestions.append(button);
  }
  welcome.append(suggestions);
  return welcome;
}

function renderMessage(message) {
  const article = element("article", `message ${message.role}${message.error ? " error" : ""}`);
  article.append(element("div", "avatar", message.role === "user" ? "TÚ" : "SN"));
  const card = element("div", "message-card");
  card.append(element("div", "message-label", message.role === "user" ? "TÚ" : message.pending ? "SNE-NL · CONSULTANDO DOCUMENTOS" : message.error ? "SNE-NL · NO SE COMPLETÓ LA CONSULTA" : "SNE-NL · RESPUESTA DOCUMENTAL"));
  if (message.data?.chat_model) card.append(element("div", "form-text", `Modelo: ${message.data.chat_model}`));
  const content = element("div", "message-text");
  if (message.role === "assistant" && message.data && !message.error && !message.pending) {
    content.classList.add("markdown-body");
    content.append(renderMarkdown(message.text, window));
  } else {
    content.textContent = message.text;
  }
  card.append(content);
  if (message.data) {
    const sources = element("details", "source-list");
    sources.append(element("summary", "", message.data.sources.length === 1 ? "1 fuente documental" : `${message.data.sources.length} fuentes documentales`));
    if (!message.data.sources.length) sources.append(element("p", "form-text", "La API no ha devuelto fuentes para esta respuesta."));
    for (const source of message.data.sources) {
      const sourceCard = element("div", "source-card");
      if (source && typeof source === "object") {
        sourceCard.append(element("strong", "", source.filename || `Documento ${source.document_id ?? "sin identificar"}`));
        const info = [`ID: ${source.document_id ?? "—"}`, `Fragmento: ${source.chunk_index ?? "—"}`];
        if (typeof source.similarity === "number") info.push(`Similitud: ${(source.similarity * 100).toFixed(1)} %`);
        sourceCard.append(element("span", "", info.join(" · ")));
        if (typeof source.content === "string") sourceCard.append(element("p", "", source.content));
      } else {
        sourceCard.textContent = String(source);
      }
      sources.append(sourceCard);
    }
    card.append(sources);
    const raw = element("details", "raw-response");
    raw.append(element("summary", "", `Ver respuesta JSON · ${(message.elapsed / 1000).toFixed(2)} s`), element("pre", "", JSON.stringify(message.data, null, 2)));
    card.append(raw);
  }
  article.append(card);
  return article;
}

function renderChat() {
  const container = $("chat-messages");
  container.replaceChildren();
  if (!messages.length) container.append(renderWelcome());
  for (const message of messages) container.append(renderMessage(message));
  container.scrollTop = container.scrollHeight;
}

function setChatBusy(busy) {
  setButtonBusy("send-chat", busy, "Enviar", "Esperando…");
  $("send-chat").disabled = busy || modelSaving;
  $("cancel-chat").hidden = !busy;
  $("chat-question").readOnly = busy;
  $("new-chat").disabled = busy;
  $("chat-model").disabled = busy || modelSaving || !modelsLoaded;
  $("retry-models").disabled = busy || modelSaving || $("model-info").getAttribute("aria-busy") === "true";
  $("chat-state").textContent = busy ? "Buscando fuentes y preparando la respuesta…" : "Respuestas basadas en tu biblioteca";
}

$("chat-question").addEventListener("input", () => {
  $("chat-question").setCustomValidity("");
  updatePreview();
});
$("chat-question").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $("chat-form").requestSubmit();
  }
});
$("chat-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (activeRequest || modelSaving || current?.id !== "rag") return;
  const question = $("chat-question").value.trim();
  if (!question) {
    $("chat-question").setCustomValidity("Escribe una pregunta que no esté vacía.");
    $("chat-question").reportValidity();
    return;
  }
  messages.push({ role: "user", text: question });
  const reply = { role: "assistant", text: "Consultando los documentos… La respuesta puede tardar unos minutos.", pending: true };
  messages.push(reply);
  renderChat();
  setChatBusy(true);
  await performRequest(current, { question }, (result, elapsed, controller) => {
    reply.pending = false;
    reply.elapsed = elapsed;
    try {
      if (!result.ok) throw new Error(result.status ? `HTTP ${result.status} · ${errorDetail(result.data)}` : result.text);
      reply.data = validateChatResponse(result.data);
      reply.text = reply.data.answer;
    } catch (error) {
      reply.error = true;
      reply.text = error.message;
    }
    if (current?.id === "rag" && activeRequest === controller) {
      renderChat();
      setChatBusy(false);
      if (!reply.error) {
        $("chat-question").value = "";
      }
      $("chat-question").focus();
    }
  });
});

$("cancel-request").addEventListener("click", () => activeRequest?.abort());
$("cancel-chat").addEventListener("click", () => activeRequest?.abort());
$("new-chat").addEventListener("click", () => {
  if (messages.length && !confirm("¿Vaciar la conversación actual? Solo se borra el historial visible, no los documentos.")) return;
  messages = [];
  $("chat-question").value = "";
  if (current?.id === "rag") {
    renderChat();
    updatePreview();
    setMenu(false);
    $("chat-question").focus();
  } else location.hash = routeFor(endpoints[0]);
});
$("copy-url").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText($("request-url").textContent);
    $("copy-feedback").textContent = "URL copiada.";
  } catch {
    $("copy-feedback").textContent = "No se pudo acceder al portapapeles. Selecciona la URL y cópiala manualmente.";
  }
});
$("menu-toggle").addEventListener("click", () => {
  const open = !document.body.classList.contains("menu-open");
  setMenu(open);
  if (open) document.querySelector(".endpoint-link.active, .endpoint-link").focus();
});
document.querySelector(".skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  setMenu(false);
  $("main").focus();
});
$("sidebar-overlay").addEventListener("click", () => {
  setMenu(false);
  $("menu-toggle").focus();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && document.body.classList.contains("menu-open")) {
    setMenu(false);
    $("menu-toggle").focus();
  }
});
window.addEventListener("hashchange", renderPage);
$("retry-models").addEventListener("click", loadModels);
renderPage();
loadModels();
