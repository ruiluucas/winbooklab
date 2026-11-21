# Calibração de microestrutura — 3 dias reais

**Data:** 21/11/2026 · **Script:** `scripts/calibrar_microestrutura.py`
**Dados:** 16/11, 17/11, 18/11 (WINZ26, banco `mercado`)

---

## Sessões

| dia | ticks | snapshots | POC | VAH | VAL |
|---|---|---|---|---|---|
| 16/11 | 219.863 | 169.183 | 171.040 | 172.065 | 170.300 |
| 17/11 | 107.450 | 79.698 | 171.100 | 172.045 | 170.390 |
| 18/11 | 116.421 | 83.152 | 169.270 | 170.805 | 168.585 |

O POC de 16/11 (171.040) bate com o que o perfil de volume da etapa 2 encontrou.

---

## O limiar antigo estava errado — e o dado mostra por quê

**Antes:** `AGRESSAO_MIN_ABSORCAO = 50`

Medido no dia 16: **5.343 disparos de absorção** — uma a cada 75 ticks.
Deslocamento em 5/15/30 s: **+0,0 pts** em todos.

Distribuição real da janela de 3 s:

| métrica | p50 | p90 | p99 | máx |
|---|---|---|---|---|
| vol_compra 3s | 45 | 83 | 138 | 342 |
| vol_total 3s | 89 | 140 | 222 | 544 |

**O limiar 50 estava no p50** — o meio da distribuição. Não filtrava nada.

---

## Depois: 150 (≈ p99)

| detector | n | 5 s | 15 s | 30 s |
|---|---|---|---|---|
| absorção compra | 66 | **−10,0** | −10,0 | −10,0 |
| absorção venda | 108 | −5,0 | 0,0 | −10,0 |
| exaustão alta | 11 | +5,0 | +10,0 | **+35,0** |
| exaustão baixa | 11 | +5,0 | −20,0 | −5,0 |

Redução: 5.343 → 174 disparos (**−97%**).

---

## O ACHADO: a absorção tem o sinal invertido da intuição

**Absorção de compra → o preço CAI (−10 pts em 5, 15 e 30 s).**

Isso é coerente com o mecanismo, não com a leitura intuitiva:

> Absorção de compra = muita compra agressiva que **não conseguiu subir**.
> Quem absorveu foi o vendedor. O preço tende a cair.

Então a regra operacional correta é **contra a agressão**, não a favor:
absorção de compra sugere venda, absorção de venda sugere compra.

Mas atenção ao tamanho: −10 pts **bruto**, e o custo realista de round trip é
7,6–22,6 pts. **Não sobrevive ao custo** no cenário realista.

---

## Exaustão: pouco dado, sinal ambíguo

- `exaustao_alta` → +35 pts em 30 s (n=11). Sinal **a favor** da alta, o
  oposto do que "exaustão de alta" sugere (deveria reverter).
- `exaustao_baixa` → −20 pts em 15 s (n=11). Também **a favor** da baixa.

Se ambos apontam "continuação", o nome "exaustão" está errado — o detector
parece estar pegando **pausa em tendência**, não esgotamento.

**n=11 em 3 dias não sustenta nenhuma conclusão.** Registrado como
não-conclusivo, não como achado.

---

## O que foi mudado no código

`dominio/microestrutura.py`:

```python
AGRESSAO_MIN_ABSORCAO = 150      # era 50 (p50); 150 ~ p99 medido
QUEDA_AGRESSAO_EXAUSTAO = 0.5    # era literal 0.5 hardcoded
TOLERANCIA_ZONA = 15.0
```

O limiar de exaustão foi **mantido** — não há dado suficiente para apertá-lo
nem afrouxá-lo. Documentado como conservador.

---

## Limitações desta calibração

1. **3 dias, um único ativo.** Não generaliza.
2. **`flags_tick = 0` em todo o histórico** — o `lado` destes dias é
   inferência, não medição. Isso afeta `vol_compra`/`vol_venda` e portanto a
   detecção de absorção.
3. **Sem controle pareado.** Não se comparou com janelas aleatórias de mesmo
   horário. Sem isso, −10 pts pode ser simplesmente o drift do dia.
4. **Não há split treino/teste.** Os 3 dias serviram para calibrar e para
   medir. É circular.

O item 3 é o mais grave: 16/11 caiu 2.891 pts, 18/11 caiu 2.308. **Num dia de
queda, "vender depois de qualquer evento" rende.** Antes de tratar −10 pts
como sinal, precisa do controle do mesmo horário.

---

## Como reproduzir

```bash
cd ~/Projetos/winbooklab
env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \
    scripts/calibrar_microestrutura.py --dias 16,17,18 --json /tmp/cal.json
```
