#!/usr/bin/env bash
# Validação ao vivo do coletor em WING27 — 28/12/2026 (sessão atípica, fora
# da regra de aceite da H1). SOMENTE LEITURA: não altera código nem core/.
# Uso: bash research/validacao_wing27_20261228.sh [pre|inicio|fim]
set -uo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ" || exit 1
FASE="${1:-pre}"
PY="$RAIZ/.venv/bin/python"
DB_PW="$(grep '^DB_PASSWORD=' "$RAIZ/.env" 2>/dev/null | cut -d= -f2-)"
DSN="postgresql://postgres:${DB_PW}@127.0.0.1:${WBL_DB_PORT:-5435}/mercado"
BASE_LOG="$RAIZ/logs/validacao_wing27_20261228.txt"

echo "=== validacao WING27 28/12 — fase ${FASE} — $(date '+%F %T %Z') ===" | tee -a "$BASE_LOG"

if [ "$FASE" = "pre" ]; then
  echo "-- [1] porta 8765 (ws só existe com WBL_CANAL=ws) e SHM" | tee -a "$BASE_LOG"
  ss -ltnp 2>/dev/null | grep -E ':8765|:8766' || echo "  sem listener em :8765/:8766 (esperado com WBL_CANAL=shm)"
  ls -la /dev/shm/winbooklab 2>/dev/null || echo "  SHM /dev/shm/winbooklab ausente (core parado/ainda subindo)"
  echo "-- [2] config: Config().simbolo e WBL_SIMBOLO no ambiente/container" | tee -a "$BASE_LOG"
  PYTHONPATH="$RAIZ/core/python" "$PY" - <<'PY' 2>&1 | tee -a "$BASE_LOG"
from winbookcore.infra.config import Config
c = Config()
print("  Config().simbolo =", c.simbolo, "| WBL_SIMBOLO env =", __import__("os").getenv("WBL_SIMBOLO"))
PY
  echo "-- [3] wbl-core env (WBL_SIMBOLO deve estar ausente ou = WING27)" | tee -a "$BASE_LOG"
  docker inspect wbl-core --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null \
    | grep -E 'WBL_SIMBOLO|WBL_ESTRATEGIA|WBL_CANAL' || echo "  (wbl-core nao esta rodando ou sem env)"
  echo "-- [4] ponte :18812 e MT5 terminal" | tee -a "$BASE_LOG"
  ss -ltn 2>/dev/null | grep ':18812' || echo "  18812 fechado"
  pgrep -fa terminal64.exe | head -2 || echo "  terminal64.exe ausente"
  echo "-- [5] linha de base: MT5 ocupado no ponte.log e uso de disco" | tee -a "$BASE_LOG"
  OCUP=$(grep -c 'MT5 ocupado' "$RAIZ/logs/ponte.log" 2>/dev/null || echo 0)
  echo "$OCUP" > "$RAIZ/logs/.base_ocupado_20261228"
  echo "  MT5 ocupado (baseline) = $OCUP"
  df -h / | tail -1
  echo "-- [6] preflight.sh" | tee -a "$BASE_LOG"
  bash scripts/preflight.sh 2>&1 | tail -25 | tee -a "$BASE_LOG"
fi

if [ "$FASE" = "inicio" ]; then
  echo "-- [A] assinatura MT5/Wine no log do wbl-core" | tee -a "$BASE_LOG"
  docker compose logs --since 10m core 2>&1 | grep -iE 'symbol_select|market_book_add|symbol|WING27|WINZ26|ponte ok' | tail -20 | tee -a "$BASE_LOG"
  echo "-- [B] estado de coleta no canal (SHM protobuf / ws) — leitura" | tee -a "$BASE_LOG"
  PYTHONPATH="$RAIZ/core/python" "$PY" - <<'PY' 2>&1 | tee -a "$BASE_LOG"
import os, struct, time
p = os.environ.get("WBL_SHM_PATH") or f"/dev/shm/{os.environ.get('WBL_SHM','winbooklab')}"
try:
    st = os.stat(p); idade = time.time() - st.st_mtime
    print(f"  SHM {p}: {st.st_size} B, mtime idade {idade:.2f}s")
    if idade > 15:
        print("  AVISO: SHM parado > 15 s (core sem publicar?)")
except FileNotFoundError:
    print(f"  SHM ausente: {p}")
try:
    from winbookcore.canal.shm import CanalSHM
    print("  canal shm importavel")
except Exception as e:
    print("  shm import falhou:", e)
PY
  echo "-- [C] conexoes :18812 com a coleta rodando (esperado ~4, sem crescer)" | tee -a "$BASE_LOG"
  ss -tn 2>/dev/null | grep ':18812' | wc -l | sed 's/^/  conexoes 18812 = /'
  echo "-- [D] offset MT5 (so se a ponte permitir chamada RPyC)" | tee -a "$BASE_LOG"
  "$PY" - <<'PY' 2>&1 | tee -a "$BASE_LOG"
try:
    import rpyc
    c = rpyc.connect("127.0.0.1", 18812, config={"allow_public_attrs": False}, timeout=3)
    try:
        print("  offset_mt5 =", c.root.offset_mt5())
    except Exception as e:
        print("  offset_mt5 falhou:", e)
    c.close()
except Exception as e:
    print("  conectar ponte falhou:", e)
PY
fi

if [ "$FASE" = "fim" ]; then
  echo "-- [1] schema real de tick/book (colunas de symbol)" | tee -a "$BASE_LOG"
  "$PY" - <<PY 2>&1 | tee -a "$BASE_LOG"
import psycopg2
cur = psycopg2.connect("$DSN").cursor()
for t in ("tick", "book"):
    cur.execute("""SELECT column_name, data_type FROM information_schema.columns
                   WHERE table_name=%s ORDER BY ordinal_position""", (t,))
    print(" ", t, ":", ", ".join(c[0] for c in cur.fetchall()))
PY
  echo "-- [2] zero WINZ26 em 28/12 + contagem por simbolo" | tee -a "$BASE_LOG"
  "$PY" - <<PY 2>&1 | tee -a "$BASE_LOG"
import psycopg2
cur = psycopg2.connect("$DSN").cursor()
for t in ("tick", "book"):
    cur.execute(f"SELECT symbol, count(*) FROM {t} WHERE ts::date='2026-12-28' GROUP BY 1 ORDER BY 2 DESC")
    print(" ", t, cur.fetchall())
cur.execute("SELECT count(*) FROM tick WHERE ts::date='2026-12-28' AND symbol='WINZ26'")
print("  WINZ26 tick 28/12 =", cur.fetchone()[0])
cur.execute("SELECT count(*) FROM book WHERE ts::date='2026-12-28' AND symbol='WINZ26'")
print("  WINZ26 book 28/12 =", cur.fetchone()[0])
PY
  echo "-- [3] agressao (flags), book L2, gaps, integridade — saude_semanal_coleta" | tee -a "$BASE_LOG"
  "$PY" scripts/saude_semanal_coleta.py --dias 2026-12-28 --out "research/saude_coleta_2026-12-28.md" 2>&1 | tail -12 | tee -a "$BASE_LOG"
  echo "-- [4] max(tick.ts) - max(book.ts) e deltas extras" | tee -a "$BASE_LOG"
  "$PY" - <<PY 2>&1 | tee -a "$BASE_LOG"
import psycopg2
cur = psycopg2.connect("$DSN").cursor()
cur.execute("SELECT max(ts) FROM tick WHERE ts::date='2026-12-28'")
ut = cur.fetchone()[0]
cur.execute("SELECT max(ts) FROM book WHERE ts::date='2026-12-28'")
ub = cur.fetchone()[0]
print("  max tick ts:", ut, "| max book ts:", ub)
if ut and ub:
    print("  delta max(tick)-max(book) =", (ut - ub).total_seconds(), "s")
cur.execute("SELECT count(*) FILTER (WHERE rtt_ponte_ns>0), count(*) FILTER (WHERE t_commit_ns>0), count(*) FROM tick WHERE ts::date='2026-12-28'")
print("  rtt>0, commit>0, n =", cur.fetchone())
PY
  echo "-- [5] delta MT5 ocupado vs baseline" | tee -a "$BASE_LOG"
  BASE=$(cat "$RAIZ/logs/.base_ocupado_20261228" 2>/dev/null || echo 0)
  OCUP=$(grep -c 'MT5 ocupado' "$RAIZ/logs/ponte.log" 2>/dev/null || echo 0)
  echo "  baseline=$BASE atual=$OCUP delta=$((OCUP - BASE))"
fi
