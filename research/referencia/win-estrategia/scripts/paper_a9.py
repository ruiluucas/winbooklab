"""Paper trader A9 — roda AO VIVO pela ponte RPyC. NUNCA envia ordem.

Le direto do MT5 via ponte RPyC (127.0.0.1:18812), mantem o estado em memoria
e opera a estrategia A9 (frequencia: alvo p60 das pernadas, stop p30).

REGRA DE OURO: este script nao tem nenhuma chamada de envio de ordem. So le
book e tick. Qualquer tentativa de adicionar order_send aqui e bug.

Arquitetura:
  - thread de book: le market_book_get a cada ~120ms, mantem o ladder
  - thread de tick: le symbol_info_tick, alimenta a fita
  - thread de estrategia: a cada 1s recalcula zonas + pernadas, decide entrada
  - estado publicado em JSON para o painel do app ler

Estado publicado em ~/.hermes/win-paper/estado.json a cada segundo:
  {
    "ts": "...", "mid": 0, "posicao": null | {...},
    "trades": [...], "stats": {...}, "sigma": ..., "zonas": [...]
  }

Uso:
    python paper_a9.py                  # roda ate o fechamento
    python paper_a9.py --simbolo WINZ26
    python paper_a9.py --sem-painel     # so log
"""
import argparse
import json
import os
import signal
import sys
import threading
import time
from collections import deque
from datetime import datetime

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PONTE_HOST = '127.0.0.1'
PONTE_PORT = 18812
TICK = 5
CAMPO = 2 * TICK
FILTRO_ZIG = 50
ALVO_PCT = 60
STOP_PCT = 30
CUSTO = 7.5
JAN_MEMORIA = 6000           # ~10 min de book a 8-9 snap/s
FILTRO_MIN = 20              # zigzag adaptativo: nunca menor que isso
FILTRO_ATR_MULT = 3.0        # filtro = 3x o range tipico de 60s
OUT_DIR = os.path.expanduser('~/.hermes/win-paper')


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


class Estado:
    """Estado compartilhado entre threads."""

    def __init__(self):
        self.lock = threading.Lock()
        self.mid = None
        self.ladder = {}                  # {(lado, preco): volume}
        self.ticks = deque(maxlen=20000)  # (t, last, volume, lado)
        self.mids = deque(maxlen=JAN_MEMORIA)   # (t, mid)
        self.historico = []               # mids do dia carregados do banco no start
        self.zonas = []
        self.pernadas = []
        self.limiar_zig = None
        self.range_60s = None
        self.posicao = None
        self.trades = []
        self.parar = threading.Event()
        self.erro = None

    def snapshot(self):
        with self.lock:
            return dict(mid=self.mid, ladder=dict(self.ladder),
                        ticks=list(self.ticks), mids=list(self.mids),
                        zonas=list(self.zonas), pernadas=list(self.pernadas),
                        limiar_zig=self.limiar_zig, range_60s=self.range_60s,
                        n_historico=len(self.historico),
                        posicao=dict(self.posicao) if self.posicao else None,
                        trades=list(self.trades))


class Conexao:
    """Conexao RPyC com reconexao. Somente leitura."""

    def __init__(self, simbolo):
        self.simbolo = simbolo
        self.conn = None
        self.mt5 = None
        self.conecta()

    def conecta(self):
        import rpyc
        import time as _t
        for tent in range(60):
            try:
                # classic.connect nao aceita `timeout` como kwarg: o timeout vai
                # na config da conexao, depois de aberta.
                self.conn = rpyc.classic.connect(PONTE_HOST, PONTE_PORT)
                self.conn._config['sync_request_timeout'] = 30
                self.mt5 = self.conn.modules['MetaTrader5']
                if self.mt5.initialize():
                    self.mt5.symbol_select(self.simbolo, True)
                    log(f"conectado a ponte, {self.simbolo} selecionado")
                    return True
            except Exception as e:
                log(f"  conexao falhou ({tent+1}/60): {str(e)[:60]}")
            _t.sleep(2)
        raise RuntimeError('nao conseguiu conectar na ponte')

    def book(self):
        try:
            b = self.mt5.market_book_get(self.simbolo)
            return b or []
        except Exception as e:
            log(f"  book falhou: {str(e)[:60]} — reconectando")
            self.conecta()
            return []

    def tick(self):
        try:
            return self.mt5.symbol_info_tick(self.simbolo)
        except Exception:
            return None


def thread_book(est, cn):
    while not est.parar.is_set():
        b = cn.book()
        if b:
            lad = {}
            bids, asks = [], []
            for x in b:
                lado = int(x.type)      # 1=ask, 2=bid
                p = int(round(x.price))
                lad[(lado, p)] = int(x.volume)
                (bids if lado == 2 else asks).append(p)
            with est.lock:
                est.ladder = lad
                if bids and asks:
                    est.mid = (max(bids) + min(asks)) / 2.0
                    est.mids.append((time.time(), est.mid))
        time.sleep(0.12)


def thread_tick(est, cn):
    ultimo_msc = None
    while not est.parar.is_set():
        t = cn.tick()
        if t and t.time_msc and t.time_msc != ultimo_msc:
            ultimo_msc = t.time_msc
            lado = 0
            if t.last and t.ask and t.last >= t.ask:
                lado = 1
            elif t.last and t.bid and t.last <= t.bid:
                lado = -1
            with est.lock:
                est.ticks.append((time.time(), float(t.last or 0),
                                  float(t.volume or 0), lado))
        time.sleep(0.1)


def thread_estrategia(est):
    """Recalcula zonas e pernadas; decide entrada; gerencia posicao."""
    while not est.parar.is_set():
        s = est.snapshot()
        mid = s['mid']
        if mid is None or len(s['mids']) < 1200:
            time.sleep(1)
            continue

        arr = np.array([m for _, m in s['mids']])
        # ---- zonas (densidade de tempo) — versao simplificada ao vivo
        precos = (np.round(arr / TICK) * TICK).astype(int)
        _, inv = np.unique(precos, return_inverse=True)
        contagem = np.bincount(inv)
        media = contagem.mean()
        fortes = sorted(set(precos[contagem[inv] > media * 1.5]))
        zonas, atual = [], []
        for p in fortes:
            if atual and p - atual[-1] > TICK * 2:
                zonas.append((min(atual), max(atual)))
                atual = []
            atual.append(p)
        if atual:
            zonas.append((min(atual), max(atual)))
        zonas = [z for z in zonas if z[1] - z[0] >= TICK * 2]

        # ---- pernadas: usa o MID DO DIA (historico + memoria), nao so a memoria.
        # O zigzag precisa de oscilacoes de 50 pts para marcar pivo. Em 10 min
        # pode nao haver nenhuma. Carregando o dia desde a abertura, sempre ha
        # dezenas de pernadas para tirar percentil.
        completo = np.concatenate([est.historico, arr]) if est.historico else arr
        if len(completo) >= 2000:
            pernadas = zigzag_amplitudes(completo, FILTRO_ZIG)
            limiar = FILTRO_ZIG
        else:
            pernadas = []
            limiar = FILTRO_ZIG

        with est.lock:
            est.zonas = zonas
            est.pernadas = pernadas
            est.limiar_zig = limiar
            posicao = dict(est.posicao) if est.posicao else None

        # ---- gestao de posicao
        if posicao:
            gerencia(est, mid, s, posicao)
        else:
            if len(pernadas) >= 8:
                alvo = float(np.percentile(pernadas, ALVO_PCT))
                stop = float(np.percentile(pernadas, STOP_PCT))
                procura_entrada(est, mid, s, zonas, alvo, stop)

        time.sleep(1)


def zigzag_amplitudes(mid, limiar):
    if len(mid) < 3:
        return []
    amps = []
    tend, ext_v, ext_i = 0, mid[0], 0
    for i in range(1, len(mid)):
        v = mid[i]
        if tend >= 0:
            if v > ext_v:
                ext_v, ext_i = v, i
            elif ext_v - v >= limiar:
                amps.append(ext_v)
                tend, ext_v, ext_i = -1, v, i
        if tend <= 0:
            if v < ext_v:
                ext_v, ext_i = v, i
            elif v - ext_v >= limiar:
                amps.append(ext_v)
                tend, ext_v, ext_i = 1, v, i
    difs = [abs(amps[i] - amps[i - 1]) for i in range(1, len(amps))]
    return [d for d in difs if d > 0]


def procura_entrada(est, mid, s, zonas, alvo_pts, stop_pts):
    """Entra quando o mid esta na beirada de uma zona e ha agressao de um lado."""
    for lo, hi in zonas:
        if abs(mid - hi) <= CAMPO or abs(mid - lo) <= CAMPO:
            borda_hi = abs(mid - hi) <= CAMPO
            # agressao dos ultimos 30s na direcao da borda
            agora = time.time()
            recentes = [t for t in s['ticks'] if agora - t[0] <= 30]
            if len(recentes) < 20:
                return
            comp = sum(v for _, _, v, l in recentes if l == 1)
            vend = sum(v for _, _, v, l in recentes if l == -1)
            if comp + vend < 50:
                return
            # direcao: para borda de cima, precisa agressao compradora
            if borda_hi and comp > vend * 1.2:
                direcao, borda = 1, hi
            elif not borda_hi and vend > comp * 1.2:
                direcao, borda = -1, lo
            else:
                return
            with est.lock:
                est.posicao = dict(
                    abre=time.time(), entrada=mid, direcao=direcao,
                    borda=borda, alvo=alvo_pts, stop=stop_pts,
                    alvo_preco=mid + direcao * alvo_pts,
                    stop_preco=mid - direcao * stop_pts,
                )
            log(f"ENTRADA {'COMPRA' if direcao>0 else 'VENDA'} @ {mid:.0f} | "
                f"alvo {alvo_pts:.0f} stop {stop_pts:.0f} | "
                f"compra {comp:.0f} venda {vend:.0f}")
            return


def gerencia(est, mid, s, pos):
    d = pos['direcao']
    avanco = (mid - pos['entrada']) * d
    saida, motivo = None, None
    if avanco >= pos['alvo']:
        saida, motivo = pos['alvo'], 'alvo'
    elif avanco <= -pos['stop']:
        saida, motivo = -pos['stop'], 'stop'

    if saida is not None and motivo is not None:
        pnl = saida - CUSTO
        with est.lock:
            est.trades.append(dict(
                entrada=pos['entrada'], saida=mid, direcao=d,
                bruto=saida, pnl=pnl, motivo=motivo,
                abre=pos['abre'], fecha=time.time(),
                dur=time.time() - pos['abre'],
            ))
            est.posicao = None
        log(f"SAIDA {motivo.upper()} @ {mid:.0f} | bruto {saida:+.0f} | liq {pnl:+.0f}")


def publica(est, simbolo):
    os.makedirs(OUT_DIR, exist_ok=True)
    caminho = os.path.join(OUT_DIR, 'estado.json')
    tmp = caminho + '.tmp'
    while not est.parar.is_set():
        s = est.snapshot()
        pnls = [t['pnl'] for t in s['trades']]
        estado = dict(
            ts=datetime.now().isoformat(timespec='seconds'),
            simbolo=simbolo,
            mid=float(s['mid']) if s['mid'] is not None else None,
            zonas=[(float(a), float(b)) for a, b in s['zonas']],
            n_pernadas=len(s['pernadas']),
            pernada_mediana=float(np.median(s['pernadas'])) if s['pernadas'] else None,
            posicao={k: (float(v) if isinstance(v, (int, float, np.number)) else v)
                     for k, v in s['posicao'].items()} if s['posicao'] else None,
            trades=[{k: (float(v) if isinstance(v, (int, float, np.number)) else v)
                     for k, v in t.items()} for t in s['trades'][-50:]],
            stats=dict(
                n=len(pnls),
                total=round(sum(pnls), 1) if pnls else 0,
                mediana=round(float(np.median(pnls)), 1) if pnls else None,
                acerto=round(sum(1 for x in pnls if x > 0) / len(pnls) * 100, 1) if pnls else None,
            ),
            ladder_n=len(s['ladder']),
            erro=est.erro,
        )
        try:
            with open(tmp, 'w') as f:
                json.dump(estado, f)
            os.replace(tmp, caminho)
        except Exception as e:
            log(f"  falha ao publicar estado: {e}")
        time.sleep(1)


def carrega_historico(est, simbolo):
    """Carrega o mid do dia do banco para dar base ao zigzag desde o start.

    Sem isso, o runner leva horas para acumular pernadas suficientes — e o
    zigzag de 50 pts pode nao disparar nenhuma vez em 10 min.
    Fonte: banco local (somente leitura). Se o banco nao responder, segue sem.
    """
    try:
        import psycopg2
        cn = psycopg2.connect(host='127.0.0.1', port=5434, user='postgres',
                              dbname='mercado', password='mercado_local',
                              connect_timeout=5)
        q = """
          WITH s AS (
            SELECT ts, max(CASE WHEN lado=2 THEN preco END) bid,
                       min(CASE WHEN lado=1 THEN preco END) ask
            FROM book
            WHERE symbol = %s AND ts >= current_date
            GROUP BY ts
          )
          SELECT (bid+ask)/2.0 FROM s WHERE bid IS NOT NULL AND ask IS NOT NULL
          ORDER BY ts"""
        import pandas as pd
        df = pd.read_sql(q, cn, params=(simbolo,))
        cn.close()
        with est.lock:
            est.historico = df.iloc[:, 0].dropna().tolist()
            # Preenche a memoria curta com os ultimos snapshots do dia, para o
            # gate de 1200 do laco de estrategia nao exigir 2min20 de espera.
            # Sem isso, o runner fica cego no comeco do pregao.
            if est.historico:
                agora = time.time()
                ult = est.historico[-JAN_MEMORIA:]
                passo = 1.0 / 8.5
                for k, m in enumerate(ult):
                    est.mids.append((agora - (len(ult) - k) * passo, m))
        log(f"historico carregado: {len(est.historico)} snapshots do dia")
    except Exception as e:
        log(f"sem historico do banco ({str(e)[:50]}) — zigzag comecara vazio")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--simbolo', default='WINZ26')
    ap.add_argument('--sem-painel', action='store_true', help='nao publica estado')
    args = ap.parse_args()

    est = Estado()
    try:
        cn = Conexao(args.simbolo)
    except Exception as e:
        log(f"ERRO FATAL: {e}")
        sys.exit(1)

    def parar(*_):
        log('parando...')
        est.parar.set()

    signal.signal(signal.SIGINT, parar)
    signal.signal(signal.SIGTERM, parar)

    log(f"PAPER TRADING A9 | {args.simbolo} | alvo p{ALVO_PCT} / stop p{STOP_PCT}")
    log("Nenhuma ordem sera enviada. Somente leitura do book e da fita.")

    carrega_historico(est, args.simbolo)

    ths = [threading.Thread(target=thread_book, args=(est, cn), daemon=True),
           threading.Thread(target=thread_tick, args=(est, cn), daemon=True),
           threading.Thread(target=thread_estrategia, args=(est,), daemon=True)]
    if not args.sem_painel:
        ths.append(threading.Thread(target=publica, args=(est, args.simbolo), daemon=True))
        log(f"estado publicado em {OUT_DIR}/estado.json")
    for t in ths:
        t.start()

    while not est.parar.is_set():
        time.sleep(5)
        s = est.snapshot()
        pnls = [t['pnl'] for t in s['trades']]
        log(f"mid {s['mid'] or 0:.0f} | zonas {len(s['zonas'])} | "
            f"pernadas {len(s['pernadas'])} | pos {'SIM' if s['posicao'] else 'nao'} | "
            f"trades {len(pnls)} | total {sum(pnls):+.0f}")

    log('encerrado')
    resumo(est)


def resumo(est):
    s = est.snapshot()
    pnls = [t['pnl'] for t in s['trades']]
    print('\n' + '=' * 60)
    print(f"RESUMO DO PAPER  ({len(pnls)} trades)")
    print('=' * 60)
    if pnls:
        p = np.array(pnls)
        print(f"total     {p.sum():+8.0f} pts")
        print(f"mediana   {np.median(p):+8.1f} pts")
        print(f"acerto    {(p>0).sum()}/{len(p)} ({(p>0).mean()*100:.0f}%)")
        print(f"maior G   {p.max():+8.0f} | maior P {p.min():+8.0f}")
        tops = np.sort(p)[::-1][:5].sum()
        print(f"top5      {tops:+.0f} ({tops/p.sum()*100 if p.sum() else 0:.0f}% do total)")
    else:
        print("nenhum trade executado")
    print('=' * 60)


if __name__ == '__main__':
    main()
