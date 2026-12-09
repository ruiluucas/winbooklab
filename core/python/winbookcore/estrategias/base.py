"""Interface base das estratégias plugáveis (09/12/2026).

O PROBLEMA QUE ESTA INTERFACE RESOLVE

    Hoje a `SessaoA9` é instanciada dentro do composition root (`wiring.py`)
    e roda no MESMO processo que o coletor de ticks. Qualquer ajuste de regra
    exige reiniciar o `wbl-core` — e reiniciar o core significa parar de
    gravar ticks e book L2. Trocar de estratégia custa dado.

    Com a interface abaixo, o coletor INSTANCIA zero estratégia por padrão
    (`estrategia = None`) e o motor de decisão só existe se for configurado.
    Trocar ou desligar uma estratégia passa a ser mudança de configuração,
    não de processo de captura.

O CONTRATO

    Uma estratégia é um objeto com quatro métodos e nada mais:

        on_tick(ts, preco, volume, lado)
        on_snapshot(snap)
        zera_dia()
        estado_replay() -> dict

    Mais `nome` (string) e, opcionalmente, `passo()` para a decisão.

    `on_tick` e `on_snapshot` NÃO devolvem evento: a decisão sai de
    `passo()`, chamado pelo host no ritmo que ele quiser (10/s no ao vivo,
    um por snapshot no replay). Isso separa "receber dado" de "decidir", e é
    o que permite rodar a MESMA estratégia em replay e ao vivo.

POR QUE NÃO É UMA ABC (`abc.ABC`)

    Uma ABC obrigaria herança, e herança aqui só atrapalha: a `SessaoA9`
    existe com uma interface diferente e não pode ser reescrita sem quebrar
    os testes de referência congelados. A interface é PROTOCOLO ESTRUTURAL
    (`typing.Protocol`), então qualquer objeto que implemente os métodos
    serve — `SessaoA9` inclusive, via adaptador, sem tocar no original.

CONGELAMENTO

    A `A9` continua sendo o comportamento medido. Este módulo NÃO a
    altera: apenas declara o contrato que o host espera e oferece um
    adaptador que delega para ela.
"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class EstrategiaBase(Protocol):
    """Contrato mínimo. Estrutural: não exige herança."""

    nome: str

    def on_tick(self, ts: float, preco: float, volume: float,
                lado: int) -> None:
        """Um negócio da fita. `lado`: +1 compra, -1 venda, 0 indefinido."""
        ...

    def on_snapshot(self, snap: Any) -> None:
        """Um retrato do livro L2 (`Snapshot`)."""
        ...

    def zera_dia(self) -> None:
        """Novo pregão: nenhum estado atravessa a sessão."""
        ...

    def estado_replay(self) -> dict:
        """Estado serializável: o que o replay precisa gravar para inspeção.

        Tem de ser JSON-serializável. É o que vai para `app/data/replay/`.
        """
        ...


class EstrategiaNula:  # noqa: PLW1641
    """Nenhuma estratégia: o coletor roda em modo de coleta pura.

    Existe como CLASSE e não como `None` para que o host não precise de um
    `if estrategia is not None` em cada ponto de chamada — o custo de um
    método vazio é menor que o de um branch repetido no caminho quente
    (o `on_tick` roda ~780 vezes por segundo).

    `passo()` devolve sempre None: coleta pura não decide nada.

    ─── COMPATIBILIDADE COM A INTERFACE ANTIGA (`SessaoA9`) ───────────────
    `ColetarSnapshot` chama `empurra_tick`, `empurra_snapshot`, `zera_dia` e
    `repoe_agressao` — a interface da `SessaoA9`, não a do `Protocol`. Em vez
    de mudar o coletor (caminho quente, com 1.169 testes em cima), a classe
    nula implementa AS DUAS: assim o wiring pode passar `EstrategiaNula()`
    onde antes passava `SessaoA9(...)`, e nada mais muda.
    """

    nome = "nula"
    #: O wiring publica a capacidade do executor aqui (achado K3). Sem o
    #: atributo, o ramo de coleta pura estoura no composition root.
    capacidade_execucao: bool | None = None

    def __init__(self) -> None:
        # ── ATRIBUTOS DE ESTADO QUE O CÓDIGO DE PRODUÇÃO LÊ/ESCREVE ───────
        #
        # MEDIDO em 09/12/2026: a primeira versão desta classe só
        # implementava os MÉTODOS. O core subiu em coleta pura e quebrou no
        # boot com `AttributeError: 'EstrategiaNula' object has no attribute
        # 'ponte'` — porque `ligar_ponta.py` e `main.py` leem e ATRIBUEM
        # estado na sessão, não só chamam método.
        #
        # Faltavam: `ativo`, `ponte`, `ponte_erro`, `estado`, `ja_tem_dia`.
        # Não estavam nos testes porque o teste exercita `ColetarSnapshot`,
        # que só chama os métodos de dado. O caminho de boot é outro.
        #
        # `ativo = False` é o valor que importa: a ponta fica DESLIGADA e
        # nenhuma ordem sai. `ponte = "desligada"` diz ao app que não há
        # caminho de execução aberto.
        self.ativo = False
        self.ponte = "desligada"
        self.ponte_erro = None
        self.alvo: float | None = None
        self.stop: float | None = None
        self.trades: list = []

    # ── interface nova (`EstrategiaBase`)
    def on_tick(self, ts: float, preco: float, volume: float,
                lado: int) -> None:
        return None

    def on_snapshot(self, snap: Any) -> None:
        return None

    def zera_dia(self) -> None:
        return None

    def estado_replay(self) -> dict:
        return {"nome": self.nome}

    def passo(self) -> None:
        return None

    # ── interface antiga (`SessaoA9`), usada por `ColetarSnapshot`
    def empurra_tick(self, ts: float, lado: int, volume: float = 0.0) -> None:
        return None

    def empurra_snapshot(self, snap: Any, ts: float | None = None):
        return None

    def repoe_agressao(self, ticks) -> None:
        return None

    # ── métodos que `ligar_ponta` / `main` / `tratar_comando` chamam ──────
    def ligar(self, modo: str, confirmacao=None) -> dict:
        """Coleta pura NUNCA liga a ponta.

        CONTRATO: devolve DICT (`{"ok", "modo", "msg"}`), não string.
        `ligar_ponta._armar` faz `r.get("ok")` — devolver `"paper"` caía em
        `'str' object has no attribute 'get'` e derrubava o core no boot
        (medido 09/12/2026).

        `ativo` continua False: nada é enviado, e `modo` fica `"paper"` para
        o app não mostrar "operando".
        """
        return {"ok": True, "modo": "paper",
                "msg": "coleta pura: nenhuma estrategia ligada"}

    def valida_modo(self, modo: str) -> str:
        return "paper"

    def tem_pedido(self) -> bool:
        return False

    def agressao(self) -> tuple[int, int]:
        return (0, 0)

    def volume_agressao(self) -> tuple[float, float]:
        return (0.0, 0.0)

    def aquecer(self, *a, **k) -> None:
        return None

    def estado(self) -> dict:
        """Retrato para o contrato do WS. `SessaoA9.estado()` é MÉTODO e
        `wiring.snapshot_estado` chama `self.sessao.estado()`.

        Definir `estado` como atributo string derrubava o servidor WS com
        `'str' object is not callable` (medido 09/12/2026). Terceiro item
        do mesmo padrão: atributo onde o contrato pede método.

        Campos espelham os da `SessaoA9` — o app depende deles — com valores
        que dizem a verdade: nada ativo, nada aberto, nenhuma zona.
        """
        return {
            "ativo": False,
            "modo": "paper",
            "capacidade_execucao": None,
            "mid": None,
            "zonas": [],
            "pernadas": 0,
            "pernada_mediana": None,
            "alvo": None,
            "stop": None,
            "posicao": None,
            "trades": 0,
            "stats": {"n": 0, "total": 0.0, "mediana": None, "acerto": None},
            "sigma": None,
            "ponte": self.ponte,
            "ponte_erro": self.ponte_erro,
            "erro": None,
            "estrategia": "nenhuma",
        }

    def ja_tem_dia(self) -> bool:
        """O dia já foi semeado?

        É MÉTODO, não atributo: `ligar_ponta._aquece` chama
        `self.sessao.ja_tem_dia()`. A primeira versão desta classe o definia
        como atributo `True` e o core caía com
        `TypeError: 'bool' object is not callable` — de novo no boot, não nos
        testes, porque o caminho de aquecimento só roda com coletor vivo.

        Coleta pura não tem histórico de dia para semear, então devolve True:
        o aquecimento é dispensado em vez de tentar repor agressão.
        """
        return True

    def __eq__(self, outro) -> bool:
        # identidade por TIPO: duas nulas são equivalentes, e isso permite
        # comparar em teste sem depender de `is`
        return type(outro) is type(self)

    def __hash__(self) -> int:
        return hash(type(self))


class AdaptadorSessaoA9:
    """Expõe a `SessaoA9` existente como `EstrategiaBase`, sem alterá-la.

    POR QUE UM ADAPTADOR E NÃO MUDAR A `SessaoA9`
        A `SessaoA9` tem interface própria (`empurra`, `empurra_tick`,
        `passo`) e vários testes de referência congelados que dependem dela.
        Mudar a classe para satisfazer um protocolo novo arriscaria os
        números medidos. O adaptador traduz, e a A9 fica intocada.

    `empurra_tick` recebe `(ts, lado, volume)` e `on_tick` recebe
    `(ts, preco, volume, lado)` — a ORDEM difere, e é justamente por isso
    que um adaptador explícito vale mais que um duck-typing implícito:
    trocar a ordem em silêncio daria agressão invertida (já aconteceu em
    08/12 com `ticks` normalizados, produzindo 139 trades em vez de 65).
    """

    nome = "a9"

    def __init__(self, sessao: Any) -> None:
        self._s = sessao

    def on_tick(self, ts: float, preco: float, volume: float,
                lado: int) -> None:
        self._s.empurra_tick(ts, lado, volume)

    def on_snapshot(self, snap: Any) -> None:
        # `empurra_snapshot` já empurra o mid e resolve a ordem pendente
        self._s.empurra_snapshot(snap)

    def zera_dia(self) -> None:
        self._s.zera_dia()

    def estado_replay(self) -> dict:
        return {"nome": self.nome, "trades": list(self._s.trades)}

    def passo(self):
        return self._s.passo()
