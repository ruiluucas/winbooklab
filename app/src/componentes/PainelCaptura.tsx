// PainelCaptura — "estou capturando?" respondido com número, não com cor.
//
// POR QUE ELE EXISTE
//   Em 23/11/2026 o tick ficou 3 dias morto (fuso do servidor MT5: o cursor
//   pedia um segundo no futuro e recebia 0 negócios). O book continuava
//   gravando, o preço andava na tela, tudo parecia saudável — e nenhum dia de
//   dado foi salvo. O app não mostrava nada sobre a captura.
//
//   O frame do WebSocket JÁ trazia `coleta` e `arquivo` desde a Fase 1. O
//   front simplesmente não os lia: `EstadoWS` não tinha os campos e o
//   normalizador descartava os dois. Este painel fecha esse buraco.
//
// O QUE IMPORTA LER
//   n_tick     > 0 e subindo. ZERO com book subindo = tick morto (o bug).
//   n_reconexao 0 é o normal; subindo = ponte instável.
//   lat_p95    ~a latência que o operador sente. Acima de 500 ms, o dado
//              chega tarde para leitura de fluxo.
//   buffer     0 é o normal (flusha a cada lote). Preso em >0 = gravador parado.
//   erro       o caso que trava tudo em silêncio: dado chega, não grava.
//
// SEM ESTADO PRÓPRIO: lê do store por `useMercado('status')`, que já tem
// throttle. Não abre assinatura nova no WebSocket.
import { useMercado } from '../hooks/useMercado';
import type { Arquivo, Coleta } from '../nucleo/tipos';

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

/** Linha de contador com bolinha de saúde. */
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

/** Veredito em uma linha — a primeira coisa que o olho precisa achar. */
function veredito(c: Coleta, a: Arquivo | null): { txt: string; saude: Saude } {
  if (a?.erro) return { txt: `GRAVADOR COM ERRO — ${a.erro}`, saude: 'parado' };
  // SAÚDE POR FLUXO TEM PRECEDÊNCIA sobre os contadores.
  // `n_tick` é acumulador: congela quando a thread morre, e congelar parece
  // saudável. `tick_ok` é derivado da IDADE do último dado — em 23/11 o tick
  // parou às 10:04 e o contador ficou em 130.520, mudo, por 20 minutos.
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
  // Core antigo (sem os booleanos): cai no critério de contador.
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
  const dados = useMercado('status', (s) => ({
    c: s.atual?.coleta ?? null,
    a: s.atual?.arquivo ?? null,
    semDadoS: s.atual?.semDadoS ?? null,
  }));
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
      {/* ---------- veredito ---------- */}
      <div className="flex items-center gap-2 pb-1">
        <span className={`h-2 w-2 shrink-0 rounded-full ${PONTO[v.saude]}`} />
        <span className={`font-mono font-bold ${COR[v.saude]}`} data-testid="captura-veredito">
          {v.txt}
        </span>
        <span className="text-panel-dim" data-testid="captura-uptime">{fmtS(c.uptime)}</span>
      </div>

      {/* ---------- o que chega ---------- */}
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

      {/* ---------- latência ---------- */}
      <Linha
        rotulo="Latência p95"
        valor={`${fmtN(c.lat_p95)} ms`}
        saude={c.lat_p95 > 500 ? 'atencao' : 'ok'}
        dica="Percentil 95 da latência de chegada. Acima de 500 ms o dado chega tarde para leitura de fluxo."
        testid="captura-lat"
      />

      {/* ---------- o que grava ---------- */}
      <div className="mt-1 border-t border-panel-line pt-1">
        <div className="flex items-center gap-2">
          <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${a?.conectado ? PONTO.ok : PONTO.parado}`} />
          <span className="text-panel-dim w-20">Gravado</span>
          <span className="font-mono" data-testid="captura-gravado">{fmtN(totalGravado)}</span>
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
        {/* Últimos erros do COLETOR (reconexão, ponte, laço). Sem isto o
            operador vê "TICK MORTO" e não sabe por quê. */}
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
