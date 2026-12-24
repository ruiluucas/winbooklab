import functools
import hashlib
from pathlib import Path

_ARQUIVOS = (
    "core/main.py",
    "core/adaptadores/coletor.py",
    "core/adaptadores/postgres.py",
    "core/adaptadores/mt5.py",
    "core/aplicacao/coletar_snapshot.py",
    "core/banco.py",
    "core/dominio/cursor_fita.py",
    "core/mt5_cliente.py",
)

_RAIZ = Path(__file__).resolve().parents[1]

@functools.lru_cache(maxsize=1)
def versao_coletor() -> str:
    h = hashlib.sha256()
    faltando = []
    for nome in _ARQUIVOS:
        p = _RAIZ / nome
        try:
            h.update(nome.encode())
            h.update(p.read_bytes())
        except OSError:
            faltando.append(nome)
            h.update(b"<ausente>")
    digest = h.hexdigest()[:12]
    if faltando:
        return f"{digest}+{len(faltando)}faltando"
    return digest

def info() -> dict:
    return {"versao": versao_coletor(), "arquivos": list(_ARQUIVOS)}
