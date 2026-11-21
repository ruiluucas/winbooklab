"""Indice dos bookmaps por trade — HTML para navegar entre os PNGs.

Gera um album com todos os trades do dia: miniatura, resultado e o bookmap.
Ordenado do pior ao melhor, para o estudo comecar pelos erros.

MINIATURAS
    Os PNGs originais tem ~460 KB cada; 59 deles = 27 MB, e o navegador
    desiste de carregar (medido: 55 imagens quebradas de 59). O indice usa
    uma miniatura de 720 px (~60 KB) e o card abre o PNG grande em outra aba.

USO
    .venv/bin/python research/bookmap_indice.py [--dias 16,17,18]
"""
import argparse
import json
from pathlib import Path

from PIL import Image

PASTA = Path("/home/rui/Projetos/winbooklab/app/trades")
MINI = PASTA / "mini"
SAIDA = PASTA / "index.html"
TRADES_JSON = "/tmp/a9h2.json"
LARGURA_MINI = 720


def gera_mini(nome: str) -> str:
    """Cria (se preciso) a miniatura e devolve o caminho relativo."""
    MINI.mkdir(exist_ok=True)
    alvo = nome.replace(".png", ".jpg")
    destino = MINI / alvo
    origem = PASTA / nome
    if not destino.exists() or destino.stat().st_mtime < origem.stat().st_mtime:
        im = Image.open(origem)
        im.thumbnail((LARGURA_MINI, LARGURA_MINI * 4), Image.LANCZOS)
        im.convert("RGB").save(destino, "JPEG", quality=82, optimize=True)
    return f"mini/{alvo}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="16,17,18")
    a = ap.parse_args()
    dias = [f"2026-11-{d.strip().zfill(2)}" for d in a.dias.split(",")]

    trades = json.loads(Path(TRADES_JSON).read_text())["trades"]
    trades = [t for t in trades if t["sessao_id"] in dias and t.get("ts_entrada")]

    linhas = []
    for t in trades:
        nome = (f"{t['sessao_id'].replace('-','')}"
                f"_{t['ordem_na_sessao']:02d}"
                f"_{'C' if t['direcao'] > 0 else 'V'}"
                f"_{t['pontos_liquidos']:+.0f}.png").replace("+", "p").replace("-", "m")
        if not (PASTA / nome).exists():
            continue
        linhas.append((t, nome))

    linhas.sort(key=lambda x: x[0]["pontos_liquidos"])

    print(f"gerando miniaturas de {len(linhas)} imagens...", flush=True)
    mini = {nome: gera_mini(nome) for _, nome in linhas}

    por_dia = {}
    for t, n in linhas:
        por_dia.setdefault(t["sessao_id"], []).append((t, n))

    tot = sum(t["pontos_liquidos"] for t, _ in linhas)
    acertos = sum(1 for t, _ in linhas if t["pontos_liquidos"] > 0)

    html = ["""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<title>Bookmaps por trade — WIN Book Lab</title>
<style>
  :root { color-scheme: dark; }
  body { background:#0a0a0c; color:#e0e0e0; font-family:ui-sans-serif,system-ui,sans-serif;
         margin:0; padding:28px 36px 80px; }
  h1 { font-size:20px; margin:0 0 4px; }
  .sub { color:#888; font-size:13px; margin-bottom:26px; }
  h2 { font-size:15px; color:#9ecbff; margin:34px 0 10px; border-top:1px solid #222;
       padding-top:18px; }
  .grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(360px,1fr)); gap:16px; }
  .card { background:#121216; border:1px solid #23232a; border-radius:8px; overflow:hidden;
          transition:border-color .15s; display:block; }
  .card:hover { border-color:#3a3a48; }
  .card img { width:100%; height:auto; display:block; background:#000; }
  .meta { padding:9px 11px; font-size:12px; display:flex; justify-content:space-between;
          align-items:center; gap:8px; }
  .pos { color:#2ed684; font-weight:600; }
  .neg { color:#ec4a52; font-weight:600; }
  .tag { color:#777; font-size:11px; }
  .num { font-variant-numeric:tabular-nums; }
  a { color:inherit; text-decoration:none; }
  .resumo { display:flex; gap:24px; font-size:13px; color:#aaa; margin-bottom:20px;
            flex-wrap:wrap; }
  .resumo b { color:#e0e0e0; }
</style></head><body>"""]

    html.append("<h1>Bookmaps por trade</h1>")
    html.append('<div class="sub">WIN Book Lab · janela em volta de cada operação · '
                'heatmap = liquidez do book · referências de Volume Profile do dia anterior · '
                'clique abre o PNG em tamanho real</div>')
    html.append(f'<div class="resumo">'
                f'<span><b>{len(linhas)}</b> trades</span>'
                f'<span><b>{acertos}</b> acertos ({100*acertos/max(1,len(linhas)):.0f}%)</span>'
                f'<span>resultado <b class="{"pos" if tot>0 else "neg"}">{tot:+.0f} pts</b></span>'
                f'<span>média <b class="{"pos" if tot>0 else "neg"}">'
                f'{tot/max(1,len(linhas)):+.1f} pts/op</b></span>'
                f'<span class="tag">ordenado do pior para o melhor</span></div>')

    for dia in sorted(por_dia):
        lst = por_dia[dia]
        s = sum(t["pontos_liquidos"] for t, _ in lst)
        ac = sum(1 for t, _ in lst if t["pontos_liquidos"] > 0)
        html.append(f'<h2>{dia} · {len(lst)} trades · '
                    f'{ac} acertos · <span class="{"pos" if s>0 else "neg"}">'
                    f'{s:+.0f} pts</span></h2>')
        html.append('<div class="grid">')
        for t, nome in lst:
            cor = "pos" if t["pontos_liquidos"] > 0 else "neg"
            direc = "COMPRA" if t["direcao"] > 0 else "VENDA"
            motivo = t["motivo"].split(":")[-1]
            html.append(
                f'<a class="card" href="{nome}" target="_blank" rel="noopener">'
                f'<img src="{mini[nome]}" decoding="async" '
                f'alt="trade {t["ordem_na_sessao"]} {direc} {t["pontos_liquidos"]:+.0f}pts">'
                f'<div class="meta"><span><b>#{t["ordem_na_sessao"]}</b> {direc} '
                f'<span class="tag">{motivo}</span></span>'
                f'<span class="num {cor}">{t["pontos_liquidos"]:+.1f} pts</span></div></a>')
        html.append('</div>')

    html.append("</body></html>")
    SAIDA.write_text("\n".join(html), encoding="utf-8")
    print(f"{len(linhas)} trades · {tot:+.0f} pts · {SAIDA}")


if __name__ == "__main__":
    main()
