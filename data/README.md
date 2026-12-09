# Datos

Los tickets pueden contener datos personales, por lo que **no se versionan** (ver `.gitignore`).

| Carpeta | Contenido | Quién la genera |
| --- | --- | --- |
| `data/raw/` | Imágenes originales de tickets (jpg, png…) | Tú: copia aquí las imágenes |
| `data/procesadas/` | Imagen recortada, enderezada y con contraste; las cajas de bronze se calculan sobre ella | Pipeline |
| `data/bronze/` | Un JSON por ticket con la salida del OCR sin transformar | Pipeline |
| `data/silver/` | Un JSON por ticket con los datos estructurados y validados, más `_indice.json` | Pipeline |
| `data/revision/` | Imágenes con las cajas de origen resaltadas | `review` |
| `data/correcciones.json` | Correcciones manuales (ticket, campo, valor original y corregido) y tickets revisados | `review` / `corregir` |

Cómo generarlos: ver [src/proceso-OCR2JSON_jjcb/README.md](../src/proceso-OCR2JSON_jjcb/README.md).
