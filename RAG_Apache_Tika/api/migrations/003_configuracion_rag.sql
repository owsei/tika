-- Ejecutar despues de 001_modelos_rag.sql en la base de datos de la API.
-- Una unica fila conserva el modelo global. Sin fila se usa CHAT_MODEL del entorno.
CREATE TABLE IF NOT EXISTS public.configuracion_rag (
    id smallint PRIMARY KEY CHECK (id = 1),
    chat_model varchar(200) NOT NULL REFERENCES public.modelos_rag (modelo)
);
