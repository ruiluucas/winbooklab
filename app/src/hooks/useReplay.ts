// useReplay — carrega um dia de replay do disco, em blocos.
//
// Duas vias, mesma interface:
//   1. Electron  -> `window.replay.ler(dia, arquivo)` (IPC restrito)
//   2. Browser   -> `fetch('./data/replay/<dia>/<arquivo>')` (vite dev)
//
// Por que blocos e não o dia inteiro: um dia tem 830 mil linhas de book. O
// índice é pequeno (lista de blocos + trades + VP) e carrega na hora; o bloco
// (~30 min, 3-15 mil células) só é buscado quando escolhido. Medido: 9 blocos
// de 76-610 KB por dia — cabe folgado.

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
  // Browser dev: o caminho depende de onde a página está servida.
  //   vite dev   -> página em `/`         -> `./data/replay/…`
  //   preview    -> página em `/dist/`    -> `./data/replay/…` (plugin copia)
  //   http.server-> página em `/dist/`    -> `../data/replay/…`
  // Tenta os dois em vez de adivinhar: um 404 custa menos que uma tela vazia.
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

  // lista os dias na montagem
  useEffect(() => {
    (async () => {
      try {
        if (window.replay) {
          const r = await window.replay.dias();
          setDias(r.dias ?? []);
        } else {
          // no browser não há listagem de diretório: tenta os dois caminhos
          for (const c of ['./data/replay/dias.json', '../data/replay/dias.json']) {
            try {
              const resp = await fetch(c);
              if (resp.ok) {
                const j = (await resp.json()) as { dias?: string[] };
                setDias(j.dias ?? []);
                return;
              }
            } catch { /* tenta o próximo */ }
          }
          setDias(['20261116', '20261117', '20261118']);
        }
      } catch {
        setDias([]);
      }
    })();
  }, []);

  /** Contador monotônico de requisições. Só a mais recente pinta. */
  const seq = useRef(0);

  const abrirDia = useCallback(async (d: string) => {
    seq.current += 1;   // trocar de dia invalida qualquer bloco em voo
    setCarregando(true);
    setErro(null);
    setBloco(null);
    setColunas([]);
    try {
      const idx = (await lerJson(d, 'indice.json')) as Indice;
      setDia(d);
      setIndice(idx);
      // abre no primeiro bloco com dado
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
      // Mesmo no cache: a guarda vale, senão um clique seguido ao cache
      // antigo pinta por cima do novo.
      seq.current += 1;
      setBloco(b);
      setColunas(emCache);
      return;
    }
    // GUARDA DE ORDEM (FASE 0, 09/12/2026)
    //
    //   `setColunas` só é aplicado se ESTA requisição ainda é a mais
    //   recente. Sem a guarda, apertar → duas vezes rápido fazia o bloco
    //   antigo chegar por último e a tela pintava o anterior — o usuário
    //   clicava "próximo" e via o bloco de trás.
    //
    //   `seq` é `useRef` e não estado: incrementar não pode re-renderizar
    //   nem reiniciar o callback.
    const meu = ++seq.current;
    setCarregando(true);
    setErro(null);
    try {
      const cols = (await lerJson(dia, b.arquivo)) as Coluna[];
      cache.current.set(chave, cols);
      if (meu !== seq.current) return;   // chegou tarde: descarta
      setBloco(b);
      setColunas(cols);
    } catch (e) {
      setErro(String(e instanceof Error ? e.message : e));
    } finally {
      setCarregando(false);
    }
  }, [dia]);

  // navegação sequencial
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

  // atalho de teclado: ← → navegam blocos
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
