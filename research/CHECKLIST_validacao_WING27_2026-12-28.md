# Checklist — validação ao vivo do coletor em WING27 (28/12/2026)

Sessão **atípica** (entre festas): FORA da regra de aceite da H1. O objetivo é
validar o coletor em produção antes da contagem oficial de 04/01/2027.
**Não altera código nem `core/`** — só valida e reporta.
Script auxiliar (somente leitura): `research/validacao_wing27_20261228.sh`
(fases `pre`, `inicio`, `fim`).

## 1. Pré-abertura (08h45–08h55 BRT) — `bash research/validacao_wing27_20261228.sh pre`
- [ ] `ss -ltnp | grep -E ':8765|:8766'` — órfão? Com o canal default
      (`WBL_CANAL=shm`) NÃO deve haver listener em 8765; o 8765 só existe se
      `WBL_CANAL=ws`. O canal real é `/dev/shm/winbooklab`.
- [ ] MT5 logado no Wine (`pgrep -fa terminal64.exe`).
- [ ] Stack no ar em coleta pura: `WBL_ESTRATEGIA=nenhuma ./scripts/start.sh --no-app`
      (nenhuma estratégia dispara; o compose já defaulta `WBL_ESTRATEGIA=nenhuma`).
- [ ] `bash scripts/preflight.sh` — zero bloqueio (avisos ok se algo ainda
      subindo).
- [ ] `Config().simbolo == "WING27"` e `WBL_SIMBOLO` ausente no ambiente do
      container `wbl-core` (`docker inspect wbl-core --format '{{range .Config.Env}}{{println .}}{{end}}' | grep WBL_SIMBOLO`
      deve dar vazio ou `=WING27`).
- [ ] Anotar **baseline** de `MT5 ocupado` no `logs/ponte.log`:
      `grep -c 'MT5 ocupado' logs/ponte.log` (o script grava em
      `logs/.base_ocupado_20261228`).
- [ ] Anotar disco `/`: `df -h /` (referência 24/12: 47 GB livres, 81%).

## 2. Primeiros minutos de pregão (09h02–09h10 BRT) — `bash research/validacao_wing27_20261228.sh inicio`
- [ ] **Assinatura MT5/Wine:** `docker compose logs --since 10m core | grep -iE 'symbol_select|market_book_add|WING27|WINZ26|ponte ok'`
      — confirmar `symbol_select("WING27", True)` e `market_book_add("WING27")`
      sem erro e `WING27` ativo no Market Watch.
- [ ] **Canal de estado (SHM; ws só com WBL_CANAL=ws):** `/dev/shm/winbooklab`
      fresco (mtime < 15 s) e, no estado publicado, `coleta.tick_ok = true`,
      `book_ok = true`, `erros = []`, `idade_tick_s`/`idade_book_s` baixos,
      `n_tick`/`n_snap` subindo, `lat_p95` saudável e `volPorSegundo`
      populado. (Leitura JSON via `WBL_CANAL=ws` em `ws://127.0.0.1:8765` se
      necessário; no canal shm, inspecionar o arquivo/snapshot.)
- [ ] **Fuso:** `offset_mt5` medido (histórico ~2 h UTC vs. BRT; o atraso de
      3 h absolutas é esperado para o servidor MT5) sem travar a fita.
- [ ] **Conexões RPyC `:18812`** com a coleta rodando:
      `ss -tn | grep ':18812' | wc -l` — estável na casa de 4, sem crescer.

## 3. Auditoria de banco (após 11h00 e/ou após 18h25 BRT) — `bash research/validacao_wing27_20261228.sh fim`
- [ ] **Zero contaminação:** `SELECT symbol, count(*) FROM tick|book WHERE ts::date='2026-12-28' GROUP BY 1`
      — `WINZ26 = 0`, só `WING27` (tabela tem coluna `symbol`).
- [ ] **Agressão (`flags`):** `%` de `flags_tick & 96` — `sem_lado ≈ 0%`,
      `neutro (96)` ~1–2%, `válido (>98%)` (saída de
      `scripts/saude_semanal_coleta.py --dias 2026-12-28`).
- [ ] **Book L2:** 20 linhas por snapshot (`BID 0..9`, `ASK 10..19`), taxa útil
      ~9,2–9,98 snaps/s fora de gaps (`snaps_20_pct` ~100%).
- [ ] **Gaps e integridade:** gaps `> 3,0 s` (n, soma, bilateral vs. unilateral);
      `ts_mono = True`; `rtt_ponte_ns > 0` e `t_commit_ns > 0` em ~100%;
      `resets` (`t_recv_ns` quedas); `max(tick.ts) − max(book.ts) ≤ 0,25 s`;
      **delta** de `MT5 ocupado` vs. baseline das 08h45.

## 4. Veredito (1 linha)
**PRONTO para contagem oficial em 04/01/2027** ou **CORRIGIR antes de 04/01**
(nomear a trava que falhou; 29–30/12 e o recesso 31/12–03/01 para ajustar).
