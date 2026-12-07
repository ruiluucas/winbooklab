#!/usr/bin/env bash
# Teste de corrida: 6 subidas simultâneas devem gerar UMA ponte e UM MT5.
# Nasceu do desastre de 07/12 (8 scopes -> 7 terminal64 -> captura perdida).
set -u
cd "$(dirname "$0")/.." || exit 1

echo "=== antes ==="
pgrep -fc 'terminal64' || echo "terminal64: 0"
echo "ponte up: $(ss -tln 2>/dev/null | grep -c ':18812 ' || true)"

# derruba a ponte para o teste valer
P=$(ss -tlnp 2>/dev/null | grep ':18812 ' | grep -o 'pid=[0-9]*' | cut -d= -f2 | head -1)
[ -n "${P:-}" ] && kill -9 "$P" 2>/dev/null
sleep 2
echo "ponte derrubada"

echo "=== 6 subidas simultaneas ==="
for i in 1 2 3 4 5 6; do
  ./scripts/start_server.sh >"/tmp/corrida_$i.log" 2>&1 &
done
wait

echo "=== depois ==="
echo "terminal64: $(pgrep -fc 'terminal64' || echo 0)"
echo "ponte up  : $(ss -tln 2>/dev/null | grep -c ':18812 ' || echo 0)"
echo "--- o que cada chamada disse ---"
for i in 1 2 3 4 5 6; do
  printf '  #%s: %s\n' "$i" "$(head -1 "/tmp/corrida_$i.log" 2>/dev/null)"
done
