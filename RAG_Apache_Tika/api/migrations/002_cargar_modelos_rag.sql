-- Ejecutar despues de 001_modelos_rag.sql, en la base de datos de la API.
-- El modelo debe estar instalado en Ollama. Este script no lo descarga.
-- Para registrar otros modelos, anadir filas con su nombre y tag exactos.


INSERT INTO public.modelos_rag (nombre, modelo, activo, orden, tipo_modelo )
VALUES
    ('Gemma 4 12B', 'gemma4:12b', true, 10, 1),
    ('Gemma 4 7B', 'gemma4:7b', true, 20,1),
    ('Mimo v2.6 9B', 'mimo-v2.6:9b', true, 30, 1),
    ('GPT OSS 20B', 'gpt-oss:20b', true, 40, 1),
    ('Gemma 4 e4B', 'gemma4:e4b', true, 50, 1),
    ('Gemma 4 26B', 'gemma4:26b', true, 10, 1)
    ('Nomic Embed Text', 'nomic-embed-text:latest', true, 60, 2)
ON CONFLICT (modelo) DO NOTHING;

-- No se modifican los nombres, el orden ni el estado de modelos ya registrados.
SELECT id, nombre, modelo, activo, orden
FROM public.modelos_rag
ORDER BY orden, nombre, id;



gemma4:12b                 6114515d63c1    8.0 GB    About an hour ago    
mimo-v2.6:9b               cc58eacf0e3e    6.6 GB    2 hours ago          
gpt-oss:20b                f38aa0c53da5    13 GB     2 hours ago          
gemma4:e4b                 dc35e8d9c606    6.6 GB    27 hours ago         
nomic-embed-text:latest    0a109f422b47    274 MB    5 days ago     

