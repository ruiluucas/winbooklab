# Rotina operacional

O que rodar, quando, e o que olhar quando algo não bate.

## Antes do pregão (08:50)

```bash
PYTHONPATH=core/python:scripts python scripts/preflight_coleta.py
```

Confere: banco responde, ponte RPyC responde, WS sobe, `symbol_info` do WIN
traz sessão. **Não** confirma que hoje tem pregão — a política de sessão
(`dominio/calendario_sessao.py`) faz isso no coletor, e o preflight só
imprime o horário que a corretora informou.

Se o preflight falhar, **não insista**: o dado do dia não vale.

## Durante o pregão

O `wbl-core` roda sozinho. Em coleta pura:

```bash
docker logs -f wbl-core
```

O que olhar:
- `cliente conectado … codec=protobuf` — o app está no canal binário
- contadores de `FiltroDeSessao`: aceitos vs descartados por estado
- ausência de `AttributeError`/`TypeError` no boot

**Não reinicie o core durante o pregão sem necessidade.** Cada restart abre
lacuna: medido em 09/12, 2 das 5 lacunas do dia foram restarts (7,2 s e 3,4 s).

## Depois do pregão (11:05 ou 18:30)

```bash
PYTHONPATH=core/python:scripts python scripts/rotina_pos_pregao.py --matinal
```

Produz o laudo: ticks, cobertura de flags, RTT p50/p95/p99, lacunas.
Grava em `docs/historico_pareado.jsonl`.

Critérios de aceitação do dia (de `rotina_pos_pregao.py`):
- `pct_flags` = 100%
- cobertura book/tick ≥ 90%
- lacunas declaradas ≤ 0,5% da janela

## O que NUNCA fazer

| Ação | Por quê |
|---|---|
| Reiniciar MT5/ponte para "testar" | perde a sessão da corretora no meio do pregão |
| Subir segundo MT5 | a regra é **um** terminal, sem distinções |
| Rodar com `MT5_ALLOW_TRADING=1` sem `CONFIRMO` | as duas travas são independentes de propósito |
| Editar `docs/legado/` | histórico é imutável; errata vai em documento novo |
| Investigar fuso horário | está correto e verificado; a suspeita é falsa |

## Diagnóstico rápido

| Sintoma | Onde olhar |
|---|---|
| app desconectado | `WBL_WS_TOKEN` no preload; `politica_ws.avalia_handshake` |
| gráfico vazio no replay | schema do `indice.json` (`direcao` int, `resultado` stop/alvo, `ts_saida`) |
| `sem dado` no painel | campo `sem_dado_s` do estado; book parado ≠ ponte caída |
| volume 10× errado | `volPorSegundo` em décimos: dividir por 10 no cliente |
| posição que não existe | reconciliação de boot: a corretora manda, não o diário |
