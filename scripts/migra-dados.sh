#!/usr/bin/env bash
# Migra os dados capturados no Postgres antigo para o banco do container.
#
# Por que existe: entre 16 e 18/11 foram capturadas 5,7M linhas no banco local
# (`mercado-db`, porta 5434). Recapturar é impossível — o mercado não repete.
# Este script move o histórico para o banco que o `docker compose` usa.
#
# Uso:
#   ./scripts/migra-dados.sh                 # copia tudo
#   ./scripts/migra-dados.sh --desde 2026-11-18   # só de uma data em diante
#
# É idempotente na prática: cada tabela é copiada por faixa de data, e a
# primeira coisa que faz é remover o que já existe naquele intervalo. Rodar
# duas vezes não duplica.
set -euo pipefail

ORIGEM="${ORIGEM:-mercado-db}"          # container antigo
DESTINO="${DESTINO:-wbl-db}"            # container do compose
DESDE="${1:-}"
if [[ "${1:-}" == "--desde" ]]; then DESDE="${2:-}"; fi
DESDE="${DESDE:-1970-01-01}"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

ok()   { printf '\033[32m[ok]\033[0m %s\n' "$*"; }
erro() { printf '\033[31m[erro]\033[0m %s\n' "$*" >&2; exit 1; }

docker inspect "$ORIGEM" >/dev/null 2>&1 || erro "container de origem '$ORIGEM' nao existe"
docker inspect "$DESTINO" >/dev/null 2>&1 || erro "container de destino '$DESTINO' nao existe (docker compose up -d db)"

echo "== migrando dados desde $DESDE =="
echo "   origem:  $ORIGEM"
echo "   destino: $DESTINO"

# Ordem importa: book_delta_v2 e derivado, mas nao depende de FK, entao a
# ordem aqui e so para o log ficar legivel.
for TABELA in book tick book_delta_v2; do
  echo
  echo "--- $TABELA"
  # 1. conta o que existe na origem
  N=$(docker exec "$ORIGEM" psql -U postgres -d mercado -t -A \
        -c "SELECT count(*) FROM $TABELA WHERE ts >= '$DESDE'" | tr -d ' \n')
  if [[ -z "$N" || "$N" == "0" ]]; then
    ok "$TABELA: nada para migrar desde $DESDE"
    continue
  fi
  echo "    $N linhas na origem"

  # 2. dump comprimido da faixa.
  # t_recv_ns existe no schema novo mas NAO no banco antigo: o dump precisa
  # emitir NULL explicito, senao o COPY recebe menos colunas que a tabela
  # (COPY csv omite nulos à direita).
  case "$TABELA" in
    tick) COLS="ts,symbol,time_msc,bid,ask,last,volume,lado_inferido,NULL::bigint" ;;
    *)    COLS="*" ;;
  esac
  docker exec "$ORIGEM" psql -U postgres -d mercado \
    -c "\copy (SELECT $COLS FROM $TABELA WHERE ts >= '$DESDE') TO STDOUT WITH (FORMAT csv)" \
    | gzip > "$TMP/$TABELA.csv.gz"
  TAM=$(du -h "$TMP/$TABELA.csv.gz" | cut -f1)
  echo "    dump: $TAM"

  # 3. apaga a faixa no destino (idempotencia) e copia
  docker exec "$DESTINO" psql -U postgres -d mercado \
    -c "DELETE FROM $TABELA WHERE ts >= '$DESDE'" >/dev/null

  gunzip -c "$TMP/$TABELA.csv.gz" \
    | docker exec -i "$DESTINO" psql -U postgres -d mercado \
        -c "\copy $TABELA FROM STDIN WITH (FORMAT csv)"

  # 4. confere
  M=$(docker exec "$DESTINO" psql -U postgres -d mercado -t -A \
        -c "SELECT count(*) FROM $TABELA WHERE ts >= '$DESDE'" | tr -d ' \n')
  [[ "$M" == "$N" ]] || erro "$TABELA: origem tem $N, destino tem $M"
  ok "$TABELA: $M linhas migradas"
done

echo
echo "== resumo do destino =="
docker exec "$DESTINO" psql -U postgres -d mercado -c "
  SELECT 'book' AS tabela, count(*) AS linhas, min(ts)::date AS desde, max(ts)::date AS ate FROM book
  UNION ALL SELECT 'tick', count(*), min(ts)::date, max(ts)::date FROM tick
  UNION ALL SELECT 'book_delta_v2', count(*), min(ts)::date, max(ts)::date FROM book_delta_v2"
