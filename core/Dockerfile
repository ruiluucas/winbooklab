# Imagem do core: cliente RPyC + estado do book em memoria + estrategia + WebSocket.
#
# O codigo pode chegar de duas formas:
#   - bind mount (docker-compose.yml), onde editar o core so pede restart;
#   - COPY abaixo, para a imagem rodar sozinha (docker run sem volume).
#
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/python

WORKDIR /app

# tzdata: sem ele o container fica em UTC e o `ts` gravado sai 3 h adiantado
# em relacao a sessao da B3. --no-install-recommends para nao puxar doc/man.
RUN apt-get update \
 && apt-get install -y --no-install-recommends tzdata \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# O fonte: pacote em python/winbookcore + entrypoint python/main.py
COPY python ./python
COPY main.py ./main.py
COPY sql ./sql

# WebSocket para o app Electron no host
EXPOSE 8765

# NAO usar `python -u` extra: PYTHONUNBUFFERED ja resolve e o SIGTERM e tratado
# pelo proprio main.py (asyncio loop.add_signal_handler). Em exec form o
# python e PID 1 e recebe o sinal direto do docker.
CMD ["python", "main.py"]
