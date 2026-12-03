"""Mede se o MT5 PRESERVA o `comment` — envia uma ordem real de teste.

POR QUE (03/12/2026)
    A ultima ressalva das revisoes sem numero. O P0.1 poe o id da intencao no
    `comment`; a correlacao NAO depende dele (usa dados + janela). Mas a
    pergunta ficou: o MT5 devolve o texto como foi mandado?

    A resposta muda QUAL e a fonte primaria:
      preserva -> `comment` e casamento forte; os dados confirmam
      altera   -> os dados sao a unica fonte confiavel (como hoje)
      trunca   -> o limite de 31 chars importa e o id precisa caber

SEGURANCA
    Volume minimo (1 contrato do mini). A ordem e FECHADA no mesmo script e o
    fechamento tambem e confirmado por consulta — se nao fechar, o script diz
    NAO SEGURO e nao finge sucesso.

    Exige `--confirmo` no argv: envia ordem de verdade.

COMO RODAR (mercado aberto)
    .venv-audit/bin/python research/mede_comment_mt5.py --confirmo
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core" / "python"))

HOST, PORTA = "127.0.0.1", 18812
SYMBOL = "WINZ26"
MAGIC = 20261118


class Ponte:
    def __init__(self, host=HOST, porta=PORTA):
        import rpyc  # noqa: PLC0415

        self.c = rpyc.connect(host, porta, config={
            "sync_request_timeout": 30,
            "allow_public_attrs": True,
        })

    def __call__(self, nome, *args, **kw):
        return getattr(self.c.root, nome)(*args, **kw)


def _d(x):
    """A ponte devolve JSON string em alguns metodos; normaliza."""
    if isinstance(x, str):
        try:
            return json.loads(x)
        except json.JSONDecodeError:
            return {"_cru": x[:200]}
    return x


def main(argv: list[str]) -> int:
    if "--confirmo" not in argv:
        print("RECUSA: sem --confirmo. Este script ENVIA ordem real.")
        return 2

    p = Ponte()
    tick = _d(p("exposed_symbol_info_tick", SYMBOL))
    bid = float(tick.get("bid") or 0)
    ask = float(tick.get("ask") or 0)
    print(f"[1] {SYMBOL} bid={bid} ask={ask} "
          f"tick={time.strftime('%H:%M:%S', time.localtime(tick.get('time', 0)))}")

    if bid <= 0 or ask <= 0:
        print("ABORTA: sem cotacao — mercado fechado ou simbolo sem tick.")
        return 1

    book = _d(p("exposed_market_book_get", SYMBOL))
    n_book = len(book) if isinstance(book, list) else 0
    print(f"[2] book: {n_book} niveis")
    if n_book == 0:
        print("AVISO: book vazio. A ordem pode nao executar a mercado.")

    from winbookcore.dominio.intencao import LIMITE_COMMENT, novo_id_sequencial

    ident = novo_id_sequencial("mede", int(time.time() * 1000), 1)
    print(f"[3] id enviado: {ident!r} ({len(ident)} chars, "
          f"limite {LIMITE_COMMENT})")

    # COMPRA a mercado, 1 contrato (minimo do mini-indice).
    req = {
        "action": 1,                # TRADE_ACTION_DEAL
        "symbol": SYMBOL,
        "volume": 1.0,
        "type": 0,                  # ORDER_TYPE_BUY
        "price": ask,
        "deviation": 20,
        "magic": MAGIC,
        "comment": ident,
        "type_filling": 2,          # IOC
        "type_time": 0,             # GTC
    }
    print(f"[4] order_send: BUY 1 @ {ask}")
    r = _d(p("exposed_order_send", req))
    rc = int(r.get("retcode", -1) or -1)
    print(f"    retcode={rc} comment={r.get('comment')!r} "
          f"price={r.get('price')} volume={r.get('volume')}")

    if rc != 10009:
        print("ABORTA: ordem nao executada. Sem ordem nao ha o que medir.")
        return 1

    # ---------------------------------------------------------- medicao
    print("\n=== MEDICAO: o comment sobreviveu? ===")
    time.sleep(1.0)

    pos = _d(p("exposed_positions_get", SYMBOL))
    achada = None
    for x in (pos if isinstance(pos, list) else []):
        if int(x.get("magic") or 0) == MAGIC:
            achada = x
            break

    if achada:
        c_pos = achada.get("comment")
        print(f"[5] positions_get  -> comment={c_pos!r}")
        print(f"    ticket={achada.get('ticket')} ")
    else:
        c_pos = None
        print("[5] positions_get  -> nenhuma posicao com nosso magic "
              "(executou e fechou? conferir history)")

    agora = int(time.time())
    deals = _d(p("exposed_history_deals_get", agora - 600, agora + 60, SYMBOL))
    c_deal = None
    for d in (deals if isinstance(deals, list) else []):
        if int(d.get("magic") or 0) == MAGIC:
            c_deal = d.get("comment")
            print(f"[6] history_deals  -> comment={c_deal!r} "
                  f"ticket={d.get('ticket')}")
            break
    else:
        print("[6] history_deals  -> nenhum deal com nosso magic")

    c_envio = r.get("comment")
    print("\n--- veredito ---")
    for nome, val in (("order_send", c_envio), ("positions_get", c_pos),
                      ("history_deals", c_deal)):
        if val is None:
            estado = "ausente"
        elif val == ident:
            estado = "PRESERVADO (igual ao enviado)"
        elif ident.startswith(str(val)) or str(val) in ident:
            estado = f"TRUNCADO/ALTERADO ({len(str(val))} de {len(ident)} chars)"
        else:
            estado = "ALTERADO"
        print(f"  {nome:>14}: {estado}")

    # ------------------------------------------------ fecha a ordem
    if achada:
        print("\n=== fechando a ordem ===")
        tipo = int(achada.get("type", 0))
        req_c = {
            "action": 1, "symbol": SYMBOL,
            "volume": float(achada.get("volume") or 1.0),
            "type": 1 if tipo == 0 else 0,   # espelho
            "position": int(achada.get("ticket")),
            "price": bid if tipo == 0 else ask,
            "deviation": 20, "magic": MAGIC,
            "comment": "mede-fecha", "type_filling": 2, "type_time": 0,
        }
        rc2 = int(_d(p("exposed_order_send", req_c)).get("retcode", -1) or -1)
        time.sleep(1.0)
        restam = [x for x in (_d(p("exposed_positions_get", SYMBOL)) or [])
                  if int(x.get("magic") or 0) == MAGIC]
        if restam:
            print(f"  ATENCAO: fechamento retcode={rc2} mas {len(restam)} "
                  f"posicao(oes) AINDA ABERTA(S) — conferir a mao")
            return 1
        print(f"  fechado e CONFIRMADO por consulta (retcode={rc2})")
    else:
        print("\n(sem posicao aberta para fechar)")

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
