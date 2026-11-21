"""Indice dos bookmaps de MECANISMO — absorcao e exaustao visiveis.

USO: env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python research/mecanismo_indice.py
"""
import re
from pathlib import Path

from PIL import Image

PASTA = Path("/home/rui/Projetos/winbooklab/app/mecanismo")
MINI = PASTA / "mini"
SAIDA = PASTA / "index.html"
LARG = 760


def mini(nome: str) -> str:
    MINI.mkdir(exist_ok=True)
    alvo = nome.replace(".png", ".jpg")
    d, o = MINI / alvo, PASTA / nome
    if not d.exists() or d.stat().st_mtime < o.stat().st_mtime:
        im = Image.open(o)
        im.thumbnail((LARG, LARG * 4), Image.LANCZOS)
        im.convert("RGB").save(d, "JPEG", quality=82, optimize=True)
    return f"mini/{alvo}"


def main():
    arqs = sorted(PASTA.glob("*.png"))
    if not arqs:
        raise SystemExit("rode bookmap_mecanismo.py antes")

    itens = []
    for p in arqs:
        m = re.match(r"(\d{8})_(\d+)_([CV])_([pm])(\d+)", p.stem)
        if not m:
            continue
        dia, num, dirn, sinal, valor = m.groups()
        pts = int(valor) * (1 if sinal == "p" else -1)
        itens.append({
            "arquivo": p.name, "dia": f"{dia[:4]}-{dia[4:6]}-{dia[6:]}",
            "num": int(num), "dir": "COMPRA" if dirn == "C" else "VENDA",
            "pts": pts,
        })

    itens.sort(key=lambda x: x["pts"])
    por_dia = {}
    for i in itens:
        por_dia.setdefault(i["dia"], []).append(i)

    print(f"miniaturas de {len(itens)} imagens...", flush=True)
    for i in itens:
        i["mini"] = mini(i["arquivo"])

    tot = sum(i["pts"] for i in itens)

    h = ["""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<title>Mecanismos por trade — WIN Book Lab</title>
<style>
  :root { color-scheme: dark; }
  body { background:#0a0a0c; color:#e0e0e0; font-family:ui-sans-serif,system-ui,sans-serif;
         margin:0; padding:26px 32px 80px; }
  h1 { font-size:19px; margin:0 0 4px; }
  .sub { color:#888; font-size:12.5px; margin-bottom:18px; line-height:1.55; }
  h2 { font-size:14px; color:#9ecbff; margin:30px 0 10px; border-top:1px solid #222;
       padding-top:16px; }
  .grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(420px,1fr)); gap:14px; }
  .card { background:#121216; border:1px solid #23232a; border-radius:8px;
          overflow:hidden; display:block; transition:border-color .15s; }
  .card:hover { border-color:#3a3a48; }
  .card img { width:100%; height:auto; display:block; background:#000; }
  .meta { padding:8px 10px; font-size:11.5px; display:flex;
          justify-content:space-between; align-items:center; }
  .pos { color:#2ed684; font-weight:600; }
  .neg { color:#ec4a52; font-weight:600; }
  a { color:inherit; text-decoration:none; }
  .legenda { display:flex; gap:20px; flex-wrap:wrap; font-size:12px;
             color:#999; margin:14px 0 6px; }
  .sw { display:inline-block; width:12px; height:12px; border-radius:2px;
        vertical-align:-2px; margin-right:5px; }
  .azul { background:#00e5ff44; border:1px solid #00e5ff; }
  .lar { background:#ff910044; border:1px solid #ff9100; }
</style></head><body>"""]

    h.append("<h1>Bookmap de mecanismo</h1>")
    h.append('<div class="sub">Quatro painéis: <b>preço + liquidez</b> (heatmap do book), '
             '<b>eficiência</b> (pts por contrato), <b>volume executado</b> e '
             '<b>consumo/reposição do topo</b>. As faixas marcam onde o mecanismo '
             'acontece — critérios da Etapa 3, não otimizados.</div>')
    h.append('<div class="legenda">'
             '<span><span class="sw azul"></span>absorção (volume ≥ p75 · eficiência ≤ p40)</span>'
             '<span><span class="sw lar"></span>exaustão (eficiência cai a ≤30% da anterior)</span>'
             '</div>')
    h.append(f'<div class="sub"><b>{len(itens)}</b> trades · '
             f'resultado <b class="{"pos" if tot>0 else "neg"}">{tot:+,.0f} pts</b> · '
             'ordenado do pior para o melhor</div>')

    for dia in sorted(por_dia):
        lst = por_dia[dia]
        s = sum(i["pts"] for i in lst)
        h.append(f'<h2>{dia} · {len(lst)} trades · '
                 f'<span class="{"pos" if s>0 else "neg"}">{s:+,.0f} pts</span></h2>')
        h.append('<div class="grid">')
        for i in lst:
            cor = "pos" if i["pts"] > 0 else "neg"
            h.append(f'<a class="card" href="{i["arquivo"]}" target="_blank" rel="noopener">'
                     f'<img src="{i["mini"]}" decoding="async" alt="trade {i["num"]}">'
                     f'<div class="meta"><span>#{i["num"]} {i["dir"]}</span>'
                     f'<span class="{cor}">{i["pts"]:+d} pts</span></div></a>')
        h.append('</div>')

    h.append("</body></html>")
    SAIDA.write_text("\n".join(h), encoding="utf-8")
    print(f"{len(itens)} trades · {tot:+,} pts · {SAIDA}")


if __name__ == "__main__":
    main()
