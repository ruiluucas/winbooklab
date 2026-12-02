"""Correlação de ordem: o `comment` é pista, o diário local é a chave.

POR QUE ESTA RESSALVA É A MAIS SÉRIA DO P0.1 (02/12/2026)
    Depois de implementar o id no `comment`, um problema ficou de pé: o
    `comment` NÃO é uma chave de idempotência da corretora.

      - O broker pode truncar (o limite é 31 chars, e outros sistemas podem
        estar escrevendo coisas maiores ali).
      - Pode reescrever, normalizar ou prefixar o texto.
      - Pode não preservar o campo no histórico de ordens/negócios, ou
        preservar só nas ORDENS e não nos DEALS.
      - Dois sistemas podem usar o mesmo prefixo.

    Se a única forma de reencontrar uma ordem for casar o `comment`, e o
    broker alterar o texto, a busca falha EM SILÊNCIO — justo no momento em
    que o sistema precisa saber se a ordem antiga executou.

ESTRATÉGIA: IDENTIDADE POR DADOS, NÃO POR TEXTO
    Uma ordem pode ser reencontrada por campos que a corretora NÃO inventa:

        symbol + magic + direção + volume + JANELA DE TEMPO

    Isso é uma identidade aproximada, e o módulo é honesto quanto a isso:
    devolve `AMBIGUO` quando mais de uma ordem casa, nunca "achei".

    O `comment` vira CONFIRMAÇÃO, não prova: quando ele casa, reforça; quando
    não casa mas os outros campos casam, ainda é a mesma ordem.

O QUE ESTE MÓDULO NÃO FAZ
    Não envia ordem, não lê disco. Recebe listas e diz o que encontrou.
"""
from __future__ import annotations

from dataclasses import dataclass

#: Uma ordem só é considerada "a mesma" se o tempo cair nesta janela do
#: `criada_em` da intenção. Rede + broker + fila de execução: 5 min cobre com
#: folga e ainda é curto o bastante para não casar com a ordem seguinte da
#: mesma estratégia.
JANELA_CORRELACAO_S = 300.0

ENC_NENHUMA = "nenhuma"
ENC_UNICA = "unica"
ENC_AMBIGUA = "ambigua"


@dataclass
class Achado:
    """Resultado da correlação. `tipo` é sempre um dos `ENC_*`."""

    tipo: str = ENC_NENHUMA
    posicao: dict | None = None
    deal: dict | None = None
    #: Quantos candidatos casaram (para diagnóstico de ambiguidade).
    candidatos: int = 0
    motivo: str = ""

    @property
    def encontrada(self) -> bool:
        return self.tipo == ENC_UNICA


def correlaciona(intencao, posicoes=None, deals=None,
                 janela_s: float = JANELA_CORRELACAO_S) -> Achado:
    """Tenta achar a ordem da `intencao` nas listas da corretora.

    Ordem de confiança:
      1. `comment` igual ao id  -> casamento forte (quando preservado)
      2. mesmos campos + janela -> casamento por dados (quando não)

    Devolve `ENC_AMBIGUA` se mais de um candidato casar sem desempate. NÃO
    escolhe o "mais provável": com dinheiro envolvido, ambiguidade é
    informação, não ruído a ser resolvido por heurística.

    `posicoes`: dicts de `positions_get` (campo `time` = abertura, s epoch).
    `deals`   : dicts de `history_deals_get` (campo `time` = execução).
    """
    posicoes = [p for p in (posicoes or []) if isinstance(p, dict)]
    deals = [d for d in (deals or []) if isinstance(d, dict)]
    ident = str(getattr(intencao, "id", "") or "")
    base = float(getattr(intencao, "criada_em", 0.0) or 0.0)

    # 1. Pelo comment, se a corretora preservou.
    if ident:
        por_texto = [_p for _p in posicoes if ident in str(_p.get("comment") or "")]
        if len(por_texto) == 1:
            return Achado(ENC_UNICA, posicao=por_texto[0], candidatos=1,
                          motivo="comment preservado pela corretora")
        if len(por_texto) > 1:
            return Achado(ENC_AMBIGUA, candidatos=len(por_texto),
                          motivo=f"{len(por_texto)} posicoes com o mesmo comment")

    # 2. Pelos DADOS que a corretora não inventa.
    cands = [p for p in posicoes if _casa(intencao, p, base, janela_s)]

    if len(cands) == 1:
        return Achado(ENC_UNICA, posicao=cands[0], candidatos=1,
                      motivo="casado por symbol+magic+direcao+volume+janela")

    if len(cands) > 1:
        return Achado(ENC_AMBIGUA, candidatos=len(cands),
                      motivo=(f"{len(cands)} posicoes casam com os mesmos "
                              f"campos — impossivel decidir sem olhar"))

    # 3. Nenhuma aberta: pode ter aberto e fechado (só o histórico sabe).
    fechadas = [d for d in deals
                if _casa_deal(intencao, d, base, janela_s)]
    if len(fechadas) == 1:
        return Achado(ENC_UNICA, deal=fechadas[0], candidatos=1,
                      motivo="executada e ja fechada (history_deals_get)")
    if len(fechadas) > 1:
        # Compra + venda da mesma posição geram 2 deals; o de ENTRADA é o
        # que interessa. Se ainda houver mais de um, é ambíguo.
        entradas = [d for d in fechadas if int(d.get("entry", 0)) == 0]
        if len(entradas) == 1:
            return Achado(ENC_UNICA, deal=entradas[0], candidatos=1,
                          motivo="deal de entrada unico no historico")
        return Achado(ENC_AMBIGUA, candidatos=len(fechadas),
                      motivo=f"{len(fechadas)} deals casam com a janela")

    return Achado(ENC_NENHUMA, motivo="nenhuma posicao ou deal corresponde")


def _casa(intencao, p: dict, base: float, janela_s: float) -> bool:
    """Campos que a corretora NÃO inventa, mais a janela de tempo."""
    try:
        if str(p.get("symbol") or "") != str(intencao.symbol):
            return False
        # `Intencao` NÃO carrega `magic` (é atributo da conta, não da ordem).
        # Usar `getattr(intencao, "magic", 0)` comparava com 0 e rejeitava
        # TODA posição real — o campo nunca casava. Quando a intenção traz
        # magic explícito, compara; senão, o controle fica com
        # symbol+direção+volume+janela.
        esperado_magic = getattr(intencao, "magic", None)
        if esperado_magic is not None and p.get("magic") not in (None, 0):
            if int(p.get("magic")) != int(esperado_magic):
                return False
        # Direção da POSIÇÃO é igual à direção da intenção de ENTRADA.
        tipo = int(p.get("type", -1))
        if getattr(intencao, "etapa", "") == "entrada":
            esperado = 0 if int(intencao.direcao) > 0 else 1
            if tipo != esperado:
                return False
        vol = float(p.get("volume") or 0.0)
        if vol <= 0:
            return False
        # EXECUÇÃO PARCIAL: o volume real pode ser MENOR que o pedido, mas
        # nunca maior. Casar por igualdade perderia justamente o caso que
        # este módulo existe para encontrar.
        if vol > float(intencao.volume) + 1e-9:
            return False
    except (TypeError, ValueError, AttributeError):
        return False
    return _na_janela(p.get("time"), base, janela_s)


def _casa_deal(intencao, d: dict, base: float, janela_s: float) -> bool:
    try:
        if str(d.get("symbol") or "") != str(intencao.symbol):
            return False
        vol = float(d.get("volume") or 0.0)
        if vol <= 0 or vol > float(intencao.volume) + 1e-9:
            return False
        esperado_magic = getattr(intencao, "magic", None)
        magic = d.get("magic")
        if (esperado_magic is not None and magic not in (None, 0)
                and int(magic) != int(esperado_magic)):
            return False
    except (TypeError, ValueError, AttributeError):
        return False
    return _na_janela(d.get("time"), base, janela_s)


def _na_janela(t, base: float, janela_s: float) -> bool:
    """O tempo da corretora tem de cair perto de `criada_em`.

    Aceita `antes` também (com folga de 5 s): relógio do broker e da máquina
    não são o mesmo, e o broker pode timestampar a abertura ligeiramente
    antes do nosso registro se houver latência negativa de relógio.
    """
    try:
        ts = float(t or 0.0)
    except (TypeError, ValueError):
        return False
    if ts <= 0:
        return False
    return (base - 5.0) <= ts <= (base + janela_s)
