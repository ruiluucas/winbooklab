// FaixaAviso.tsx — diz QUAL elo caiu, não só "desconectado".
//
// POR QUE ISTO EXISTE (regressão que a migração quase levou)
//   "o app está desconectado" é uma frase que esconde dois problemas
//   diferentes: o WebSocket com o core, e a ponte do core com o MT5. O app
//   vanilla mostrava a diferença numa faixa; o React portou os painéis e
//   esqueceu esta. Sem ela, core no ar + MT5 fora parece "app sem conexão" e o
//   operador vai caçar o problema no lugar errado.
//
// REGRA
//   - tudo em ordem -> faixa some (hidden)
//   - ponte fora    -> "MT5: sem leitura" + motivo, e o core segue conectado
//   - WS fora       -> "core desconectado" + BOTÃO PARA TROCAR O ENDEREÇO
//
// O botão não é enfeite: o app persiste o último `ws` e reconecta nele. Quando
// esse endereço deixa de existir (mock em porta efêmera, container em outra
// porta), o usuário via "tentando de novo" para sempre, sem caminho de volta na
// tela. O modal de configurações é esse caminho.
import { BellRing, RefreshCw, TriangleAlert, Unplug } from 'lucide-react';
import { useMercado } from '../hooks/useMercado';
import { useConexao } from '../store/conexao';
import type { MercadoState } from '../store/mercado';

interface Aviso {
  oculto: boolean;
  texto: string;
  ruim: boolean;
  /**
   * Ícone e tom visual (04/12/2026). `ruim` já existia e é o que os testes
   * usam; `tom` só o desdobra em três leituras que o operador precisa
   * distinguir de relance:
   *
   *   `bad`  — caiu e NÃO volta sozinho (core desconectado, MT5 sem leitura)
   *   `warn` — degradado ou transitório (conectando, mercado sem dado)
   *   `ok`   — silencioso (a faixa está oculta)
   */
  tom?: 'bad' | 'warn' | 'ok';
  icone?: 'pluge' | 'carga' | 'alerta' | 'sino';
}

/**
 * Deriva a faixa do estado do push: puro, testável sem DOM.
 *
 * `semDadoS` = segundos desde o último snapshot do book (o core manda).
 * É a diferença entre "ligado e lendo" e "ligado mas o mercado parou".
 */
export function derivarAviso(
  conexao: string,
  ponte: boolean,
  ponteErro: string | null,
  url = '',
  semDadoS: number | null = null,
): Aviso {
  if (conexao === 'desconectado') {
    const onde = url ? ` (${url})` : '';
    return { oculto: false, texto: `core desconectado${onde} — tentando de novo`,
             ruim: true, tom: 'bad', icone: 'pluge' };
  }
  if (conexao === 'conectando') {
    return { oculto: false, texto: 'conectando ao core…', ruim: false,
             tom: 'warn', icone: 'carga' };
  }
  if (!ponte) {
    // Aqui está o ponto: o core está no ar, quem não está é o MT5.
    const motivo = ponteErro ? ` — ${ponteErro}` : '';
    return { oculto: false,
             texto: `MT5: sem leitura${motivo} · core conectando normalmente`,
             ruim: true, tom: 'bad', icone: 'alerta' };
  }
  // PONTE LIGADA, MAS O DADO PAROU.
  // Medido em 19/11 com o mercado fechado: `ponte=true`, `mid` congelado e o
  // book a 0 snapshot/s. A faixa ficava oculta e a tela dizia tudo verde — o
  // operador olhava um preço de 3 min atrás achando que era o atual.
  // Limiar de 20 s: o push é de 100 ms e o snapshot de ~100 ms; 20 s sem nada
  // é 200 frames perdidos, não é ruído de rede.
  if (semDadoS !== null && semDadoS >= 20) {
    const m = semDadoS >= 90 ? `${Math.round(semDadoS / 60)} min` : `${Math.round(semDadoS)} s`;
    const fechado = semDadoS >= 300;
    return {
      oculto: false,
      texto: fechado
        ? `mercado sem dado há ${m} · provável fechamento; religa sozinho na abertura`
        : `sem dado do book há ${m} · ponte ligada, aguardando o mercado`,
      ruim: !fechado,
      tom: fechado ? 'warn' : 'warn',
      icone: 'sino',
    };
  }
  return { oculto: true, texto: '', ruim: false, tom: 'ok' };
}

const selPonte = (s: MercadoState) => ({
  ponte: s.atual ? s.atual.ponte : false,
  erro: s.atual ? s.atual.ponteErro : null,
  semDado: s.atual ? s.atual.semDadoS : null,
});

export function FaixaAviso({ onConfig, onRestaurar }: {
  onConfig: () => void;
  /** Descarta a URL salva e volta ao padrão. */
  onRestaurar: () => void;
}) {
  const conexao = useConexao((s) => s.estado);
  const url = useConexao((s) => s.url);
  const { ponte, erro, semDado } = useMercado('status', selPonte);
  const a = derivarAviso(conexao, ponte, erro, url, semDado);
  const semCore = conexao === 'desconectado';

  return (
    <div
      id="aviso-ws"
      hidden={a.oculto}
      role="status"
      aria-live="polite"
      className={`flex items-center gap-2 border-b px-4 py-1 text-[11px] ${
        a.ruim ? 'border-bad/30 bg-bad/10 text-bad' : 'border-panel-border bg-panel2 text-panel-dim'
      }`}
    >
      {/* ÍCONE no lugar da bolinha (04/12/2026): a bolinha dizia "tem algo",
          não QUAL elo. O ícone identifica o culpado de relance:
            plugue partido  -> WS com o core
            triângulo       -> ponte com o MT5
            sino            -> ponte OK, dado parado
            seta circular   -> reconectando */}
      {(() => {
        const Icone = a.icone === 'pluge' ? Unplug
          : a.icone === 'alerta' ? TriangleAlert
            : a.icone === 'sino' ? BellRing
              : RefreshCw;
        return <Icone className="h-3.5 w-3.5 flex-none" strokeWidth={2} aria-hidden />;
      })()}
      <span id="aviso-txt">{a.texto}</span>
      {semCore && (
        <span className="ml-auto flex items-center gap-1.5">
          {/* Um clique: esquece a URL salva e volta para o padrão (8765). É o
              caminho de saída para QUALQUER endereço morto — inclusive os que o
              teste gravou no perfil antes de o smoke ganhar --user-data-dir
              próprio. Não adivinha: só descarta a configuração persistida. */}
          <button
            type="button"
            onClick={onRestaurar}
            className="rounded border border-current/40 px-2 py-[1px] text-[10.5px] font-semibold uppercase tracking-[.4px] hover:bg-white/10"
          >
            usar 8765
          </button>
          <button
            type="button"
            onClick={onConfig}
            className="rounded border border-current/40 px-2 py-[1px] text-[10.5px] font-semibold uppercase tracking-[.4px] hover:bg-white/10"
          >
            trocar endereço
          </button>
        </span>
      )}
    </div>
  );
}
