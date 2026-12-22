-- El modelo global se valida contra el proveedor, no contra modelos_rag.
ALTER TABLE public.configuracion_rag
    DROP CONSTRAINT IF EXISTS configuracion_rag_chat_model_fkey;
