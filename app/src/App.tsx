

import { useCallback, useEffect, useState } from 'react';
import { Titlebar } from './componentes/Titlebar';
import { FaixaAviso } from './componentes/FaixaAviso';
import { Layout } from './componentes/Layout';
import { ReplayTrade } from './componentes/ReplayTrade';
import { LimiteErro } from './componentes/LimiteErro';
import { ModalConfig, CONFIG_PADRAO, type ConfigApp } from './componentes/ModalConfig';
import { useConexao } from './store/conexao';
import { useConexaoWS } from './hooks/useConexao';
import { trocarBucket } from './store/analise';
import { useGrafico } from './store/grafico';

const CHAVE = 'winbooklab.cfg2';
const CHAVE_MODO = 'winbooklab.modo';
const CFG_VERSAO = 2;

type Modo = 'ao-vivo' | 'replay';

function urlUtil(ws: string): boolean {
  if (!/^wss?:\/\/.+/.test(ws)) return false;
  try {
    new URL(ws);
    return true;
  } catch {
    return false;
  }
}

function carregarConfig(): ConfigApp {
  try {
    const bruto = localStorage.getItem(CHAVE);
    if (!bruto) return { ...CONFIG_PADRAO };
    const salvo = JSON.parse(bruto) as Partial<ConfigApp> & { v?: number };
    if (salvo.v !== CFG_VERSAO) {
      localStorage.removeItem(CHAVE);
      return { ...CONFIG_PADRAO };
    }
    const cfg = { ...CONFIG_PADRAO, ...salvo };
    delete (cfg as { v?: number }).v;

    if (!urlUtil(cfg.ws)) cfg.ws = CONFIG_PADRAO.ws;
    return cfg;
  } catch {
    return { ...CONFIG_PADRAO };
  }
}

export default function App() {
  const [config, setConfig] = useState<ConfigApp>(carregarConfig);
  const [modal, setModal] = useState(false);
  const [modo, setModo] = useState<Modo>(() => {
    try {
      return localStorage.getItem(CHAVE_MODO) === 'replay' ? 'replay' : 'ao-vivo';
    } catch {
      return 'ao-vivo';
    }
  });
  const estadoConexao = useConexao((s) => s.estado);
  const url = useConexao((s) => s.url);
  const tf = useGrafico((s) => s.tf);
  const trocar = useGrafico((s) => s.trocar);

  useConexaoWS(config.ws);

  const trocarModo = useCallback((m: Modo) => {
    setModo(m);
    try { localStorage.setItem(CHAVE_MODO, m); } catch {  }
  }, []);

  useEffect(() => {
    document.body.dataset.conexao = estadoConexao;
  }, [estadoConexao]);

  useEffect(() => {
    window.__ready = true;
    return () => { window.__ready = false; };
  }, []);

  useEffect(() => {
    trocarBucket(tf.bucket);
  }, [tf.bucket]);

  const restaurarPadrao = useCallback(() => {
    try { localStorage.removeItem(CHAVE); } catch {  }
    setConfig({ ...CONFIG_PADRAO });
  }, []);

  const salvar = useCallback((novo: ConfigApp) => {
    setConfig(novo);
    try { localStorage.setItem(CHAVE, JSON.stringify({ ...novo, v: CFG_VERSAO })); } catch {  }
    const [, bucket] = novo.tf.split(':').map(Number);
    const rotulo = bucket === 15 ? '15s' : bucket === 300 ? '5 min' : '1 min';
    trocar({ min: Number(novo.tf.split(':')[0]), bucket, rotulo });
    setModal(false);
  }, [trocar]);

  return (
    <div className="flex min-h-screen flex-col">
      <Titlebar onConfig={() => setModal(true)} />
      {}
      <div className="flex items-center gap-1 border-b border-panel-border px-4 py-1.5">
        {(['ao-vivo', 'replay'] as const).map((m) => (
          <button
            key={m}
            type="button"
            onClick={() => trocarModo(m)}
            aria-pressed={modo === m}
            className={modo === m
              ? 'rounded bg-accent px-2.5 py-1 text-[11px] font-semibold text-white'
              : 'rounded px-2.5 py-1 text-[11px] text-panel-dim hover:bg-panel2 hover:text-panel-txt'}
          >
            {m === 'ao-vivo' ? 'Ao vivo' : 'Replay'}
          </button>
        ))}
        <span className="ml-auto font-mono text-[10px] text-panel-dim">
          {modo === 'ao-vivo' ? estadoConexao : 'dados do banco · offline'}
        </span>
      </div>
      {modo === 'ao-vivo' && (
        <FaixaAviso onConfig={() => setModal(true)} onRestaurar={restaurarPadrao} />
      )}
      {modo === 'ao-vivo'
        ? <LimiteErro onde="ao vivo"><Layout config={config} /></LimiteErro>
        : (
          <main className="flex min-h-0 flex-1 flex-col">
            <LimiteErro onde="replay"><ReplayTrade /></LimiteErro>
          </main>
        )}
      <ModalConfig
        aberto={modal}
        config={config}
        conexao={estadoConexao}
        urlAtual={url}
        aoFechar={() => setModal(false)}
        aoSalvar={salvar}
      />
    </div>
  );
}
