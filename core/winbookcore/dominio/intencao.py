from __future__ import annotations

from dataclasses import dataclass, field

LIMITE_COMMENT = 31

@dataclass
class Intencao:

    id: str
    etapa: str
    symbol: str
    direcao: int
    volume: float
    preco_planejado: float
    criada_em: float
    estado: str = "criada"
    retcode: int | None = None
    preco_exec: float | None = None
    volume_exec: float | None = None
    ticket: int | None = None
    erro: str | None = None
    historico: list[dict] = field(default_factory=list)

    def transita(self, estado: str, agora: float | None = None,
                 **campos) -> None:
        self.historico.append({
            "de": self.estado,
            "para": estado,
            "em": agora if agora is not None else 0.0,
            "campos": {k: v for k, v in campos.items() if v is not None},
        })
        self.estado = estado
        for k, v in campos.items():
            if v is not None and hasattr(self, k):
                setattr(self, k, v)

    def pendente(self) -> bool:
        return self.estado in ("criada", "indeterminada")

def novo_id(etapa: str, agora_ms: int, sufixo: str) -> str:
    candidato = f"a9-{etapa}-{int(agora_ms)}-{sufixo}"
    if len(candidato) <= LIMITE_COMMENT:
        return candidato
    abreviado = f"a9-{etapa[:3]}-{int(agora_ms)}-{sufixo}"
    if len(abreviado) <= LIMITE_COMMENT:
        return abreviado
    sobra = LIMITE_COMMENT - len(f"a9-{etapa[:3]}-{int(agora_ms)}-")
    return f"a9-{etapa[:3]}-{int(agora_ms)}-{sufixo}"[:LIMITE_COMMENT] \
        if sobra > 0 else f"a9-{int(agora_ms)}"

SEQ_INICIAL = 1

SEQ_MAX = 999_999

def novo_id_sequencial(etapa: str, agora_ms: int, seq: int) -> str:
    if seq < SEQ_INICIAL:
        raise ValueError(
            f"seq {seq} abaixo do inicial {SEQ_INICIAL} — id repetiria")
    if seq > SEQ_MAX:
        raise ValueError(
            f"seq {seq} passou de {SEQ_MAX}: o campo nao cabe em "
            f"{LIMITE_COMMENT} chars sem truncar o epoch. Alargar o formato "
            f"ou arquivar o diario — NAO seguir reutilizando numeros")
    preenchido = f"{int(seq):03d}"
    candidato = f"a9-{etapa}-{int(agora_ms)}-{preenchido}"
    if len(candidato) <= LIMITE_COMMENT:
        return candidato
    return f"a9-{etapa[:3]}-{int(agora_ms)}-{preenchido}"[:LIMITE_COMMENT]
