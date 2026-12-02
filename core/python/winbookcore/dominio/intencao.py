"""Intenção de ordem: a parte PURA (id e registro), sem tocar em disco.

POR QUE A PERSISTÊNCIA NÃO ESTÁ AQUI (02/12/2026, P0.1)
    `test_arquitetura.py::test_dominio_nao_importa_nada_de_fora` proíbe
    `json`, `os`, `pathlib` e `time` no domínio — e a regra está certa: o
    domínio tem de ser determinístico e testável sem disco nem relógio.

    Por isso a 1ª versão deste arquivo (com `DiarioDeIntencoes` dentro)
    quebrou a suíte. A divisão correta:

      domínio  -> `Intencao`, `novo_id(etapa, agora_ms)`  (puro, sem I/O)
      infra    -> `DiarioDeIntencoes` (`infra/diario_intencoes.py`)

    O epoch entra como PARÂMETRO no domínio; quem lê o relógio é a aplicação.
    Assim o id é reprodutível em teste sem `freezegun` e sem monkeypatch.

FORMATO DO ID
    `a9-<etapa>-<epoch_ms>-<sufixo>`, sempre <= 31 chars.

    O MT5 aceita `comment` com até 31 caracteres no MqlTradeRequest; passar
    disso faz o servidor truncar. Um id truncado é pior que nenhum: a busca
    por ele no histórico falha justamente quando importa.
"""
from __future__ import annotations

from dataclasses import dataclass, field

#: Limite do campo `comment` no MqlTradeRequest.
LIMITE_COMMENT = 31


@dataclass
class Intencao:
    """Uma ordem que o sistema DECIDIU enviar.

    `estado` conta a história:
      - `criada`       : persistida, envio ainda não começou
      - `confirmada`   : executou com preenchimento conhecido
      - `indeterminada`: envio levantou ou a consulta não soube responder
      - `falhou`       : a corretora confirmou que NÃO executou
    """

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
        """Muda de estado guardando o rastro da transição.

        `agora` entra por parâmetro (domínio não lê relógio). Quem chama
        passa `time.time()`; nos testes passa o que quiser.
        """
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
        """Não chegou a um desfecho conhecido — o boot tem de revisitar."""
        return self.estado in ("criada", "indeterminada")


def novo_id(etapa: str, agora_ms: int, sufixo: str) -> str:
    """Identificador probabilístico. Ver `novo_id_sequencial` para a garantia.

    Componentes:
      `a9`    prefixo da estratégia (distingue de ordem manual no histórico)
      etapa   `entrada` / `saida`
      epoch   milissegundos — ordena e localiza no tempo
      sufixo  aleatório curto — desempata ordens no mesmo milissegundo

    `agora_ms` e `sufixo` entram por parâmetro: o domínio não lê relógio nem
    gera aleatório. Com 13 dígitos de epoch a partir de 2026, `entrada` dá
    30 chars — exatamente dentro do limite.

    LIMITE DESTA FUNÇÃO (02/12/2026)
        Epoch + hex NÃO é garantia matemática de unicidade, é probabilidade.
        Com 6 hex são 24 bits: colisão no mesmo ms é improvável mas não
        impossível. Para uma GUI ou para ids de evento isso basta. Para uma
        ORDEM enviada à corretora, `novo_id_sequencial` existe — ele usa um
        contador persistido e não depende de sorte.

    Se um dia não couber, abrevia a etapa: o epoch é o que localiza no tempo
    e não pode cair.
    """
    candidato = f"a9-{etapa}-{int(agora_ms)}-{sufixo}"
    if len(candidato) <= LIMITE_COMMENT:
        return candidato
    # Não coube: a etapa encurta. Com epoch de 13 dígitos e sufixo de 8 chars,
    # `a9-entrada-<13>-<8>` dá 32 — 1 char acima do limite. Abreviar a etapa
    # para 3 letras (`ent`) traz para 30.
    abreviado = f"a9-{etapa[:3]}-{int(agora_ms)}-{sufixo}"
    if len(abreviado) <= LIMITE_COMMENT:
        return abreviado
    # Último recurso: corta o sufixo, nunca o epoch (é o que localiza).
    sobra = LIMITE_COMMENT - len(f"a9-{etapa[:3]}-{int(agora_ms)}-")
    return f"a9-{etapa[:3]}-{int(agora_ms)}-{sufixo}"[:LIMITE_COMMENT] \
        if sobra > 0 else f"a9-{int(agora_ms)}"


#: Valor inicial do contador de ordens. Começa em 1 para que `000000` fique
#: reservado a "não inicializado" — um id com seq 0 é sempre suspeito.
SEQ_INICIAL = 1

#: Teto do contador. 6 dígitos = 999.999 ordens antes de precisar de mais
#: digits. Acima disso `novo_id_sequencial` levanta: rodar over a colisão em
#: silêncio é o que não se faz com identificador de ordem.
SEQ_MAX = 999_999


def novo_id_sequencial(etapa: str, agora_ms: int, seq: int) -> str:
    """Identificador com UNICIDADE GARANTIDA por contador persistido.

    POR QUE (02/12/2026 — terceira ressalva do usuário)
        Epoch + hex é probabilístico. Para `comment` de ordem real, uma
        colisão faz a correlação casar duas ordens à mesma intenção — e o
        sistema pode concluir "não executou" havendo posição, ou o contrário.

        Um contador monotônico PERSISTIDO no diário não tem esse risco: se o
        número é único no arquivo, o id é único. Não depende de sorte.

    Formato: `a9-<etapa>-<epoch13>-<seq3..6>` — 28 chars com seq de 3.

    O epoch continua no meio de propósito: mesmo com unicidade garantida
    pelo contador, ter o tempo no id permite ordenar e localizar no histórico
    da corretora sem consultar o diário.
    """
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
