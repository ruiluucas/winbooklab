// PainelMicroestrutura — Volume Profile e fluxo de ordem ao vivo.
//
// O QUE ELE MOSTRA E POR QUÊ
//   POC/VAH/VAL   onde o volume se acumulou hoje. É estrutura, não sinal.
//   POC D-1       referência do pregão anterior; destacada enquanto
//                 `poc_d1_virgem` (o preço ainda não tocou nela hoje).
//   Microprice    preço justo ponderado pelo desequilíbrio do topo. Comparado
//                 ao mid em TICKS (não em pontos): 1 tick = 5 pts no WIN.
//   Book Skew     barra de -1 a +1 nos 5 níveis. Verde = fila de compra.
//   OFI 1s/5s     pressão de ordem (Cont/Kukanov/Stoikov).
//   Delta         compra agressiva menos venda na sessão.
//   Absorção/     badges. Ligam quando o detector acende — e o DADO diz que
//   Exaustão      absorção tem sinal CONTRA a agressão (ver
//                 docs/CALIBRACAO_MICROESTRUTURA.md): absorção de compra
//                 antecedeu queda de 10 pts em 5/15/30 s.
//
// SEM ESTADO PRÓPRIO: lê do store por `useMercado('status')`, que já tem
// throttle. Não abre assinatura nova no WebSocket.
import { useMercado } from '../hooks/useMercado';
import type { Microestrutura } from '../nucleo/tipos';

const TICK = 5;

const fmt = (v: number | null, d = 0) =>
  v === null || v === undefined ? '--' : v.toFixed(d);

/** Microprice em ticks em relação ao mid. Positivo = acima do mid. */
function microEmTicks(micro: Microestrutura, mid: number | null): string {
  if (micro.microprice === null || mid === null) return '--';
  const t = (micro.microprice - mid) / TICK;
  const sinal = t > 0 ? '+' : '';
  return `${sinal}${t.toFixed(1)}`;
}

/** Cor do OFI: verde comprador, vermelho vendedor, cinza neutro. */
function corOfi(v: number): string {
  if (v > 0) return 'text-emerald-400';
  if (v < 0) return 'text-rose-400';
  return 'text-panel-dim';
}

export function PainelMicroestrutura() {
  // `useMercado` exige o seletor: é ele que o throttle memoriza. Devolver
  // `estado.atual` inteiro seria pintar tudo a 1 Hz; aqui só o que o painel lê.
  const dados = useMercado('status', (s) => ({
    m: s.atual?.microestrutura ?? null,
    mid: s.atual?.mid ?? null,
  }));
  const m = dados.m;
  const mid = dados.mid;

  if (!m) {
    return (
      <div className="p-2 text-[11px] text-panel-dim" data-testid="micro-vazio">
        microestrutura indisponível
      </div>
    );
  }

  // skew em %, -1 -> 0%, 0 -> 50%, +1 -> 100%
  const skew = m.book_skew ?? 0;
  const pctBid = Math.round(((skew + 1) / 2) * 100);

  return (
    <div className="flex flex-col gap-1 p-2 text-[11px]" data-testid="micro-painel">
      {/* ---------- Volume Profile da sessão ---------- */}
      <div className="flex items-center gap-2">
        <span className="text-panel-dim w-16">POC</span>
        <span className="font-mono text-sky-400" data-testid="micro-poc">{fmt(m.poc)}</span>
        <span className="text-panel-dim">VAH</span>
        <span className="font-mono text-amber-400" data-testid="micro-vah">{fmt(m.vah)}</span>
        <span className="text-panel-dim">VAL</span>
        <span className="font-mono text-amber-400" data-testid="micro-val">{fmt(m.val)}</span>
      </div>

      {/* ---------- POC de D-1, destacado se intocado ---------- */}
      <div className="flex items-center gap-2">
        <span className="text-panel-dim w-16">POC D-1</span>
        <span
          className={m.poc_d1_virgem ? 'font-mono text-fuchsia-400 font-bold' : 'font-mono text-panel-dim'}
          data-testid="micro-poc-d1"
        >
          {fmt(m.poc_d1)}
        </span>
        {m.poc_d1_virgem && (
          <span
            className="rounded bg-fuchsia-500/20 px-1 text-[10px] text-fuchsia-300"
            data-testid="micro-virgem"
          >
            intocado
          </span>
        )}
      </div>

      {/* ---------- Microprice vs mid ---------- */}
      <div className="flex items-center gap-2">
        <span className="text-panel-dim w-16">Microprice</span>
        <span className="font-mono" data-testid="micro-microprice">
          {m.microprice === null ? '--' : m.microprice.toFixed(1)}
        </span>
        <span className="text-panel-dim" data-testid="micro-microprice-ticks">
          {microEmTicks(m, mid)} ticks
        </span>
      </div>

      {/* ---------- Book skew: barra bidirecional ---------- */}
      <div className="flex items-center gap-2">
        <span className="text-panel-dim w-16">Book skew</span>
        <div className="relative h-2 w-28 overflow-hidden rounded bg-panel-line">
          <div className="absolute left-0 top-0 h-full bg-emerald-500" style={{ width: `${pctBid}%` }} />
          <div className="absolute left-1/2 top-0 h-full w-px bg-panel-dim/60" />
        </div>
        <span className="font-mono" data-testid="micro-skew">{skew.toFixed(2)}</span>
      </div>

      {/* ---------- OFI ---------- */}
      <div className="flex items-center gap-3">
        <span className="text-panel-dim w-16">OFI</span>
        <span className={`font-mono ${corOfi(m.ofi_1s)}`} data-testid="micro-ofi1">
          1s {m.ofi_1s > 0 ? '+' : ''}{m.ofi_1s.toFixed(0)}
        </span>
        <span className={`font-mono ${corOfi(m.ofi_5s)}`} data-testid="micro-ofi5">
          5s {m.ofi_5s > 0 ? '+' : ''}{m.ofi_5s.toFixed(0)}
        </span>
      </div>

      {/* ---------- Delta da sessão ---------- */}
      <div className="flex items-center gap-2">
        <span className="text-panel-dim w-16">Delta</span>
        <span className={`font-mono ${corOfi(m.delta_total)}`} data-testid="micro-delta">
          {m.delta_total > 0 ? '+' : ''}{m.delta_total.toFixed(0)}
        </span>
      </div>

      {/* ---------- Detectores ----------
          O rótulo diz o que o dado mostrou: absorção de compra antecedeu
          QUEDA. Mostrar só "absorção de compra" faria o operador comprar
          contra a estatística medida. */}
      <div className="flex flex-wrap items-center gap-1 pt-1">
        {m.absorcao && (
          <span
            className={`rounded px-1 py-0.5 text-[10px] ${
              m.absorcao === 'compra'
                ? 'bg-rose-500/25 text-rose-300'
                : 'bg-emerald-500/25 text-emerald-300'
            }`}
            data-testid="micro-absorcao"
            title={
              m.absorcao === 'compra'
                ? 'Absorção de compra: agressão compradora não conseguiu subir. Medido: preço caiu ~10 pts depois.'
                : 'Absorção de venda: agressão vendedora não conseguiu descer. Medido: preço caiu ~10 pts depois.'
            }
          >
            absorção {m.absorcao} → {m.absorcao === 'compra' ? 'venda' : 'compra'}
          </span>
        )}
        {m.exaustao && (
          <span
            className="rounded bg-amber-500/25 px-1 py-0.5 text-[10px] text-amber-300"
            data-testid="micro-exaustao"
            title="Exaustão: fluxo caiu. Amostra pequena (n=11 em 3 dias) — não conclusivo."
          >
            exaustão {m.exaustao}
          </span>
        )}
        {!m.absorcao && !m.exaustao && (
          <span className="text-[10px] text-panel-dim" data-testid="micro-sem-alerta">
            sem alerta de fluxo
          </span>
        )}
      </div>
    </div>
  );
}
