# SNE-NL: laboratorio documental

Interfaz en espanol con Bootstrap 5.3.3, colores blanco y rojo, menu lateral
rojo `#b52828` con textos blancos,
menu lateral y 19 paginas enlazables (rutas hash), una por operacion de la API.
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

- La cabecera muestra un selector de modelos de chat RAG y el modelo fijo de
  embeddings. El endpoint local `/app-config` consulta `/ai/models` y devuelve
  unicamente los nombres y el catalogo publico de `modelos_rag`, sin URLs de
  conexion ni credenciales. "Actualizar modelos" vuelve a consultar la tabla.
- La seleccion se guarda en `localStorage` de este navegador y se envia como
  `chat_model` en cada pregunta RAG. No modifica `CHAT_MODEL` ni afecta a otros
  navegadores, a los endpoints de prueba ni a los embeddings. La opcion "Por
  defecto" omite ese parametro y sigue utilizando `CHAT_MODEL`.
- Solo se admiten modelos activos de la tabla. Un modelo retirado de la tabla
  se rechaza al consultar; al actualizar el catalogo se restablece el
  predeterminado con un aviso. Si la consulta falla, se puede reintentar.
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

Las pruebas contrastan las 19 operaciones con las rutas del backend y verifican
parametros, archivos, errores, proxy HTTP con una API simulada local y conversion
segura de Markdown. No llaman a Ollama ni modifican documentos reales.

## Catalogo de modelos RAG en PostgreSQL

Aplicar una vez la migracion aditiva desde la raiz del proyecto. Usa la base
configurada en el contenedor PostgreSQL, que debe coincidir con `DATABASE_URL`:

```powershell
Get-Content -Raw .\api\migrations\001_modelos_rag.sql | docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Despues, registrar el modelo inicial con
[`002_cargar_modelos_rag.sql`](../api/migrations/002_cargar_modelos_rag.sql):

```powershell
Get-Content -Raw .\api\migrations\002_cargar_modelos_rag.sql | docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Ambos scripts se pueden repetir. El segundo registra `gemma4:12b` si no existe,
sin sobrescribir los nombres, el orden ni el estado de registros existentes.
Para cargar otros modelos, anadir filas al `VALUES` con sus tags de Ollama.
Tras ejecutar el script, pulsar "Actualizar modelos" en la web.

Dar de alta modelos de **chat** mediante SQL, por ejemplo desde pgAdmin:

```sql
INSERT INTO modelos_rag (nombre, modelo, orden)
VALUES ('Gemma 4 12B', 'gemma4:12b', 10)
ON CONFLICT (modelo) DO UPDATE
SET nombre = EXCLUDED.nombre, activo = true, orden = EXCLUDED.orden;

SELECT id, nombre, modelo, activo, orden FROM modelos_rag ORDER BY orden, nombre;

-- Retirar una opcion sin borrar su registro:
UPDATE modelos_rag SET activo = false WHERE modelo = 'gemma4:12b';
```

`nombre` es la etiqueta visible; `modelo` es el nombre exacto de Ollama, incluido
su tag. `activo` permite ocultar una opcion y `orden` determina su posicion.
No se descargan modelos automaticamente: deben estar instalados en el servidor
Ollama configurado por `LLM_URL`. No registrar aqui modelos de embeddings.
La opcion predeterminada de entorno sigue disponible aunque la tabla este vacia.

El modelo seleccionado se utiliza para la respuesta y para el reranking RAG
cuando este esta habilitado. Cada respuesta incluye `chat_model` y la web
conserva esa informacion en su mensaje, aunque luego cambies de modelo.

Pruebas de API, sin llamadas a modelos reales:

```powershell
python -m unittest discover -s .\api\tests -v
```
