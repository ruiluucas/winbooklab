
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const stackApi = {
  estado: vi.fn(),
  subir: vi.fn(),
  subirTudo: vi.fn(),
  arranque: vi.fn(),
  derrubar: vi.fn(),
  abrirApp: vi.fn(),
};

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

  (window as unknown as { stack: typeof api }).stack = api;
}

describe('PainelStack — nada sobe sem clique', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    instalarApi();
  });

  afterEach(() => {

    cleanup();
    delete (window as unknown as { stack?: unknown }).stack;
  });

  it('montar o painel NÃO sobe a stack', async () => {
    vi.resetModules();
    const { PainelStack } = await import('./PainelStack');
    render(<PainelStack />);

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

    const botao = await screen.findByTestId('stack-subir-tudo');
    await userEvent.click(botao);

    expect(stackApi.subirTudo).toHaveBeenCalledTimes(1);
  });

  it('clicar num pilar sobe só aquela peça', async () => {
    vi.resetModules();
    const { PainelStack } = await import('./PainelStack');
    render(<PainelStack />);
    await waitFor(() => expect(stackApi.estado).toHaveBeenCalled());

    await screen.findByTestId('stack-subir-tudo');
    const pilares = screen.getAllByRole('button');
    const ponte = pilares.find((b) => /ponte/i.test(b.textContent || ''));
    expect(ponte, 'não achei o pilar "ponte"').toBeTruthy();

    await userEvent.click(ponte!);

    expect(stackApi.subir).toHaveBeenCalledWith('ponte');
    expect(stackApi.subirTudo).not.toHaveBeenCalled();
  });
});
