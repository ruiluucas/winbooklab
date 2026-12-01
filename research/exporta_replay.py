"""EXPORTADOR DE REPLAY — gera os blocos JSON que o app consome.

O QUE FAZ
    Le o banco e escreve, em disco, o material do modo "replay" do app:
      <dia>/indice.json          -> lista de blocos + metadados + trades + VP
      <dia>/bloco_<n>.json       -> Coluna[] de ~30 min (contrato do Bookmap.tsx)

POR QUE EM BLOCOS
    3 dias de book = 3,3 M linhas. Um JSON unico disso derruba o navegador
    (medido antes: 59 PNGs de 460 KB já quebravam o carregamento). O indice é
    pequeno e carrega na hora; os blocos são buscados sob demanda.

CONTRATO DA COLUNA (igual a app/src/componentes/Bookmap.tipos.ts)
    {
      "ts": <epoch segundos float>,
      "mid": <float|null>,
      "celulas": [[lado, preco, volume], ...],   # lado 2=bid, 1=ask
      "compra": <volume agressivo comprador>,
      "venda":  <volume agressivo vendedor>
    }

    Uma coluna por SEGUNDO (o app ao vivo usa ~300 ms; 1 s reduz o JSON a
    ~1/3 sem perder a leitura, e o heatmap já agrega por segundo).

USO
    WBL_RESEARCH_DSN=... env -u PYTHONPATH python research/exporta_replay.py \
        --dias 16,17,18 --bloco-min 30 --saida app/data/replay
"""
import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

TZ = "America/Sao_Paulo"
SYM = "WINZ26"
PREGAO = (10, 17)
TRADES_JSON = "/tmp/a9h2.json"
# janela contaminada por resolucao 0,5 pt (Etapa 1)
BAD = ("2026-11-18 14:45:00-03", "2026-11-18 14:46:15-03")


def q(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    return s[min(len(s) - 1, int(p / 100.0 * len(s)))]


def perfil(cur, dia_iso):
    """POC / HVN / LVN do dia — referencia congelada para o dia SEGUINTE."""
    cur.execute(f"""
      select last, sum(volume) from tick
      where symbol=%s and volume>0 and (last::bigint %% 5)=0
        and (ts at time zone '{TZ}')::date = %s::date group by 1""", (SYM, dia_iso))
    vol = {float(p): float(v) for p, v in cur.fetchall()}
    if not vol:
        return None
    precos = sorted(vol)
    total = sum(vol.values())
    poc = max(vol, key=lambda k: vol[k])
    media = total / len(precos)
    hvn, lvn = [], []
    for i in range(3, len(precos) - 3):
        v = vol[precos[i]]
        esq = [vol[precos[i - k]] for k in (1, 2, 3)]
        drt = [vol[precos[i + k]] for k in (1, 2, 3)]
        if v >= 2.0 * media and all(v > x for x in esq + drt):
            if ((esq[0] > esq[1] > esq[2]) and (drt[0] > drt[1] > drt[2])) or v >= 3.0 * media:
                hvn.append(precos[i])
        if v <= 0.4 * media and all(v < x for x in esq + drt):
            if ((esq[0] < esq[1] < esq[2]) and (drt[0] < drt[1] < drt[2])) or v <= 0.2 * media:
                lvn.append(precos[i])
    return {"poc": poc, "hvn": hvn, "lvn": lvn}


def perfil_dev(cur, dia, t_ini, t_fim, passo_s=60, desde=None):
    """POC/HVN/LVN DESENVOLVIDOS: recalculados com volume acumulado até o instante.

    POR QUE
        O `refDia` (perfil do dia anterior) é uma referência FIXA. Ele diz onde
        o volume se acumulou ontem — que pode não ter nada a ver com a estrutura
        que está se formando hoje. O Rui pediu: "não fixas, que se movam com base
        no preço, para não estarem prevendo o futuro".

    SEM LOOK-AHEAD
        Em cada instante T, o perfil usa APENAS os negócios entre `desde` e T.
        Nada depois de T entra. É a mesma disciplina do `developing profile` da
        literatura: o POC se move conforme o dia se desenvolve.

    CUSTO
        O(n²) inocente se recalculasse do zero a cada passo. Aqui é incremental:
        um único SELECT ordenado por ts, e um acumulador que cresce. O perfil é
        recalculado sobre o dicionário acumulado a cada `passo_s`.

    RETORNO
        Lista de {ts, poc, hvn, lvn} — o React desenha cada um na sua faixa de
        tempo, então as linhas acompanham o desenvolvimento.
    """
    t_ini_iso = t_ini.isoformat()
    t_fim_iso = t_fim.isoformat()
    desde_iso = (desde or t_ini).isoformat()

    cur.execute(f"""
      select ts, last, volume from tick
      where symbol=%s and volume>0 and (last::bigint %% 5)=0
        and ts >= %s and ts < %s and ts >= %s
      order by ts""", (SYM, t_ini_iso, t_fim_iso, desde_iso))
    linhas = cur.fetchall()
    if not linhas:
        return []

    def calc(vol):
        precos = sorted(vol)
        if not precos:
            return None
        total = sum(vol.values())
        if total <= 0:
            return None
        poc = max(vol, key=lambda k: vol[k])
        media = total / len(precos)
        hvn, lvn = [], []
        for i in range(3, len(precos) - 3):
            v = vol[precos[i]]
            esq = [vol[precos[i - k]] for k in (1, 2, 3)]
            drt = [vol[precos[i + k]] for k in (1, 2, 3)]
            if v >= 2.0 * media and all(v > x for x in esq + drt):
                if ((esq[0] > esq[1] > esq[2]) and (drt[0] > drt[1] > drt[2])) or v >= 3.0 * media:
                    hvn.append(precos[i])
            if v <= 0.4 * media and all(v < x for x in esq + drt):
                if ((esq[0] < esq[1] < esq[2]) and (drt[0] < drt[1] < drt[2])) or v <= 0.2 * media:
                    lvn.append(precos[i])
        return {"poc": poc, "hvn": hvn, "lvn": lvn}

    acum = defaultdict(float)
    saida = []
    proximo = t_ini.timestamp()
    for ts, last, volume in linhas:
        ep = ts.timestamp()
        acum[float(last)] += float(volume or 0)
        while ep >= proximo:
            r = calc(acum)
            if r:
                saida.append({"ts": int(proximo), **r})
            proximo += passo_s
    return saida


def colunas(cur, t0, t1):
    """Coluna[] por segundo: celulas do book + agressao do tick.

    O QUE ESTAVA ERRADO (bug encontrado pelo usuário)
    A versão anterior agregava o segundo inteiro:

        select date_trunc('second', ts) s, preco, lado, max(volume) v
        from book ... group by 1,2,3

    `date_trunc` junta os ~10 snapshots do segundo e `max(volume)` pega, para
    CADA preço, o maior volume visto — mas cada preço pode ter vindo de um
    SNAPSHOT DIFERENTE. Pior: `max(preco)` por lado no mesmo segundo mistura
    snapshots em que o book já tinha andado 5-10 pontos.

    Resultado medido: 92% das colunas saíam com bid >= ask (book "cruzado").
    No banco, 2870 de 2870 snapshots estavam corretos (spread médio 5,21). O
    defeito era só da exportação.

    Consequência visual: o heatmap pintava uma faixa de preço que não existia
    naquele instante, e o overlay (que usa pMin/pMax reais) desenhava entrada e
    saída fora dela — o usuário viu "trades que terminam FORA do preço dos
    ticks".

    CORREÇÃO: escolher UM snapshot representativo do segundo — o do meio (por
    contagem), que é o mais próximo do instante e não é nem o primeiro nem o
    último. Usar só aquele snapshot garante bid/ask coerentes entre si.
    """
    # 1) o snapshot do meio de cada segundo (por ordem de ts)
    cur.execute(f"""
      with s as (
        select distinct ts from book
        where symbol=%s and ts >= %s and ts < %s
          and not (ts between %s and %s)),
      r as (
        select ts, date_trunc('second', ts) seg,
               row_number() over (partition by date_trunc('second', ts) order by ts) k,
               count(*) over (partition by date_trunc('second', ts)) n
        from s)
      select extract(epoch from seg), ts from r
      where k = (n + 1) / 2
      order by 1""",
      (SYM, t0, t1, BAD[0], BAD[1]))
    escolhido = {float(seg): ts for seg, ts in cur.fetchall()}

    cel = defaultdict(list)
    if escolhido:
        # 2) as celulas SO desse snapshot
        cur.execute(f"""
          select extract(epoch from date_trunc('second', ts)), preco, lado, volume
          from book
          where symbol=%s and ts = any(%s)
          order by 1, lado, nivel""",
          (SYM, list(escolhido.values())))
        for ts, preco, lado, v in cur.fetchall():
            cel[float(ts)].append([int(lado), float(preco), float(v or 0)])

    cur.execute(f"""
      with t as (
        select date_trunc('second', ts) s,
          avg((bid+ask)/2.0) mid,
          sum(volume) filter (where lado_inferido > 0) compra,
          sum(volume) filter (where lado_inferido < 0) venda
        from tick where symbol=%s and ts >= %s and ts < %s
          and volume>0 and bid>0 and ask>0 and ask>bid
          and not (ts between %s and %s)
        group by 1)
      select extract(epoch from s), mid, compra, venda from t order by 1""",
      (SYM, t0, t1, BAD[0], BAD[1]))
    agr = {float(ts): (float(m), float(c or 0), float(v or 0))
           for ts, m, c, v in cur.fetchall()}

    # uma coluna por segundo do intervalo, com mid/agressao de quem tiver
    out = []
    t = t0.timestamp()
    fim = t1.timestamp()
    while t < fim:
        key = float(int(t))
        if key in cel or key in agr:
            m, c, v = agr.get(key, (None, 0.0, 0.0))
            out.append({"ts": key, "mid": m,
                        "celulas": cel.get(key, []),
                        "compra": c, "venda": v})
        t += 1.0
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="16,17,18")
    ap.add_argument("--bloco-min", type=int, default=30)
    ap.add_argument("--saida", default="app/data/replay")
    a = ap.parse_args()

    dias = [f"2026-11-{d.strip().zfill(2)}" for d in a.dias.split(",")]
    raiz = Path(a.saida)
    raiz.mkdir(parents=True, exist_ok=True)

    trades_all = json.loads(Path(TRADES_JSON).read_text())["trades"]

    cn = psycopg.connect(DSN, connect_timeout=15)
    cur = cn.cursor()

    print(f"exportando {len(dias)} dia(s) em blocos de {a.bloco_min} min", flush=True)

    # referencia de cada dia = perfil do dia anterior disponivel
    todos = sorted({d for d in dias} | {"2026-11-16"})
    refs = {}
    for d in dias:
        i = todos.index(d) if d in todos else -1
        prev = todos[i - 1] if i > 0 else (
            datetime.date(datetime.fromisoformat(d)) - timedelta(days=1)).isoformat()
        refs[d] = perfil(cur, prev)

    for d in dias:
        pasta = raiz / d.replace("-", "")
        pasta.mkdir(parents=True, exist_ok=True)

        base = datetime.fromisoformat(d)
        blocos = []
        t_ini = base.replace(hour=PREGAO[0], minute=0, second=0)
        t_fim_pregao = base.replace(hour=PREGAO[1], minute=0, second=0)
        n = 0
        # passo em MINUTOS (era `h += bloco_min // 60`: com 30 min isso dá 0 e
        # o laço nunca anda — gerou ~1200 blocos e 316 MB de um dia).
        while t_ini < t_fim_pregao:
            t1 = min(t_ini + timedelta(minutes=a.bloco_min), t_fim_pregao)
            cols = colunas(cur, t_ini, t1)
            if not cols:
                t_ini = t1
                continue
            nome = f"bloco_{n:02d}.json"
            precos_cel = [c[1] for k in cols for c in k["celulas"]]
            preco_min = min(precos_cel) if precos_cel else 0
            preco_max = max(precos_cel) if precos_cel else 0
            (pasta / nome).write_text(json.dumps(cols, separators=(",", ":")))
            kb = (pasta / nome).stat().st_size / 1024
            blocos.append({
                "arquivo": nome,
                "inicio": t_ini.isoformat(),
                "fim": t1.isoformat(),
                "label": f"{t_ini:%H:%M}–{t1:%H:%M}",
                "colunas": len(cols),
                "celulas": sum(len(k["celulas"]) for k in cols),
                "precoMin": preco_min, "precoMax": preco_max,
                "kb": round(kb),
            })
            print(f"  {d} {t_ini:%H:%M}–{t1:%H:%M}: {len(cols)} colunas · "
                  f"{blocos[-1]['celulas']:,} células · {kb:.0f} KB", flush=True)
            n += 1
            t_ini = t1

        trs = [t for t in trades_all if t["sessao_id"] == d and t.get("ts_entrada")]
        for t in trs:
            t.pop("_t_ent", None)
            t.pop("_t_sai", None)
            t.pop("_alvo_sup", None)

        # ───── RECALCULA entrada/saída pelo mid REAL do book
        #
        # O `a9h2.json` foi gerado com o mid bugado (`date_trunc('second')` +
        # `max/min` sobre a tabela book). Aquele mid junta snapshots diferentes
        # do mesmo segundo — medido: 92% das colunas com bid >= ask.
        #
        # Se o JSON for copiado como está, o heatmap (que desenha o book
        # CORRETO) e a seta de entrada apontam para preços que nunca existiram
        # naquele instante. O Rui viu e cobrou: entrada marcada em 173271 com o
        # mercado em 173305 — 34 pontos de erro.
        #
        # Correção: descartar o preço do a9h2 e usar o mid da coluna exportada
        # do segundo correspondente. A DIREÇÃO e o MOTIVO continuam vindo do
        # a9h2 (são a decisão da estratégia); só o PREÇO é reancorado no dado.
        mids_por_seg = {}
        for b in blocos:
            for c in json.loads((pasta / b["arquivo"]).read_text()):
                if c.get("mid") is not None:
                    mids_por_seg[int(c["ts"])] = float(c["mid"])

        def mid_em(iso):
            if not iso:
                return None
            seg = int(datetime.fromisoformat(iso).timestamp())
            # tolera 1 s de defasagem entre o a9h2 e a coluna exportada
            for k in (seg, seg - 1, seg + 1):
                if k in mids_por_seg:
                    return mids_por_seg[k]
            return None

        reancorados = 0
        nao_reancorados = []
        for t in trs:
            me = mid_em(t.get("ts_entrada"))
            ms = mid_em(t.get("ts_saida"))
            if me is None or ms is None:
                # Não há coluna exportada para este instante (ex.: trade de
                # pré-abertura em 17/11, 09:09–09:52, antes do bloco 10:00).
                # O preço fica o do a9h2 — que veio do mid bugado. Marcar
                # explicitamente é o mínimo: sem isso o gráfico mostra uma seta
                # que parece medida e não é.
                t["preco_orig"] = t.get("entrada")
                t["reancorado"] = False
                t["motivo_nao_reancorado"] = "sem coluna de book no instante"
                nao_reancorados.append((t.get("ordem_na_sessao"),
                                        str(t.get("ts_entrada"))[:19]))
                continue
            d_ = 1 if t.get("direcao", 0) > 0 else -1
            # guarda o valor antigo para auditoria
            t["preco_orig"] = t.get("entrada")
            t["saida_orig"] = t.get("saida")
            t["entrada"] = round(me, 1)
            t["saida"] = round(ms, 1)
            t["pontos_liquidos"] = round((ms - me) * d_, 1)
            t["reancorado"] = True
            reancorados += 1

        print(f"  trades reancorados no mid real: {reancorados}/{len(trs)}", flush=True)
        if nao_reancorados:
            print(f"  ATENÇÃO — {len(nao_reancorados)} ficaram com preço antigo "
                  f"(sem book no instante):", flush=True)
            for o, ts in nao_reancorados:
                print(f"    #{o} em {ts}", flush=True)

        # Perfil DESENVOLVIDO: um ponto a cada 30 s, sempre do início do dia até
        # aquele instante. A referência fixa (`refDia`, do dia anterior) continua
        # no índice como contexto histórico — as duas convivem, e o usuário
        # escolhe qual olhar no toggle.
        inicio_dia = base.replace(hour=PREGAO[0], minute=0, second=0)
        dev = perfil_dev(cur, d, inicio_dia, t_fim_pregao, passo_s=30)
        print(f"  perfil desenvolvido: {len(dev)} pontos", flush=True)

        indice = {
            "dia": d,
            "symbol": SYM,
            "gerado": datetime.now().isoformat(timespec="seconds"),
            "refDia": refs.get(d),
            "perfilDev": dev,
            "blocos": blocos,
            "trades": trs,
        }
        (pasta / "indice.json").write_text(json.dumps(indice, indent=1))
        print(f"  -> {pasta}/indice.json ({len(blocos)} blocos, {len(trs)} trades)",
              flush=True)

    cn.close()
    print(f"\n{raiz}")


if __name__ == "__main__":
    main()
