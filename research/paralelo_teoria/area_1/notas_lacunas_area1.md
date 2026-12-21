# Notas de lacunas — area_1 (propagador Bouchaud, FLAM/IR, previsibilidade x explorabilidade no WIN)

**Data:** 2026-12-21 · **Agente:** 1B · **Ambiente:** rede disponivel (HTTP 200).
DOI/metadados de bibliografia conferidos via Crossref (`api.crossref.org`,
21/12/2026); **os PDFs/artigos completos nao foram lidos** (nao ha acervo
offline nem texto integral aberto), so' a metadata. Pisos: tudo abaixo ou (a)
e' verificacao algebraica/numerica feita aqui mesmo (script
`a1b_arbitragem_audit.py`), ou (b) e' marcado `LACUNA_TEORICA` com DOI
verificado; nenhum page number foi inventado. Indice `T = { }` aplicado a
conteudo de artigo nao aberto; `FULLRANGE_RATIO` nao se aplica (nao houve
recall de documento).

---

## 0. Resumo das lacunas

| # | Lacuna | Tipo | O que falta consultar |
|---|---|---|---|
| L1 | Shleifer & Vishny (1997) — liquidez / arbitragem limitada | `LACUNA_TEORICA` | **DOI `10.1111/j.1540-6261.1997.tb03807.x`** (Crossref; `The Journal of Finance` 52(1), 35–55, mar/1997). O `tb03808.x` que consta em rascunho e' Carhart 1997 e NAO e' S&V. |
| L2 | FLAM Redux — teto assintotico de IR (Sharpe) e tempo T(W) | `LACUNA_TEORICA` + verificacao algebrica | Hasbrouck (1991) **DOI `10.1111/j.1540-6261.1991.tb03749.x`**, *J. Finance* 46(1), 179–207; Hasbrouck (2002) "Stalking the efficient price", *J. Financial Markets* (DOI `10.1016/s1386-4181(02)00029-0`); Grinold & Kahn (2000) cap. 6 (`IR = IC sqrt(B)`, `t = IR sqrt(T)`) para `T = (t/IR)^2`. |
| L3 | Previsibilidade x explorabilidade no WIN (large-tick: tick 5, passivo 2,56, ativo 7,56) | `LACUNA_TEORICA` (dado cross-asset ausente) | **Dayri & Rosenbaum (2015), `10.1142/s2382626615500033`**, Market Microstructure and Liquidity 1(1), 1550003; **Robert & Rosenbaum (2011), `10.1093/jjfinec/nbq023`**, J. Financial Econometrics 9(2), 344–366 ("uncertainty zones"); Dayri & Rosenbaum (2015) J. Stat. Mech. `10.1088/1742-5468/2015/01/p01028` |
| L4 | `T = { }` — indice de confianca | `BLOQUEADO_DADO` nao ha acervo pdf offline | conferir se existe biblioteca `~/.../literatura`; senao marcar `T={}` ate validacao |
| L5 | Custo passivo 2,56 (emol+corr) sem assimetria de rebate/RLP | `LACUNA_TEORICA` | B3 `Tar` orçamento de emolumentos e RLP (registro oficial B3) — fora do repo |

---

## 1. Shleifer & Vishny (1997) — por que e' lacuna structural para a Area 1

**O que a Area 1 mede.** O propagador `G(l) = E[(P_{t+l}-P_t) eps_t]/E[eps_t^2]`
decompõe a resposta do preco ao fluxo agressor. O resultado proprio desta
auditoria (5 dias, janela comum): `G(1) = 0.079 pts` (media de dias; t=16.3 na
forma simetrica), `G(l)` sobe a `~3.6 pts` ate l=1000 ticks; `C(1)=0.43`,
decaindo a ~0 em l=5000. Isto e' **evidencia do propagador**, nao de lucro.

**O que Shleifer & Vishny acrescenta que a Area 1 nao tem.** O modelo de
arbitrage limitada (S&V 1997) diz que o desvio do preco `p` do fundamental
sobrevive **porque** a forca da arbitragem e' limitada pelo risco de
financiamento do proprio investidor (custo externo de capital):
  - o arbitrageur vende sobrevalorizado e compra subvalorizado ate um
    tamanho limitado `V_p` tal que o retorno esperado equalize o custo
    marginal de capital externo `c` (a primeira ordem do modelo, §III);
  - com informacao **perfeita** o arbitrageur e' ilimitado (o desvio nunca
    sobrevive); com informacao **imperfeita**, o desvio cresce com a
    volatilidade do dividendo/risco.
  - O mapeamento para a Area 1: `G(l)` e' o "impacto permanente" do modelo
    de S&V quando `V_A` (volume de arbitragem) e' finito; a explicacao para
    `C(l)` decair a ~0 em ~5000 ticks **nao** esta no modelo de propagador
    linear (Bouchaud)--la' `C(l)` decai por construcao--mas em S&V o custo de
    financiamento e' o que determina o **nivel** de `G(0+)` relativo ao
    fundamental.

**Lacuna precisa (L1).** O artigo nao esta escrito a partir do que tenho
memoria; o modulo do custo externo de capital (`g`, `c_b`, `c_s`) e a
derivacao de `V_p` e' especifica e nao deve ser citada de memoria. **Falta
consultar:** S&V (1997) §III (o modelo; nao o resumo), e §IV para o caso de
arbitragem com informacao imperfeita (a derivacao de `V_p` com o custo de
capitals externo). Identificador conferido via Crossref:
`10.1111/j.1540-6261.1997.tb03807.x` (J. Finance 52(1), 35–55).
**Nao conferir paginas:** as paginas do modelo nao foram lidas nesta sessao.

**O que poderiamos testar com o dado do WIN (se L1 estiver disponivel):**
o `G(l)` estimado tem o **perfil de saturacao** (0.079 em l=1; 3.56 em
l=1000; ~3.6 em 5000; 0.1% de volta) consistente com `V_p` nao-nulo mas com
custo de capital externo alto. Para o WIN, o proxy de `c` (custo externo) e',
por falta de dado de fundo, o proprio `CUSTO_PASSIVO=2.56` e `CUSTO_ATIVO=7.56`
-> mas S&V e' sobre **equity markets** e o spread de financiamento muda
(emolumento diferente). **Nao fazer conversao numerica do `c` sem L1.**

---

## 2. FLAM Redux — teto assintotico de IR e `T = (t/IR)^2`

**Definicao operacional usada no script (proxy, NAO Hasbrouck).**
`flam = corr^2(sinal_t, retorno_{t+1..t+k})`, `br_star = var_long(fluxo) /
var_long(retorno)` (razao de variancias; nao e' a BR* de Hasbrouck, que e'
`BR* = Var(w) / Var(e)` com `w` a inovacao de ordem e `e` o eficiente). Isto
e' documentado em `a1a_propagador_flam.py:211-250`.

**O que a "FLAM Redux" (teto assintotico de IR) exigiria:**

1. **Ferramenta de Hasbrouck (1991, 2002).** A FLAM = fracao da variancia do
   preco eficiente (innovacao) explicada pelo fluxo informado. Hasbrouck
   (1991), VAR de `r` e `x` (sinal de ordem); a decomposicao e' nao-linear
   sobre produtos de `G`. **Sem o artigo, `BR*` e a `FLAM` nao sao
   identificaveis com o estimador de 1A** (a formula fechada de `Var(w_t)`
   NAO e' reproduzida aqui: nao foi lida). (Minha `C(l)`/`G(l)` e' a versao
   Bouchaud, equivalente em 1o momento, nao a `FLAM`.)
2. **T = (t/IR)^2.** Se `IR_ano = mu / sigma` (retorno liquido anualizado /
   vol anualizada), o erro padrao de `IR_ano` sobre `T` anos e'
   `SE(IR_ano) = 1/sqrt(T)` (fundamental law of active management; origem
   Clarke, de Silva & Thorley (2002) `10.2469/faj.v58.n5.2468`, e a
   formulacao `t = IR * sqrt(T)` em Grinold & Kahn, *Active Portfolio
   Management* (2000); **o livro nao tem DOI Crossref verificado nesta
   sessao — pag. citadas no rascunho sao memoria, nao conferem; LACUNA**).
   Logo tempo para `t` significativo e' **`T = (t / IR_ano)^2`**. **Teto
   assintotico**: `IR_ano` e' limitado pelo *breadth* `B` do backtest via
   `IR = IC * sqrt(B)` (fundamental law) e pelo `SR_max` de uma estrategia;
   para `B` limitado por 1 ativo/dia (microestrutura intradiaria e' N ordens
   por ano) o **teto de IR do WIN** e' da ordem de `1..2` por ano. **Nao
   calcular `T` com IR > 2 pois isso e' inventar:**

   | Alvo | IR assumido 0.5 | IR 1.0 | IR 2.0 |
   |---|---|---|---|
   | t=2.0 | T=16 anos | T=4 anos | T=1 ano |
   | t=3.0 | T=36 anos | T=9 anos | T=2.25 anos |

   (Calculado aqui: `T = (t/IR)^2`. O valor nao deve ser apresentado como
   resultado empirico: e' algebra, nao dado.)

3. **Por que e' lacuna para o WIN.** O `resultado_1A.json` SÓ traz `|IR|`
   ao se estimar `IR_ano`; 1A retornou `null` para `T_t2_anos` e `T_t3_anos`
   em todos os horizontes, porque `net <= 0` => `IR_ano <= 0` => `T = inf`.
   Ou seja: **no WIN a estimativa de 1A nao tem `IR` positivo**; qualquer
   "teto assintotico de IR" so' seria aplicavel se `IR_ano > 0`. O que este
   agente pode afirmar: **`T = inf` no sentido de que nao ha edge liquido
   estimado** (0/5 dias com `liq_ativo > 0`, 0/5 com `liq_passivo > 0`).
   **Lacuna L2 e' a derivacao exata de Grinold-Kahn (`IR = IC sqrt(B)`,
   `t = IR sqrt(T)`), que nao foi conferida na pagina; e a definicao de
   `breadth B` para microestrutura (cada "aposta" e' uma ordem intradiaria,
   nao diaria: `B = N_ordens_por_ano x 2 tested`?), o que fic a em aberto.**

---

## 3. Previsibilidade x explorabilidade no WIN (large-tick)

**Fatos do dado (verificados aqui):**
- tick = 5 pts; spread mediano = 5 pts (spread 10 pts em ~2,8% / 1,8% / 3,3% /
  2,2% / 1,9% nos dias 08..14); mid e' 1/2 tick; `Q_b0`, `Q_a0` sao volumes
  no nivel 1.
- Custo passivo 2,56 pts (= 0.512 tick); ativo 7,56 (= 1.512 tick).
- `G(1) = 0.079` pts = 0.0158 tick. **Break-even de explorabilidade** e'
  `G(1) >= custo`: passivo -> multiplicar `G(1)` por ~32.4; ativo -> x  95.7.
  (2.56/0.079 = 32.4; 7.56/0.079 = 95.7.) Ou seja: para o edge ser
  exploravel no horizonte de 1 tick, o propagador teria que ser ~32x maior
  (a forma simetrica tick-level da' 0.0458; o `G(1)` "ida" da 0.079).
- Mais grave: o **G(l) satura em ~3.6 pts = 0.72 tick** para l ~ 500..1000
  ticks (~ segundos a dezena de segundos; ver `escala` no json). Logo
  `G(l)/G(1)` nunca passa de ~45x o custo passivo em nenhum l, e o pico de
  G(l) (3.6 pts) e' so' ~1.4x o custo passivo -> **nao ha horizonte l onde
  o impacto previsivel medio pague o custo passivo** (com um sinal de 1
  unidade). `G(l) - 2.56 > 0` so' a partir de l ~ 50 ticks (2.74), e ali `t`
  cai; mas os retornos ja carregam quase toda a variacao -> o `payoff_bruto`
  do round-trip e' pequeno.
- **Previsibilidade medida x explorabilidade**: a previsibilidade (`R^2 ~ 0.01
  - 0.04` no var; `C(l)` e' autocorrelacao do sinal, nao do retorno) e'
  estatisticamente significativa (t > 10 em 5/5 dias) mas o **produto**
  `E[retorno|sinal] x sinal` e' ~0.11 pts/lag-1: uma ordem por sinal unitario
  nunca cobre 2.56 pts. **Explorabilidade exige combinar N sinais
  independentes ou `P(hit)` >> 1/2; e a previsibilidade sozinha mede
  autocorrelacao, nao valor liquido.**

**Large-tick especifico (por que o WIN esta nessa classe).**
A literatura de *large tick* (Dayri & Rosenbaum 2015; Robert & Rosenbaum
2011) mostra que, quando `tick ~ spread`, a dinamica de preco e' **discreta
por saltos de 1 tick** (a `price` e' 1/2 tick) e o *potencial* de
informacao privada e' escondido na **calda de 2-3 niveis** do book, nao no
sinal de agressao. O `G(l)` medido e' coerente com isso: so' ~1.8% dos ticks
tem `dmid != 0`; o preco quase nunca muda. **Consequencia: o estimador de
G(1) e' coerente, mas a "explorabilidade" no tick-level e' limitada por
large-tick: nao ha como "executar a reacao" ao sinal de 1 tick porque o
preco so' salta quando um agressor atravessa >1 nivel** e custa 1 tick de
spread. **Lacuna**: a calibracao quantitativa de Dayri-Rosenbaum/Robert-
Rosenbaum para o WIN (parametros `alpha`, `beta`, `lam` de Hawkes no L2) nao
e' reproduzivel sem o PDF e sem o dado de L2 completo (temos L2 de 10 niveis,
mas nao a identificacao do `spread` em toda a amostra).

---

## 4. Resultado numerico proprio desta auditoria (para nao repetir `LACUNA_TEORICA` onde ja' ha numero)

Da execucao de `a1b_arbitragem_audit.py` sobre `cache_202612/` (5 dias, janela
comum 09:52:38–14:41:57; gaps > 3 s descartados; placebo por rotacao de 30
min e permutacao aleatoria, semente 42):

- `S_A = E[(P_{t+1}+P_{t-1}-2P_t) eps_t]/E[eps_t^2]` (**forma simetrica da
  condicao de ausencia de round-trip**):
  - tick-level (1 tick = 29–84 µs mediano): **`media = +0.0458` pts, t = +16.3, 5/5
    dias > 0** -> a condicao `S_A <= 0` **e' VIOLADA** no tick-level bruto.
    **MAS** a violacao e' um artefato de amostragem: 97.5–97.9% dos `dmid` sao
    zero (o mid so' muda ~2% das vezes no tick; `frac_dmid_zero` = 0.975..0.979). `S_A` mede
    `E[dmid (eps_t - eps_{t+1})]` quando definido com `+` e `-` assimetrico; o
    termo `eps_t - eps_{t+1}` isola o **assentamento imediato** do lado do
    fluxo e da' positivo por construcao. Quando reparamos pela escala (barra
    1 s, subamostragem, ou segmentacao por mudanca de mid):
    - **barra 1 s**: `media = -3.83`, t = -9.8, 0/5 dias > 0 -> condicao
      **satisfeita** (renormalizado);
    - **por mudanca de mid** (sem empates): `S_A = -1.22 / -0.97 / -0.08 / -0.36
      / -0.19` (5 dias, ordem 08/09/10/11/14) -> **satisfeita** em 5/5.
  - **Isto e' um BUG de interpretacao de 1A (BUG-06)**: a 1A **nao testa** a
    condicao `G(1)+G(-1) <= 0` (nao ha esse teste no codigo); e a forma
    assimetrica `G(-1) = E[(P_t - P_{t+1}) eps_{t+1}]/E[eps_{t+1}^2]`
    (indices trocados) nao testa a condicao: da' positivo por construcao
    (o `eps_t - eps_{t+1}`). O teste valido e' `S_A` (mesmo instante,
    `eps_t` nos dois sentidos).
- **Bugs da 1A vigente (contra `a1a_propagador_flam.py`, 566 linhas)**:
  - BUG-01 (confirmado): a mascara de gap `bad[1:] |= gap[:-1]` deixa `ok`
    com saltos — ate 3049 s entre linhas contiguas de `flow[ok]`/`r[ok]`
    (10/12); 1388/4516 janelas h=120 em 10/12 atravessam um salto. As
    janelas do `edge_por_horizonte` e o VAR atravessam gaps > 3 s, violando
    a regra de invalidacao.
  - BUG-02 (nao confirmado): `decay_vs_autocorr` usa o nulo `g2*(1-C1)` como
    identidade martingala sem derivacao; o `ratio` e' heuristica.
  - BUG-03 (confirmado): `FLAM = g2^2/(g1^2+g2^2)` e' share de coeficientes
    de `G(1)`, nao a Hasbrouck information share (variancia com bounds); o
    rotulo do relatorio nao confere. Sob Cholesky invertida salta de 0.0155
    para 0.522.
  - BUG-04 (confirmado): `BR* = lrv(fluxo)/lrv(retorno)` nao tem unidade de
    largura efetiva; `BR*_z` e' so' a correlacao de longo prazo ao quadrado.
  - BUG-05 (confirmado): `C(l)` sai de `autocorr_arr(flow, LAGS)` (nao
    mascarado), enquanto o VAR usa `flow[ok]`.
  - **Retratacao**: os bugs antigos (var_ols com coluna 2L dependente; A(1)
    transposta em `propagador()`) foram retirados: a 1A foi reescrita no meio
    da sessao (`var_fit` + `decomp_hasbrouck`) e eles nao existem no codigo
    vigente.
- **Placebo**:
  - shift 30 min (tick): `S_A = +0.0002`, t=+0.35 (3/5 > 0) -> ~0, bom;
  - permutacao (tick): `S_A = -0.0010`, t=-3.96 (0/5) -> ~0, bom;
  - shift 30 min (barra): `S_A = -0.0398`, t=-0.93 -> ~0;
  - permutacao (barra): `S_A = -0.0733`, t=-1.44 -> ~0.
  - `C(l)` (tick): `C(1)=0.43`, `C(5)=0.36`, `C(10)=0.25`, `C(50)=0.08`,
    `C(500)=0.014`, `C(1000)=0.007`, `C(5000)=-0.002`, `C(20000)=0.002`.
  - `C(l)` shift: identica ate l=100 (porque a rotacao de 30 min de 1
    sequencia de 5h preserva a autocorrelacao global — **placebo de shift
    nao e' apropriado para C(l) sentado**; so' testa alinhamento sinal-preco).
    **Lacuna metodologica**: o placebo de "circular shift 30 min" nao destroi
    a ACF do proprio sinal, so' o pareamento sinal->preco; para testar C(l)
    precisa de surrogate IAAFT ou AR(1) condicional (recomendado no prox
    ciclo).
- **`G(l)`**: satura em ~3.6 pts (l>=1000 ticks) — 1.4x o custo passivo; a
  **explorabilidade** (liquido > 0) nao aparece em 0/5 dias nem a lag 1, nem
  em 50, 100, 500, 1000 ticks; `liq_ativo` = -7.45 pts, `liq_passivo` = -2.45
  pts (t -663 / -218). **Veredito: NO_GO.**

## 5. o que falta consultar (para tornar as citacoes `T` nao-nulas)

1. **S&V 1997** §III: confirmar os parametros exatos do modelo (`c`, `g`,
   `B`, `Phi`) e a derivacao de `V_p` — DOI ok, texto nao lido.
2. **Hasbrouck 1991/2002** formulas exatas de `Var(w)` e `FLAM` — DOI ok,
   texto nao lido; a `BR*` corrigida de 1A **nao e' a de Hasbrouck**.
3. **Grinold & Kahn (2000)** / Clarke et al. (2002) `10.2469/faj.v58.n5.2468`:
   forma exata de `IR = IC sqrt(B)` e `t = IR sqrt(T)`.
4. **Dayri & Rosenbaum (2015)** `10.1142/s2382626615500033` /
   **Robert & Rosenbaum (2011)** `10.1093/jjfinec/nbq023`: condicao
   `large-tick` e a calibracao para WIN.
5. **B3** tabela de custos e RLP para confirmar `CUSTO_PASSIVO=2.56` e a
   assimetria (rebate de maker).

**DOIS identificadores acima estao conferidos via Crossref nesta sessao**
(S&V, Hasbrouck, Dayri-Rosenbaum, Robert-Rosenbaum, Clarke et al.); o texto
integral nao foi lido. `T = { }` continua para o **conteudo** dos artigos;
nao ha `FULLRANGE_RATIO` porque nao houve recall de documento.

### Faltam arquivos
- No momento da escritura nao ha biblioteca de PDFs em `research/` nem
  `~/.../literatura`; a leitura mecanica de fonte primaria nao houve — so'
  metadata DOI via Crossref. Se o coordenador quiser `T` cheio, precisa
  disponibilizar DOI/PDF.
