# Nota operacional — troca de símbolo para WING27 (24/12/2026)

**Motivo:** WINZ26 venceu em 16/12/2026. O símbolo vigente na B3 desde
17/12/2026 é **WING27**, com vencimento em **17/02/2027**.

## O que mudou

- `config.simbolo` (alias `WBL_SIMBOLO`) passa de `WINZ26` para `WING27`,
  e os defaults residuais (`SessaoA9`, `FonteMT5`, `GuardiaoRisco`,
  `historico`) seguem o mesmo valor.
- **Nada da lógica de captura foi alterado** (coletor, filtros, schema,
  gravação). É troca de default de config.

## Regra de blocos (não misturar contratos)

- Os **5 dias de WINZ26** (08, 09, 10, 11, 14/12/2026) **não validam nem se
  misturam** com WING27. Eles são base de desenho, não de validação.
- O bloco novo de **WING27** tem meta de **20–30 pregões**.
- **40–50 pregões** atravessam a rolagem para **WINJ27** em 17/02/2027 e
  exigirão **bloco novo separado** (não continuam o bloco WING27).
- Sessões atípicas (`28–30/12/2026` entre festas; `10/02/2027`, Quarta-feira
  de Cinzas, abertura às 13h) entram etiquetadas à parte, fora da regra de
  aceite (ver `pre_registro_H1.md` §Sessões atípicas).

## Antes da coleta de 28/12/2026

- `scripts/preflight.sh` (o nome `preflight_coleta.py` não existe no repo:
  é `.sh`) deve ser lido de novo no dia: as falhas esperadas no feriado são
  ponte MT5 offline (porta 18812) e, se o wbl-db estiver parado, o aviso de
  banco — o calendário também marca fim de semana/feriado.
- A janela comum e o `p70` de `beta_CKS` são recalculados só sobre WING27;
  nenhum número de WINZ26 entra.
