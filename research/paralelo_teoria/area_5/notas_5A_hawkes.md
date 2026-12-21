# Notas 5A — Identificabilidade Hawkes (WINZ26, 5 dias)

## TL;DR
- **O piso beta=0.020 (commit d5e0575) era BORDA DE GRADE, não ótimo.**
  LL(beta) é estritamente crescente em [0.002 .. 0.5] nos 5 dias
  (monotone=True, probe_monotone=True até beta=10). beta_hat = 0.5 (borda
  superior) em 5/5.
- **Trade-off n(beta) vs mu(beta)**: subir beta leva n de ~0.02 a 0.85–0.995
  e derruba mu(t) por 3.7x–23.5x. O likelihood troca baseline sazonal por
  ramificação — beta não é identificável com kernel exponencial.
- **K=3 exponenciais** ajusta lei de potência com inclinação log ~ -0.85 a
  -0.92 (Phi ~ 1/t^{1.85..1.92}); LL um pouco abaixo da exponencial única na
  borda (K3 perde por ter 1 dof efetivo a menos atingindo a borda).
- **Inibição (phi_ij < 0)**: ΔLL = 0.0 nos 5 dias — o ótimo não-restrito já
  tem todos phi_ij >= 0; parede passiva NÃO trava agressão (na parameterização
  Hawkes bivariada do tick).
- **Temporal**: n já está elevado ANTES dos bursts (corr_prev 0.54–0.78), mas
  MUITO mais durante (corr_dur 0.93–0.97; ratio_prev 1.9–2.3, ratio_dur
  1.9–2.7). Intensidade prediz modestamente; domina a coincidência.

## Arquivos
- `a5a_hawkes_identificabilidade.py` — estimador (numba; sem scipy).
- `hawkes_core.py` — núcleo numba (branch_and_nll, branch_only,
  lambda_series, baseline_mle_binned, make_csr).
- `a5a_results.json` — perfil completo LL(beta), n(beta), mu(beta) 5 dias.
- `../manifest_5A.jsonl` — 20 linhas (4 testes x 5 dias).

## Metodologia
- Janela comum 09:52:38–14:41:57 (SOD 35558.1..52917.9), eventos com
  lado_valido != 0, gaps recomputados em ticks (dt > 3.0 s) — 3–4 maiores
  segmentos livres de gap por dia (cobertura impressa).
- Baseline mu(t): 24 bins por segmento, MLE por bisseção (convexa dado phi).
- Perfil em beta: busca global 1-D no raio de ramificação (n em [0.05,0.97])
  + ascensão por coordenadas nas 4 entradas de phi.
- 5 dias impressos separados; G=3–4 segmentos por dia.

## Caveats
- beta_hat na borda superior (0.5) → o dado só diz "memória curta";
  a exponencial não identifica o timescale. O probe até beta=10 continua a
  subir (cairia em kernel instantâneo). Sem hipótese estrutural nova, não
  é um estimando útil — reportar como NÃO-IDENTIFICADO.
- K=3 e inibição rodados na mesma janela/segmentos para LL comparável
  (K3 usa 4 segmentos).
