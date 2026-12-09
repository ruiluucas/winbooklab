# MECÂNICA — Exaustão v2: entrada, saída e o que a decisão depende

> **Doc de ESTRATÉGIA.** Arquitetura e infraestrutura ficam em `docs/arquitetura/`.
> Medições citadas: `docs/estrategia/HISTORICO-DE-RESULTADOS.md`.
> Escrito em 08/12/2026, depois de medir o resultado real dos 748 eventos.

## O que este documento fecha, e o que ele NÃO fecha

Fecha: **como entrar, como sair, e com que critério aceitar ou descartar.**
Não fecha: validar com dado novo. O banco tem **um único dia** (08/12), e ele
é da A9. Os dias 23–26/11 da Exaustão foram apagados — os 748 eventos existem
como resultado, não como dado bruto para re-testar.

Consequência prática: **toda a mecânica abaixo é desenho, não backtest.** O
primeiro pregão novo que rodar sob ela é o primeiro teste de verdade.

---

## 1. O gatilho (já medido, não é o que está em discussão)

`gatilho_exaustao(s)` em `research/motor_v2_microestrutura.py`. Dispara quando
o fluxo agressivo morre depois de uma perna: agressão alta na janela anterior,
agressão caindo agora, na borda de uma estrutura (POC/VAH/VAL).

O controle estatístico aprovou o gatilho. **O que não estava medido era a
conta** — e a conta é o assunto deste documento.

## 2. O número que manda

748 eventos, 23–26/11, com **uma posição por vez** (sobreposições = 0,
`3a5e0c7`):

| | |
|---|---|
| alvos (+50) | 266 |
| stops (−25) | 482 |
| **acerto** | **35,6 %** |
| bruto | +1.250,0 pts (**+1,67 pts/op**) |

Geometria fixa −25 / +50. Break-even sem custo: **33,3 %**. Ela tem
**2,3 pontos percentuais de folga**. É toda a margem que existe.

### O que cada custo faz com essa margem

| execução | custo/op | acerto necessário | medido |
|---|---|---|---|
| mercado nas duas pontas | 10,06 | **46,7 %** | 35,6 % |
| passiva na entrada, mercado na saída | 5,06 | **40,1 %** | 35,6 % |
| passiva + meio spread na saída | 7,56 | 43,4 % | 35,6 % |

**O custo que ela pode pagar e ainda empatar é 1,67 pts/op.** Qualquer execução
realista custa no mínimo 5,06.

---

## 3. Entrada — decisão

### 3.1 A regra escolhida: ordem passiva no topo do book

```
no instante do gatilho (t0):
    lado = sinal da exaustão (-1 alta / +1 baixa)
    preco = bid  se lado == +1   (compra fica no bid)
    preco = ask  se lado == -1   (venda fica no ask)
    fila  = qbid0 (compra) / qask0 (venda) no nível
    expira em 5 s

executa quando:
    o volume NEGOCIADO CONTRA o nosso lado, no nível ou além dele,
    consome a fila que estava à frente — agregado na janela
```

Implementação já existente e documentada: `simula_passiva()` em
`research/experimento_v3_exaustao.py`.

### 3.2 Por que esta e não a mercado

| | spread pago | fill |
|---|---|---|
| a mercado | 2,5 na entrada | ~100 % |
| **passiva** | **0** | **< 100 %** (só quando vem contra) |

A ordem passiva economiza o meio spread **e** não paga o spread na saída se a
saída também for passiva. Mas ela tem um custo escondido, e é o que decide:

**Seleção adversa.** A ordem só enche quando o mercado vem contra você. E o
gatilho da Exaustão é uma aposta de **reversão** — ou seja, o modelo passivo
enche justamente nos casos em que a reversão não veio. Isso não é teoria: o
`simula_passiva` já documenta isso como premissa ("seleção adversa embutida").

### 3.3 O que precisa ser medido antes de adotar

A `-0,31 pts` de lacuna que motivou a escolha é **lacuna de custo** — quanto
a entrada passiva economiza contra a mercado. Ela **não** inclui a perda por
fill perdido nem a seleção adversa.

O teste que decide, e que o dado novo permite:

```
para cada evento da Exaustão:
    fill_passiva = simula_passiva(...)
    if fill_passiva is None:  conta como NÃO OPERADO (não é zero: é ausência)
    else:                     P&L com o preço de fill real
    compara com o mesmo evento a mercado
```

**Métrica de aceitação:** o P&L passivo, somando os não-operados como zero,
tem de superar o de mercado. Se não superar, a economia de spread não paga a
perda de fill e a entrada volta a ser a mercado.

---

## 4. Saída — decisão

### 4.1 As três candidatas

| regra | como funciona | o que otimiza | o que estraga |
|---|---|---|---|
| **(A) Barreira fixa** (−25 / +50) | sai no primeiro toque | simplicidade, testabilidade | corta ganho cedo; é a atual |
| **(B) Breakeven após custo** | stop vai a 0 depois de +custo | reduz perda | transforma vencedores em empates; mata a cauda |
| **(C) Trailing após custo** | stop segue o preço depois de +custo | deixa a cauda correr | sai tarde em reversão |

### 4.2 Por que a (A) ainda não pode ser trocada

A geometria atual (−25/+50) precisa de **33,3 %** de acerto. Ela dá **35,6 %**.
A margem é 2,3 p.p.

- **(B) breakeven** reduz o stop médio (bom), mas converte algum vencedor em
  zero (ruim). Com margem de 2,3 p.p., qualquer conversão come a folga.
- **(C) trailing** aumenta o alvo médio (bom), mas aumenta a variância (ruim).
  Com 748 eventos e t = +1,27 no bruto, a variância extra não é distinguível
  de ruído.

**Decisão: (A) fica como está até haver segundo dia.** Trocar a regra de saída
sobre os mesmos 748 eventos é otimização — exatamente o overfitting que se
quer evitar.

### 4.3 O que se registra agora, para poder decidir depois

Toda execução sob esta mecânica grava, por trade:

```
entrada_ts, entrada_preco, entrada_regra (mercado|passiva)
saida_ts,   saida_preco,   saida_regra  (alvo|stop|horizonte|breakeven|trailing)
mfe, mae            -- máximo a favor / contra enquanto estava aberto
fill_esperado_s     -- quanto tempo a ordem passiva esperou
```

`mfe` e `mae` são o que permite comparar (B) e (C) **depois**, sem re-rodar:
com eles se reconstrói o que cada regra teria feito. Sem eles, cada mudança de
saída exige um backtest novo — e backtest novo sobre o mesmo dia é overfitting.

---

## 5. Critério de aceitação

A Exaustão v2 só passa a `[TAKE]` se **as três** valerem, no dado novo:

1. **Acerto ≥ 40,1 %** com entrada passiva (o break-even da melhor execução
   realista possível). Abaixo disso nenhuma mecânica salva.
2. **P&L passivo > P&L a mercado** na mesma amostra, contando não-operados
   como zero (§3.3).
3. **Intervalo de confiança de 95 % da média acima de zero** com pelo menos
   **5 pregões**. Com 748 eventos de 4 dias o t do bruto é +1,27 — nem o
   bruto passa sozinho.

Se (1) falhar, a resposta é `[PASS]` e a pergunta deixa de ser execução.

---

## 6. O que NÃO fazer

- **Não** escolher alvo/stop por grid sobre os 748 eventos. Já se sabe onde
  isso leva: a grade da A9 deu 0 de 25 positivas, e a melhor ainda era −0,54.
- **Não** trocar a saída (B)/(C) antes do segundo dia. A margem é 2,3 p.p.
- **Não** contar o bruto de +1,67/op como edge. O t é +1,27.
- **Não** tratar a `-0,31 pts` de lacuna como resultado: é custo, não P&L.

---

## 7. Estado em uma linha

```
[PASS] — gatilho aprovado, conta reprovada.
Bruto +1,67 pts/op contra custo mínimo realista de 5,06.
Acerto 35,6 % contra 40,1 % necessário mesmo na melhor execução.
```
