/**
 * O QUE ESTE TESTE PROVA (04/12/2026 — pedido do dono)
 *
 *   "ao iniciar o app, ele inicializa mt5 e containers dele, e quero isso eu
 *    fazendo via clique em algum botão"
 *
 * O `PainelStack` tinha um `useEffect` de montagem chamando
 * `stackApi.arranque()`, que é `subirTudo()` no main: MT5, ponte, core e
 * `docker compose up`. A janela abria e a stack subia sozinha.
 *
 * O comentário no código dizia que isso existia porque "o atalho do desktop
 * subia tudo ANTES de abrir a janela: o usuário esperava ~2 min". A solução
 * correta para aquilo era NÃO bloquear a abertura da janela — e ela já está
 * resolvida: a janela abre na hora de qualquer forma. Subir a stack sem o
 * usuário pedir é efeito colateral que ele não quer.
 *
 * A regra agora:
 *   1. MONTAR o painel não chama `arranque()` nem `subirTudo()`.
 *   2. CLICAR em "subir" chama `subirTudo()` — o botão é o único caminho.
 *   3. CLICAR num pilar chama `subir(<peça>)` — subir UMA peça continua.
 *   4. A consulta de estado a cada 5 s continua: ela LÊ, não sobe.
 */
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/** Mock do contrato exposto pelo preload (`window.wbl.stack`). */
const stackApi = {
  estado: vi.fn(),
  subir: vi.fn(),
  subirTudo: vi.fn(),
  arranque: vi.fn(),
  derrubar: vi.fn(),
  abrirApp: vi.fn(),
};

/** A forma que `PecaEstado` exige: `NoAr`, `detalhe`, `dica`, `rotulo`.
 *  `nome` no plural do antigo mock (`banco`, `app`) estava errado — as peças
 *  são `mt5 | ponte | andaime | core | db` (`ipc/stack.ts`). */
const PECA = (noAr: boolean) => ({
  rotulo: 'x', dica: 'x', noAr, detalhe: '', porta: null,
});

const ESTADO_VAZIO = {
  mt5: PECA(false),
  ponte: PECA(false),
  andaime: PECA(false),
  core: PECA(false),
  db: PECA(false),
};

function instalarApi() {
  stackApi.estado.mockResolvedValue(ESTADO_VAZIO);
  stackApi.subirTudo.mockResolvedValue({ ok: true, saida: 'subiu', estado: ESTADO_VAZIO });
  stackApi.arranque.mockResolvedValue({ ok: true, saida: 'subiu', estado: ESTADO_VAZIO });
  stackApi.subir.mockResolvedValue({ ok: true, saida: 'ok', estado: ESTADO_VAZIO });

  const api = {
    estado: stackApi.estado,
    subir: stackApi.subir,
    subirTudo: stackApi.subirTudo,
    arranque: stackApi.arranque,
    derrubar: stackApi.derrubar,
    abrirApp: stackApi.abrirApp,
  };
  // O painel lê `window.stack` — e `ipc/stack.ts` resolve ISSO NO IMPORT,
  // não na chamada. Por isso a instalação acontece aqui, antes de
  // `await import('./PainelStack')`; instalar depois deixaria a constante
  // `stackApi` em `null` e o painel cairia no ramo "só existe no app".
  (window as unknown as { stack: typeof api }).stack = api;
}

describe('PainelStack — nada sobe sem clique', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    instalarApi();
  });

  afterEach(() => {
    // `resetModules` recarrega o React; sem `cleanup` o container anterior
    // fica no body e o próximo `render` acha uma árvore morta (div vazia).
    cleanup();
    delete (window as unknown as { stack?: unknown }).stack;
  });

  it('montar o painel NÃO sobe a stack', async () => {
    vi.resetModules();  // `ipc/stack.ts` resolve `window.stack` no import
    const { PainelStack } = await import('./PainelStack');
    render(<PainelStack />);

    // Dá tempo para qualquer efeito de montagem dispar
    await waitFor(() => expect(stackApi.estado).toHaveBeenCalled());

    expect(stackApi.arranque).not.toHaveBeenCalled();
    expect(stackApi.subirTudo).not.toHaveBeenCalled();
  });

  it('a consulta de estado continua (ela LÊ, não sobe)', async () => {
    vi.resetModules();
    const { PainelStack } = await import('./PainelStack');
    render(<PainelStack />);

    await waitFor(() => expect(stackApi.estado).toHaveBeenCalledTimes(1));
    expect(stackApi.subirTudo).not.toHaveBeenCalled();
  });

  it('clicar em "subir" sobe a stack — o botão é o caminho', async () => {
    vi.resetModules();
    const { PainelStack } = await import('./PainelStack');
    render(<PainelStack />);
    await waitFor(() => expect(stackApi.estado).toHaveBeenCalled());

    // O painel só desenha os botões quando o estado chega (antes disso o
    // ramo é "carregando"). Esperar o botão existir é parte do contrato.
    const botao = await screen.findByTestId('stack-subir-tudo');
    await userEvent.click(botao);

    expect(stackApi.subirTudo).toHaveBeenCalledTimes(1);
  });

  it('clicar num pilar sobe só aquela peça', async () => {
    vi.resetModules();
    const { PainelStack } = await import('./PainelStack');
    render(<PainelStack />);
    await waitFor(() => expect(stackApi.estado).toHaveBeenCalled());

    // CelulaPeca desenha um botão por peça; "ponte" é uma delas.
    await screen.findByTestId('stack-subir-tudo');
    const pilares = screen.getAllByRole('button');
    const ponte = pilares.find((b) => /ponte/i.test(b.textContent || ''));
    expect(ponte, 'não achei o pilar "ponte"').toBeTruthy();

    await userEvent.click(ponte!);

    expect(stackApi.subir).toHaveBeenCalledWith('ponte');
    expect(stackApi.subirTudo).not.toHaveBeenCalled();
  });
});
