#!/usr/bin/env bash
# Preflight da coleta: verifica cada dependencia ANTES de subir o stack.
# Nao sobe nada. Sai com 1 se algo que impede a coleta estiver faltando.
#
# Por que existe: subir o stack com a ponte quebrada deixa o core unhealthy
# e a sessao do pregao comeca perdida — o mercado nao espera.

set -uo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ" || exit 1

FALHAS=0
AVISOS=0
ok()    { printf '  \033[32m[ok]\033[0m %s\n' "$*"; }
falha() { printf '  \033[31m[!!]\033[0m %s\n' "$*"; FALHAS=$((FALHAS+1)); }
aviso() { printf '  \033[33m[..]\033[0m %s\n' "$*"; AVISOS=$((AVISOS+1)); }

echo
echo "=== winbooklab: preflight da coleta ==="
echo

# ---------------------------------------------------------------- arquivos
echo "configuracao"
[ -f .env ] && ok ".env presente" || falha ".env ausente: cp .env.example .env"
if [ -f .env ]; then
  perms=$(stat -c '%a' .env)
  [ "$perms" = "600" ] && ok ".env modo 600" || aviso ".env modo $perms (recomendado 600)"
  /usr/bin/grep -qE '^DB_PASSWORD=.+' .env && ok "DB_PASSWORD definido" || falha "DB_PASSWORD vazio"
  /usr/bin/grep -qE '^WBL_WS_TOKEN=.+' .env && ok "WBL_WS_TOKEN definido" || falha "WBL_WS_TOKEN vazio (app recusa WS)"
fi

# ---------------------------------------------------------------- docker
echo
echo "docker"
command -v docker >/dev/null || falha "docker nao encontrado"
docker info >/dev/null 2>&1 && ok "daemon do docker responde" || falha "daemon do docker fora"

# ---------------------------------------------------------------- venv
echo
echo "ambiente python"
[ -x .venv/bin/python ] && ok ".venv presente" || falha ".venv ausente"
.venv/bin/python -c "import rpyc" 2>/dev/null && ok "rpyc no .venv" || falha "rpyc ausente no .venv"
.venv/bin/python -c "import psycopg" 2>/dev/null && ok "psycopg no .venv" || falha "psycopg ausente"

# ---------------------------------------------------------------- wine/mt5
echo
echo "MT5 / Wine"
WINPY="${MT5_WINPY:-$HOME/.local/share/mt5/winpy}"
PREFIXO="${WINEPREFIX:-$HOME/.local/share/mt5/wineprefix}"
[ -d "$PREFIXO/drive_c" ] && ok "wineprefix inicializado" || falha "wineprefix ausente: $PREFIXO"
[ -f "$WINPY/python.exe" ] && ok "python embeddable (winpy)" || falha "winpy sem python.exe"
[ -f "$WINPY/Lib/site-packages/MetaTrader5/__init__.py" ] && ok "pacote MetaTrader5 no winpy" \
  || falha "MetaTrader5 nao instalado no winpy"
[ -f "$WINPY/patch_wine_mt5.py" ] && ok "patch_wine_mt5 presente" \
  || falha "patch_wine_mt5 ausente (IPC do MT5 trava 30 s)"
command -v wine >/dev/null && ok "wine no PATH ($(wine --version 2>/dev/null))" || falha "wine nao encontrado"

# ---------------------------------------------------------------- ponte
echo
echo "ponte RPyC"
if ss -ltn 2>/dev/null | grep -q ':18812 '; then
  ok "porta 18812 escutando"
  # Testa de verdade: ping RPyC nao prova MT5 logado, mas prova a ponte viva
  if .venv/bin/python - "$WINPY" <<'PY' 2>/dev/null
import sys
try:
    import rpyc
    c = rpyc.connect('127.0.0.1', 18812, config={'allow_public_attrs': False})
    print(c.root.ping())
    c.close()
except Exception:
    sys.exit(1)
PY
  then ok "ponte responde ping"; else falha "ponte escuta mas nao responde"; fi
else
  aviso "porta 18812 fechada (sera aberta pelo start.sh)"
fi

# ---------------------------------------------------------------- banco
echo
echo "banco"
if docker ps --format '{{.Names}}' | grep -q '^wbl-db$'; then
  ok "container wbl-db rodando"
  PW=$(/usr/bin/grep '^DB_PASSWORD=' .env 2>/dev/null | cut -d= -f2-)
  if docker exec -e PGPASSWORD="$PW" wbl-db psql -U postgres -d mercado -tAc \
       "select 1" >/dev/null 2>&1; then
    ok "consulta ao banco responde"
    docker exec -e PGPASSWORD="$PW" wbl-db psql -U postgres -d mercado -tAc \
      "select pg_size_pretty(pg_database_size('mercado'))" 2>/dev/null \
      | sed 's/^/       tamanho: /'
  else
    falha "banco nao responde com a senha do .env"
  fi
else
  aviso "wbl-db parado (start.sh sobe)"
fi

# ---------------------------------------------------------------- disco
echo
echo "disco"
DISP=$(df -BG --output=avail / | tail -1 | tr -dc '0-9')
[ "${DISP:-0}" -ge 10 ] && ok "raiz com ${DISP} GB livres" || falha "raiz com so ${DISP} GB livres"
# uma sessao de ~6h30 de WIN: ~2,5 GB no banco (medido em 08-09/12)
[ "${DISP:-0}" -ge 6 ] && ok "espaco suficiente para uma sessao (~2,5 GB)" \
  || aviso "espaco apertado para uma sessao inteira"

# ---------------------------------------------------------------- pregao
echo
echo "calendario"
HOJE=$(date +%Y-%m-%d)
DOW=$(date +%u)
AGORA=$(date +%H%M)
[ "$DOW" -le 5 ] && ok "dia util ($(date +%A))" || falha "fim de semana: B3 fechada"
if [ "$AGORA" -lt 0945 ]; then
  ok "antes da pre-abertura (agora $(date +%H:%M))"
elif [ "$AGORA" -lt 1000 ]; then
  aviso "pre-abertura em andamento ($(date +%H:%M)) — abrir ja"
elif [ "$AGORA" -lt 1700 ]; then
  ok "dentro do pregao ($(date +%H:%M))"
else
  aviso "pregao encerrado ($(date +%H:%M))"
fi

# ---------------------------------------------------------------- resumo
echo
echo "----------------------------------------"
if [ "$FALHAS" -eq 0 ]; then
  printf '\033[32mpronto para coletar\033[0m'
  [ "$AVISOS" -gt 0 ] && printf ' (%d aviso(s))' "$AVISOS"
  echo
  echo "  ./scripts/start.sh"
  exit 0
fi
printf '\033[31m%d bloqueio(s)\033[0m' "$FALHAS"
[ "$AVISOS" -gt 0 ] && printf ', %d aviso(s)' "$AVISOS"
echo " — corrija antes de subir"
exit 1
