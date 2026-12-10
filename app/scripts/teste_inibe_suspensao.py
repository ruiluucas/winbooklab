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
