from __future__ import annotations

import calendar
import json
import sys
from datetime import datetime, timedelta, timezone

BRT = timezone(timedelta(hours=-3))
SYMBOL = "WINZ26"

EXTREMOS = [
    ("HIGH", datetime(2026, 12, 4, 11, 32, 9, tzinfo=BRT), 172630.0),
    ("LOW",  datetime(2026, 12, 4, 9, 32, 31, tzinfo=BRT), 170635.0),
]
FOLGA_S = 3

D1_MT5 = dict(open=171225.0, high=172220.0, low=170895.0, close=172215.0,
              volume=491100)

def _hora_mt5(epoch_s) -> datetime:
    return datetime.fromtimestamp(int(epoch_s), tz=timezone.utc)

def _epoch_mt5(quando: datetime) -> int:
    return calendar.timegm(quando.replace(tzinfo=None).timetuple())

def _fmt(t):
    return f"{t:%d/%m %H:%M:%S.%f}"[:-3]

def secao(t):
    print(f"\n{'='*74}\n{t}\n{'='*74}")

def main():
    try:
        import rpyc
    except ImportError:
        print("rpyc ausente — rode de dentro do container (wbl-core).")
        return 1

    try:
        c = rpyc.connect("127.0.0.1", 18812, config={"sync_request_timeout": 120})
    except OSError as e:
        print(f"PONTE FORA ({e}). MT5 aberto? Fim de semana nao responde.")
        return 2
    r = c.root

    secao("0. PREFLIGHT — o MT5 esta mesmo de pe?")
    try:
        info = r.exposed_initialize()
        print(f"  initialize: {info}")
        if isinstance(info, str):
            info = json.loads(info)
        if not (info.get("ok") or info.get("retcode") == 1):
            print("  initialize NAO autorizou. Abortando — nao ha dado para auditar.")
            return 3
    except Exception as e:  # noqa: BLE001
        print(f"  initialize falhou: {type(e).__name__}: {e}")
        return 3

    agora = r.exposed_agora_servidor()
    print(f"  agora no servidor: {agora} = "
          f"{_hora_mt5(agora):%d/%m %H:%M:%S} (hora de parede do MT5)")

    secao("1. SIMBOLO — o que o terminal tem, nao o que presumimos")
    if hasattr(r, "exposed_symbol_info"):
        try:
            bruto = r.exposed_symbol_info(SYMBOL)
            si = json.loads(bruto) if isinstance(bruto, str) else bruto
            if si is None:
                print(f"  symbol_info({SYMBOL}) = None — o terminal NAO tem esse "
                      f"contrato. Isso sozinho explicaria todo o desvio.")
            else:
                for k in ("name", "description", "digits", "point", "spread",
                          "trade_tick_size", "trade_contract_size",
                          "session_deals", "expiration_time"):
                    print(f"  {k:<22} {si.get(k)}")
        except Exception as e:  # noqa: BLE001
            print(f"  symbol_info falhou: {type(e).__name__}: {e}")
    else:
        print("  ponte nao expoe symbol_info — rode de uma versao atualizada")

    secao("2. TICKS DO MT5 NOS EXTREMOS DO BANCO (a pergunta central)")
    veredito = {}
    for nome, quando, preco_banco in EXTREMOS:
        ini = _epoch_mt5(quando - timedelta(seconds=FOLGA_S))
        fim = _epoch_mt5(quando + timedelta(seconds=FOLGA_S))
        print(f"\n  --- {nome} do banco: {preco_banco:,.0f} @ {_fmt(quando)} ---")
        try:
            bruto = r.exposed_copy_ticks_from(SYMBOL, ini, 5000, -1)
            ticks = json.loads(bruto) if isinstance(bruto, str) else (bruto or [])
        except Exception as e:  # noqa: BLE001
            print(f"    copy_ticks falhou: {type(e).__name__}: {e}")
            continue

        janela = [t for t in ticks
                  if ini <= _epoch(t) <= fim]
        print(f"    ticks do MT5 na janela +-{FOLGA_S}s: {len(janela)}")
        if janela:
            precos = [_last(t) for t in janela]
            print(f"    last min..max no MT5: {min(precos):,.0f} .. {max(precos):,.0f}")
            achou = any(abs(p - preco_banco) < 0.5 for p in precos)
            print(f"    o precio {preco_banco:,.0f} APARECE no feed do MT5? "
                  f"{'SIM' if achou else 'NAO'}")
            veredito[nome] = achou
            for t in janela[:6]:
                print(f"      {_fmt(_quando(t))}  last={_last(t):>8,.0f}  "
                      f"vol={_vol(t):.0f}")
        else:
            print("    SEM tick do MT5 nessa janela (mercado pode estar sem "
                  "negocio no instante)")
            veredito[nome] = None

    secao("3. RATES NATIVAS DO MT5 — o candle que ELE acha que existe")
    if hasattr(r, "exposed_copy_rates_range"):
        ini = _epoch_mt5(datetime(2026, 12, 4, 0, 0))
        fim = _epoch_mt5(datetime(2026, 12, 5, 0, 0))
        for tf, nome in ((1, "M1"), (16408, "D1")):
            try:
                bruto = r.exposed_copy_rates_range(SYMBOL, tf, ini, fim)
                rates = json.loads(bruto) if isinstance(bruto, str) else (bruto or [])
                print(f"\n  --- {nome}: {len(rates)} barras ---")
                for b in rates:
                    t = _hora_mt5(b["time"])
                    if nome == "M1" and not (t.hour in (9, 11) and t.minute in (32,)):
                        continue
                    if nome == "D1" and t.day != 4:
                        continue
                    print(f"    {t:%d/%m %H:%M}  O={b['open']:>9,.0f} "
                          f"H={b['high']:>9,.0f} L={b['low']:>9,.0f} "
                          f"C={b['close']:>9,.0f}  tickvol={b['tick_volume']:>8,} "
                          f"realvol={b['real_volume']:>8,}")
            except Exception as e:  # noqa: BLE001
                print(f"  {nome} falhou: {type(e).__name__}: {e}")
    else:
        print("  ponte nao expoe copy_rates_range — secao pulada")

    secao("4. D1 DO MT5 — reconstruido por copy_ticks do dia inteiro")
    ini = _epoch_mt5(datetime(2026, 12, 4, 0, 0))
    fim = _epoch_mt5(datetime(2026, 12, 5, 0, 0))
    try:
        bruto = r.exposed_copy_ticks_from(SYMBOL, ini, 5_000_000, -1)
        todos = json.loads(bruto) if isinstance(bruto, str) else (bruto or [])
        dia = [t for t in todos if ini <= _epoch(t) <= fim]
        if dia:
            precos = [_last(t) for t in dia if _last(t) > 0]
            print(f"  ticks do MT5 no dia: {len(dia):,}")
            print(f"  OPEN  {_last(dia[0]):>10,.0f}")
            print(f"  HIGH  {max(precos):>10,.0f}   (D1 declarado: {D1_MT5['high']:,.0f})")
            print(f"  LOW   {min(precos):>10,.0f}   (D1 declarado: {D1_MT5['low']:,.0f})")
            print(f"  CLOSE {_last(dia[-1]):>10,.0f}   (D1 declarado: {D1_MT5['close']:,.0f})")
            print(f"  VOL   {sum(_vol(t) for t in dia):>10,.0f}   "
                  f"(D1 declarado: {D1_MT5['volume']:,.0f})")
        else:
            print("  nenhum tick do dia — MT5 sem historico de ticks para 04/12")
    except Exception as e:  # noqa: BLE001
        print(f"  falhou: {type(e).__name__}: {e}")

    secao("5. VEREDITO")
    for nome, quando, preco in EXTREMOS:
        v = veredito.get(nome)
        if v is True:
            print(f"  {nome} {preco:,.0f}: o MT5 TEM o tick. O banco nao inventou.")
            print(f"      -> se o D1 do MT5 nao mostra, e FILTRO do terminal (causa A).")
        elif v is False:
            print(f"  {nome} {preco:,.0f}: o MT5 NAO tem esse preco na janela.")
            print(f"      -> tick orfao/stale na ponte. Banco capturou o que nao "
                  f"foi negociado (causa B).")
        else:
            print(f"  {nome}: inconclusivo — precisa de outra via.")

    c.close()
    return 0

def _campo(t, nome, idx, default=0.0):
    if isinstance(t, dict):
        return t.get(nome, default)
    try:
        return t[idx]
    except (IndexError, TypeError):
        return default

def _epoch(t):
    ms = _campo(t, "time_msc", 5, 0)
    if isinstance(ms, (int, float)) and ms:
        return int(ms / 1000)
    v = _campo(t, "time", 0, 0)
    if isinstance(v, (int, float)):
        return int(v / 1000) if v > 1e11 else int(v)
    if isinstance(v, str):
        try:
            return calendar.timegm(datetime.fromisoformat(v).timetuple())
        except ValueError:
            return 0
    return 0

def _quando(t):
    return _hora_mt5(_epoch(t))

def _last(t):
    return float(_campo(t, "last", 3, 0.0) or 0.0)

def _vol(t):
    return float(_campo(t, "volume", 4, 0.0) or 0.0)

if __name__ == "__main__":
    sys.exit(main())