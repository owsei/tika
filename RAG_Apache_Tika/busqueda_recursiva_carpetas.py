import argparse
import asyncio
import mimetypes
import os
import sys
from pathlib import Path

from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from procesar_carpeta import extract_document


def mostrar_error(error: OSError) -> None:
    raise error


async def procesar_archivos(carpeta: Path) -> int:
    errores = 0
    try:
        for directorio, _, archivos in os.walk(carpeta, onerror=mostrar_error):
            for archivo in archivos:
                ruta = Path(directorio) / archivo
                tipo = mimetypes.guess_type(ruta.name)[0] or "application/octet-stream"
                try:
                    with ruta.open("rb") as contenido:
                        fichero = UploadFile(
                            file=contenido,
                            filename=ruta.name,
                            headers=Headers({"content-type": tipo}),
                        )
                        resultado = await extract_document(fichero)
                    if resultado.get("stored") is not True:
                        print(
                            f"Error al procesar {ruta}: {resultado.get('error', 'resultado inválido')}. "
                            "El documento podría haberse guardado parcialmente.",
                            file=sys.stderr,
                        )
                        errores += 1
                    else:
                        print(f"Procesado: {ruta} (id: {resultado['id']})")
                except (HTTPException, OSError) as error:
                    detalle = error.detail if isinstance(error, HTTPException) else str(error)
                    print(f"Error al procesar {ruta}: {detalle}", file=sys.stderr)
                    errores += 1
    except OSError as error:
        print(f"Error al recorrer la carpeta: {error}", file=sys.stderr)
        return 1
    return 1 if errores else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extrae y guarda los archivos de una carpeta y sus subcarpetas."
    )
    parser.add_argument("carpeta", type=Path, help="Carpeta donde buscar")
    args = parser.parse_args()

    if not args.carpeta.is_dir():
        parser.error(f"La ruta no es una carpeta accesible: {args.carpeta}")

    return asyncio.run(procesar_archivos(args.carpeta))


if __name__ == "__main__":
    sys.exit(main())
