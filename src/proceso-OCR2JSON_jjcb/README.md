# proceso-OCR2JSON_jjcb

Convierte imágenes de tickets de supermercado en datos **bronze** (OCR sin transformar) y **silver** (datos
estructurados, tipados y validados, en JSON). Especificación: `.docs/Especificaciones extracción de datos de tickets (capa silver).md`.

```
imagen → OpenCV → OCR por consenso (RapidOCR) → bronze.json → reglas/regex → normalización → Pydantic + nota → silver.json
```

Componentes pequeños que corren en CPU. **La nota la calcula siempre el código.**

**OCR por consenso.** Un detector localiza las cajas y varios reconocedores leen cada recorte; el texto se elige por voto ponderado por
puntuación (`OCR_MODELOS`, por defecto `v6,v5latin`). El modelo PP-OCRv6 es multilingüe y a veces lee un ideograma ("日") donde hay una "B";
los PP-OCRv5 `latin`/`en` solo conocen caracteres latinos y fallan en otros sitios. Bronze conserva la lectura de cada modelo en `candidatos`.

**LLM desactivado por defecto.** En las pruebas con tickets reales ni Qwen2.5 1.5B/3B ni Qwen3 4B superaron a las reglas, y su salida solo se
aceptaba si cuadraba con el total (no lo hizo nunca). Se puede activar con `--con-llm` o `USE_LLM=1` (`qwen2.5:1.5b` vía Ollama).

## Opción A · 100 % local

Requisitos: [uv](https://docs.astral.sh/uv/) (o Python 3.10–3.12) y, opcionalmente, [Ollama](https://ollama.com).

```bash
cd src/proceso-OCR2JSON_jjcb
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
source .venv/bin/activate
# ollama pull qwen2.5:1.5b          # solo si vas a usar --con-llm

python -m ocr2json check            # valida dependencias, modelos OCR, Ollama y carpetas
cp mis_tickets/*.jpg ../../data/raw/
python -m ocr2json run              # data/raw → data/bronze + data/silver  (run ya ejecuta check antes)
python -m ocr2json run --con-llm    # opcional: fallback LLM (requiere Ollama)
```

`check` informa de cada fallo con la acción para arreglarlo. Los modelos OCR se descargan la primera vez (hace falta red). Ollama solo se
comprueba si se usa el LLM; cualquier otra dependencia ausente aborta `run`.

## Opción B · Docker

```bash
cd src/proceso-OCR2JSON_jjcb
docker compose up -d ollama
docker compose run --rm ollama-pull   # una sola vez: descarga qwen2.5:1.5b al volumen
docker compose run --rm app           # procesa ../../data/raw
```

## Revisión manual

```bash
python -m ocr2json review <ticket_id>                       # imagen con las cajas de origen en data/revision/
python -m ocr2json corregir <ticket_id> total 12.40         # registra la corrección; bronze no se modifica
python -m ocr2json corregir <ticket_id> "productos[0].importe" 1.25
python -m ocr2json ajuste                                   # campos corregidos / campos revisados
```

## Configuración (variables de entorno)

`TICKETS_DATA_DIR` (por defecto `<repo>/data`), `OCR_MODELOS` (`v6,v5latin`; también `v5en`), `OCR_LANG` (`es`), `USE_LLM` (`0`),
`OLLAMA_URL` (`http://localhost:11434`), `LLM_MODEL` (`qwen2.5:1.5b`). Pesos de la nota y umbrales en `ocr2json/config.py`.

**LLM externo (API compatible con OpenAI).** `LLM_PROVIDER=openai` usa `LLM_BASE_URL` (por defecto opencode,
`https://opencode.ai/inference/openai/v1`) y `LLM_API_KEY`; `LLM_MODEL` es el id del modelo del proveedor. Se pide salida con
`json_schema` y, si el modelo no lo admite, `json_object`. Nota: los modelos gratuitos de opencode no se pueden usar por API
(responden `FreeUsageLimitError`); hace falta un modelo de pago o suscripción.

```bash
LLM_PROVIDER=openai LLM_MODEL=gpt-5-nano LLM_API_KEY=... python -m ocr2json run --con-llm
```

## Pruebas

```bash
python -m pytest tests
```

## Resultados con 12 tickets reales (sin etiquetar: "cuadra" = suma de importes igual al total impreso)

| OCR | Cuadran |
| --- | --- |
| v6 solo (antes) | 6 / 12 |
| consenso v6 + v5latin (por defecto) | **8 / 12** |

Probados sin mejora: v6 tiny (5), v6 medium (6, 12× más lento), detector v5 server (6, 10× más lento).

## Limitaciones conocidas

- **Resolución de la foto.** Los 4 tickets que no cuadran miden entre 256 y 299 px de ancho (texto de unos 15 px de alto); ampliarlos no
  recupera la información. Los tickets de Lidl que sí cuadran miden ≥ 304 px. Conviene fotografiar a más resolución (≥ 800 px de ancho).
- Las reglas se han ajustado con 12 tickets (Lidl, El Jamón y otros); falta una prueba con tickets etiquetados a mano.
- Los importes que el OCR lee con dígitos confundidos solo se reparan si la reparación hace cuadrar el ticket, y quedan marcados para revisión.
- Los pesos de la nota son la propuesta inicial del spec, sin calibrar. IVA, propinas y criterio de aceptación siguen pendientes.
- `ticket_id` es un hash del contenido de la imagen: la misma imagen siempre da el mismo id.
