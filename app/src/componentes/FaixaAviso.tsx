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
//   - WS fora       -> "core desconectado"
import { useMercado } from '../hooks/useMercado';
import { useConexao } from '../store/conexao';
import type { MercadoState } from '../store/mercado';

interface Aviso {
  oculto: boolean;
  texto: string;
  ruim: boolean;
}

/** Deriva a faixa do estado do push: puro, testável sem DOM. */
export function derivarAviso(conexao: string, ponte: boolean, ponteErro: string | null): Aviso {
  if (conexao === 'desconectado') {
    return { oculto: false, texto: 'core desconectado — tentando de novo', ruim: true };
  }
  if (conexao === 'conectando') {
    return { oculto: false, texto: 'conectando ao core…', ruim: false };
  }
  if (!ponte) {
    // Aqui está o ponto: o core está no ar, quem não está é o MT5.
    const motivo = ponteErro ? ` — ${ponteErro}` : '';
    return { oculto: false, texto: `MT5: sem leitura${motivo} · core conectando normalmente`, ruim: true };
  }
  return { oculto: true, texto: '', ruim: false };
}

const selPonte = (s: MercadoState) => ({
  ponte: s.atual ? s.atual.ponte : false,
  erro: s.atual ? s.atual.ponteErro : null,
});

export function FaixaAviso() {
  const conexao = useConexao((s) => s.estado);
  const { ponte, erro } = useMercado('status', selPonte);
  const a = derivarAviso(conexao, ponte, erro);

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
      <span className={`h-1.5 w-1.5 flex-none rounded-full ${a.ruim ? 'bg-bad' : 'bg-warn'}`} />
      <span id="aviso-txt">{a.texto}</span>
    </div>
  );
}
