# ETAPA 12 — Teto de previsibilidade e poder real

**Data:** 20/11/2026 · **Pergunta:** antes de coletar mais e partir para deep
learning, existe sinal? E quantos dias bastam?

---

## 1. Teto de previsibilidade: zero

Regressão linear com 7 features (retorno passado 1/5/30/60 s, delta de agressão
5 s e 30 s, posição no range de 5 min, imbalance do book), treino em 16/11,
teste em 17 e 18/11. Sem embaralhar.

| horizonte | teste | R² | IC de rank |
|---|---|---|---|
| 30 s | 17/11 | **−0,0060** | −0,024 |
| 30 s | 18/11 | **−0,0054** | +0,013 |
| 60 s | 17/11 | **−0,0158** | −0,007 |
| 60 s | 18/11 | **−0,0033** | +0,008 |

**R² negativo** = pior que prever sempre a média do treino. O IC de rank é
indistinguível de zero nas quatro células.

**Conclusão:** na janela de 1 s, este conjunto de features não extrai informação
linear nem monotônica sobre o retorno de 30-60 s. Não é "sinal fraco" — é
ausência de sinal linear detectável.

---

## 2. Autocorrelação destrói o n

```
rho lag-1 dos retornos de 60 s = +0,989
n_eff = 20.653 × (1−rho)/(1+rho) = 116
fator = 0,006
```

**20.653 segundos valem 116 observações independentes.** Tratar segundos como n
infla o z em √(20653/116) = **13,3×**.

Isso explica por que todas as tentativas desta sessão produziram números que
pareciam significativos e sumiam na checagem por dia.

---

## 3. Quantos dias são necessários

sd do retorno de 60 s = **69,6 pts**.

| efeito a detectar | n independente | dias equivalentes |
|---|---|---|
| 7,6 pts (custo otimista) | 658 | **21** |
| 10 pts | 380 | **12** |
| 15 pts | 169 | 5,4 |

(30 observações independentes por dia de pregão.)

**A meta de 28 h em 6 dias NÃO atinge poder para um edge de 7,6 pts.** Ela só
serve se o efeito for ≥15 pts.

---

## 4. O que isso significa para deep learning

| pergunta | resposta |
|---|---|
| Existe sinal linear em 1 s? | não (R² negativo) |
| Deep learning pode achar não-linearidade? | sim, em princípio |
| O gargalo é não-linearidade? | **não — é n independente** |
| Com 116 obs, uma rede generaliza? | não; decora |

Rede neural resolve **falta de não-linearidade**. O problema aqui é **falta de
observações independentes**. São coisas diferentes, e treinar mais modelo num
dataset de 116 unidades não muda o resultado.

**Corolário duro:** o LSTM já refutado neste projeto falhou pelo mesmo motivo,
não por arquitetura.

---

## 5. O que a próxima coleta precisa resolver (e a atual não resolve)

Não é "mais horas" — é **mais dias independentes**. E há uma escolha melhor que
aumentar horas no mesmo dia:

| estratégia de coleta | ganho em n_eff |
|---|---|
| 28 h em 6 dias | ~180 |
| 28 h em 28 dias (1 h/dia) | ~840 |

**Menos horas por dia, mais dias.** Uma hora por dia em 28 dias dá mais poder
estatístico que 5 h por dia em 6 dias, porque a autocorrelação intra-dia é
quase 1 e a variação entre dias é o que carrega informação.

Sugestão concreta: **coletar 1-2 h por dia, durante 20-30 dias**, sempre no mesmo
horário (ex.: 10:00-12:00), com book e tick. Isso atinge n_eff ≈ 600-900, que é
o necessário para detectar um edge de 7,6-10 pts.

---

## 6. O que testar antes de qualquer modelo

Na ordem, e todos baratos:

1. **Benchmark de ruído por horizonte** — R² de previsores ingênuos em 5/15/30/60
   min. Se em 30 min também der ~0, order flow de 1 s não é o caminho.
2. **Custo real por hora** — slippage realizada, não a régua fixa de 7,6. Se o
   custo real for maior, o alvo sobe e o projeto fica mais difícil.
3. **Só então** um modelo. E mesmo assim, com split por dia e teste final tocado
   uma vez.

---

## Como reproduzir

```bash
cd ~/Projetos/winbooklab
env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python research/etapa12_teto.py
```
