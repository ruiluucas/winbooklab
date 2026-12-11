"""Contrato da sonda de estado do core (app/lib/stack.js).

O painel do Electron decidia "core no ar" por porta TCP aberta (:8766). Essa
porta saiu quando o canal virou SHM — o core ficava UP, publicando em
/dev/shm/winbooklab, e o painel dizia "down". Este teste cobra o veredito pelo
canal real: SHM fresco = no ar, SHM velho = morto, sem anel = fora.

E cobra o segundo veredito, o que pintava a pílula de amarelo: com o anel
fresco e o frame legível, `degradada` tem de ser False. A sonda fazia
`require()` do gerado ESM, caía no `catch` e devolvia null — e o painel
mostrava "canal aberto, mas não responde" com o core saudável.

Roda com pytest (node disponível no PATH).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
STACK = RAIZ / "app" / "lib" / "stack.js"


def _estado(shm_path: Path) -> dict:
    """Chama stack.estado() com o SHM apontado para shm_path."""
    script = (
        "require(%s).estado().then(e => "
        "process.stdout.write(JSON.stringify(e.core)));" % json.dumps(str(STACK))
    )
    env = dict(os.environ, WBL_SHM_PATH=str(shm_path))
    r = subprocess.run(["node", "-e", script], cwd=str(RAIZ), env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-800:]
    return json.loads(r.stdout)


def _shm_temporario(tmp_path: Path, idade_s: float) -> Path:
    real = Path("/dev/shm/winbooklab")
    if not real.exists():
        raise AssertionError(
            "pré-requisito: /dev/shm/winbooklab não existe — suba o core "
            "(docker compose up -d core) antes")
    alvo = tmp_path / "winbooklab"
    shutil.copy2(real, alvo)
    t = time.time() - idade_s
    os.utime(alvo, (t, t))
    return alvo


def test_shm_fresco_conta_como_core_no_ar(tmp_path):
    alvo = _shm_temporario(tmp_path, idade_s=0)
    core = _estado(alvo)
    assert core["noAr"] is True, f"core com SHM fresco marcado como {core}"


def test_shm_velho_nao_conta_como_core_no_ar(tmp_path):
    """Mordida: sem o corte de idade, o arquivo velho passaria por 'no ar'."""
    alvo = _shm_temporario(tmp_path, idade_s=600)
    core = _estado(alvo)
    assert core["noAr"] is False, f"core parado há 10 min ainda marcado no ar: {core}"


MOTOR = shutil.which("electron") or str(RAIZ / "node_modules" / ".bin" / "electron")


def test_core_fresco_e_legivel_nao_fica_degradado(tmp_path):
    """Pílula amarela: com frame legível, `degradada` não pode ser True.

    Defeito de 11/12/2026: a sonda carregava o gerado por `require()`. O
    processo que decide o painel é o MAIN DO ELECTRON, e ali o `require` de
    ESM não existe — estoura, o `catch` mudo engole e o painel mostra
    "canal aberto, mas não responde" com o core saudável. Rodar o estado sob
    o Node do sistema não pega isso: no Node 26 o require de ESM é aceito,
    no renderer do Electron não é. Por isso o motor aqui é o Electron.
    O veredito é lido do frame real do /dev/shm (mesmo caminho do app).
    """
    alvo = _shm_temporario(tmp_path, idade_s=0)

    script = (
        "const path = require('path');\n"
        "const SO = process.cwd();\n"
        "const { LeitorSHM } = require(path.join(SO, 'app/leitor-shm.js'));\n"
        "const l = new LeitorSHM(process.env.WBL_SHM_PATH);\n"
        "const out = { disco: l.abrir(), frame: false, bytes: 0 };\n"
        "if (out.disco) { for (let i = 0; i < 300 && !out.frame; i++) { const c = l.ler(); if (c) { out.frame = true; out.bytes = c.length; } } }\n"
        "console.log(JSON.stringify(out));\n"
    )
    env = dict(os.environ, WBL_SHM_PATH=str(alvo), ELECTRON_RUN_AS_NODE="1")
    r = subprocess.run([MOTOR, "-e", script], cwd=str(RAIZ), env=env,
                       capture_output=True, text=True, timeout=90)
    assert r.returncode == 0, r.stderr[-800:]
    leitura = json.loads(r.stdout.strip().splitlines()[-1])
    assert leitura["disco"] is True, leitura
    assert leitura["frame"] is True, f"o leitor não devolveu frame: {leitura}"

    # Agora o veredito completo, com o mesmo motor (o do Electron).
    script2 = (
        "const { estado } = require(process.cwd() + '/app/lib/stack.js');\n"
        "estado().then(e => console.log(JSON.stringify(e.core)));\n"
    )
    r2 = subprocess.run([MOTOR, "-e", script2], cwd=str(RAIZ), env=env,
                        capture_output=True, text=True, timeout=90)
    assert r2.returncode == 0, r2.stderr[-800:]
    core = json.loads(r2.stdout.strip().splitlines()[-1])
    assert core["degradada"] is False, (
        f"core saudável marcado como degradado: {core['detalhe']!r}")
    assert "não responde" not in core["detalhe"], core["detalhe"]
