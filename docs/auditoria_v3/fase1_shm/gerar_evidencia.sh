#!/bin/sh
# Gera docs/auditoria_v3/fase1_shm/EVIDENCIA.txt com saidas reais dos testes.
set -u
cd /home/rui/Projetos/winbooklab
OUT=docs/auditoria_v3/fase1_shm/EVIDENCIA.txt
{
echo "=== Fase 1 -- SPEC_SHM.md + teste concorrente Python+Node ==="
echo "data: $(date -Iseconds)"
echo "HEAD: $(git rev-parse --short HEAD)"
echo "python: $(env -u PYTHONPATH .venv/bin/python -V 2>&1)"
echo "node: $(node -v)"
echo
echo "--- pytest (env -u PYTHONPATH .venv/bin/python -m pytest docs/auditoria_v3/fase1_shm/test_fase1_shm.py -q) ---"
env -u PYTHONPATH .venv/bin/python -m pytest docs/auditoria_v3/fase1_shm/test_fase1_shm.py -q 2>&1
echo "pytest_exit=$?"
echo
echo "--- pytest -rxX (xfail/defeito) ---"
env -u PYTHONPATH .venv/bin/python -m pytest docs/auditoria_v3/fase1_shm/test_fase1_shm.py -q -rxX 2>&1
echo
echo "--- node shm_model_test.js ---"
( cd docs/auditoria_v3/fase1_shm && node shm_model_test.js 2>&1 )
echo "node_exit=$?"
echo
echo "--- ruff check docs/auditoria_v3/fase1_shm/ ---"
.venv/bin/ruff check docs/auditoria_v3/fase1_shm/ 2>&1
echo "ruff_exit=$?"
echo
echo "--- arquivos ---"
ls -la docs/auditoria_v3/fase1_shm/ docs/SPEC_SHM.md 2>&1
} > "$OUT" 2>&1
