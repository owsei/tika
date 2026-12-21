import http from "node:http";
import https from "node:https";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { dirname, join, resolve } from "node:path";

const directory = dirname(fileURLToPath(import.meta.url));
const assets = new Map([
  ["/", ["index.html", "text/html; charset=utf-8"]],
  ["/index.html", ["index.html", "text/html; charset=utf-8"]],
  ["/app.mjs", ["dist/app.mjs", "text/javascript; charset=utf-8"]],
  ["/api.mjs", ["api.mjs", "text/javascript; charset=utf-8"]],
  ["/styles.css", ["styles.css", "text/css; charset=utf-8"]],
]);

function jsonError(response, status, detail) {
  if (response.destroyed) return;
  if (response.headersSent) {
    response.destroy();
    return;
  }
  response.removeHeader("Content-Length");
  response.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
  response.end(JSON.stringify({ detail }));
}

const ollamaOperations = new Map([
  ["/api/tags", "GET"],
  ["/api/show", "POST"],
  ["/api/ps", "GET"],
  ["/api/version", "GET"],
]);

function upstreamOrigin(upstream, name) {
  let target;
  try {
    target = new URL(upstream);
  } catch {
    throw new Error(`${name} debe ser un origen HTTP(S) válido.`);
  }
  if (!["http:", "https:"].includes(target.protocol) || target.username || target.password || target.pathname !== "/" || target.search || target.hash) {
    throw new Error(`${name} debe ser un origen HTTP(S) sin ruta, credenciales ni parámetros.`);
  }
  return target;
}

export function createWebServer(upstream = "http://127.0.0.1:8000", ollamaUpstream = "http://127.0.0.1:11434") {
  const target = upstreamOrigin(upstream, "API_UPSTREAM");
  const ollamaTarget = upstreamOrigin(ollamaUpstream, "OLLAMA_UPSTREAM");
  const server = http.createServer(async (request, response) => {
    response.setHeader("X-Content-Type-Options", "nosniff");
    response.setHeader("Referrer-Policy", "no-referrer");
    response.setHeader("Cache-Control", "no-store");
    response.setHeader("Content-Security-Policy", "default-src 'self'; style-src 'self' https://cdn.jsdelivr.net; script-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'");
    const url = new URL(request.url, "http://localhost");
    const isOllama = url.pathname === "/ollama" || url.pathname.startsWith("/ollama/");
    if (isOllama || url.pathname === "/api" || url.pathname.startsWith("/api/")) {
      const path = url.pathname.slice(isOllama ? 7 : 4) || "/";
      if (isOllama) {
        const method = ollamaOperations.get(path);
        if (!method) {
          jsonError(response, 404, "Operación de Ollama no disponible en esta web.");
          return;
        }
        if (request.method !== method) {
          response.setHeader("Allow", method);
          jsonError(response, 405, "Método no permitido para esta operación de Ollama.");
          return;
        }
      }
      const proxyTarget = isOllama ? ollamaTarget : target;
      const service = isOllama ? "Ollama" : "la API";
      // Assign the path separately: a user-controlled //path must never change the upstream host.
      const destination = new URL(proxyTarget);
      destination.pathname = path;
      destination.search = url.search;
      const headers = { ...request.headers, host: proxyTarget.host };
      for (const name of ["connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer", "transfer-encoding", "upgrade"]) delete headers[name];
      const proxy = (proxyTarget.protocol === "https:" ? https : http).request(destination, { method: request.method, headers }, (apiResponse) => {
        response.statusCode = apiResponse.statusCode;
        for (const name of ["content-type", "content-length"]) {
          if (apiResponse.headers[name]) response.setHeader(name, apiResponse.headers[name]);
        }
        apiResponse.on("error", () => {
          console.error(`La respuesta de ${service} se interrumpió.`);
          jsonError(response, 502, `La respuesta de ${service} se interrumpió.`);
        });
        apiResponse.pipe(response);
      });
      proxy.setTimeout(600_000, () => {
        jsonError(response, 504, `La consulta a ${service} superó los 10 minutos de espera.`);
        proxy.destroy();
      });
      proxy.on("error", (error) => {
        console.error(`Error de conexión con ${service}: ${error.code || error.name}`);
        jsonError(response, 502, isOllama
          ? "No se pudo conectar con Ollama. Comprueba que esté disponible y que OLLAMA_UPSTREAM sea correcto."
          : "No se pudo conectar con la API. Comprueba que el servicio api esté disponible y que API_UPSTREAM sea correcto.");
      });
      request.on("aborted", () => proxy.destroy());
      response.on("close", () => {
        if (!response.writableFinished) proxy.destroy();
      });
      request.pipe(proxy);
      return;
    }
    if (!["GET", "HEAD"].includes(request.method)) {
      response.setHeader("Allow", "GET, HEAD");
      jsonError(response, 405, "Método no permitido para archivos estáticos.");
      return;
    }
    if (url.pathname === "/app-config") {
      try {
        const apiResponse = await fetch(new URL("/ai/models", target), { headers: { Accept: "application/json" }, signal: AbortSignal.timeout(10_000), redirect: "error" });
        if (!apiResponse.ok) {
          console.error(`No se pudieron consultar los modelos: HTTP ${apiResponse.status}`);
          jsonError(response, 502, "No se pudo consultar la configuración de los modelos en la API.");
          return;
        }
        const config = await apiResponse.json();
        if (!config || ["chat_model", "embed_model"].some((key) => config[key] !== null && typeof config[key] !== "string") || !Array.isArray(config.modelos) || config.modelos.some((model) => !model || !Number.isSafeInteger(model.id) || typeof model.nombre !== "string" || typeof model.modelo !== "string")) {
          console.error("La API devolvió una configuración de modelos con formato incorrecto.");
          jsonError(response, 502, "La API no devolvió una configuración de modelos válida.");
          return;
        }
        const content = JSON.stringify({
          chat_model: config.chat_model,
          embed_model: config.embed_model,
          modelos: config.modelos.map(({ id, nombre, modelo }) => ({ id, nombre, modelo })),
        });
        response.writeHead(200, { "Content-Type": "application/json; charset=utf-8" });
        response.end(request.method === "HEAD" ? undefined : content);
      } catch (error) {
        console.error(`Error al consultar la configuración de modelos: ${error.name}`);
        jsonError(response, error.name === "TimeoutError" ? 504 : 502, "No se pudo cargar la configuración de los modelos desde la API.");
      }
      return;
    }
    const asset = assets.get(url.pathname);
    if (!asset) {
      jsonError(response, 404, "Recurso no encontrado.");
      return;
    }
    try {
      const content = await readFile(join(directory, asset[0]));
      response.writeHead(200, { "Content-Type": asset[1], "Content-Length": content.length });
      response.end(request.method === "HEAD" ? undefined : content);
    } catch (error) {
      console.error(`No se pudo servir ${asset[0]}: ${error.code || error.name}`);
      jsonError(response, 500, "No se pudo leer un archivo de la web.");
    }
  });
  server.requestTimeout = 660_000;
  return server;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === resolve(process.argv[1])) {
  const port = Number(process.env.PORT || 8080);
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error("PORT debe ser un entero entre 1 y 65535.");
  const server = createWebServer(process.env.API_UPSTREAM, process.env.OLLAMA_UPSTREAM);
  server.on("error", (error) => {
    console.error(`No se pudo iniciar la web: ${error.message}`);
    process.exitCode = 1;
  });
  server.listen(port, process.env.HOST || "127.0.0.1", () => {
    console.log(`SNE-NL disponible en http://localhost:${port}`);
  });
}
