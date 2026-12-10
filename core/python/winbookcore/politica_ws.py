from __future__ import annotations

import hmac
import os

ORIGENS_CONFIAVEIS = frozenset({
    "http://localhost:5173",
    "http://127.0.0.1:5173",
})

ORIGENS_OPACAS = frozenset({"null", "file://"})

PARAM_TOKEN = "token"

HEADER_TOKEN = "x-wbl-token"

ENV_TOKEN = "WBL_WS_TOKEN"

def token_esperado() -> str | None:
    valor = os.environ.get(ENV_TOKEN, "").strip()
    return valor or None

def normaliza_origem(origem: str | None) -> str | None:
    if origem is None:
        return None
    limpo = origem.strip().lower()
    if limpo.endswith("/") and not limpo.endswith("//"):
        limpo = limpo[:-1]
    return limpo or None

def _token_confere(recebido: str | None) -> bool:
    esperado = token_esperado()
    if esperado is None:
        return False
    if not recebido:
        return False
    return hmac.compare_digest(recebido, esperado)

def _token_da_query(path: str | bytes | None) -> str | None:
    if not path:
        return None
    from urllib.parse import parse_qs, urlparse

    if isinstance(path, (bytes, bytearray)):
        try:
            path = bytes(path).decode("latin-1")
        except Exception:  # noqa: BLE001 — path corrompido é "sem token"
            return None
    try:
        q = parse_qs(urlparse(path).query)
    except (ValueError, TypeError):
        return None
    valores = q.get(PARAM_TOKEN)
    return valores[0] if valores else None

def avalia_handshake(headers: dict | None,
                     path: str | None = None) -> tuple[bool, str]:
    if not headers:
        return True, "sem headers: cliente nao-navegador"

    def _txt(v) -> str:
        return v.decode("latin-1") if isinstance(v, (bytes, bytearray)) else str(v)

    norm = {_txt(k).lower(): _txt(v) for k, v in dict(headers).items()}

    origem = normaliza_origem(norm.get("origin"))
    if origem is None:
        return True, "sem Origin: cliente nao-navegador"

    if origem in ORIGENS_CONFIAVEIS:
        return True, f"origem confiavel: {origem}"

    if origem in ORIGENS_OPACAS:
        token = norm.get(HEADER_TOKEN) or _token_da_query(path)
        if _token_confere(token):
            return True, f"origem opaca {origem} com token"
        if token_esperado() is None:
            return False, (
                f"origem opaca {origem} recusada: {ENV_TOKEN} nao configurado "
                f"(iframe sandboxed e data: mandam a mesma origem)")
        return False, f"origem opaca {origem} sem token valido"

    return False, f"origem externa recusada: {origem}"
