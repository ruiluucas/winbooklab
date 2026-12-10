

import { useCallback, useEffect, useRef, useState } from 'react';
import type { Bloco, Coluna, Indice, TradeA9 } from '../componentes/Replay.tipos';

declare global {
  interface Window {
    replay?: {
      dias: () => Promise<{ ok: boolean; dias: string[] }>;
      ler: (dia: string, arquivo: string) => Promise<{ ok: boolean; dados?: unknown; erro?: string }>;
    };
  }
}

async function lerJson(dia: string, arquivo: string): Promise<unknown> {
  if (window.replay) {
    const r = await window.replay.ler(dia, arquivo);
    if (!r.ok) throw new Error(r.erro || 'falha ao ler');
    return r.dados;
  }

  const candidatos = [
    `./data/replay/${dia}/${arquivo}`,
    `../data/replay/${dia}/${arquivo}`,
  ];
  let ultimoErro = '';
  for (const c of candidatos) {
    try {
      const resp = await fetch(c);
      if (resp.ok) return resp.json();
      ultimoErro = `${resp.status} em ${c}`;
    } catch (e) {
      ultimoErro = String(e instanceof Error ? e.message : e);
    }
  }
  throw new Error(ultimoErro || 'nao achei o arquivo');
}

export interface EstadoReplay {
  dias: string[];
  dia: string | null;
  indice: Indice | null;
  bloco: Bloco | null;
  colunas: Coluna[];
  trades: TradeA9[];
  carregando: boolean;
  erro: string | null;
}

export function useReplay() {
  const [dias, setDias] = useState<string[]>([]);
  const [dia, setDia] = useState<string | null>(null);
  const [indice, setIndice] = useState<Indice | null>(null);
  const [bloco, setBloco] = useState<Bloco | null>(null);
  const [colunas, setColunas] = useState<Coluna[]>([]);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const cache = useRef(new Map<string, Coluna[]>());

  useEffect(() => {
    (async () => {
      try {
        if (window.replay) {
          const r = await window.replay.dias();
          setDias(r.dias ?? []);
        } else {

          for (const c of ['./data/replay/dias.json', '../data/replay/dias.json']) {
            try {
              const resp = await fetch(c);
              if (resp.ok) {
                const j = (await resp.json()) as { dias?: string[] };
                setDias(j.dias ?? []);
                return;
              }
            } catch {  }
          }
          setDias(['20261116', '20261117', '20261118']);
        }
      } catch {
        setDias([]);
      }
    })();
  }, []);

  const seq = useRef(0);

  const abrirDia = useCallback(async (d: string) => {
    seq.current += 1;
    setCarregando(true);
    setErro(null);
    setBloco(null);
    setColunas([]);
    try {
      const idx = (await lerJson(d, 'indice.json')) as Indice;
      setDia(d);
      setIndice(idx);

      const primeiro = idx.blocos.find((b) => b.colunas > 0);
      if (primeiro) {
        const cols = (await lerJson(d, primeiro.arquivo)) as Coluna[];
        cache.current.set(`${d}/${primeiro.arquivo}`, cols);
        setBloco(primeiro);
        setColunas(cols);
      }
    } catch (e) {
      setErro(String(e instanceof Error ? e.message : e));
    } finally {
      setCarregando(false);
    }
  }, []);

  const abrirBloco = useCallback(async (b: Bloco) => {
    if (!dia) return;
    const chave = `${dia}/${b.arquivo}`;
    const emCache = cache.current.get(chave);
    if (emCache) {

      seq.current += 1;
      setBloco(b);
      setColunas(emCache);
      return;
    }

    const meu = ++seq.current;
    setCarregando(true);
    setErro(null);
    try {
      const cols = (await lerJson(dia, b.arquivo)) as Coluna[];
      cache.current.set(chave, cols);
      if (meu !== seq.current) return;
      setBloco(b);
      setColunas(cols);
    } catch (e) {
      setErro(String(e instanceof Error ? e.message : e));
    } finally {
      setCarregando(false);
    }
  }, [dia]);

  const anterior = useCallback(() => {
    if (!indice || !bloco) return;
    const i = indice.blocos.indexOf(bloco);
    if (i > 0) void abrirBloco(indice.blocos[i - 1]);
  }, [indice, bloco, abrirBloco]);

  const proximo = useCallback(() => {
    if (!indice || !bloco) return;
    const i = indice.blocos.indexOf(bloco);
    if (i >= 0 && i < indice.blocos.length - 1) void abrirBloco(indice.blocos[i + 1]);
  }, [indice, bloco, abrirBloco]);

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (e.key === 'ArrowLeft') anterior();
      else if (e.key === 'ArrowRight') proximo();
    };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, [anterior, proximo]);

  return {
    dias, dia, indice, bloco, colunas,
    trades: (indice?.trades ?? []) as TradeA9[],
    refDia: indice?.refDia ?? null,
    perfilDev: indice?.perfilDev ?? [],
    carregando, erro,
    abrirDia, abrirBloco, anterior, proximo,
  };
}
