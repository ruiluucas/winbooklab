import functools
import hashlib
from pathlib import Path

_ARQUIVOS = (
    "main.py",
    "python/winbookcore/adaptadores/coletor.py",
    "python/winbookcore/adaptadores/postgres.py",
    "python/winbookcore/adaptadores/mt5.py",
    "python/winbookcore/aplicacao/coletar_snapshot.py",
    "python/winbookcore/banco.py",
    "python/winbookcore/dominio/cursor_fita.py",
    "python/winbookcore/mt5_cliente.py",
)

_RAIZ = Path(__file__).resolve().parents[2]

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
