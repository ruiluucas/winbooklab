"""Decomposicao do custo SEM dupla contagem — e o que o -10,22 ja embutia.

O ERRO DA VERSAO ANTERIOR
    Somei spread mediano (5,0 pts) + |last - mid| (2,5 pts) = 7,5 pts de
    "custo de spread". Mas |last - mid| JA E metade do spread: medir o
    desvio do preco negociado em relacao ao mid mede exatamente o quanto o
    comprador pagou alem do meio. Somar as duas e contar o mesmo spread duas
    vezes.

    O custo do spread num round trip e UM spread inteiro (paga o ask na
    entrada, recebe o bid na saida), nao dois.

O QUE O HARNESS JA COBRA (verificado no codigo, nao suposto)
    `executa_mercado()` em wbl_research/execucao/simulador.py:
      1. consome o nivel do lado certo (compra paga ASK, venda recebe BID)
         e paga o PRECO PIOR do consumo -> o spread esta embutido AQUI
      2. soma `slippage_pts = 0.5` contra voce
      3. `custo_por_contrato()` = 2 x `custo_lado_pts (0.15)` = 0.3 pts

    Portanto o -10,22 pts/op JA CONTEM:
      - spread inteiro (via preco de fill no book)
      - 0,5 pts de slippage por lado x 2 = 1,0 pt
      - 0,3 pts de "custos"
    Nao existe -10,22 "antes do custo". Comparar -10,22 com custo total e
    circular. O numero correto precisa vir dos PRECOS DE FILL observados.
"""
print("=" * 70)
print("DECOMPOSICAO DO CUSTO — sem sobreposicao")
print("=" * 70)
print("""
NOTACAO (por round trip, 1 contrato, entrada a mercado):
  S  = spread medido no book = 5,0 pts (97,1% dos snapshots, 1 tick)
  E  = emolumentos + registro B3 = R$ 0,5122 = 2,56 pts
  C  = corretagem (NAO VERIFICAVEL daqui — depende da nota)
  X  = slippage ALEM do toque = o que voce paga acima do ask (na compra)
       ou abaixo do bid (na venda). NAO inclui o spread.

  CUSTO TOTAL = S + E + C + 2X

POR QUE 2X e nao X:
  voce paga slippage na entrada E na saida, um por lado.
""")

print("MEDICAO DO X (slippage alem do toque):")
print("""
  Para compra a mercado: fill esperado = ask. Slippage = fill - ask.
  Para venda a mercado:  fill esperado = bid. Slippage = bid - fill.

  O que eu medi antes (|last - mid| p50 = 2,5) NAO e isso: e metade do
  spread, porque last negociado fica entre bid e ask. Nao serve como X.

  X preciso exige comparar o preco de execucao REAL com o ask/bid vigente.
  Sem dado de execucao propria, o valor honesto e: X = 0 (assumir fill no
  toque) ate X = 1 tick (assumir atravessar o book).
""")

print("=" * 70)
print("CENARIOS DE CUSTO")
print("=" * 70)
S, E = 5.0, 2.56
for nome, X, C in (
    ("otimista: fill no toque, corretagem zero", 0.0, 0.0),
    ("realista: X = meio tick, corretagem zero", 2.5, 0.0),
    ("realista + corretagem R$1,00/ordem", 2.5, 5.0),   # R$1 = 5 pts
    ("pessimista: X = 1 tick, corretagem R$1/ordem", 5.0, 5.0),
):
    tot = S + E + C + 2 * X
    print(f"  {nome:46s} = {tot:5.1f} pts")

print("\n" + "=" * 70)
print("O QUE O -10,22 JA EMBUTIA")
print("=" * 70)
print(f"""
O harness cobrou, por operacao:
  spread via preco de fill   = S (embutido no preco)
  slippage 0,5/lado x 2      = 1,0 pts
  custo_por_contrato 0,3     = 0,3 pts (2 x 0,15)
  ----------------------------------------
  ja cobrado                 >= {1.0 + 0.3:.1f} pts + spread

Se o custo real e 10,1 pts e o harness cobrou 1,3 + spread(5,0) = 6,3 pts,
entao o resultado "bruto" NAO e -10,22 + 10,1 = -0,12. E:
""")
for nome, tot in (("otimista", 5.0 + 2.56), ("realista", 5.0 + 2.56 + 2.5*2),
                  ("pessimista", 5.0 + 2.56 + 5.0*2 + 5.0)):
    # resultado medido -10,22 = bruto - (o que o harness cobrou)
    cobrado_harness = 5.0 + 1.0 + 0.3
    bruto = -10.22 + cobrado_harness
    liquido_real = bruto - tot
    print(f"  {nome:12s}: custo real {tot:5.1f} · bruto {bruto:+.2f} "
          f"-> liquido {liquido_real:+.2f} pts/op")

print(f"""
IC95 (51 trades, sd por trade ~40 pts):
  erro padrao = 40/sqrt(51) = {40/(51**0.5):.1f} pts
  IC95 = media +- 1.96 x SE
""")
se = 40 / (51 ** 0.5)
for nome, tot in (("otimista", 7.56), ("realista", 12.56), ("pessimista", 22.56)):
    cobrado = 6.3
    bruto = -10.22 + cobrado
    liq = bruto - tot
    print(f"  {nome:12s}: {liq:+.1f} +- {1.96*se:.1f} -> "
          f"IC95 [{liq-1.96*se:+.1f}; {liq+1.96*se:+.1f}]")
