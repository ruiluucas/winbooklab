// PainelStack.tsx — liga o que falta, sem mexer no que já está no ar.
//
// A REGRA QUE O USUÁRIO PEDIU
//   "se tiver aberto, só passa para o próximo que precisa subir". O botão único
//   sobe NA ORDEM (mt5 -> ponte -> core) e pula o que já responde. Quem decide é
//   o main process (`lib/stack.js`), não a tela: a tela só desenha o resultado.
//
// POR QUE CADA PEÇA TEM SEU BOTÃO
//   Subir tudo é o caso comum, mas quando o MT5 está aberto e só a ponte caiu, o
//   usuário quer subir SÓ a ponte. A célula da peça é essa válvula de escape.
import { useCallback, useEffect, useState } from 'react';
import { stackApi, type EstadoStack, type NomePeca, type Resposta } from '../ipc/stack';
import { Painel } from './Tooltip';
import { BarraAcoes, CelulaPeca, mensagemDaSubida } from './PainelStack.partes';
import { PlugZap } from 'lucide-react';
import { EstadoVazio } from './EstadoVazio';

// `andaime` FORA (07/12/2026 — auditado): encaminhava 0.0.0.0:18813 ->
// 127.0.0.1:18812 para o core em rede do compose. Com `network_mode: host`
// o core fala direto, a porta nunca escutou e o bloco do start.sh que
// tentava subi-lo falhava em silêncio. A célula só ocupava espaço e nunca
// acendia — ele continua no backend (app/lib/stack.js) para o caso de
// alguém voltar o core para o bridge.
const ORDEM: NomePeca[] = ['mt5', 'ponte', 'core', 'db'];
/** O "subir tudo" cobre estes; o banco é opcional e fica de fora. */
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
    // MESMA REGRA do "subir tudo" (05/12/2026): sucesso não fala.
    //   `r.saida` num sucesso é eco do que a pílula já mostra — "ponte no ar
    //   em :18812" repete a bolinha verde da ponte. E fica na tela para
    //   sempre, envelhecendo sem avisar. Falha continua falando.
    setMsg(r.ok ? null : { texto: r.saida || 'não subiu', ruim: true });
  }, []);

  // Estado é PROCESSO, não websocket: consulta no boot e a cada 5 s. É barato
  // (4 sockets) e é o que faz a tela refletir algo feito no shell por fora.
  useEffect(() => {
    if (!stackApi) return;
    void recarregar();
    const id = setInterval(() => { void recarregar(); }, 5000);
    return () => clearInterval(id);
  }, [recarregar]);

  // NADA SOBE AO ABRIR O APP (04/12/2026 — decisão do dono)
  //
  //   Aqui havia um `useEffect` de montagem chamando `stackApi.arranque()`,
  //   que é `subirTudo()` no main: MT5, ponte, core e `docker compose up`.
  //   A janela abria e a stack inteira subia sozinha.
  //
  //   O comentário original justificava: "antes o atalho do desktop subia tudo
  //   ANTES de abrir a janela; agora a janela abre na hora e é ela quem liga".
  //   O problema daquilo era a JANELA BLOQUEADA por ~2 min, e isso já está
  //   resolvido — a janela abre na hora de qualquer jeito. Subir a stack sem
  //   pedido é efeito colateral que o operador não quer.
  //
  //   Agora quem sobe é o BOTÃO "subir (n)" ou o pilar da peça, e só ele.
  //   O `useEffect` acima continua: ele LÊ o estado a cada 5 s, não sobe nada.
  //


  const subirTudo = async () => {
    if (!stackApi) return;
    setBusy('tudo');
    setMsg({ texto: 'subindo o que falta…', ruim: false });
    try {
      const r = await stackApi.subirTudo();
      if (r.estado) setEstado(r.estado);
      // Sucesso não gera mensagem: as pílulas acima já mostram cada peça com
      // bolinha. `mt5: ok · ponte: ok · core: ok` era a MESMA informação três
      // vezes, e ficava na tela para sempre como se fosse o agora.
      setMsg(mensagemDaSubida(r.passos || [], r.ok));
    } finally { setBusy(null); }
  };

  const subirUma = async (p: NomePeca) => {
    if (!stackApi) return;
    setBusy(p);
    try { aplicar(await stackApi.subir(p)); } finally { setBusy(null); }
  };

  // Só aparece quando o painel roda no navegador (vite dev): ali não há janela
  // Electron para o botão "app" abrir, então ele é o caminho.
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

  // UMA LINHA, SEM `<Painel>`. Antes era um card com padding, título, grade de
  // 4 células e barra de ações — ~110 px de tela para algo que é diagnóstico.
  // A borda fina mantém a leitura de "isto é um bloco" sem gastar altura.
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
      {/* O contador `4/4` saiu: os quatro pills já mostram o estado de cada
          peça com a bolinha. O número repetia a mesma informação e, pior,
          CONTava o banco — que não é essencial e pode faltar sem o app parar
          (daria "3/4" com tudo operando). */}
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
