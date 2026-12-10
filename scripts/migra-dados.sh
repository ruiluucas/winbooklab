#!/usr/bin/env bash
set -euo pipefail

ORIGEM="${ORIGEM:-mercado-db}"
DESTINO="${DESTINO:-wbl-db}"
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

for TABELA in book tick book_delta_v2; do
  echo
  echo "--- $TABELA"
  N=$(docker exec "$ORIGEM" psql -U postgres -d mercado -t -A \
        -c "SELECT count(*) FROM $TABELA WHERE ts >= '$DESDE'" | tr -d ' \n')
  if [[ -z "$N" || "$N" == "0" ]]; then
    ok "$TABELA: nada para migrar desde $DESDE"
    continue
  fi
  echo "    $N linhas na origem"

  case "$TABELA" in
    tick) COLS="ts,symbol,time_msc,bid,ask,last,volume,lado_inferido,NULL::bigint" ;;
    *)    COLS="*" ;;
  esac
  docker exec "$ORIGEM" psql -U postgres -d mercado \
    -c "\copy (SELECT $COLS FROM $TABELA WHERE ts >= '$DESDE') TO STDOUT WITH (FORMAT csv)" \
    | gzip > "$TMP/$TABELA.csv.gz"
  TAM=$(du -h "$TMP/$TABELA.csv.gz" | cut -f1)
  echo "    dump: $TAM"

  docker exec "$DESTINO" psql -U postgres -d mercado \
    -c "DELETE FROM $TABELA WHERE ts >= '$DESDE'" >/dev/null

  gunzip -c "$TMP/$TABELA.csv.gz" \
    | docker exec -i "$DESTINO" psql -U postgres -d mercado \
        -c "\copy $TABELA FROM STDIN WITH (FORMAT csv)"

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
