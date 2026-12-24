import functools
import hashlib
from pathlib import Path

_ARQUIVOS = (
    "main.py",
    "winbookcore/adaptadores/coletor.py",
    "winbookcore/adaptadores/postgres.py",
    "winbookcore/adaptadores/mt5.py",
    "winbookcore/aplicacao/coletar_snapshot.py",
    "winbookcore/banco.py",
    "winbookcore/dominio/cursor_fita.py",
    "winbookcore/mt5_cliente.py",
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
