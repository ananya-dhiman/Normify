# Normify backend.
#
# docker-compose referenced `build: ./backend` but no Dockerfile existed, so
# `docker compose up` failed before starting anything. This is that file.
FROM python:3.12-slim

WORKDIR /app

# Build tooling for lxml and pdfplumber's wheels, removed after install.
RUN apt-get update \
 && apt-get install -y --no-install-recommends gcc g++ libxml2-dev libxslt1-dev \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
 && apt-get purge -y gcc g++ && apt-get autoremove -y

COPY . .

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
