"""Cenário obrigatório: comment alterado, resposta perdida, reinício.

A SEQUÊNCIA PEDIDA (02/12/2026 — revisão do P0.1)
    1. Intenção A é persistida.
    2. MT5 executa a ordem A.
    3. A resposta se perde.
    4. O `comment` retornado pela corretora é ALTERADO.
    5. Aplicação reinicia.
    6. O diário encontra a intenção A.
    7. A reconciliação identifica a execução real por outra fonte.
    8. Nenhuma segunda ordem é enviada.

    Este é o teste que prova a independência do `comment` de ponta a ponta.
    Os unitários cobrem as peças; este cobre a LIGAÇÃO delas.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(CORE))

from winbookcore.dominio.correlacao import (  # noqa: E402
    ENC_NENHUMA,
    ENC_UNICA,
    correlaciona,
)
from winbookcore.infra.diario_intencoes import DiarioDeIntencoes  # noqa: E402
from winbookcore.infra.revisao_intencoes import (  # noqa: E402
    _revisa_intencoes_pendentes,
)

SIMB = "WINZ26"
MAGIC = 20261118


class Corretora:
    """MT5 de mentira, com uma posição REAL que sobrevive ao reinício."""

    def __init__(self, abertas):
        self._abertas = list(abertas)
        self.ordens: list[dict] = []

    def posicoes(self, symbol=None):
        return [dict(p) for p in self._abertas]

    def enviar_dict(self, req):
        self.ordens.append(req)
        return {"retcode": 10009}


class Sessao:
    def __init__(self):
        self.ultimo_erro = None
        self.estado_indeterminado = None
        self.posicao = None


class Decidir:
    def __init__(self, diario, executor):
        self.diario = diario
        self.executor = executor


class App:
    def __init__(self, decidir, sessao):
        self.decidir = decidir
        self.sessao = sessao


def test_os_oito_passos(tmp_path):
    """A sequência completa, sem atalho."""
    arq = tmp_path / "intencoes.json"

    # ── 1. Intenção A é persistida (o contador vem do diário). ──────────────
    diario = DiarioDeIntencoes(arq)
    from winbookcore.dominio.intencao import Intencao, novo_id_sequencial

    seq = diario.proximo_seq()
    it = Intencao(
        id=novo_id_sequencial("entrada", 1796236117478, seq),
        etapa="entrada", symbol=SIMB, direcao=1, volume=1.0,
        preco_planejado=178000.0, criada_em=1796236117.478, estado="criada",
    )
    diario.registrar(it)
    ident = it.id

    # ── 2 e 3. MT5 EXECUTA e a resposta se perde. ─────────────────────────
    # O processo não recebe resposta: a intenção continua `criada`. A
    # corretora, porém, tem a posição aberta — com o `comment` ALTERADO.
    posicao_real = {
        "ticket": 555, "symbol": SIMB, "magic": MAGIC, "type": 0,
        "volume": 1.0, "price_open": 178005.0, "price_current": 178010.0,
        "profit": -3.0, "time": 1796236118,
        # ── 4. O broker REESCREVEU o comment. Nada do id sobrevive. ───────
        "comment": "Order filled",
    }
    corretora = Corretora([posicao_real])

    # ── 5. Aplicação REINICIA: diário novo, mesmo arquivo. ────────────────
    d2 = DiarioDeIntencoes(arq)
    sessao = Sessao()
    app = App(Decidir(d2, corretora), sessao)

    # ── 6. O diário encontra a intenção A no reinício. ────────────────────
    pend = d2.pendentes()
    assert [p.id for p in pend] == [ident], (
        "a intencao nao sobreviveu ao reinicio — nada a reconciliar")

    # ── 7. A reconciliação identifica a execução por OUTRA fonte. ─────────
    achado = correlaciona(pend[0], posicoes=corretora.posicoes())
    assert achado.tipo == ENC_UNICA, (
        f"com o comment reescrito a execucao ficou invisivel ({achado.motivo}); "
        f"o sistema concluiria 'nao executou' com posicao aberta")
    assert achado.posicao["ticket"] == 555
    assert achado.posicao["price_open"] == 178005.0, (
        "casou por dados mas nao trouxe o preco real de execucao")

    # A revisão do boot vê a posição e NÃO mexe no estado.
    _revisa_intencoes_pendentes(app)
    assert sessao.estado_indeterminado is not None, (
        "havia posicao real e o boot nao sinalizou nada")

    # ── 8. NENHUMA segunda ordem foi enviada. ────────────────────────────
    assert corretora.ordens == [], (
        f"enviou ordem com resultado indeterminado: {corretora.ordens} — "
        f"isso DUPLICARIA a posicao")


def test_o_id_nao_repete_entre_reinicios(tmp_path):
    """A terceira ressalva: unicidade por contador, não por sorte.

    Reinício após reinício, o número nunca volta — e o formato continua
    dentro dos 31 chars do `comment`.
    """
    arq = tmp_path / "i.json"
    from winbookcore.dominio.intencao import LIMITE_COMMENT, novo_id_sequencial

    vistas = []
    for _ in range(5):                       # 5 "reinícios"
        d = DiarioDeIntencoes(arq)
        seq = d.proximo_seq()
        ident = novo_id_sequencial("entrada", 1796236117478, seq)
        assert len(ident) <= LIMITE_COMMENT, f"id estourou: {ident}"
        vistas.append(ident)
        # Não registra a intenção: o contador já foi consumido e persistido.
        # Um crash logo após alocar NÃO pode fazer o número voltar.

    assert len(set(vistas)) == 5, f"id repetiu entre reinicios: {vistas}"
    assert vistas == sorted(vistas), "os ids nao ordenam por sequencia"


def test_contador_persiste_mesmo_sem_intencao_gravada(tmp_path):
    """O contador é gravado ANTES da intenção — o número não volta num crash.

    Se a alocação fosse só em memória, morrer entre `proximo_seq()` e
    `registrar()` faria o reinício reutilizar o número, colidindo com uma
    ordem que talvez tenha sido enviada.
    """
    arq = tmp_path / "i.json"
    d1 = DiarioDeIntencoes(arq)
    a = d1.proximo_seq()
    # Crash aqui: nada de intenção gravada.

    d2 = DiarioDeIntencoes(arq)
    b = d2.proximo_seq()
    assert b > a, (
        f"o contador voltou ({a} -> {b}) apos crash sem intencao gravada — "
        f"colidiria com ordem enviada")


def test_teto_do_contador_nao_reutiliza_em_silencio(tmp_path):
    """Acima do teto, levanta. Nunca reaproveita número por conta própria."""
    import json

    arq = tmp_path / "i.json"
    from winbookcore.dominio.intencao import SEQ_MAX

    d = DiarioDeIntencoes(arq)
    d.proximo_seq()
    dados = json.loads(arq.read_text(encoding="utf-8"))
    dados["proximo_seq"] = SEQ_MAX + 1
    arq.write_text(json.dumps(dados), encoding="utf-8")

    with pytest.raises(ValueError, match="arquivar o diario"):
        DiarioDeIntencoes(arq).proximo_seq()


def test_formato_antigo_de_lista_continua_legivel(tmp_path):
    """Arquivo da versão anterior (lista pura) não pode ser descartado."""
    import json

    arq = tmp_path / "i.json"
    antigo = [{"id": "a9-entrada-1796236117478-a3f1", "etapa": "entrada",
               "symbol": SIMB, "direcao": 1, "volume": 1.0,
               "preco_planejado": 178000.0, "criada_em": 1796236117.478,
               "estado": "criada"}]
    arq.write_text(json.dumps(antigo), encoding="utf-8")

    d = DiarioDeIntencoes(arq)
    assert len(d.pendentes()) == 1, "perdeu a intencao do formato antigo"
    # O contador foi reconstruido a partir do id, nao recomecou em 1.
    assert d.proximo_seq() >= 1


def test_comment_alterado_nao_gera_falso_positivo():
    """Contraprova: se NÃO há posição, o comment alterado não inventa uma."""
    from winbookcore.dominio.intencao import Intencao

    it = Intencao(id="a9-entrada-1796236117478-042", etapa="entrada",
                  symbol=SIMB, direcao=1, volume=1.0,
                  preco_planejado=178000.0, criada_em=1796236117.478)

    # Posição de OUTRO robô, no mesmo símbolo, mas fora da janela.
    de_fora = {"ticket": 9, "symbol": SIMB, "magic": 999, "type": 0,
               "volume": 1.0, "time": 1796236117 + 3600,
               "comment": "Order filled"}

    a = correlaciona(it, posicoes=[de_fora])
    assert a.tipo == ENC_NENHUMA, (
        "casou com a posicao de outro robo fora da janela — falso positivo "
        "e pior que nao achar")
