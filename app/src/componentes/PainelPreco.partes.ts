// PainelPreco.partes — as decisões do painel que não dependem de canvas.
//
// Separado para poder testar sem montar o gráfico: o `PainelPreco` em si
// precisa de `lightweight-charts` e de um div com tamanho.
import type { Candle } from '../nucleo/candles';

/**
 * Há volume conhecido na série desenhada?
 *
 * O DEFEITO (05/12/2026 — "fica mostrando vol: indisponível")
 *   O painel decidia olhando `passado` — o histórico vindo do BANCO, no
 *   formato [t,o,h,l,c], SEM volume. Então era 100% `null` e a legenda dizia
 *   "indisponível" para sempre, mesmo com o core mandando 297 buckets e o
 *   candle ao vivo valendo 27 contratos (medido no app real).
 *
 *   O dado que existe está em `candles` (histórico + ao vivo fundidos), que é
 *   o que o gráfico desenha. Olhar a fonte errada dava o aviso errado.
 *
 * `null` = não sei; `0` = nenhum negócio no balde (informação, não ausência).
 * Os dois são diferentes e esse é o ponto de a função existir.
 */
export function temVolumeDesenhavel(
  lista: readonly Pick<Candle, 'volume'>[],
): boolean {
  return lista.some((c) => c.volume !== null && c.volume !== undefined);
}
