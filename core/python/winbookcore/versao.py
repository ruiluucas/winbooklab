"""Versão do coletor, gravada em cada linha de dado.

POR QUE ISSO EXISTE
    Sem a versão, um dia de dados não diz com que código foi gerado. Em 20/11
    isso doeu na prática: 19/11 tinha 821 snapshots de book e 18 mil ticks, e
    não havia como provar qual versão do coletor produziu aquele buraco — a
    hipótese (loop de reconexão a cada 62 s) precisou ser reconstruída a
    partir do log do container, não do dado.

COMO É DERIVADA
    Hash curto do CONTEÚDO dos arquivos que decidem o comportamento da
    coleta, não um número digitado à mão. Número manual desatualiza silencioso;
    hash muda quando o código muda, sem ninguém lembrar de incrementar.

    Hash só dos arquivos do COLETOR (coleta + persistência + laço). Mudança na
    estratégia não altera a procedência do dado bruto, e vice-versa.

O QUE NÃO COBRE
    Versão de biblioteca, versão do terminal MT5 e versão do bridge não são
    lidas aqui — apenas o código Python deste repositório. O `mt5_build` fica
    em campo separado quando disponível.
"""
import functools
import hashlib
from pathlib import Path

# arquivos que, se mudarem, mudam a procedência do dado gravado
_ARQUIVOS = (
    "main.py",
    "python/winbookcore/adaptadores/coletor.py",
    "python/winbookcore/adaptadores/postgres.py",
    "python/winbookcore/adaptadores/mt5.py",
    "python/winbookcore/aplicacao/coletar_snapshot.py",
    "python/winbookcore/banco.py",
    # ENTRAM NO HASH POR MEDIÇÃO (07/12/2026)
    #   Estes dois decidem QUAIS negócios viram linha: o cursor pelo que
    #   aceita, o cliente pelo teto do que pede. Ficaram de fora até hoje, e
    #   o resultado foi um dia inteiro com a mesma `versao` c89... para o
    #   código de antes e de depois da correção do cursor — procedência
    #   mentiu exatamente sobre o defeito que ela serve para rastrear.
    "python/winbookcore/dominio/cursor_fita.py",
    "python/winbookcore/mt5_cliente.py",
)

_RAIZ = Path(__file__).resolve().parents[2]


@functools.lru_cache(maxsize=1)
def versao_coletor() -> str:
    """12 primeiros hex do SHA-256 do conteúdo dos arquivos do coletor.

    Cacheado: o hash é calculado uma vez por processo. Arquivo ausente entra
    como marcador `-` em vez de levantar — um coletor que não grava por causa
    de um arquivo faltando é pior do que um que grava sem a versão exata.
    """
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
    """Versão + lista de arquivos entrando no hash (para o log de boot)."""
    return {"versao": versao_coletor(), "arquivos": list(_ARQUIVOS)}
