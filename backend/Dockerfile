FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Tesseract's English model, for the OCR fallback on PDFs whose text can't be
# read (app/ingest/ocr.py). PyMuPDF has Tesseract compiled in and needs only
# this data: about 4 MB, without the tesseract program and its libraries.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
ENV TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Render, Fly and Railway all inject the port to bind on. 8000 is the local default.
ENV PORT=8000
EXPOSE 8000

# Shell form so $PORT expands, and so migrations run before the first request.
# A deploy that serves traffic against an un-migrated database fails on every
# query, which is a confusing way to find out the release step was missing.
CMD alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT}
