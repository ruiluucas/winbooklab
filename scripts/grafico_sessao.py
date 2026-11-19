#!/usr/bin/env python3
"""Desenha a sessão (preço × book × agressão × trades) como PNG, sem dependências.

POR QUE PNG FEITO À MÃO
    O venv do repositório não tem matplotlib/PIL, e instalar biblioteca de
    desenho não é motivo para mexer no ambiente. Um codificador PNG com zlib
    e struct resolve: ~60 linhas, zero dependência, e a imagem vai para o chat
    ou para o relatório sem servidor.

    Os dados vêm de `analisa_sessao.py` (mesma consulta, mesma janela).

USO
    python scripts/grafico_sessao.py --dsn postgresql://... --dia 2026-11-19 \
        --saida /tmp/sessao.png
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import struct
import sys
import zlib
from datetime import date
from pathlib import Path

AQUI = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("analisa_sessao", AQUI / "analisa_sessao.py")
analisa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(analisa)  # noqa: E402

# ---------------------------------------------------------------- o PNG
FUNDO = (13, 17, 23)
GRADE = (33, 38, 45)
TEXTO = (139, 148, 158)
BRANCO = (230, 237, 243)
AZUL = (79, 140, 255)
VERDE = (63, 185, 80)
VERMELHO = (248, 81, 73)
VERDE_F = (25, 70, 40)
VERMELHO_F = (80, 30, 34)


class Png:
    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.px = bytearray(FUNDO * (w * h))

    def ponto(self, x: int, y: int, cor) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(cor)

    def bloco(self, x0, y0, x1, y1, cor) -> None:
        x0, x1 = max(0, int(x0)), min(self.w, int(x1))
        y0, y1 = max(0, int(y0)), min(self.h, int(y1))
        if x1 <= x0 or y1 <= y0:
            return
        linha = bytes(cor) * (x1 - x0)
        for y in range(y0, y1):
            i = (y * self.w + x0) * 3
            self.px[i:i + len(linha)] = linha

    def linha(self, x0, y0, x1, y1, cor) -> None:  # Bresenham
        x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        erro = dx + dy
        while True:
            self.ponto(x0, y0, cor)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * erro
            if e2 >= dy:
                erro += dy
                x0 += sx
            if e2 <= dx:
                erro += dx
                y0 += sy

    # fonte 3x5 mínima, legível no painel
    GLIFOS = {
        '0': "111101101101111", '1': "010110010010111", '2': "111001111100111",
        '3': "111001111001111", '4': "101101111001001", '5': "111100111001111",
        '6': "111100111101111", '7': "111001010010010", '8': "111101111101111",
        '9': "111101111001111", '-': "000000111000000", '+': "000010111010000",
        '.': "000000000000010", ':': "000010000010000", 'x': "000101010101000",
        'k': "100110101110101", '/': "001001010100100", ' ': "000000000000000",
    }

    def texto(self, x: int, y: int, txt: str, cor=TEXTO, esc: int = 1) -> int:
        cx = x
        for ch in txt:
            g = self.GLIFOS.get(ch)
            if g is None:
                cx += 2 * esc
                continue
            for i, bit in enumerate(g):
                if bit == '1':
                    r, c = divmod(i, 3)
                    self.bloco(cx + c * esc, y + r * esc, cx + (c + 1) * esc, y + (r + 1) * esc, cor)
            cx += 4 * esc
        return cx

    def texto_inv(self, x1: int, y: int, txt: str, cor=TEXTO, esc: int = 1) -> None:
        """"Alinha o fim do texto em x1 (rótulo de eixo à esquerda)."""
        larg = self._larg(txt, esc)
        self.texto(x1 - larg, y, txt, cor, esc)

    def _larg(self, txt: str, esc: int) -> int:
        return len(txt) * 4 * esc

    def salva(self, caminho: str) -> None:
        bruto = b''.join(b'\x00' + bytes(self.px[y * self.w * 3:(y + 1) * self.w * 3])
                         for y in range(self.h))

        def chunk(tipo: bytes, dados: bytes) -> bytes:
            return (struct.pack('>I', len(dados)) + tipo + dados
                    + struct.pack('>I', zlib.crc32(tipo + dados) & 0xFFFFFFFF))

        png = (b'\x89PNG\r\n\x1a\n'
               + chunk(b'IHDR', struct.pack('>IIBBBBB', self.w, self.h, 8, 2, 0, 0, 0))
               + chunk(b'IDAT', zlib.compress(bruto, 7))
               + chunk(b'IEND', b''))
        with open(caminho, 'wb') as f:
            f.write(png)


# ---------------------------------------------------------------- o gráfico
LARG, MARGEM_ESQ, MARGEM_DIR = 1600, 62, 16
ALT_PRECO, ALT_BOOK, ALT_AGRES, ESPACO = 360, 150, 140, 26


def desenha(d: dict, r: dict, saida: str, titulo: str) -> None:
    seg, trades = d["seg"], d["trades"]
    h_total = 64 + ALT_PRECO + ESPACO + ALT_BOOK + ESPACO + ALT_AGRES + 46
    img = Png(LARG, h_total)
    t0, t1 = seg[0]["t"], seg[-1]["t"]
    xw = LARG - MARGEM_ESQ - MARGEM_DIR
    X = lambda t: MARGEM_ESQ + (t - t0) / max(1.0, t1 - t0) * xw

    img.texto(MARGEM_ESQ, 10, titulo, BRANCO, 2)
    resumo = (f"trades {r['n_trades']}  alvo {r['alvos']}  stop {r['stops']}  "
              f"liq {r['total']:+.1f} pts  acerto {r['acerto']}%  "
              f"ampl {int(r['amplitude'])} pts  vol {r['vol_negociado']}")
    img.texto(MARGEM_ESQ, 30, resumo, TEXTO, 1)

    # relógio
    def hhmm(t: float) -> str:
        import time as _t
        return _t.strftime('%H:%M', _t.localtime(t))
    for k in range(7):
        t = t0 + (t1 - t0) * k / 6
        x = int(X(t))
        img.linha(x, 52, x, h_total - 30, GRADE)
        img.texto(x - 12, h_total - 22, hhmm(t), TEXTO)

    # ---------- preço
    y0 = 60
    mids = [s["mid"] for s in seg]
    lo, hi = min(mids) - 15, max(mids) + 15
    Y = lambda v: y0 + (hi - v) / max(1.0, hi - lo) * ALT_PRECO
    img.bloco(MARGEM_ESQ, y0, LARG - MARGEM_DIR, y0 + ALT_PRECO, FUNDO)
    for k in range(5):
        v = lo + (hi - lo) * k / 4
        y = int(Y(v))
        img.linha(MARGEM_ESQ, y, LARG - MARGEM_DIR, y, GRADE)
        img.texto_inv(MARGEM_ESQ - 4, y - 2, f"{int(v)}", TEXTO)

    for t in trades:
        xa, xf = X(t["abre"]), X(t["fecha"])
        ya, yf = Y(t["entrada"]), Y(t["saida"])
        ok = t["liq"] >= 0
        cor = VERDE if ok else VERMELHO
        img.bloco(xa, min(ya, yf), max(xa + 2, xf), max(ya, yf) + 1,
                  VERDE_F if ok else VERMELHO_F)
        img.linha(xa, ya, xf, yf, cor)
        img.bloco(xa - 2, ya - 2, xa + 3, ya + 3, cor)
        rot = f"{'+' if t['liq'] > 0 else ''}{t['liq']:.1f}"
        img.texto(int(xa) + 3, int(ya) - 10 if t["dir"] > 0 else int(ya) + 5, rot, cor)
    for i, s in enumerate(seg[:-1]):
        img.linha(X(seg[i]["t"]), Y(seg[i]["mid"]), X(seg[i + 1]["t"]), Y(seg[i + 1]["mid"]), BRANCO)
    img.texto(MARGEM_ESQ, y0 + 4, f"preço  min {int(r['min'])}  max {int(r['max'])}", TEXTO)

    # ---------- book por lado
    yb = y0 + ALT_PRECO + ESPACO
    maxb = max(1.0, max(max(s["vb"], s["va"]) for s in seg))
    meio = yb + ALT_BOOK // 2
    for s in seg:
        x = int(X(s["t"]))
        hb = (s["vb"] / maxb) * (ALT_BOOK // 2 - 10)
        ha = (s["va"] / maxb) * (ALT_BOOK // 2 - 10)
        img.bloco(x, meio - hb, x + 1, meio, (23, 100, 60))
        img.bloco(x, meio, x + 1, meio + ha, (120, 38, 42))
    img.linha(MARGEM_ESQ, meio, LARG - MARGEM_DIR, meio, GRADE)
    img.texto_inv(MARGEM_ESQ - 4, meio - 4, "ask", VERMELHO)
    img.texto_inv(MARGEM_ESQ - 4, meio + 2, "bid", VERDE)
    img.texto(MARGEM_ESQ, yb + 2, f"book: volume PARADO por lado (máx {int(maxb)} contratos)", TEXTO)

    # ---------- agressão
    ya0 = yb + ALT_BOOK + ESPACO
    maxa = max(1.0, max(max(s["compra"], s["venda"]) for s in seg))
    base = ya0 + ALT_AGRES
    for s in seg:
        x = int(X(s["t"]))
        hc = (s["compra"] / maxa) * (ALT_AGRES - 16)
        hv = (s["venda"] / maxa) * (ALT_AGRES - 16)
        img.bloco(x, base - hc, x + 1, base, (34, 120, 60))
        img.bloco(x + 1, base - hv, x + 2, base, (150, 45, 50))
    img.linha(MARGEM_ESQ, base, LARG - MARGEM_DIR, base, GRADE)
    img.texto(MARGEM_ESQ, ya0 + 2,
              f"agressão da fITA: volume por lado (compra verde / venda vermelho) — max {int(maxa)}", TEXTO)

    # faixas das posições atravessando os três painéis (alinha a leitura)
    for t in trades:
        xa, xf = int(X(t["abre"])), int(X(t["fecha"]))
        ok = t["liq"] >= 0
        img.linha(xa, y0 + ALT_PRECO + 4, xa, base, VERDE if ok else VERMELHO)
        img.linha(xf, y0 + ALT_PRECO + 4, xf, base, (60, 60, 60))

    img.salva(saida)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dia", default=str(date.today()))
    ap.add_argument("--simbolo", default=os.getenv("WBL_SIMBOLO", "WINZ26"))
    ap.add_argument("--saida", default=f"/tmp/wbl-sessao-{date.today()}.png")
    ap.add_argument("--dsn", default=None)
    a = ap.parse_args()
    dsn = a.dsn or analisa._dsn_do_ambiente()
    if not dsn:
        sys.exit("sem DSN: passe --dsn ou defina DATABASE_URL/DSN")
    d = analisa.carrega(dsn, date.fromisoformat(a.dia), a.simbolo)
    r = analisa.resumo(d)
    if r.get("vazio"):
        sys.exit(f"sem book_seg para {a.simbolo} em {a.dia}")
    desenha(d, r, a.saida, f"WIN Book Lab — {a.simbolo} — sessão {a.dia}")
    print(a.saida)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
