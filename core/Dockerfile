# Imagem do core: cliente RPyC + estado do book em memoria + estrategia + WebSocket.
#
# O codigo e montado em /app por bind mount (docker-compose.yml), entao o
# Dockerfile instala dependencias e NAO copia o fonte — editar o core nao exige
# rebuild, apenas `docker compose restart core`.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# psycopg2-binary dispensa libpq-dev/gcc. tzdata garante que -03 nao vire UTC
# silenciosamente dentro do container.
RUN apt-get update \
 && apt-get install -y --no-install-recommends tzdata \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# O fonte vem do bind mount; esta copia serve apenas para rodar a imagem sozinha.
COPY . .

# WebSocket para o app Electron no host
EXPOSE 8765

CMD ["python", "main.py"]
