FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 TICKETS_DATA_DIR=/data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Descarga los modelos OCR en la imagen para que funcione sin red en ejecución
COPY ocr2json ./ocr2json
RUN python -c "from ocr2json.ocr import precargar; [precargar(m) for m in ('v6','v5latin','v5en')]"
ENTRYPOINT ["python", "-m", "ocr2json"]
CMD ["run", "--sin-check"]
