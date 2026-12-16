CREATE TABLE IF NOT EXISTS public.modelos_rag (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre varchar(120) NOT NULL CHECK (length(btrim(nombre)) > 0),
    modelo varchar(200) NOT NULL UNIQUE
        CHECK (length(modelo) > 0 AND modelo = btrim(modelo)),
    activo boolean NOT NULL DEFAULT true,
    orden integer NOT NULL DEFAULT 0
);
