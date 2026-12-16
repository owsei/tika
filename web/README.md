# SNE-NL: laboratorio documental

Interfaz en espanol con Bootstrap 5.3.3, colores blanco y rojo, menu lateral
rojo `#b52828` con textos blancos,
menu lateral y 18 paginas enlazables (rutas hash), una por operacion de la API.
GET y DELETE de un documento tienen paginas independientes.

## Con Docker Compose

Desde la raiz del proyecto:

```powershell
docker compose up -d --build web
```

Abrir <http://localhost:8080>. Compose tambien inicia las dependencias de la API.
Si ya estan ejecutandose y solo quieres levantar la web:

```powershell
docker compose up -d --build --no-deps web
```

## Sin Docker

Requiere Node.js 24 LTS. Instalar las dependencias y compilar el JavaScript
una vez (y repetir la compilacion si cambia el codigo del cliente).
Con la API escuchando en el puerto 8000, desde la raiz del proyecto:

```powershell
npm.cmd --prefix .\web ci
npm.cmd --prefix .\web run build
node .\web\server.mjs
```

Opcionalmente, configurar otro origen de API o puerto:

```powershell
$env:API_UPSTREAM = "http://127.0.0.1:8000"
$env:PORT = "8080"
node .\web\server.mjs
```

El servidor local escucha en loopback por defecto. En Docker escucha en todas
las interfaces. No publiques esta consola en Internet sin autenticacion:
permite cargar y eliminar documentos, y el endpoint raiz de la API puede
devolver configuracion sensible.

## Funcionamiento

- La cabecera muestra los valores reales de `chat_model` y `embed_model` de la
  API, consultados al cargar la web. El endpoint local `/app-config` filtra la
  respuesta de la raiz de la API y devuelve unicamente esos dos campos, sin
  reenviar URLs de conexion ni credenciales. Si falla la consulta, se muestra
  un aviso y un boton para reintentar; un modelo vacio figura como no configurado.
- La web llama a `/api/...` en su propio origen. El servidor elimina `/api`
  y reenvia la peticion al origen fijo `API_UPSTREAM`: no requiere cambiar CORS
  ni los endpoints existentes.
- Cada pagina muestra metodo, URL real, parametros, ubicacion de cada parametro,
  estado HTTP, duracion y respuesta. Ninguna peticion se ejecuta al navegar.
- Los archivos se envian como `multipart/form-data`, con limite de 25 MiB.
  `procesar_embeddings` se envia como parametro de consulta, tambien cuando es
  `false`. Las eliminaciones requieren confirmacion.
- El chat envia `POST /ai/askRAG?question=...`, sin cuerpo JSON, conforme a la
  firma actual de FastAPI. Muestra mensajes, fuentes desplegables y JSON completo.
- Las respuestas del asistente se convierten de Markdown a HTML con Marked
  y se sanean con DOMPurify antes de mostrarse. Se admiten titulos, listas,
  enlaces, citas, tablas y bloques de codigo. No se cargan imagenes ni se
  permiten scripts, formularios o atributos de eventos del contenido generado.
  Los mensajes del usuario, errores, fuentes y JSON se mantienen como texto.
  Estas librerias se incluyen en el JavaScript local, sin enviar la respuesta
  a servicios externos.
- El boton de enviar muestra un spinner y "Esperando..." durante la consulta;
  recupera su estado al recibir la respuesta, cancelar o producirse un error.
- Todos los botones de ejecucion de endpoints muestran tambien un spinner junto
  a "Procesando..." hasta finalizar, cancelar o fallar la peticion.
- La conversacion solo vive en memoria y se pierde al recargar. La API no recibe
  el historial: cada pregunta es independiente. No se simula streaming.
- Enter envia; Mayus + Enter inserta una linea. Se pueden cancelar las peticiones
  y hay un tiempo maximo de espera de 10 minutos. Cancelar o cambiar de pagina
  no garantiza detener el procesamiento que ya haya comenzado en el backend.
- Bootstrap se carga desde jsDelivr y necesita acceso a Internet. Las preguntas,
  documentos y respuestas se envian unicamente a la API configurada.
- No abrir el HTML como `file://`: utilizar el servidor o Docker.

## Pruebas

Desde la raiz del proyecto:

```powershell
npm.cmd --prefix .\web test
```

Las pruebas contrastan las 18 operaciones con las rutas del backend y verifican
parametros, archivos, errores, proxy HTTP con una API simulada local y conversion
segura de Markdown. No llaman a Ollama ni modifican documentos reales.
