from __future__ import annotations

import json

def plano(obj) -> str:
    ""
    return json.dumps(obj, default=str)

def plano_ocupado(nome: str, teto: float) -> str:
    return plano({
        "erro": f"MT5 ocupado: {nome} não pegou o lock em {teto:.1f}s",
        "servidor_ocupado": True,
    })

def plano_erro(mensagem: str, **extra) -> str:
    return plano({"erro": mensagem, **extra})
