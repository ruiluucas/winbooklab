

import { useMercado } from '../hooks/useMercado';
import type { Arquivo, Coleta } from '../nucleo/tipos';
import type { MercadoState } from '../store/mercado';

const selCaptura = (s: MercadoState) => ({
  c: s.atual?.coleta ?? null,
  a: s.atual?.arquivo ?? null,
  semDadoS: s.atual?.semDadoS ?? null,
});

const fmtN = (v: number | null | undefined) =>
  v === null || v === undefined ? '--' : Math.round(v).toLocaleString('pt-BR');

const fmtS = (v: number | null | undefined) => {
  if (v === null || v === undefined) return '--';
  if (v < 120) return `${v.toFixed(0)}s`;
  const h = Math.floor(v / 3600);
  const m = Math.floor((v % 3600) / 60);
  return h > 0 ? `${h}h${String(m).padStart(2, '0')}` : `${m}min`;
};

type Saude = 'ok' | 'atencao' | 'parado';

const COR: Record<Saude, string> = {
  ok: 'text-emerald-400',
  atencao: 'text-amber-400',
  parado: 'text-rose-400',
};

const PONTO: Record<Saude, string> = {
  ok: 'bg-emerald-500',
  atencao: 'bg-amber-500',
  parado: 'bg-rose-500',
};

function Linha({
  rotulo, valor, saude, dica, testid,
}: {
  rotulo: string;
  valor: string;
  saude: Saude;
  dica: string;
  testid: string;
}) {
  return (
    <div className="flex items-center gap-2" title={dica}>
      <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${PONTO[saude]}`} />
      <span className="w-20 text-panel-dim">{rotulo}</span>
      <span className={`font-mono ${COR[saude]}`} data-testid={testid}>{valor}</span>
    </div>
  );
}

function veredito(c: Coleta, a: Arquivo | null): { txt: string; saude: Saude } {
  if (a?.erro) return { txt: `GRAVADOR COM ERRO — ${a.erro}`, saude: 'parado' };

  if (c.tick_ok === false && c.book_ok === false) {
    return { txt: 'NADA CHEGANDO', saude: 'parado' };
  }
  if (c.tick_ok === false) {
    const s = c.idade_tick_s;
    return {
      txt: `BOOK OK / TICK MORTO${s != null ? ` (${Math.round(s)}s)` : ''}`,
      saude: 'parado',
    };
  }
  if (c.book_ok === false) {
    const s = c.idade_book_s;
    return {
      txt: `TICK OK / BOOK MORTO${s != null ? ` (${Math.round(s)}s)` : ''}`,
      saude: 'parado',
    };
  }

  if (c.n_tick === 0 && c.n_snap === 0) return { txt: 'NADA CHEGANDO', saude: 'parado' };
  if (c.n_tick === 0) return { txt: 'BOOK OK / TICK MORTO', saude: 'parado' };
  if (c.n_snap === 0) return { txt: 'TICK OK / BOOK MORTO', saude: 'parado' };
  if (a && !a.conectado) return { txt: 'GRAVADOR DESCONECTADO', saude: 'parado' };
  if (a && a.buffer > 500) return { txt: 'BUFFER ACUMULANDO', saude: 'atencao' };
  if (c.lat_p95 > 500) return { txt: 'CAPTURANDO — LATÊNCIA ALTA', saude: 'atencao' };
  if (c.n_reconexao > 0) return { txt: 'CAPTURANDO — COM RECONEXÃO', saude: 'atencao' };
  return { txt: 'CAPTURANDO', saude: 'ok' };
}

export function PainelCaptura() {
  const dados = useMercado('status', selCaptura);
  const c = dados.c;
  const a = dados.a;

  if (!c) {
    return (
      <div className="p-2 text-[11px] text-panel-dim" data-testid="captura-vazio">
        captura indisponível — o core não está publicando contadores
      </div>
    );
  }

  const v = veredito(c, a);
  const g = a?.gravados ?? {};
  const totalGravado = Object.values(g).reduce((s, n) => s + n, 0);

  return (
    <div className="flex flex-col gap-1 p-2 text-[11px]" data-testid="captura-painel">
      {}
      <div className="flex items-center gap-2 pb-1">
        <span className={`h-2 w-2 shrink-0 rounded-full ${PONTO[v.saude]}`} />
        <span className={`font-mono font-bold ${COR[v.saude]}`} data-testid="captura-veredito">
          {v.txt}
        </span>
        <span className="text-panel-dim" data-testid="captura-uptime">{fmtS(c.uptime)}</span>
      </div>

      {}
      <Linha
        rotulo="Book"
        valor={fmtN(c.n_snap)}
        saude={c.n_snap > 0 ? 'ok' : 'parado'}
        dica="Snapshots de book recebidos desde o boot do core."
        testid="captura-snap"
      />
      <Linha
        rotulo="Negócios"
        valor={fmtN(c.n_tick)}
        saude={c.n_tick > 0 ? 'ok' : 'parado'}
        dica="Ticks de negócio desde o boot. Zero com book subindo = fita do MT5 não respondeu (bug de fuso, 23/11)."
        testid="captura-tick"
      />
      <Linha
        rotulo="Reconexão"
        valor={fmtN(c.n_reconexao)}
        saude={c.n_reconexao === 0 ? 'ok' : 'atencao'}
        dica="Quantas vezes o coletor recomeçou. Subindo = ponte instável."
        testid="captura-reconexao"
      />

      {}
      <Linha
        rotulo="Latência p95"
        valor={`${fmtN(c.lat_p95)} ms`}
        saude={c.lat_p95 > 500 ? 'atencao' : 'ok'}
        dica="Percentil 95 da latência de chegada. Acima de 500 ms o dado chega tarde para leitura de fluxo."
        testid="captura-lat"
      />

      {}
      <div className="mt-1 border-t border-panel-line pt-1">
        <div className="flex items-center gap-2">
          <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${a?.conectado ? PONTO.ok : PONTO.parado}`} />
          <span className="text-panel-dim w-20">Gravado</span>
          <span className="font-mono" data-testid="captura-gravado">
            {a ? fmtN(totalGravado) : '--'}
          </span>
          <span className="text-panel-dim text-[10px]" data-testid="captura-por-tabela">
            {Object.entries(g)
              .filter(([, n]) => n > 0)
              .map(([k, n]) => `${k}:${n}`)
              .join(' ')}
          </span>
        </div>
        <Linha
          rotulo="Buffer"
          valor={fmtN(a?.buffer)}
          saude={(a?.buffer ?? 0) > 500 ? 'atencao' : 'ok'}
          dica="Linhas esperando flush. Preso acima de 500 = gravador parado."
          testid="captura-buffer"
        />
        <Linha
          rotulo="Descartados"
          valor={fmtN(a?.descartados)}
          saude={(a?.descartados ?? 0) > 0 ? 'atencao' : 'ok'}
          dica="Dado recebido que não pôde ser gravado. Qualquer valor > 0 pede explicação."
          testid="captura-descartados"
        />
        {a?.erro && (
          <div className="mt-1 rounded bg-rose-500/20 px-1 py-0.5 text-[10px] text-rose-300" data-testid="captura-erro">
            {a.erro}
          </div>
        )}
        {}
        {c.erros && c.erros.length > 0 && (
          <div className="mt-1 space-y-0.5" data-testid="captura-erros-coletor">
            {c.erros.slice(-2).map((e, i) => (
              <div key={i} className="truncate rounded bg-amber-500/15 px-1 py-0.5 text-[10px] text-amber-300" title={e}>
                {e}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
