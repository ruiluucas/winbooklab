

import { useCallback, useEffect, useState } from 'react';
import { stackApi, type EstadoStack, type NomePeca, type Resposta } from '../ipc/stack';
import { Painel } from './Tooltip';
import { BarraAcoes, CelulaPeca, mensagemDaSubida } from './PainelStack.partes';
import { PlugZap } from 'lucide-react';
import { EstadoVazio } from './EstadoVazio';

const ORDEM: NomePeca[] = ['mt5', 'ponte', 'core', 'db'];

const ESSENCIAIS: NomePeca[] = ['mt5', 'ponte', 'core'];

export function PainelStack() {
  const [estado, setEstado] = useState<EstadoStack | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ texto: string; ruim: boolean } | null>(null);

  const recarregar = useCallback(async () => {
    if (!stackApi) return;
    setEstado(await stackApi.estado());
  }, []);

  const aplicar = useCallback((r: Resposta) => {
    if (r.estado) setEstado(r.estado);

    setMsg(r.ok ? null : { texto: r.saida || 'não subiu', ruim: true });
  }, []);

  useEffect(() => {
    if (!stackApi) return;
    void recarregar();
    const id = setInterval(() => { void recarregar(); }, 5000);
    return () => clearInterval(id);
  }, [recarregar]);

  const subirTudo = async () => {
    if (!stackApi) return;
    setBusy('tudo');
    setMsg({ texto: 'subindo o que falta…', ruim: false });
    try {
      const r = await stackApi.subirTudo();
      if (r.estado) setEstado(r.estado);

      setMsg(mensagemDaSubida(r.passos || [], r.ok));
    } finally { setBusy(null); }
  };

  const subirUma = async (p: NomePeca) => {
    if (!stackApi) return;
    setBusy(p);
    try { aplicar(await stackApi.subir(p)); } finally { setBusy(null); }
  };

  const abrirApp = async () => {
    if (!stackApi) return;
    setBusy('app');
    try { aplicar(await stackApi.abrirApp()); } finally { setBusy(null); }
  };

  const derrubar = async () => {
    if (!stackApi) return;
    const ok = window.confirm(
      'Derrubar a stack?\n\nFecha core, ponte e MT5 (o banco fica).\n'
      + 'O MT5 é o seu terminal de operação — ele fecha junto.',
    );
    if (!ok) return;
    setBusy('derrubar');
    try { aplicar(await stackApi.derrubar()); } finally { setBusy(null); }
  };

  if (!stackApi) {
    return (
      <Painel data-testid="painel-stack">
        <EstadoVazio
          icone={PlugZap}
          titulo="controle da stack só no app"
          texto="esta tela é o renderer no navegador; no Electron aparecem os pilares"
          tom="neutro"
          papel="dica"
        />
      </Painel>
    );
  }

  const faltando = estado ? ESSENCIAIS.filter((p) => !estado[p].noAr).length : 0;

  return (
    <div
      data-testid="painel-stack"
      className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-[7px] border border-panel-border/60 bg-panel/40 px-2 py-1"
    >
      <span className="font-mono text-[9px] uppercase tracking-[.6px] text-panel-dim/70">stack</span>
      <div className="flex items-center gap-1">
        {ORDEM.map((nome) => (
          <CelulaPeca
            key={nome}
            nome={nome}
            p={estado?.[nome]}
            desabilitado={busy !== null}
            onSubir={(n) => void subirUma(n)}
          />
        ))}
      </div>
      {}
      <div className="ml-auto">
        <BarraAcoes
          faltando={faltando}
          tudoOk={estado !== null && faltando === 0}
          busy={busy}
          msg={msg}
          onSubirTudo={() => void subirTudo()}
          onAbrirApp={stackApi ? () => void abrirApp() : undefined}
          onDerrubar={() => void derrubar()}
        />
      </div>
    </div>
  );
}
