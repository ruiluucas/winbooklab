// App.tsx — a composição da tela.
//
// Este arquivo é o único que segura estado de UI (modal aberto, config). O dado
// ao vivo nunca passa por aqui: cada painel assina o store com o seu throttle.
// Assim um frame de 10 Hz não re-renderiza o App nem os irmãos.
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

type Modo = 'ao-vivo' | 'replay';

/**
 * Valida o formato do endereço, NADA MAIS.
 *
 * A primeira versão desta função rejeitava porta efêmera (>32768) e voltava
 * para 8765. Errado: o smoke sobe o mock em porta efêmera de propósito, e a
 * guarda fazia o app ignorar o servidor de teste e conectar em 8765 — 9
 * checagens do E2E caíram. O app não tem como saber qual porta é "a boa".
 *
 * O problema original (URL morta gravada no localStorage = "tentando de novo"
 * para sempre) é resolvido ONDE DEVE: a faixa de aviso mostra o endereço em uso
 * e oferece "trocar endereço". Um clique e o usuário corrige.
 */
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
    const salvo = JSON.parse(localStorage.getItem(CHAVE) || '{}') as Partial<ConfigApp>;
    const cfg = { ...CONFIG_PADRAO, ...salvo };
    // Sem wss?:// a conexão morre calada: valida aqui, não na hora de abrir.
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
    try { localStorage.setItem(CHAVE_MODO, m); } catch { /* sem storage */ }
  }, []);

  useEffect(() => {
    document.body.dataset.conexao = estadoConexao;
  }, [estadoConexao]);

  // Sinal de boot para teste E2E (`npm run smoke`): o smoke espera este global
  // antes de checar qualquer coisa. Sem ele o teste falha por "ainda navegando",
  // não por bug real. Equivale ao `window.__ready = true` do renderer antigo.
  useEffect(() => {
    window.__ready = true;
    return () => { window.__ready = false; };
  }, []);

  // O timeframe escolhido no modal reconstrói a série do histórico cru — sem
  // pedir nada ao core (CONTRATO-UI §1).
  useEffect(() => {
    trocarBucket(tf.bucket);
  }, [tf.bucket]);

  // Descarta o que está salvo e volta ao padrão. É o escape de QUALQUER URL
  // morta no localStorage — sem adivinhar qual porta é a certa.
  const restaurarPadrao = useCallback(() => {
    try { localStorage.removeItem(CHAVE); } catch { /* sem storage */ }
    setConfig({ ...CONFIG_PADRAO });
  }, []);

  const salvar = useCallback((novo: ConfigApp) => {
    setConfig(novo);
    try { localStorage.setItem(CHAVE, JSON.stringify(novo)); } catch { /* sem storage */ }
    const [, bucket] = novo.tf.split(':').map(Number);
    const rotulo = bucket === 15 ? '15s' : bucket === 300 ? '5 min' : '1 min';
    trocar({ min: Number(novo.tf.split(':')[0]), bucket, rotulo });
    setModal(false);
  }, [trocar]);

  return (
    <div className="flex min-h-screen flex-col">
      <Titlebar onConfig={() => setModal(true)} />
      {/* Ao vivo e Replay são TELAS SEPARADAS, não abas no mesmo layout.
          O Layout ao vivo espera WebSocket; o Replay lê disco. Misturar os
          dois faria cada um brigar pelo mesmo espaço e pelos mesmos hooks. */}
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
