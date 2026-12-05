// useHistorico — carrega o passado do banco ANTES do primeiro candle ao vivo.
//
// O PROBLEMA QUE ISSO RESOLVE
//   O app só sabia desenhar o que chegava pelo WebSocket. Abria a tela e o
//   gráfico nascia vazio, mesmo com 3,3 milhões de linhas de book gravadas: o
//   operador via "a partir do momento 0 em que eu abro ele".
//
// COMO
//   Ao abrir a conexão, pede `{cmd:"historico", alvo:"candles"}`. O core lê o
//   Postgres e devolve candles prontos. O app continua sem `pg`, sem DSN e sem
//   acesso ao banco — quem conversa com o banco é o core.
//
// ESCOLHA DO DIA
//   Pede primeiro `alvo:"sessoes"` para saber quais dias têm dado de verdade
//   (um dia com 100 linhas é coletor que caiu, não sessão) e carrega o mais
//   recente que tenha volume. Assim o gráfico abre com a última sessão útil,
//   não com um buraco.
import { useEffect, useRef, useState } from 'react';
import type { Candle } from '../nucleo/candles';
import type { Comando } from '../nucleo/operacao';

export interface Sessao {
  dia: string;
  linhas: number;
}

/**
 * Converte [t, o, h, l, c] do core para o formato do gráfico.
 *
 * DE ONDE VEM ESTE OHLC — e por que não é o mesmo caminho do ao vivo
 *   O core monta estes candles no SQL (`historico.py`): agrupa o `book` por
 *   segundo, tira `max(preco) WHERE lado=2` como bid e `min(preco) WHERE
 *   lado=1` como ask, e faz `(bid+ask)/2`. Ou seja: mid derivado do LIVRO.
 *
 *   O candle ao vivo (`store/analise.ts`) usa `e.mid`, que o core calcula no
 *   snapshot do momento. Os dois são mid — mas um vem da agregação dos 10
 *   níveis do book e o outro do mid do frame. NÃO são provadamente idênticos,
 *   e este código não afirma que sejam: se divergirem, a emenda entre passado
 *   e ao vivo aparece como degrau no gráfico.
 *
 *   Por isso os `mid*` são preenchidos aqui como CÓPIA do que veio — sem
 *   recalcular nada. Se algum dia o core mandar `last` junto, o índice novo
 *   entra em `open/high/low/close` e estes `mid*` continuam guardando o mid
 *   do SQL, que é o que este array realmente traz.
 */
const paraCandles = (bruto: number[][]): Candle[] =>
  // O histórico do core traz [t, o, h, l, c] — SEM volume. `null` declara
  // "não sei", e o gráfico mostra buraco em vez de barra inventada. Se um
  // dia o core mandar [t,o,h,l,c,v], o índice 5 entra aqui.
  bruto.map(([time, open, high, low, close, v]) => ({
    time, open, high, low, close,
    midOpen: open, midHigh: high, midLow: low, midClose: close,
    volume: typeof v === 'number' ? v : null,
    nTicks: 0,
  }));

export function useHistorico(
  enviar: ((cmd: Comando) => boolean) | undefined,
  registrarAck: ((fn: (m: Record<string, unknown>) => void) => () => void) | undefined,
  conectado: boolean,
  ativo: boolean,
) {
  const [candles, setCandles] = useState<Candle[]>([]);
  const [sessoes, setSessoes] = useState<Sessao[]>([]);
  const [estado, setEstado] = useState<'ocioso' | 'carregando' | 'ok' | 'vazio' | 'erro'>('ocioso');
  const [msg, setMsg] = useState('');
  const pediu = useRef(false);

  useEffect(() => {
    if (!conectado || !enviar || !registrarAck) return;
    if (pediu.current) return;
    // O passado independe de a operação estar ligada: pede de qualquer forma.
    // `ativo` entra só no log para separar "abriu o app" de "ligou a operação".
    void ativo;
    pediu.current = true;
    setEstado('carregando');

    let pedidoCandles = false;

    const sair = registrarAck((m) => {
      if (m.cmd !== 'historico') return;

      if (!m.ok) {
        // Sem banco: não é falha fatal, o gráfico segue só com o ao vivo.
        setEstado('erro');
        setMsg(String(m.msg ?? 'historico indisponivel'));
        return;
      }

      // Resposta 1: lista de sessões. Escolhe a mais recente e pede os candles.
      if (Array.isArray(m.dias)) {
        const lista = (m.dias as Sessao[]).filter((d) => d.linhas > 1000);
        setSessoes(lista);
        if (!lista.length) { setEstado('vazio'); setMsg('nenhuma sessao gravada'); return; }
        if (!pedidoCandles) {
          pedidoCandles = true;
          enviar({ cmd: 'historico', alvo: 'candles', dia: lista[0].dia, balde: 60 } as Comando);
        }
        return;
      }

      // Resposta 2: os candles.
      const bruto = (m.candles ?? []) as number[][];
      if (!bruto.length) { setEstado('vazio'); setMsg('sem candle no periodo'); return; }
      setCandles(paraCandles(bruto));
      setEstado('ok');
      setMsg(`${bruto.length} candles · ${m.de ?? ''} → ${m.ate ?? ''}`);
    });

    enviar({ cmd: 'historico', alvo: 'sessoes' } as Comando);
    return sair;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conectado]);

  return { candles, sessoes, estado, msg };
}
