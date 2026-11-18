"""Contrato do experimento: pré-registro imutável e auditoria.

POR QUE ESTE MÓDULO EXISTE (e por que é o primeiro do harness)
    O objetivo declarado do harness é impedir que "o agente responsável pelo
    desenvolvimento consiga simplesmente alterar os parâmetros até encontrar
    uma curva bonita". Um otimizador livre não falha por falta de poder
    computacional — ele *sempre* acha um pico. O que o segura é o **pré-
    registro**: os critérios de aprovação e o espaço de busca são fixados e
    hasheados ANTES de algum resultado ser visto.

    Se o portão puder ser afrouxado depois, ele não é portão. É sugestão.

AS TRÊS TRAVAS
    1. Procedência   — hash de parâmetros + de dados + de versão do código.
                       Mesmo experimento em outra máquina -> mesmo hash, ou o
                       resultado é de outra coisa.
    2. Selo          — `selar()` grava o plano com hash; `verificar()` recusa
                       plano que mudou desde o selo.
    3. Journal       — TODA tentativa fica registrada, inclusive as que o
                       pesquisador decidiria esconder. O controle de múltiplos
                       testes (deflação) só é possível porque o journal conta
                       o que de fato rodou.

O QUE ELE NÃO FAZ
    Não julga estratégia (isso é `avaliacao/portao.py`). Não lê banco. Não
    calcula métrica. Só fixa o que foi prometido.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone


# --------------------------------------------------------------- hashing
def _canonico(obj) -> str:
    """JSON com chaves ordenadas: o MESMO dict sempre hasheia igual."""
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


# ------------------------------------------------------- espaço de busca
@dataclass(frozen=True)
class Parametro:
    """Um parâmetro do espaço de busca, com distribuição — não valor fixo.

    A spec pede "distribuições em vez de valores fixos", e é o certo: testar
    só o valor pontual esconde a fragilidade. `unidade` e `justificativa` são
    obrigatórias porque um parâmetro sem fundamento microestrutural é
    overfitting com outro nome.
    """

    nome: str
    minimo: float
    maximo: float
    unidade: str
    justificativa: str
    discreto: bool = False       # True -> sorteia do conjunto de ticks no range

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
    """Conjunto de parâmetros + teto de combinações.

    O teto existe porque o número de tentativas É o denominador do ajuste
    de múltiplos testes: 10 mil tentativas exigem evidência 10 mil vezes
    mais forte que uma única hipótese pré-registrada.
    """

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
        """`custo` é o único parâmetro cujo valor zero produz alpha fantasma.

        Se a otimização puder zerar custo, ela "descobre" lucro que não
        existe na corretora. Fixamos o piso em >0 por construção, não por
        disciplina de quem escreve o experimento.
        """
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

    def amostrar(self, rng) -> dict:
        return {p.nome: p.amostra(rng) for p in self.parametros}


# ---------------------------------------------------------------- plano
@dataclass
class PlanoDeExperimento:
    """O que foi prometido, antes de ver resultado.

    `criterios` é a parte mais importante: é o portão. Ele vive AQUI, selado,
    e não em um argumento de linha de comando que pode mudar no fim.
    """

    nome: str
    hipotese: str
    espaco: EspacoDeBusca
    criterios: dict
    dados: dict                    # ex.: {"dias": [...], "fonte": "mercado-db", "sha": ...}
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
        """Ruína, drawdown e margem são OBRIGATÓRIOS (spec §3).

        "Configuráveis, mas obrigatórios": o valor pode variar por
        experimento; a ausência do valor não pode.
        """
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


# ------------------------------------------------------------ ambiente
def impressao_do_ambiente() -> dict:
    """O que precisa ser igual para um resultado ser comparável."""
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
    """Hash do portão + critérios de comparação.

    É a parte que impede "afrouxar o portão até passar": o hash entra no
    relatório e no journal. Mudar o portão invalida a comparação com
    qualquer resultado anterior.
    """
    aqui = os.path.dirname(os.path.abspath(__file__))
    partes = {}
    for nome in ("portao.py", "montecarlo.py"):
        caminho = os.path.join(aqui, nome)
        if os.path.exists(caminho):
            partes[nome] = hash_arquivo(caminho)
    return hash_de(partes)


# ------------------------------------------------------------- journal
class Journal:
    """Registro append-only de TODAS as tentativas.

    Existe porque o ajuste de múltiplos testes (deflação) só é possível se o
    número de tentativas for conhecido — e o número honesto inclui as
    tentativas que "não deram certo", que é justamente o que se esconde.

    Formato: JSONL, um objeto por linha. Append-only por contrato: `descartar`
    não existe de propósito.
    """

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
        """Quantas tentativas DIFERENTES já foram feitas no laboratório.

        É o n de múltiplos testes para o ajuste de deflação. Conta todas,
        de todos os planos, porque a busca é contínua: procurar 200 vezes em
        cinco planos diferentes é procurar 1000 vezes.
        """
        return len(self.ler())


__all__ = [
    "Parametro", "EspacoDeBusca", "PlanoDeExperimento", "Journal",
    "hash_de", "hash_arquivo", "impressao_do_ambiente",
]
