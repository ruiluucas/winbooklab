#!/usr/bin/env bash
# O launch.sh entrega o dist ATUALIZADO ao app?
#
# O DEFEITO (04/12/2026 — "não vejo nenhum ícone ainda")
#   `app/launch.sh` garante o Electron instalado e abre a janela. Ele NUNCA
#   builda o renderer. `app/dist/` está no `.gitignore` e o `main.js` serve
#   esse `dist/` estático quando não está em modo dev.
#
#   Resultado: editei Titlebar/Titlebar.partes, os testes passaram, o commit
#   foi feito — e o app abriu o bundle de 01/12. Nenhum erro, nenhum aviso:
#   simplesmente o código velho. O usuário viu a UI antiga e disse, com razão,
#   "não vejo nenhum ícone ainda".
#
# O QUE ESTE TESTE EXIGE
#   Se algum fonte do renderer for MAIS NOVO que `dist/index.html`, o launcher
#   tem de reconstruir antes de abrir — ou o operador fica olhando código
#   velho sem saber.
set -uo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
APP="$RAIZ/app"
DIST="$APP/dist/index.html"
FALHAS=0

falha() { echo "  FALHA: $*"; FALHAS=$((FALHAS + 1)); }
ok()    { echo "  ok: $*"; }

echo "== 1. o launcher sabe construir o renderer? =="
if grep -qE "vite build|bun run build|npm run build" "$APP/launch.sh"; then
  ok "launch.sh chama o build do renderer"
else
  falha "launch.sh NÃO chama o build — o app vai servir dist/ velho"
fi

echo "== 2. o guia de build decide por mtime, não por 'existe'? =="
if grep -qE "index\.html|-nt " "$APP/launch.sh"; then
  ok "há checagem de mtime/carência do dist"
else
  falha "sem checagem: dist existente (mesmo com 3 dias) é aceito"
fi

echo "== 3. dist está mais novo que os fontes que importam? =="
if [ ! -f "$DIST" ]; then
  falha "dist/index.html não existe — o app não tem o que servir"
else
  mais_novo=$(find "$APP/src" -name '*.tsx' -o -name '*.ts' \
              | xargs -r stat -c '%Y %n' 2>/dev/null | sort -rn | head -1)
  mt_fonte=${mais_novo%% *}
  mt_dist=$(stat -c '%Y' "$DIST")
  nome_fonte=${mais_novo#* }
  if [ "$mt_fonte" -gt "$mt_dist" ]; then
    falha "fonte mais novo que o dist: ${nome_fonte#"$RAIZ"/} ($(( (mt_fonte - mt_dist) / 60 )) min depois)"
  else
    ok "dist atualizado (fontes mais antigos)"
  fi
fi

echo
if [ "$FALHAS" -eq 0 ]; then
  echo "RESULTADO: ok"
  exit 0
fi
echo "RESULTADO: $FALHAS falha(s)"
exit 1
