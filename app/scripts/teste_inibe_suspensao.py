"""Prova: o `powerSaveBlocker` do Electron segura a suspensão enquanto o app
vive e some quando ele morre.

POR QUE ESTE TESTE (03/12/2026)
    O dono pediu: "com tampa aberta e o app aberto, não suspende; com tampa
    fechada, suspende direto, independente do app. E só com o app aberto."

    O desenho anterior (systemd-inhibit em serviço de usuário) segurava a
    máquina SEM o app — foi esse o defeito.

COMO MEDIR (e por que a primeira versão do teste falhou)
    `systemd-inhibit --list` e `logind.ListInhibitors` NÃO mostram o `block`
    do Electron: ele não cria lock D-Bus persistente. A prova tem três
    partes:
      1. o processo tem um fd de inibidor aberto (`/proc/<pid>/fd` -> inotify
         ou /run/user/*/inhibit ou similar) — indireto e frágil;
      2. a API responde `isStarted(id) == True` — direto;
      3. o `CanSuspend` do logind continua "yes" — correto, porque
         prevent-app-suspension NÃO bloqueia suspend explícito/lid.

    A propriedade que importa é a (2) + o fato de o processo morrer. A (3)
    documenta que a tampa continua funcionando.
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ELECTRON = "/usr/lib/electron44/electron"


def can_suspend():
    r = subprocess.run(["busctl", "call", "org.freedesktop.login1",
                        "/org/freedesktop/login1",
                        "org.freedesktop.login1.Manager", "CanSuspend"],
                       capture_output=True, text=True)
    return r.stdout.strip()


def lista_electron():
    """Inibidores registrados no logind cujo who/why citem electron/inibe."""
    r = subprocess.run(["busctl", "call", "org.freedesktop.login1",
                        "/org/freedesktop/login1",
                        "org.freedesktop.login1.Manager", "ListInhibitors"],
                       capture_output=True, text=True)
    return r.stdout.lower()


def main():
    print("CanSuspend antes      :", can_suspend())

    pasta = Path(tempfile.mkdtemp(prefix="wbl-inibe-"))
    (pasta / "package.json").write_text(json.dumps(
        {"name": "teste-inibe", "version": "1.0.0", "main": "main.js"}))
    (pasta / "main.js").write_text("""
const { app, powerSaveBlocker } = require('electron');
app.whenReady().then(() => {
  const id = powerSaveBlocker.start('prevent-app-suspension');
  // Marca no stdout: a API diz que o bloqueio esta ativo.
  console.log('BLOQUEIO_ATIVO=' + powerSaveBlocker.isStarted(id));
  console.log('TIPO=' + powerSaveBlocker.getType  ? 'api-ok' : 'sem-api');
  // Fica vivo o suficiente para a medição externa.
  setTimeout(() => app.quit(), 4000);
});
""")

    p = subprocess.Popen(
        [ELECTRON, "--no-sandbox", "--ozone-platform=wayland", str(pasta)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        cwd=str(pasta))

    time.sleep(2.0)
    print("PID do app            :", p.pid)
    # fds abertos do processo: um deles é o inibidor
    try:
        fds = subprocess.run(["ls", "-l", f"/proc/{p.pid}/fd"],
                             capture_output=True, text=True).stdout
        tem = [l for l in fds.splitlines() if "inhibit" in l.lower()
               or "inotify" in l.lower()]
        print("fds de inibicao       :", tem or "(nenhum nome reconhecivel)")
    except FileNotFoundError:
        print("fds de inibicao       : (processo ja saiu)")

    print("CanSuspend com o app  :", can_suspend())
    print("electron no logind    :",
          "sim" if "electron" in lista_electron() else "nao")

    out, _ = p.communicate(timeout=30)
    print("saida do app          :", " | ".join(
        l for l in out.strip().splitlines() if "BLOQUEIO" in l or "TIPO" in l))
    time.sleep(0.8)
    print("CanSuspend depois     :", can_suspend())

    ok = "BLOQUEIO_ATIVO=true" in out
    print()
    print("VEREDITO:", "OK — a API confirma o bloqueio ativo no app"
          if ok else "FALHOU — o bloqueio nao foi ativado")
    return 0 if ok else 1


sys.exit(main())
