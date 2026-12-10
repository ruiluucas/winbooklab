

import { useEffect, useRef, useState } from 'react';
import type { Candle } from '../nucleo/candles';
import type { Comando } from '../nucleo/operacao';

export interface Sessao {
  dia: string;
  linhas: number;
}

const paraCandles = (bruto: number[][]): Candle[] =>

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

    void ativo;
    pediu.current = true;
    setEstado('carregando');

    let pedidoCandles = false;

    const sair = registrarAck((m) => {
      if (m.cmd !== 'historico') return;

      if (!m.ok) {

        setEstado('erro');
        setMsg(String(m.msg ?? 'historico indisponivel'));
        return;
      }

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

      const bruto = (m.candles ?? []) as number[][];
      if (!bruto.length) { setEstado('vazio'); setMsg('sem candle no periodo'); return; }
      setCandles(paraCandles(bruto));
      setEstado('ok');
      setMsg(`${bruto.length} candles · ${m.de ?? ''} → ${m.ate ?? ''}`);
    });

    enviar({ cmd: 'historico', alvo: 'sessoes' } as Comando);
    return sair;

  }, [conectado]);

  return { candles, sessoes, estado, msg };
}
