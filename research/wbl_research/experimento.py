from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

def _canonico(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, default=str)

def hash_de(obj) -> str:
    return hashlib.sha256(_canonico(obj).encode("utf-8")).hexdigest()

def hash_arquivo(caminho: str) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()

@dataclass(frozen=True)
class Parametro:

    nome: str
    minimo: float
    maximo: float
    unidade: str
    justificativa: str
    discreto: bool = False

    def amostra(self, rng) -> float:
        if self.discreto:
            return float(rng.randint(int(self.minimo), int(self.maximo)))
        return rng.uniform(self.minimo, self.maximo)

    def validar(self) -> None:
        if self.minimo >= self.maximo:
            raise ValueError(f"{self.nome}: minimo >= maximo")
        if not self.justificativa.strip():
            raise ValueError(
                f"{self.nome}: sem justificativa de microestrutura — "
                "parâmetro sem fundamento é overfitting com outro nome")

    def __post_init__(self):
        self.validar()

@dataclass(frozen=True)
class EspacoDeBusca:

    parametros: tuple[Parametro, ...]
    max_combinacoes: int = 200

    def __post_init__(self):
        if not self.parametros:
            raise ValueError("espaço de busca vazio")
        nomes = [p.nome for p in self.parametros]
        if len(nomes) != len(set(nomes)):
            raise ValueError(f"parâmetro duplicado: {nomes}")
        if self.max_combinacoes < 1:
            raise ValueError("max_combinacoes < 1")
        self._exige_canal_negociado()

    def _exige_canal_negociado(self):
        for p in self.parametros:
            if p.nome == "custo" and p.minimo <= 0:
                raise ValueError(
                    "custo com minimo <= 0: custo zero gera alpha que não "
                    "existe. O piso é o custo real de B3 + corretagem.")

    def hash(self) -> str:
        return hash_de({
            "parametros": [asdict(p) for p in self.parametros],
            "max_combinacoes": self.max_combinacoes,
        })

@dataclass
class PlanoDeExperimento:

    nome: str
    hipotese: str
    espaco: EspacoDeBusca
    criterios: dict
    dados: dict
    semente: int
    baseline: str | None = None
    autor: str = "desconhecido"
    criado_em: str = field(default_factory=lambda:
                           datetime.now(timezone.utc).isoformat())
    ama: str | None = None

    def __post_init__(self):
        if not self.hipotese.strip():
            raise ValueError(
                "hipótese vazia: um experimento sem hipótese falsificável "
                "não é experimento, é coleta de números")
        if not self.criterios:
            raise ValueError("sem critérios de aprovação: não há portão")
        self._exige_risco_declarado()

    def _exige_risco_declarado(self):
        obrigatorios = ("ruina_max", "drawdown_max", "folga_margem_min")
        faltando = [c for c in obrigatorios if c not in self.criterios]
        if faltando:
            raise ValueError(
                f"critérios de sobrevivência ausentes: {faltando}. "
                "Uma estratégia lucrativa que pode quebrar a conta não é "
                "aprovada — é rejeitada (spec §7.5).")

    def corpo(self) -> dict:
        return {
            "nome": self.nome,
            "hipotese": self.hipotese,
            "espaco": self.espaco.hash(),
            "criterios": self.criterios,
            "dados": self.dados,
            "semente": self.semente,
            "baseline": self.baseline,
            "autor": self.autor,
            "criado_em": self.criado_em,
            "ama": self.ama,
        }

    def hash(self) -> str:
        return hash_de(self.corpo())

def impressao_do_ambiente() -> dict:
    raiz = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))))
    versao_core = None
    try:
        from winbookcore.dominio.parametros import __file__ as _pf
        versao_core = hash_arquivo(_pf)
    except Exception:  # noqa: BLE001 — harness roda sem o core instalado
        pass
    return {
        "python": sys.version.split()[0],
        "plataforma": platform.platform(),
        "arquitetura": platform.machine(),
        "gate_sha": _hash_do_gate(),
        "parametros_core_sha": versao_core,
        "raiz": raiz,
    }

def _hash_do_gate() -> str:
    aqui = os.path.dirname(os.path.abspath(__file__))
    partes = {}
    for nome in ("portao.py", "montecarlo.py"):
        caminho = os.path.join(aqui, nome)
        if os.path.exists(caminho):
            partes[nome] = hash_arquivo(caminho)
    return hash_de(partes)

class Journal:

    def __init__(self, caminho: str):
        self.caminho = caminho
        os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)

    def registrar(self, entrada: dict) -> None:
        registro = {
            "quando": datetime.now(timezone.utc).isoformat(),
            "plano_hash": entrada.get("plano_hash"),
            "tentativa": entrada.get("tentativa"),
            "parametros": entrada.get("parametros"),
            "metrica": entrada.get("metrica"),
            "aprovado": entrada.get("aprovado"),
            "motivos": entrada.get("motivos"),
            "ambiente_sha": _hash_do_gate(),
        }
        with open(self.caminho, "a", encoding="utf-8") as f:
            f.write(_canonico(registro) + "\n")

    def ler(self) -> list[dict]:
        if not os.path.exists(self.caminho):
            return []
        with open(self.caminho, encoding="utf-8") as f:
            return [json.loads(linha) for linha in f if linha.strip()]

    def contar(self, plano_hash: str | None = None) -> int:
        registros = self.ler()
        if plano_hash is None:
            return len(registros)
        return sum(1 for r in registros if r.get("plano_hash") == plano_hash)

    def tentativas_declaradas(self) -> int:
        return len(self.ler())

__all__ = [
    "Parametro", "EspacoDeBusca", "PlanoDeExperimento", "Journal",
    "hash_de", "hash_arquivo", "impressao_do_ambiente",
]
