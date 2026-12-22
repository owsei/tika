import test from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import { once } from "node:events";
import { readFile } from "node:fs/promises";
import { JSDOM } from "jsdom";
import { endpoints, buildRequest, readResponse, validateChatResponse, routeFor } from "../api.mjs";
import { createWebServer } from "../server.mjs";

const endpoint = (id) => endpoints.find((item) => item.id === id);

test("el combo guarda globalmente, espera confirmación y no envía preferencias locales en RAG", async (t) => {
  const [html, bundle] = await Promise.all([
    readFile(new URL("../index.html", import.meta.url), "utf8"),
    readFile(new URL("../dist/app.mjs", import.meta.url), "utf8"),
  ]);
  let model = "global-a";
  let release;
  let fail = false;
  const requests = [];
  const response = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
  async function fetchMock(url, options = {}) {
    requests.push({ url, options });
    if (url === "/app-config") return response({
      chat_model: model, embed_model: "fixed-embedding",
      modelos: [{ id: 1, nombre: "A", modelo: "global-a" }, { id: 2, nombre: "B", modelo: "global-b" }],
    });
    if (url.startsWith("/api/ai/models/default")) {
      if (fail) return response({ detail: "Base de datos no disponible" }, 503);
      await new Promise((resolve) => { release = resolve; });
      model = new URL(url, "http://localhost").searchParams.get("chat_model");
      return response({ chat_model: model, embed_model: "fixed-embedding" });
    }
    if (url.startsWith("/api/ai/askRAG")) return response({ success: true, answer: "**Respuesta**", sources: [], chat_model: model });
    throw new Error(`Consulta inesperada: ${url}`);
  }
  function browser() {
    const dom = new JSDOM(html, { url: "http://localhost/#/rag", runScripts: "outside-only" });
    t.after(() => dom.window.close());
    dom.window.fetch = fetchMock;
    dom.window.AbortSignal = AbortSignal;
    dom.window.localStorage.setItem("sne-nl.chat-model", "preferencia-antigua");
    dom.window.eval(bundle);
    return dom.window;
  }
  async function settle(window) {
    for (let i = 0; i < 50; i++) {
      if (window.document.getElementById("model-info").getAttribute("aria-busy") === "false") return;
      await new Promise(setImmediate);
    }
    assert.fail("La configuración del modelo no terminó de cargarse");
  }
  const window = browser();
  const get = (id) => window.document.getElementById(id);
  await settle(window);
  assert.deepEqual(Array.from(get("chat-model").options, (option) => option.value), ["", "global-a", "global-b"]);
  assert.equal(get("chat-model").value, "global-a");
  get("chat-model").value = "global-b";
  get("chat-model").dispatchEvent(new window.Event("change"));
  assert.equal(get("send-chat").disabled, true);
  assert.equal(get("execute-button").disabled, true);
  assert.equal(model, "global-a");
  get("chat-question").value = "Pregunta mientras se guarda";
  get("chat-form").dispatchEvent(new window.Event("submit", { cancelable: true }));
  assert.equal(requests.filter(({ url }) => url.startsWith("/api/ai/askRAG")).length, 0);
  release();
  await settle(window);
  assert.equal(get("chat-model").value, "global-b");
  const saved = requests.find(({ options }) => options.method === "PUT");
  assert.equal(new URL(saved.url, "http://localhost").searchParams.get("chat_model"), "global-b");
  const second = browser();
  await settle(second);
  assert.equal(second.document.getElementById("chat-model").value, "global-b");
  fail = true;
  get("chat-model").value = "global-a";
  get("chat-model").dispatchEvent(new window.Event("change"));
  await settle(window);
  assert.equal(get("chat-model").value, "global-b");
  assert.equal(get("models-error").hidden, false);
  assert.match(get("models-error").textContent, /Base de datos no disponible/);
  assert.equal(get("send-chat").disabled, false);
  get("chat-question").value = "Pregunta global";
  get("chat-form").dispatchEvent(new window.Event("submit", { cancelable: true }));
  const rag = requests.find(({ url }) => url.startsWith("/api/ai/askRAG"));
  assert.ok(rag);
  assert.equal(new URL(rag.url, "http://localhost").searchParams.has("chat_model"), false);
  for (let i = 0; i < 50 && get("send-chat").disabled; i++) await new Promise(setImmediate);
  assert.equal(get("send-chat").disabled, false);
  assert.match(get("chat-messages").textContent, /Modelo: global-b/);
});

test("cada operación FastAPI tiene su propia página, incluyendo GET y DELETE del documento", async () => {
  const source = await readFile(new URL("../../api/app/main.py", import.meta.url), "utf8");
  const backend = [...source.matchAll(/@app\.(get|post|put|delete|patch)\("([^"]+)"\)/g)].map(([, method, path]) => `${method.toUpperCase()} ${path}`).sort();
  assert.deepEqual(endpoints.filter((item) => item.service !== "ollama").map((item) => `${item.method} ${item.path}`).sort(), backend);
  assert.equal(new Set(endpoints.map(routeFor)).size, endpoints.length);
});

test("Ollama construye sus consultas y envía la información del modelo como JSON", () => {
  const operations = endpoints.filter((item) => item.service === "ollama");
  assert.deepEqual(operations.map((item) => `${item.method} ${item.path}`).sort(), [
    "GET /api/ps", "GET /api/tags", "GET /api/version", "POST /api/show",
  ]);
  for (const id of ["ollama-models", "ollama-running", "ollama-version"]) {
    const request = buildRequest(endpoint(id), {});
    assert.equal(request.url, `/ollama${endpoint(id).path}`);
    assert.equal(request.options.method, "GET");
    assert.equal(request.options.body, undefined);
  }
  const request = buildRequest(endpoint("ollama-show"), { model: " biblioteca/modelo:9b ", verbose: "true" });
  assert.equal(request.url, "/ollama/api/show");
  assert.equal(request.options.method, "POST");
  assert.equal(request.options.headers["Content-Type"], "application/json");
  assert.deepEqual(JSON.parse(request.options.body), { model: "biblioteca/modelo:9b", verbose: true });
  assert.deepEqual(JSON.parse(buildRequest(endpoint("ollama-show"), { model: "modelo:9b" }).options.body), { model: "modelo:9b", verbose: false });
  assert.throws(() => buildRequest(endpoint("ollama-show"), { model: " " }), /obligatorio/);
  assert.throws(() => buildRequest(endpoint("ollama-show"), { model: "modelo", verbose: "no" }), /true o false/);
  assert.equal(buildRequest(endpoint("ollama-show"), {}, { preview: true }).params[0].location, "json");
});

test("RAG usa POST y query codificada, nunca un cuerpo JSON o un historial inventado", () => {
  const request = buildRequest(endpoint("rag"), { question: "¿Qué es RAG? & Tika + Docling" });
  assert.equal(request.options.method, "POST");
  assert.equal(request.options.body, undefined);
  assert.equal(new URL(request.url, "http://localhost").searchParams.get("question"), "¿Qué es RAG? & Tika + Docling");
  assert.equal(new URL(request.url, "http://localhost").pathname, "/api/ai/askRAG");
  assert.equal(new URL(request.url, "http://localhost").searchParams.has("chat_model"), false);
  const global = buildRequest(endpoint("set-global-model"), { chat_model: "modelo-chat:9b" });
  assert.equal(global.options.method, "PUT");
  assert.equal(new URL(global.url, "http://localhost").searchParams.get("chat_model"), "modelo-chat:9b");
  assert.equal(buildRequest(endpoint("set-global-model"), {}).url, "/api/ai/models/default");
  assert.throws(() => buildRequest(endpoint("rag"), { question: "   " }), /obligatorio/);
});

test("buscadores respetan límites, filtros opcionales y desplazamiento cero", () => {
  const request = buildRequest(endpoint("document-search"), { q: "", filename: "resumen & notas.pdf", offset: "0" });
  const url = new URL(request.url, "http://localhost");
  assert.equal(url.searchParams.has("q"), false);
  assert.equal(url.searchParams.get("filename"), "resumen & notas.pdf");
  assert.equal(url.searchParams.get("limit"), "20");
  assert.equal(url.searchParams.get("offset"), "0");
  assert.throws(() => buildRequest(endpoint("ask"), { q: "abc", limit: "11" }), /hasta 10/);
  assert.throws(() => buildRequest(endpoint("semantic-search"), { q: "ab" }), /al menos 3/);
  assert.throws(() => buildRequest(endpoint("document-search"), { offset: "-1" }), /desde 0/);
  assert.throws(() => buildRequest(endpoint("document"), { document_id: "1.5" }), /entero/);
  assert.throws(() => buildRequest(endpoint("document"), {}), /obligatorio/);
  assert.equal(buildRequest(endpoint("document"), { document_id: "42" }).url, "/api/documents/42");
  assert.equal(buildRequest(endpoint("delete-document"), { document_id: "42" }).options.method, "DELETE");
});

test("archivos multipart, falso explícito y límite exacto de 25 MiB", () => {
  const file = new File(["texto de prueba"], "documento.txt", { type: "text/plain" });
  const request = buildRequest(endpoint("extract"), { file, procesar_embeddings: "false" });
  assert.equal(request.url, "/api/extract?procesar_embeddings=false");
  assert.equal(request.options.body.get("file").name, "documento.txt");
  assert.equal(request.options.headers, undefined);
  assert.equal(buildRequest(endpoint("extract"), { file }).url, "/api/extract?procesar_embeddings=true");
  assert.throws(() => buildRequest(endpoint("docling"), {}), /Selecciona/);
  assert.throws(() => buildRequest(endpoint("docling"), { file: new File([], "vacio") }), /vacío/);
  const max = new File([new Uint8Array(25 * 1024 * 1024)], "limite.bin");
  assert.equal(buildRequest(endpoint("docling"), { file: max }).options.body.get("file").size, 25 * 1024 * 1024);
  assert.throws(() => buildRequest(endpoint("docling"), { file: new File([max, "x"], "grande.bin") }), /25 MiB/);
});

test("respuestas JSON, texto y errores HTTP conservan su forma real", async () => {
  const error = await readResponse(new Response(JSON.stringify({ detail: "No encontrado" }), { status: 404, headers: { "content-type": "application/json" } }));
  assert.equal(error.ok, false);
  assert.equal(error.status, 404);
  assert.equal(error.data.detail, "No encontrado");
  assert.equal((await readResponse(new Response("Servicio no disponible", { status: 502 }))).text, "Servicio no disponible");
  await assert.rejects(readResponse(new Response("no es JSON", { headers: { "content-type": "application/json" } })), /JSON inválido/);
  assert.throws(() => validateChatResponse({ answer: "respuesta", sources: [] }), /formato esperado/);
  assert.equal(validateChatResponse({ success: true, answer: "respuesta", sources: [] }).answer, "respuesta");
});

async function listen(server) {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  return `http://127.0.0.1:${server.address().port}`;
}

async function close(server) {
  server.closeAllConnections();
  await new Promise((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
}

test("servidor sirve solo assets públicos y proxy conserva método, query y multipart", async (t) => {
  const mock = http.createServer(async (request, response) => {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    response.writeHead(request.url.startsWith("/documents/404") ? 404 : 200, { "Content-Type": "application/json" });
    response.end(JSON.stringify({ method: request.method, url: request.url, type: request.headers["content-type"], body: Buffer.concat(chunks).toString() }));
  });
  const upstream = await listen(mock);
  const server = createWebServer(upstream);
  const origin = await listen(server);
  t.after(async () => { await close(server); await close(mock); });
  const home = await fetch(origin);
  assert.equal(home.status, 200);
  assert.match(await home.text(), /bootstrap@5\.3\.3/);
  for (const asset of ["/app.mjs", "/api.mjs", "/styles.css"]) assert.equal((await fetch(`${origin}${asset}`)).status, 200);
  for (const privatePath of ["/server.mjs", "/.env", "/README.md", "/tests/web.test.mjs"]) assert.equal((await fetch(`${origin}${privatePath}`)).status, 404);
  assert.equal((await fetch(origin, { method: "POST" })).status, 405);
  const rag = await fetch(`${origin}/api/ai/askRAG?question=%C2%BFQu%C3%A9%3F`, { method: "POST" });
  const ragData = await rag.json();
  assert.equal(ragData.method, "POST");
  assert.equal(ragData.url, "/ai/askRAG?question=%C2%BFQu%C3%A9%3F");
  assert.equal(ragData.body, "");
  const form = new FormData();
  form.append("file", new File(["documento de prueba"], "prueba.txt"));
  const upload = await (await fetch(`${origin}/api/extract?procesar_embeddings=false`, { method: "POST", body: form })).json();
  assert.match(upload.type, /^multipart\/form-data; boundary=/);
  assert.match(upload.body, /documento de prueba/);
  assert.match(upload.body, /filename="prueba.txt"/);
  assert.equal(upload.url, "/extract?procesar_embeddings=false");
  assert.equal((await fetch(`${origin}/api/documents/404`)).status, 404);
  const deleted = await (await fetch(`${origin}/api/documents/42`, { method: "DELETE" })).json();
  assert.equal(deleted.method, "DELETE");
  assert.equal(deleted.url, "/documents/42");
});

test("cabecera obtiene solo los modelos sin exponer otros datos de configuración", async (t) => {
  let config = {
    chat_model: "modelo-chat:9b",
    embed_model: "modelo-embedding:latest",
    database_url: "must-not-reach-browser",
    LLM_URL: "private-upstream",
    modelos: [{ id: 1, nombre: "Chat de prueba", modelo: "modelo-chat:9b", private_value: "must-not-reach-browser" }],
  };
  let status = 200;
  const mock = http.createServer((request, response) => {
    assert.equal(request.url, "/ai/models");
    response.writeHead(status, { "Content-Type": "application/json" });
    response.end(JSON.stringify(config));
  });
  const upstream = await listen(mock);
  const server = createWebServer(upstream);
  const origin = await listen(server);
  t.after(async () => { await close(server); await close(mock); });
  const response = await fetch(`${origin}/app-config`);
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.deepEqual(await response.json(), {
    chat_model: "modelo-chat:9b",
    embed_model: "modelo-embedding:latest",
    modelos: [{ id: 1, nombre: "Chat de prueba", modelo: "modelo-chat:9b" }],
  });
  config = { chat_model: null, embed_model: "", modelos: [] };
  assert.deepEqual(await (await fetch(`${origin}/app-config`)).json(), config);
  config = { database_url: "must-not-reach-browser" };
  const invalid = await fetch(`${origin}/app-config`);
  assert.equal(invalid.status, 502);
  assert.doesNotMatch(await invalid.text(), /must-not-reach-browser/);
  config = { chat_model: "default-chat", embed_model: "", modelos: [{ id: 1 }] };
  assert.equal((await fetch(`${origin}/app-config`)).status, 502);
  status = 500;
  assert.equal((await fetch(`${origin}/app-config`)).status, 502);
});

test("Ollama usa su propio destino y limita el proxy a las cuatro operaciones de consulta", async (t) => {
  let calls = 0;
  const mock = http.createServer(async (request, response) => {
    calls++;
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    const body = Buffer.concat(chunks).toString();
    response.writeHead(body.includes("inexistente") ? 404 : 200, { "Content-Type": "application/json" });
    response.end(JSON.stringify({ method: request.method, url: request.url, type: request.headers["content-type"], body }));
  });
  const ollama = await listen(mock);
  const api = http.createServer((request, response) => { response.end("api"); });
  const upstream = await listen(api);
  const server = createWebServer(upstream, ollama);
  const origin = await listen(server);
  t.after(async () => { await close(server); await close(api); await close(mock); });
  for (const id of ["ollama-models", "ollama-running", "ollama-version", "ollama-show"]) {
    const request = buildRequest(endpoint(id), { model: "modelo:9b" });
    const response = await fetch(`${origin}${request.url}`, request.options);
    assert.equal(response.status, 200);
    const data = await response.json();
    assert.equal(data.url, endpoint(id).path);
    assert.equal(data.method, endpoint(id).method);
    if (id === "ollama-show") {
      assert.equal(data.type, "application/json");
      assert.deepEqual(JSON.parse(data.body), { model: "modelo:9b", verbose: false });
    } else assert.equal(data.body, "");
  }
  const missing = buildRequest(endpoint("ollama-show"), { model: "inexistente" });
  assert.equal((await fetch(`${origin}${missing.url}`, missing.options)).status, 404);
  for (const path of ["/ollama/api/pull", "/ollama/api/delete", "/ollama//another-host/api/tags"]) {
    assert.equal((await fetch(`${origin}${path}`, { method: "POST" })).status, 404);
  }
  for (const [path, method, allowed] of [["/api/tags", "DELETE", "GET"], ["/api/show", "GET", "POST"]]) {
    const response = await fetch(`${origin}/ollama${path}`, { method });
    assert.equal(response.status, 405);
    assert.equal(response.headers.get("allow"), allowed);
  }
  assert.equal(calls, 5);
  assert.equal(await (await fetch(`${origin}/api/health`)).text(), "api");
  for (const value of ["file:///tmp", "http://localhost/base", "http://user:password@localhost"]) {
    assert.throws(() => createWebServer(upstream, value), /OLLAMA_UPSTREAM/);
  }
});

test("Ollama no disponible devuelve un error explícito sin usar la API como alternativa", async (t) => {
  const unavailable = http.createServer();
  const ollama = await listen(unavailable);
  await close(unavailable);
  const server = createWebServer("http://127.0.0.1:8000", ollama);
  const origin = await listen(server);
  t.after(() => close(server));
  const response = await fetch(`${origin}/ollama/api/version`);
  assert.equal(response.status, 502);
  assert.match((await response.json()).detail, /Ollama/);
});

test("proxy devuelve un error explícito si la API no está disponible", async (t) => {
  const unavailable = http.createServer();
  const upstream = await listen(unavailable);
  await close(unavailable);
  const server = createWebServer(upstream);
  const origin = await listen(server);
  t.after(() => close(server));
  const response = await fetch(`${origin}/api/health`);
  assert.equal(response.status, 502);
  assert.match((await response.json()).detail, /No se pudo conectar/);
  const models = await fetch(`${origin}/app-config`);
  assert.equal(models.status, 502);
  assert.match((await models.json()).detail, /No se pudo cargar/);
});
