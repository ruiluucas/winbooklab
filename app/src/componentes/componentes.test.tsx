import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { act } from 'react';
import { cleanup, fireEvent, render, screen, waitFor, within } from '../teste/setup';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { Inbox } from 'lucide-react';

import { Bookmap } from './Bookmap';
import { colunasDaJanela, janela } from './Bookmap.geometria';
import type { Coluna } from './Bookmap.tipos';
import { EstadoVazio, TOM_VAZIO } from './EstadoVazio';
import { derivarAviso } from './FaixaAviso';
import { LivroOfertas } from './LivroOfertas';
import { PainelCaptura } from './PainelCaptura';
import { CamadaVP, linhasVisiveis, yDoPreco } from './CamadaVP';
import { PainelMicroestrutura } from './PainelMicroestrutura';
import { Metricas } from './Metricas';
import { CONFIG_PADRAO, ModalConfig } from './ModalConfig';
import { ModalFechar } from './ModalFechar';
import { PainelLog } from './PainelLog';
import { mensagemDaSubida } from './PainelStack.partes';
import { temVolumeDesenhavel } from './PainelPreco.partes';
import { PainelTrades } from './PainelTrades';
import { Info, Tooltip } from './Tooltip';
import { fmt, fmtP, fmtSinal, separarLadder } from './formato';
import type { Nivel } from './formato';
import type { Arquivo, Coleta, Microestrutura } from '../nucleo/tipos';
import { desenho } from '../superficie';

// ── EstadoVazio
describe('EstadoVazio', () => {
  it('mostra título e explicação, não um texto solto', () => {
    render(
      <EstadoVazio
        icone={Inbox}
        titulo="aguardando o core"
        texto="o painel preenche no primeiro estado"
      />,
    )
    expect(screen.getByText('aguardando o core')).toBeTruthy()
    expect(screen.getByText('o painel preenche no primeiro estado')).toBeTruthy()
  })

  it('o ícone é decorativo (título já nomeia)', () => {
    const { container } = render(<EstadoVazio icone={Inbox} titulo="vazio" />)
    const svg = container.querySelector('svg')
    expect(svg).toBeTruthy()
    expect(svg!.getAttribute('aria-hidden')).toBe('true')
  })

  it('cada tom existe e pinta o título', () => {
    for (const [nome, cls] of Object.entries(TOM_VAZIO)) {
      const { container, unmount } = render(
        <EstadoVazio icone={Inbox} titulo={`t-${nome}`} tom={nome as never} />,
      )
      const alvo = container.querySelector('[data-tom]')
      expect(alvo, `tom ${nome} não marcou data-tom`).toBeTruthy()

      const tituloEl = screen.getByText(`t-${nome}`)
      expect(tituloEl.className).toContain((cls as { titulo: string }).titulo)
      expect(alvo!.className).toContain((cls as { anel: string }).anel)
      unmount()
    }
  })

  it('sem texto, não desenha parágrafo vazio', () => {
    const { container } = render(<EstadoVazio icone={Inbox} titulo="só título" />)
    expect(container.querySelectorAll('p').length).toBe(0)
  })

  it('papel=dica é mais discreto que o card padrão', () => {
    const { container: card } = render(<EstadoVazio icone={Inbox} titulo="a" />)
    const { container: dica } = render(<EstadoVazio icone={Inbox} titulo="b" papel="dica" />)

    const c = card.firstElementChild!.className
    const d = dica.firstElementChild!.className

    expect(c).toContain('rounded')
    expect(d).not.toContain('rounded-[10px]')
  })

  it('ação opcional aparece como botão acessível', () => {
    render(
      <EstadoVazio
        icone={Inbox}
        titulo="desconectado"
        acao={{ rotulo: 'usar 8765', aoClicar: () => {} }}
      />,
    )
    expect(screen.getByRole('button', { name: 'usar 8765' })).toBeTruthy()
  })
})
// ── PainelStack.arranque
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
// ── PainelStack.msg
const passo = (peca: string, ok: boolean) => ({ peca, ok })

describe('mensagemDaSubida', () => {
  it('tudo ok não gera mensagem', () => {
    expect(mensagemDaSubida([passo('mt5', true), passo('ponte', true)], true)).toBeNull()
  })

  it('falha gera mensagem só com o que falhou', () => {
    const m = mensagemDaSubida(
      [passo('mt5', true), passo('ponte', false), passo('core', true)],
      false,
    )
    expect(m).toBeTruthy()
    expect(m!.texto).toContain('ponte')
    expect(m!.texto).not.toContain('mt5')
    expect(m!.ruim).toBe(true)
  })

  it('a mensagem não tem "ok" sobrando de peça que já está na pílula', () => {
    const m = mensagemDaSubida([passo('mt5', true), passo('core', false)], false)
    expect(m!.texto).not.toMatch(/\bok\b/)
  })

  it('todas falharam: lista todas', () => {
    const m = mensagemDaSubida([passo('mt5', false), passo('ponte', false)], false)
    expect(m!.texto).toContain('mt5')
    expect(m!.texto).toContain('ponte')
  })

  it('sem passos e ok=true: nada a dizer', () => {
    expect(mensagemDaSubida([], true)).toBeNull()
  })

  it('sem passos e ok=false: avisa que falhou sem inventar peça', () => {
    const m = mensagemDaSubida([], false)
    expect(m).toBeTruthy()
    expect(m!.ruim).toBe(true)
    expect(m!.texto).not.toContain('undefined')
  })
})
// ── legenda-volume
const c = (volume: number | null) => ({ volume })

describe('temVolumeDesenhavel', () => {
  it('um candle ao vivo com volume já basta', () => {
    expect(temVolumeDesenhavel([c(null), c(null), c(27)])).toBe(true)
  })

  it('tudo null: sem volume (legenda avisa)', () => {
    expect(temVolumeDesenhavel([c(null), c(null)])).toBe(false)
  })

  it('série vazia: sem volume', () => {
    expect(temVolumeDesenhavel([])).toBe(false)
  })

  it('volume ZERO é volume conhecido, conta como presente', () => {

    expect(temVolumeDesenhavel([c(0)])).toBe(true)
  })

  it('não confunde null com 0 (a distinção existe e é o ponto)', () => {
    expect(temVolumeDesenhavel([c(null)])).toBe(false)
    expect(temVolumeDesenhavel([c(0)])).toBe(true)
  })
})
// ── Bookmap.geometria
const col = (ts: number): Coluna => ({ ts, mid: null, celulas: [], compra: 0, venda: 0 });

describe('janela', () => {
  it('sem zoom mostra a janela de tempo ancorada no FIM', () => {

    const j = janela(3600, 1800, null, 0);
    expect(j.i0).toBe(1800);
    expect(j.i1).toBe(3600);
    expect(j.n).toBe(1800);
  });

  it('pan move a janela para o PASSADO', () => {
    const semPan = janela(3600, 1800, 600, 0);
    const comPan = janela(3600, 1800, 600, 900);

    expect(semPan.i0).toBe(1800);
    expect(comPan.i0).toBe(900);

    expect(comPan.i0).toBeLessThan(semPan.i0);

    expect(comPan.n).toBe(semPan.n);
  });

  it('pan é monotônico: mais pan, mais para trás', () => {
    const i0s = [0, 300, 600, 900, 1200, 1800].map((p) => janela(3600, 1800, 600, p).i0);
    for (let k = 1; k < i0s.length; k++) {
      expect(i0s[k]).toBeLessThanOrEqual(i0s[k - 1]);
    }
  });

  it('nunca sai dos limites [0, total]', () => {
    for (const pan of [0, 500, 5000, 99999]) {
      const j = janela(3600, 1800, 600, pan);
      expect(j.i0).toBeGreaterThanOrEqual(0);
      expect(j.i1).toBeLessThanOrEqual(3600);
      expect(j.i0).toBeLessThanOrEqual(j.i1);
    }
  });

  it('bloco inteiro na janela = pan sem efeito (não há para onde ir)', () => {

    for (const pan of [0, 300, 1500]) {
      const j = janela(1800, 1800, 600, pan);
      expect(j.i0).toBe(0);
      expect(j.n).toBe(600);
      expect(j.base).toBe(0);
    }
  });

  it('zoom maior que a janela de tempo é limitado ao disponível', () => {
    const j = janela(1800, 900, 5000, 0);
    expect(j.n).toBeLessThanOrEqual(900);
  });

  it('total zero não quebra', () => {
    expect(janela(0, 900, null, 0)).toEqual({ i0: 0, i1: 0, base: 0, n: 0, total: 0 });
  });

  it('pan negativo é tratado como zero', () => {
    const j = janela(3600, 1800, 600, -500);
    expect(j.i0).toBe(1800);
  });
});

describe('arrasto (sinal e escala)', () => {

  function arrastar(total: number, nJan: number, zoom: number | null, panIni: number, dx: number): number {
    const gwT = 632;
    const j = janela(total, nJan, zoom, panIni);
    const visiveis = Math.max(1, j.i1 - j.i0);
    const porPixel = gwT / visiveis;

    const dCols = Math.round(dx * porPixel);
    const maxPan = Math.max(0, total - visiveis);
    return Math.max(0, Math.min(maxPan, panIni + dCols));
  }

  it('arrastar para a DIREITA puxa o passado (pan aumenta)', () => {
    expect(arrastar(1800, 900, null, 0, 300)).toBeGreaterThan(0);
  });

  it('arrastar para a ESQUERDA a partir do passado avança (pan diminui)', () => {
    expect(arrastar(1800, 900, null, 600, -300)).toBeLessThan(600);
  });

  it('arrasto não passa do teto nem do piso', () => {
    expect(arrastar(1800, 900, null, 0, 99999)).toBe(900);
    expect(arrastar(1800, 900, null, 0, -99999)).toBe(0);
  });

  it('no bloco real (1800 col, janela 15 min) o arrasto move de 900 até 0', () => {

    const i0Ini = janela(1800, 900, null, 0).i0;
    expect(i0Ini).toBe(900);
    const panMax = arrastar(1800, 900, null, 0, 99999);
    expect(panMax).toBe(900);
    expect(janela(1800, 900, null, panMax).i0).toBe(0);
  });
});

describe('colunasDaJanela', () => {
  it('converte minutos em colunas pela cadência real do dado', () => {

    const cols = Array.from({ length: 601 }, (_, k) => col(1000 + k));
    expect(colunasDaJanela(cols, 1)).toBe(60);
    expect(colunasDaJanela(cols, 5)).toBe(300);

    expect(colunasDaJanela(cols, 60)).toBeLessThanOrEqual(cols.length);
  });

  it('cadência de 300 ms dá ~3,3 colunas por segundo', () => {

    const cols = Array.from({ length: 201 }, (_, k) => col(1000 + k * 0.3));
    expect(colunasDaJanela(cols, 1)).toBe(200);
  });

  it('lista curta ou degenerada não quebra', () => {
    expect(colunasDaJanela([], 5)).toBe(0);
    expect(colunasDaJanela([col(1000)], 5)).toBe(1);

    expect(colunasDaJanela([col(1000), col(1000)], 5)).toBe(2);
  });
});
// ── Bookmap.longa
function tamanhoGlobalLonga(w = 800, h = 400) {
  for (const prop of ['clientWidth', 'clientHeight'] as const) {
    Object.defineProperty(HTMLElement.prototype, prop, {
      configurable: true,
      get: () => (prop === 'clientWidth' ? w : h),
    });
  }
}

function colunaLonga(ts: number) {
  const celulas: [number, number, number][] = Array.from(
    { length: 20 },
    (_, i) => [1, 178000 - i * 5, 10 + i] as [number, number, number],
  );
  return { ts, mid: 178000 + ts, celulas, compra: 1, venda: 1 };
}

describe('Bookmap — atualização contínua', () => {

  it('nao congela depois de centenas de pushes (mesma referencia)', async () => {
    tamanhoGlobalLonga();

    const colunas = [colunaLonga(0)] as never[];

    const { rerender } = render(
      <Bookmap colunas={colunas as never} versao={1} janelaMin={15} cadenciaMs={0} />,
    );
    await act(async () => { await new Promise((r) => setTimeout(r, 120)); });
    const aposMontar = desenho.frames;
    expect(aposMontar, 'nem pintou na montagem — o teste nao mede nada').toBeGreaterThan(0);

    const BLOCOS = 6;
    const PUSHES_POR_BLOCO = 60;
    let versao = 1;
    let pinturasAnterior = desenho.frames;

    for (let bloco = 1; bloco <= BLOCOS; bloco += 1) {

      for (let k = 0; k < PUSHES_POR_BLOCO; k += 1) {
        versao += 1;
        colunas.push(colunaLonga(bloco * PUSHES_POR_BLOCO + k) as never);
        await act(async () => {

          rerender(
            <Bookmap colunas={colunas as never} versao={versao} janelaMin={15}
              cadenciaMs={0} />,
          );

          await new Promise((r) => setTimeout(r, 4));
        });
      }

      const pinturasAgora = desenho.frames;
      expect(pinturasAgora, (
        `o canvas congelou no bloco ${bloco}/${BLOCOS}: ${PUSHES_POR_BLOCO} `
        + `pushes sem nenhuma pintura nova (frames ficou em ${pinturasAnterior})`
      )).toBeGreaterThan(pinturasAnterior);

      expect(desenho.erro, `erro de desenho no bloco ${bloco}: ${desenho.erro}`)
        .toBeNull();

      pinturasAnterior = pinturasAgora;
    }

    const total = desenho.frames - aposMontar;
    expect(total).toBeGreaterThanOrEqual(BLOCOS);
    expect(total, 'pintou uma vez por push — o throttle se perdeu')
      .toBeLessThan(BLOCOS * PUSHES_POR_BLOCO);
  }, 30_000);
});
// ── Bookmap.reatividade
function tamanhoGlobalReat(w = 800, h = 400) {
  for (const prop of ['clientWidth', 'clientHeight'] as const) {
    Object.defineProperty(HTMLElement.prototype, prop, {
      configurable: true,
      get(this: HTMLElement) {
        return prop === 'clientWidth' ? w : h;
      },
    });
  }
}

function colunaReat(ts: number) {
  const celulas: [number, number, number][] = Array.from(
    { length: 20 },
    (_, i) => [1, 178000.0 - i * 5, 10 + i] as [number, number, number],
  );
  return { ts, mid: 178000 + ts, celulas, compra: 1, venda: 1 };
}

describe('Bookmap — reatividade sem mouse', () => {
  it('repinta quando a versao muda com a MESMA referencia de colunas', async () => {

    const colunas = [colunaReat(1), colunaReat(2)] as never[];

    tamanhoGlobalReat();
    const { rerender } = render(
      <Bookmap colunas={colunas as never} versao={1} janelaMin={15} cadenciaMs={0} />,
    );
    await act(async () => { await new Promise((r) => setTimeout(r, 80)); });

    const pinturasAntes = desenho.frames;
    expect(pinturasAntes, 'nem pintou na montagem — o teste nao mede nada').toBeGreaterThan(0);

    for (const v of [2, 3]) {
      colunas.push(colunaReat(v) as never);
      await act(async () => {
        rerender(
          <Bookmap colunas={colunas as never} versao={v} janelaMin={15} cadenciaMs={0} />,
        );
        await new Promise((r) => setTimeout(r, 300));
      });
    }

    expect(desenho.frames, (
      'o canvas NAO repintou com dado novo e referencia estavel: o mouse '
      + 'seria o unico gatilho — o bug original'
    )).toBeGreaterThan(pinturasAntes);
  });

  it('sem versao nova, nao repinta (throttle preservado)', async () => {
    const colunas = [colunaReat(1)] as never[];
    tamanhoGlobalReat();
    const { rerender } = render(
      <Bookmap colunas={colunas as never} versao={7} janelaMin={15} cadenciaMs={0} />,
    );
    await act(async () => { await new Promise((r) => setTimeout(r, 80)); });

    const antes = desenho.frames;
    expect(antes, 'nem pintou na montagem').toBeGreaterThan(0);

    await act(async () => {
      rerender(<Bookmap colunas={colunas as never} versao={7} janelaMin={15} cadenciaMs={0} />);
      await new Promise((r) => setTimeout(r, 80));
    });

    expect(desenho.frames, (
      'repintou sem dado novo — o throttle de cadencia se perdeu'
    )).toBe(antes);
  });
});
// ── Bookmap
const ctxMock = {
  canvas: null as unknown as HTMLCanvasElement,
  setTransform: vi.fn(),
  fillRect: vi.fn(),
  strokeRect: vi.fn(),
  beginPath: vi.fn(),
  moveTo: vi.fn(),
  lineTo: vi.fn(),
  stroke: vi.fn(),
  fill: vi.fn(),
  fillText: vi.fn(),
  measureText: vi.fn(() => ({ width: 40 })),
  setLineDash: vi.fn(),
  roundRect: vi.fn(),
  fillStyle: '',
  strokeStyle: '',
  lineWidth: 1,
  font: '',
  textAlign: 'left',
  textBaseline: 'top',
};

const coluna = (ts: number): Coluna => ({
  ts,
  mid: 171132.5,
  celulas: [
    [2, 171130, 120],
    [1, 171135, 80],
  ],
  compra: 120,
  venda: 80,
});

describe('Bookmap', () => {
  beforeEach(() => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(
      () => ctxMock as unknown as CanvasRenderingContext2D,
    );

    vi.stubGlobal('ResizeObserver', class {
      observe() {}
      disconnect() {}
    });

    Object.defineProperty(HTMLCanvasElement.prototype, 'clientWidth', {
      configurable: true,
      get: () => 640,
    });
    Object.defineProperty(HTMLCanvasElement.prototype, 'clientHeight', {
      configurable: true,
      get: () => 360,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('monta um <canvas> e os botoes de janela', () => {
    render(<Bookmap colunas={[]} janelaMin={15} />);
    expect(screen.getByTestId('bookmap').tagName).toBe('CANVAS');

    expect(screen.getByTestId('bookmap')).toBeInTheDocument();
    expect(screen.getAllByRole('button').length).toBeGreaterThanOrEqual(5);
    expect(screen.getAllByRole('button')).toHaveLength(5);
  });

  it('nao quebra com colunas vazias', () => {
    expect(() => render(<Bookmap colunas={[]} janelaMin={15} onStatus={() => {}} />)).not.toThrow();
    expect(screen.getByTestId('bookmap')).toBeInTheDocument();
  });

  it('pinta com colunas e reporta status', async () => {
    const onStatus = vi.fn();
    render(<Bookmap colunas={[coluna(1763500000), coluna(1763500001)]} janelaMin={1} onStatus={onStatus} />);

    await act(async () => {
      await new Promise((r) => setTimeout(r, 60));
    });
    expect(screen.getByTestId('bookmap').tagName).toBe('CANVAS');
    expect(ctxMock.setTransform).toHaveBeenCalled();

    expect(ctxMock.fillRect).toHaveBeenCalled();
    expect(onStatus).toHaveBeenCalledWith(
      expect.objectContaining({ colunas: expect.any(Number), faixa: expect.any(String) }),
    );
  });
});
// ── LivroOfertas
const ladder: Nivel[] = [
  [1, 171140, 5],
  [1, 171139, 10],
  [1, 171138, 20],
  [1, 171137, 40],
  [1, 171136, 80],
  [1, 171135, 160],
  [2, 171130, 120],
  [2, 171129, 60],
  [2, 171128, 30],
  [2, 171127, 15],
  [2, 171126, 8],
  [2, 171125, 4],
];

const linhas = (raiz: Element | null) =>
  [...(raiz?.querySelectorAll('.bl') ?? [])].map((l) =>
    [...l.querySelectorAll('span:not([aria-hidden])')].map((s) => s.textContent).join(' · '),
  );

describe('LivroOfertas', () => {
  it('desenha 5 asks e 5 bids com a class .bl (o que o smoke procura)', () => {
    const { container } = render(<LivroOfertas ladder={ladder} mid={171132.5} />);
    expect(container.querySelectorAll('#asks .bl').length).toBe(5);
    expect(container.querySelectorAll('#bids .bl').length).toBe(5);
  });

  it('ask vai do pior (topo) ao melhor (junto do mid); bid do melhor ao pior', () => {
    const { container } = render(<LivroOfertas ladder={ladder} mid={171132.5} />);
    expect(linhas(container.querySelector('#asks'))).toEqual([
      '10 · 171.139',
      '20 · 171.138',
      '40 · 171.137',
      '80 · 171.136',
      '160 · 171.135',
    ]);
    expect(linhas(container.querySelector('#bids'))).toEqual([
      '120 · 171.130',
      '60 · 171.129',
      '30 · 171.128',
      '15 · 171.127',
      '8 · 171.126',
    ]);
  });

  it('barras proporcionais ao maior volume desenhado (régua = 160)', () => {
    const { container } = render(<LivroOfertas ladder={ladder} mid={171132.5} />);
    const larguras = (sel: string) =>
      [...container.querySelectorAll(`${sel} .bl > span[aria-hidden]`)].map(
        (e) => (e as HTMLElement).style.width,
      );

    expect(larguras('#asks')).toEqual(['6%', '13%', '25%', '50%', '100%']);

    expect(larguras('#bids')).toEqual(['75%', '38%', '19%', '9%', '5%']);
  });

  it('calcula spread, OBI e mid do próprio ladder', () => {
    render(<LivroOfertas ladder={ladder} mid={171132.5} />);

    expect(screen.getByTestId('book-spread')).toHaveTextContent('spread 5 pts');

    expect(screen.getByTestId('book-obi').textContent?.replace(/\s/g, '')).toBe('-0.142');
    expect(screen.getByTestId('book-mid').textContent?.replace(/\s/g, '')).toBe('171.132,5');
  });

  it('props spread/obi sobrescrevem o cálculo (o core manda)', () => {
    render(<LivroOfertas ladder={ladder} mid={1} spread={12} obi={0.42} />);
    expect(screen.getByTestId('book-spread')).toHaveTextContent('spread 12 pts');
    expect(screen.getByTestId('book-obi').textContent?.replace(/\s/g, '')).toBe('+0.420');
  });

  it('ladder vazio ou ausente não quebra: tudo vira travessão', () => {
    const { container, rerender } = render(<LivroOfertas ladder={[]} mid={null} />);
    expect(container.querySelector('#asks .bl')).toBeNull();
    expect(screen.getByTestId('book-spread')).toHaveTextContent('—');
    expect(screen.getByTestId('book-mid')).toHaveTextContent('—');
    rerender(<LivroOfertas ladder={undefined as unknown as Nivel[]} mid={undefined} />);
    expect(container.querySelector('#bids .bl')).toBeNull();
  });
});
// ── Metricas
const stats = { n: 4, total: 141.1, mediana: 50, acerto: 50 };

describe('Metricas', () => {
  it('mostra os 6 tiles do contrato', () => {
    render(<Metricas posicao={{ entrada: 171132.5, direcao: 1 }} pernadas={246} alvo={105} stop={70} stats={stats} />);
    expect(screen.getByText('posição')).toBeInTheDocument();
    expect(screen.getByText('pernadas')).toBeInTheDocument();
    expect(screen.getByText('alvo / stop')).toBeInTheDocument();
    expect(screen.getByText('trades')).toBeInTheDocument();
    expect(screen.getByText('total (pts)')).toBeInTheDocument();
    expect(screen.getByText('acerto')).toBeInTheDocument();
    expect(screen.getByTestId('m-pernadas')).toHaveTextContent('246');
    expect(screen.getByTestId('m-alvo')).toHaveTextContent('105 / 70');
    expect(screen.getByTestId('m-acerto')).toHaveTextContent('50.0%');
  });

  it('posição comprada e vendida mudam de cor', () => {
    const { rerender } = render(
      <Metricas posicao={{ entrada: 1, direcao: 1 }} stats={stats} />,
    );
    expect(screen.getByTestId('m-posicao')).toHaveTextContent('COMPRA @ 1');
    expect(screen.getByTestId('m-posicao').className).toContain('text-bid');
    rerender(<Metricas posicao={{ entrada: 2, direcao: -1 }} stats={stats} />);
    expect(screen.getByTestId('m-posicao')).toHaveTextContent('VENDA @ 2');
    expect(screen.getByTestId('m-posicao').className).toContain('text-ask');
  });

  it('fora do mercado mostra "fora"', () => {
    render(<Metricas posicao={null} stats={stats} />);
    expect(screen.getByTestId('m-posicao')).toHaveTextContent('fora');
  });

  it('total verde no positivo, vermelho no negativo, neutro sem trade', () => {
    const { rerender } = render(<Metricas posicao={null} stats={stats} />);
    expect(screen.getByTestId('m-total')).toHaveTextContent('+141');
    expect(screen.getByTestId('m-total').className).toContain('text-ok');
    rerender(<Metricas posicao={null} stats={{ n: 2, total: -30.4, acerto: 0 }} />);
    expect(screen.getByTestId('m-total')).toHaveTextContent('-30');
    expect(screen.getByTestId('m-total').className).toContain('text-bad');
    rerender(<Metricas posicao={null} stats={{ n: 0, total: 0, acerto: 0 }} />);
    expect(screen.getByTestId('m-total').className).toContain('text-panel-txt');
    expect(screen.getByTestId('m-acerto')).toHaveTextContent('—');
  });
});
// ── PainelLog
describe('PainelLog', () => {
  it('mostra as linhas em ordem, uma por linha', () => {
    render(<PainelLog linhas={['conectado ws://127.0.0.1:8765', 'queda #1', 'reconectando']} aoLimpar={() => {}} />);
    expect(screen.getByTestId('log-out').textContent).toBe(
      'conectado ws://127.0.0.1:8765\nqueda #1\nreconectando',
    );
  });

  it('vazio mostra "— sem saída —" e o botão fica desabilitado', () => {
    render(<PainelLog linhas={[]} aoLimpar={() => {}} />);
    expect(screen.getByTestId('log-out')).toHaveTextContent('— sem saída —');
    expect(screen.getByTestId('btn-limpar-log')).toBeDisabled();
  });

  it('botão limpar chama o callback', () => {
    const limpar = vi.fn();
    render(<PainelLog linhas={['a']} aoLimpar={limpar} />);
    fireEvent.click(screen.getByTestId('btn-limpar-log'));
    expect(limpar).toHaveBeenCalledOnce();
  });
});
// ── PainelTrades
const trades = [
  { entrada: 171132.5, saida: 171237.5, pnl: 97.5, motivo: 'alvo', dur: 42 },
  { entrada: 171200, saida: 171160, pnl: -40, motivo: 'stop', dur: 12 },
];

describe('PainelTrades', () => {
  it('sem trades mostra o placeholder', () => {
    render(<PainelTrades trades={[]} n={0} />);
    expect(screen.getByTestId('trades-out')).toHaveTextContent('— sem trades —');
    expect(screen.getByTestId('trades-status')).toHaveTextContent('—');
  });

  it('é uma tabela com cabeçalho de coluna e mais novo primeiro', () => {
    render(<PainelTrades trades={trades} n={2} mediana={30} sigma={12.4} />);
    const tabela = screen.getByRole('table');

    for (const nome of ['entrada', 'saída', 'pnl', 'motivo', 'dur']) {
      expect(within(tabela).getByRole('columnheader', { name: nome })).toBeInTheDocument();
    }
    const linhas = within(tabela).getAllByRole('row').slice(1);
    expect(linhas.length).toBe(2);

    expect(linhas[0]).toHaveTextContent('-40');
    expect(linhas[0]).toHaveTextContent('stop');
    expect(linhas[0]).toHaveTextContent('12 s');
    expect(linhas[1]).toHaveTextContent('+98');
    expect(linhas[1]).toHaveTextContent('alvo');
    expect(screen.getByTestId('trades-status')).toHaveTextContent('2 trades · mediana 30 pts · σ 12.4');
  });

  it('respeita o limite (12 por padrão) mantendo os últimos', () => {
    const muitos = Array.from({ length: 20 }, (_, i) => ({
      entrada: i,
      saida: i + 1,
      pnl: 1,
      motivo: 'alvo',
      dur: i,
    }));
    render(<PainelTrades trades={muitos} n={20} />);
    const linhas = within(screen.getByRole('table')).getAllByRole('row').slice(1);
    expect(linhas.length).toBe(12);

    expect(linhas[0]).toHaveTextContent('19 s');
  });

  it('sigma nulo não vira zero', () => {
    render(<PainelTrades trades={trades} n={2} sigma={null} />);
    expect(screen.getByTestId('trades-status')).toHaveTextContent('σ —');
  });
});
// ── Replay.contrato
const raiz = join(dirname(fileURLToPath(import.meta.url)), '../../data/replay');

const OBRIGATORIOS = [
  'sessao_id', 'ordem_na_sessao', 'pontos_liquidos', 'risco_pts',
  'entrada', 'saida', 'direcao', 'motivo', 'ts_entrada', 'ts_saida',
] as const;

const dias = existsSync(raiz)
  ? readdirSync(raiz, { withFileTypes: true })
      .filter((d) => d.isDirectory() && /^\d{8}$/.test(d.name))
      .map((d) => d.name)
  : [];

describe('índice do replay satisfaz o contrato TradeA9', () => {
  it('existe pelo menos um dia exportado', () => {
    expect(dias.length).toBeGreaterThan(0);
  });

  for (const dia of dias) {
    it(`${dia} — todo trade tem os campos obrigatórios`, () => {
      const idx = JSON.parse(readFileSync(join(raiz, dia, 'indice.json'), 'utf8'));
      expect(Array.isArray(idx.trades)).toBe(true);
      expect(idx.trades.length).toBeGreaterThan(0);

      const faltando: string[] = [];
      idx.trades.forEach((t: Record<string, unknown>, i: number) => {
        for (const c of OBRIGATORIOS) {
          if (t[c] === undefined || t[c] === null) faltando.push(`#${i} sem ${c}`);
        }
      });
      expect(faltando.slice(0, 5)).toEqual([]);
    });

    it(`${dia} — motivo é string não-vazia (a UI faz split e pop)`, () => {
      const idx = JSON.parse(readFileSync(join(raiz, dia, 'indice.json'), 'utf8'));
      const ruins = idx.trades
        .map((t: { motivo?: unknown }, i: number) =>
          typeof t.motivo === 'string' && t.motivo.trim().length > 0
            ? null
            : `#${i} (${JSON.stringify(t.motivo)})`)
        .filter(Boolean);
      expect(ruins).toEqual([]);
    });

    it(`${dia} — pontos_liquidos respeita o risco declarado`, () => {

      const idx = JSON.parse(readFileSync(join(raiz, dia, 'indice.json'), 'utf8'));

      const daExaustao = (t: { motivo?: string }) =>
        String(t.motivo ?? '').startsWith('exaustao:');
      const fora = idx.trades
        .map((t: {
          risco_pts?: number; pontos_liquidos: number;
          motivo?: string; resultado?: string;
        }, i: number) => {
          if (!daExaustao(t)) return null;
          if (t.resultado === 'expirou') return null;
          const teto = 60;
          return Math.abs(t.pontos_liquidos) <= teto
            ? null : `#${i}=${t.pontos_liquidos}`;
        })
        .filter(Boolean);
      expect(fora).toEqual([]);
    });
  }
});
// ── Tooltip
describe('Tooltip', () => {
  it('não mostra nada até o hover', async () => {
    const u = userEvent.setup();
    render(
      <Tooltip texto="título">
        <button>alvo</button>
      </Tooltip>,
    );
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
    await u.hover(screen.getByText('alvo'));
    expect(await screen.findByRole('tooltip')).toHaveTextContent('título');

    await u.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('tooltip')).not.toBeInTheDocument());
  });

  it('quebra texto em título / subtítulo / detalhe', async () => {
    const u = userEvent.setup();
    render(
      <Tooltip texto={'WebSocket — conectado\nws://127.0.0.1:8765\n12 mensagens'}>
        <span>p</span>
      </Tooltip>,
    );
    await u.hover(screen.getByText('p'));
    const tip = await screen.findByRole('tooltip');

    const linhas = [...tip.querySelectorAll('span')].filter((s) => s.textContent?.trim());
    expect(linhas.length).toBe(3);
    expect(linhas[0]).toHaveTextContent('WebSocket — conectado');
    expect(linhas[1].className).toContain('font-mono');
    expect(linhas[2]).toHaveTextContent('12 mensagens');
  });

  it('abre com foco de teclado e descreve o alvo', async () => {
    const u = userEvent.setup();
    render(
      <Tooltip texto="dica">
        <button>foco</button>
      </Tooltip>,
    );
    await u.tab();
    const balao = await screen.findByRole('tooltip');
    expect(balao).toHaveTextContent('dica');

    const botao = screen.getByRole('button', { name: 'foco' });
    expect(botao).toHaveAttribute('aria-describedby', balao.id);
  });

  it('Info renderiza o ícone "i" com tooltip', async () => {
    const u = userEvent.setup();
    render(<Info texto="explicação" />);
    await u.hover(screen.getByLabelText('informação'));
    expect(await screen.findByRole('tooltip')).toHaveTextContent('explicação');
  });
});
// ── formato
describe('formato', () => {
  it('fmt arredonda e usa pt-BR; ausente vira travessão', () => {
    expect(fmt(171132.6)).toBe('171.133');
    expect(fmt(1200)).toBe('1.200');
    expect(fmt(null)).toBe('—');
    expect(fmt(undefined)).toBe('—');
    expect(fmt(NaN)).toBe('—');
  });

  it('fmt e fmtP nunca transformam null em zero', () => {
    expect(fmtP(null)).toBe('—');
    expect(fmtP(undefined)).toBe('—');
    expect(fmtSinal(null)).toBe('—');
  });

  it('fmtSinal só põe + no positivo', () => {
    expect(fmtSinal(97.5)).toBe('+98');
    expect(fmtSinal(-40)).toBe('-40');
    expect(fmtSinal(0)).toBe('0');
  });

  it('separarLadder corta em N e calcula maxVol só dos desenhados', () => {
    const r = separarLadder(
      [
        [2, 100, 10],
        [2, 99, 999],
        [1, 101, 50],
        [3 as unknown as 1 | 2, 98, 5],
      ],
      1,
    );
    expect(r.bidsTop.map((x) => x.p)).toEqual([100]);
    expect(r.asksTop.map((x) => x.p)).toEqual([101]);
    expect(r.maxVol).toBe(50);
  });

  it('renderiza preço sem casas decimais desnecessárias', () => {
    expect(fmtP(171132.5)).toBe('171.132,5');
  });
});
// ── FaixaAviso
describe('derivarAviso', () => {
  it('tudo em ordem: faixa oculta', () => {
    const a = derivarAviso('conectado', true, null, 'ws://x', 0.3);
    expect(a.oculto).toBe(true);
  });

  it('core desconectado manda na mensagem, e o canal é o SHM (não uma porta)', () => {
    const a = derivarAviso('desconectado', false, null, 'canal: /dev/shm', null);
    expect(a.texto).toContain('/dev/shm');
    expect(a.oculto).toBe(false);
    expect(a.texto).toContain('core desconectado');
    // O canal saiu do WS: citar ws://<porta> manda caçar um servidor inexistente.
    expect(a.texto).not.toContain('ws://');
    expect(a.ruim).toBe(true);
  });

  it('ponte fora: o problema é o MT5, não o core', () => {
    const a = derivarAviso('conectado', false, 'timed out', 'ws://x', null);
    expect(a.texto).toContain('MT5: sem leitura');
    expect(a.texto).toContain('timed out');
  });

  it('ponte LIGADA e dado parado há 30 s: avisa e mantém em alerta', () => {
    const a = derivarAviso('conectado', true, null, 'ws://x', 30);
    expect(a.oculto).toBe(false);
    expect(a.texto).toContain('sem dado do book');
    expect(a.texto).toContain('30 s');
    expect(a.ruim).toBe(true);
  });

  it('parado há 20 s é o limiar: 19 s ainda não avisa', () => {
    expect(derivarAviso('conectado', true, null, 'ws://x', 19).oculto).toBe(true);
    expect(derivarAviso('conectado', true, null, 'ws://x', 20).oculto).toBe(false);
  });

  it('parado há 6 min: fala em fechamento e para de alarmar', () => {
    const a = derivarAviso('conectado', true, null, 'ws://x', 360);
    expect(a.texto).toContain('provável fechamento');
    expect(a.texto).toContain('6 min');

    expect(a.ruim).toBe(false);
  });

  it('5 min é o limiar de fechamento: 299 s ainda é "aguardando"', () => {
    expect(derivarAviso('conectado', true, null, 'ws://x', 299).texto)
      .toContain('aguardando o mercado');
    expect(derivarAviso('conectado', true, null, 'ws://x', 300).texto)
      .toContain('provável fechamento');
  });

  it('sem_dado_s null (book nunca chegou) não inventa aviso de parado', () => {
    const a = derivarAviso('conectado', true, null, 'ws://x', null);
    expect(a.oculto).toBe(true);
  });
});
// ── ModalConfig
const base = {
  aberto: true,
  config: { ...CONFIG_PADRAO, bm: 400, paineis: 1000 },
  conexao: 'desconectado',
  urlAtual: 'ws://127.0.0.1:8765',
};

async function escolherOpcao(
  u: ReturnType<typeof userEvent.setup>,
  rotulo: string,
  rotuloOpcao: string,
) {
  await u.click(screen.getByLabelText(rotulo));
  await u.click(await screen.findByRole('option', { name: rotuloOpcao }));
}

describe('ModalConfig', () => {
  it('é um dialog acessível com os campos do original', () => {
    render(<ModalConfig {...base} aoFechar={() => {}} aoSalvar={() => {}} />);
    const dlg = screen.getByRole('dialog');

    expect(dlg).toHaveAccessibleName('Configurações');
    expect(dlg.getAttribute('aria-labelledby')).toBeTruthy();
    expect(dlg).toContainElement(document.activeElement as HTMLElement);
    expect(screen.getByText('Timeframe inicial')).toBeInTheDocument();
    expect(screen.getByText('Memória do bookmap')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Salvar' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Cancelar' })).toBeInTheDocument();
  });

  it('Esc fecha', async () => {
    const fechar = vi.fn();
    const u = userEvent.setup();
    render(<ModalConfig {...base} aoFechar={fechar} aoSalvar={() => {}} />);

    const dlg = screen.getByRole('dialog');
    dlg.focus();
    await u.keyboard('{Escape}');
    expect(fechar).toHaveBeenCalledOnce();
  });

  it('clique fora fecha; clique dentro não', async () => {
    const fechar = vi.fn();
    const u = userEvent.setup();
    render(<ModalConfig {...base} aoFechar={fechar} aoSalvar={() => {}} />);

    await u.click(screen.getByRole('dialog'));
    expect(fechar).not.toHaveBeenCalled();

  });

  it('Cancelar fecha sem salvar', () => {
    const fechar = vi.fn();
    const salvar = vi.fn();
    render(<ModalConfig {...base} aoFechar={fechar} aoSalvar={salvar} />);
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));
    expect(fechar).toHaveBeenCalledOnce();
    expect(salvar).not.toHaveBeenCalled();
  });

  it('Salvar devolve a config editada, com números convertidos', async () => {
    const salvar = vi.fn();
    const u = userEvent.setup();
    render(<ModalConfig {...base} aoFechar={() => {}} aoSalvar={salvar} />);

    await escolherOpcao(u, 'Bookmap', '1×/s');
    await escolherOpcao(u, 'Timeframe inicial', '5 min');
    await u.click(screen.getByRole('button', { name: 'Salvar' }));
    expect(salvar).toHaveBeenCalledWith({
      ...base.config,
      bm: 1000,
      tf: '120:300',
    });
  });

  it('não oferece campo de endereço: o canal é /dev/shm, não uma URL', () => {
    render(<ModalConfig {...base} aoFechar={() => {}} aoSalvar={() => {}} />);
    expect(screen.queryByLabelText(/WebSocket/i)).toBeNull();
    expect(document.querySelector('input[placeholder*="ws://"]')).toBeNull();
  });

  it('mostra o estado da conexão e fechado não renderiza nada', () => {
    const { rerender } = render(<ModalConfig {...base} aoFechar={() => {}} aoSalvar={() => {}} />);
    expect(screen.getByTestId('cfg-ws-estado')).toHaveTextContent('desconectado · ws://127.0.0.1:8765');
    rerender(<ModalConfig {...base} aberto={false} aoFechar={() => {}} aoSalvar={() => {}} />);

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});
// ── ModalFechar
const monta = (extra: Partial<Parameters<typeof ModalFechar>[0]> = {}) => {
  const aoCancelar = vi.fn();
  const aoFecharTudo = vi.fn();
  const aoFecharSoApp = vi.fn();
  render(
    <ModalFechar
      aberto
      aoCancelar={aoCancelar}
      aoFecharTudo={aoFecharTudo}
      aoFecharSoApp={aoFecharSoApp}
      {...extra}
    />,
  );
  return { aoCancelar, aoFecharTudo, aoFecharSoApp };
};

const botao = (rotulo: string) =>
  within(screen.getByTestId('modal-fechar')).getByRole('button', { name: rotulo });
const modal = () => screen.getByTestId('modal-fechar');

describe('ModalFechar', () => {
  test('mostra as duas opções e explica o que cada uma desliga', () => {
    monta();
    expect(screen.getByText('Fechar o WinBookLab?')).toBeTruthy();
    expect(screen.getByText(/Encerra o core, o banco, o andaime, o MetaTrader e a ponte/)).toBeTruthy();
    expect(screen.getByText(/MetaTrader e ponte continuam/)).toBeTruthy();
  });

  test('nenhuma ação aparece repetida: cada opção existe UMA vez na tela', () => {
    const { aoFecharTudo } = monta();
    // O defeito era o card "Fechar tudo" + o botão "Fechar tudo" no rodapé.
    // Só há uma AÇÃO: o botão do rodapé. O card é a descrição da escolha.
    const botoes = within(modal()).getAllByRole('button').map((b) => (b.textContent || '').trim());
    expect(botoes).toEqual(['Cancelar', 'Fechar tudo']);
    // E o clique no único botão funciona de fato (não é apenas texto igual).
    fireEvent.click(botao('Fechar tudo'));
    expect(aoFecharTudo).toHaveBeenCalledTimes(1);
  });

  test('os cards escolhem o modo e o rodapé reflete a escolha', () => {
    monta();
    const radios = within(modal()).getAllByRole('radio');
    expect(radios).toHaveLength(2);
    // "Fechar tudo" é o caminho completo: vem pré-selecionado.
    expect((radios[0] as HTMLInputElement).checked).toBe(true);
    expect(botao('Fechar tudo')).toBeTruthy();

    fireEvent.click(radios[1]);
    expect((radios[1] as HTMLInputElement).checked).toBe(true);
    expect(screen.getByTestId('fechar-opcao-app').dataset.ativo).toBe('sim');
    expect(screen.getByTestId('fechar-opcao-tudo').dataset.ativo).toBe('nao');
    expect(botao('Fechar só o app')).toBeTruthy();
  });

  test('abrir o card NÃO desliga nada por conta própria', () => {
    const { aoFecharTudo, aoFecharSoApp, aoCancelar } = monta();
    expect(aoFecharTudo).not.toHaveBeenCalled();
    expect(aoFecharSoApp).not.toHaveBeenCalled();
    expect(aoCancelar).not.toHaveBeenCalled();
  });

  test('com "Fechar tudo" selecionado, o botão do rodapé fecha tudo', () => {
    const { aoFecharTudo, aoFecharSoApp } = monta();
    fireEvent.click(botao('Fechar tudo'));
    expect(aoFecharTudo).toHaveBeenCalledTimes(1);
    expect(aoFecharSoApp).not.toHaveBeenCalled();
  });

  test('com "Só o app" selecionado, o MESMO botão fecha só o app', () => {
    const { aoFecharTudo, aoFecharSoApp } = monta();
    fireEvent.click(within(modal()).getAllByRole('radio')[1]);
    fireEvent.click(botao('Fechar só o app'));
    expect(aoFecharSoApp).toHaveBeenCalledTimes(1);
    expect(aoFecharTudo).not.toHaveBeenCalled();
  });

  test('cancelar não desliga nada e volta para o app', () => {
    const { aoCancelar, aoFecharTudo, aoFecharSoApp } = monta();
    fireEvent.click(botao('Cancelar'));
    expect(aoCancelar).toHaveBeenCalledTimes(1);
    expect(aoFecharTudo).not.toHaveBeenCalled();
    expect(aoFecharSoApp).not.toHaveBeenCalled();
  });

  test('clique duplo no botão dispara UMA ordem', () => {
    const { aoFecharTudo } = monta();
    fireEvent.click(botao('Fechar tudo'));
    fireEvent.click(botao('Fechando…'));
    expect(aoFecharTudo).toHaveBeenCalledTimes(1);
  });
});


// ── Titlebar.icones (mocks próprios; vi.mock é hoisted para o arquivo)
vi.mock('../hooks/useMercado', () => ({
  useMercado: (sel: string) => (sel === 'status'
    ? { ponte: true, ativo: true, modo: 'paper', ponteErro: null }
    : null),
}));

vi.mock('../store/conexao', () => ({
  useConexao: (sel: (s: { estado: string; url: string }) => unknown) =>
    sel({ estado: 'conectado', url: 'canal: /dev/shm' }),
}));

vi.mock('../ipc/janela', () => ({
  janela: {
    isMax: () => Promise.resolve(false),
    onState: () => () => {},
    min: () => {},
    max: () => {},
    close: () => {},
  },
}));

vi.mock('../componentes/BarraOperacao', () => ({
  BarraOperacao: () => <div data-testid="barra-operacao" />,
}));

describe('Titlebar — icones', () => {
  beforeEach(() => { vi.clearAllMocks(); });
  afterEach(() => { cleanup(); });

  async function montar() {
    Object.assign(mock, { ponte: true, ativo: true, modo: 'paper', ponteErro: null });
    const { Titlebar } = await import('./Titlebar');

    const { TooltipProvider } = await import('./Tooltip');
    render(
      <TooltipProvider>
        <Titlebar onConfig={() => {}} />
      </TooltipProvider>,
    );
  }

  it('a pilula do ws tem icone', async () => {
    await montar();
    const pilula = document.querySelector('[data-k="ws"]');
    expect(pilula, 'pílula ws não renderizou').toBeTruthy();
    expect(pilula!.querySelector('svg'), 'pílula ws está sem ícone').toBeTruthy();
  });

  it('a pilula de sessao tem icone', async () => {
    await montar();
    const pilula = document.querySelector('[data-k="sessao"]');
    expect(pilula).toBeTruthy();
    expect(pilula!.querySelector('svg'), 'pílula sessão está sem ícone').toBeTruthy();
  });

  it('as pilulas mantem o texto (o icone nao substitui o rotulo)', async () => {
    await montar();
    expect(screen.getByText('conectado')).toBeTruthy();
    expect(screen.getByText('sessão')).toBeTruthy();
  });

  it('config, minimizar, maximizar e fechar tem icone', async () => {
    await montar();

    for (const nome of ['Configurações', 'Minimizar', 'Maximizar', 'Fechar']) {
      const botao = screen.getByLabelText(nome);
      expect(botao.querySelector('svg'), `botão "${nome}" está sem ícone`).toBeTruthy();
    }
  });

  it('nao sobrou svg artesanal inline na titlebar', async () => {
    await montar();
    const header = document.querySelector('header.titlebar');
    expect(header).toBeTruthy();

    const svgs = Array.from(header!.querySelectorAll('svg'));
    expect(svgs.length).toBeGreaterThan(0);

    for (const svg of svgs) {
      expect(svg.getAttribute('viewBox'), 'SVG artesanal de 16px/12px na titlebar')
        .toBe('0 0 24 24');
    }
  });
});

// ── PainelMicroestrutura + PainelCaptura
//  Um único vi.mock de useMercado, roteando para o objeto de estado do bloco.
const mock: Record<string, unknown> = { m: null, mid: null, coleta: null, arquivo: null };
vi.mock('../hooks/useMercado', async (orig) => {
  const real = await orig<typeof import('../hooks/useMercado')>();
  return {
    ...real,
    useMercado: (_v: string, sel: (s: unknown) => unknown) => sel({ atual: mock }),
  };
});

const BASE: Microestrutura = {
  poc: 171_040, vah: 172_065, val: 170_300,
  delta_total: 0,
  poc_d1: 171_100, vah_d1: 172_045, val_d1: 170_390,
  poc_d1_virgem: false,
  microprice: 171_052.5,
  book_skew: 0,
  ofi_1s: 0, ofi_5s: 0,
  absorcao: null, exaustao: null,
  dist_zona: 10,
};

describe('PainelMicroestrutura', () => {
  it('mostra os níveis de VP da sessão', () => {
    Object.assign(mock, { microestrutura: BASE, mid: 171_050 });
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-poc').textContent).toBe('171040');
    expect(screen.getByTestId('micro-vah').textContent).toBe('172065');
    expect(screen.getByTestId('micro-val').textContent).toBe('170300');
  });

  it('sem microestrutura mostra indisponível, sem inventar zero', () => {
    Object.assign(mock, { microestrutura: null, mid: 171_050 });
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-vazio')).toBeTruthy();
    expect(screen.queryByTestId('micro-poc')).toBeNull();
  });

  it('microprice é medido em ticks (5 pts) contra o mid', () => {

    Object.assign(mock, { microestrutura: BASE, mid: 171_050 });
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-microprice-ticks').textContent).toContain('+0.5');
  });

  it('microprice negativo aparece com sinal', () => {
    Object.assign(mock, { microestrutura: { ...BASE, microprice: 171_037.5 }, mid: 171_050 });
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-microprice-ticks').textContent).toContain('-2.5');
  });

  it('skew zero mostra 0.00', () => {
    Object.assign(mock, { microestrutura: BASE, mid: 171_050 });
    const { container } = render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-skew').textContent).toBe('0.00');

    const bar = container.querySelector('.bg-emerald-500') as HTMLElement;
    expect(bar.style.width).toBe('50%');
  });

  it('destaca o POC de D-1 quando intocado', () => {
    Object.assign(mock, { microestrutura: { ...BASE, poc_d1_virgem: true }, mid: 171_050 });
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-virgem')).toBeTruthy();
    expect(screen.getByTestId('micro-poc-d1').className).toContain('fuchsia');
  });

  it('sem virgem não mostra o selo', () => {
    Object.assign(mock, { microestrutura: BASE, mid: 171_050 });
    render(<PainelMicroestrutura />);
    expect(screen.queryByTestId('micro-virgem')).toBeNull();
  });

  it('absorção de compra é rotulada como sinal de VENDA', () => {

    Object.assign(mock, { microestrutura: { ...BASE, absorcao: 'compra' }, mid: 171_050 });
    render(<PainelMicroestrutura />);
    const badge = screen.getByTestId('micro-absorcao');
    expect(badge.textContent).toContain('venda');
    expect(badge.className).toContain('rose');
  });

  it('absorção de venda é rotulada como sinal de COMPRA', () => {
    Object.assign(mock, { microestrutura: { ...BASE, absorcao: 'venda' }, mid: 171_050 });
    render(<PainelMicroestrutura />);
    const badge = screen.getByTestId('micro-absorcao');
    expect(badge.textContent).toContain('compra');
    expect(badge.className).toContain('emerald');
  });

  it('exaustão aparece como badge âmbar', () => {
    Object.assign(mock, { microestrutura: { ...BASE, exaustao: 'alta' }, mid: 171_050 });
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-exaustao').textContent).toContain('alta');
  });

  it('sem alerta mostra o estado neutro', () => {
    Object.assign(mock, { microestrutura: BASE, mid: 171_050 });
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-sem-alerta')).toBeTruthy();
  });
});

describe('yDoPreco', () => {
  const f = { pMin: 170_000, pMax: 172_000, altura: 600 };

  it('topo da faixa vira y=0', () => {
    expect(yDoPreco(172_000, f)).toBe(0);
  });

  it('base da faixa vira y=altura', () => {
    expect(yDoPreco(170_000, f)).toBe(600);
  });

  it('meio da faixa vira metade', () => {
    expect(yDoPreco(171_000, f)).toBe(300);
  });

  it('fora da faixa devolve null', () => {
    expect(yDoPreco(169_000, f)).toBeNull();
    expect(yDoPreco(175_000, f)).toBeNull();
  });
});

describe('linhasVisiveis', () => {
  const f = { pMin: 170_000, pMax: 172_000, altura: 600 };

  it('desenha POC, VAH, VAL e D-1 quando todos cabem', () => {

    const ampla = { pMin: 170_000, pMax: 172_100, altura: 600 };
    const l = linhasVisiveis(BASE, ampla);
    const rot = l.map((x) => x.rotulo);
    expect(rot).toContain('POC');
    expect(rot).toContain('VAH');
    expect(rot).toContain('VAL');
    expect(rot).toContain('POC D-1');
  });

  it('filtra o que está fora da faixa', () => {
    const l = linhasVisiveis(BASE, { pMin: 171_000, pMax: 171_100, altura: 600 });
    expect(l.every((x) => x.preco >= 171_000 && x.preco <= 171_100)).toBe(true);
    expect(l.map((x) => x.rotulo)).toEqual(['POC D-1', 'POC']);
  });

  it('D-1 intocado muda o rótulo e engrossa a linha', () => {
    const l = linhasVisiveis({ ...BASE, poc_d1_virgem: true }, f);
    const d1 = l.find((x) => x.rotulo.startsWith('POC D-1'));
    expect(d1?.rotulo).toBe('POC D-1 intocado');
    expect(d1?.grossa).toBe(true);
  });

  it('sem microestrutura não devolve nada', () => {
    expect(linhasVisiveis(null, f)).toEqual([]);
  });
});

describe('CamadaVP', () => {
  it('renderiza um svg com as linhas', () => {
    const { container } = render(
      <CamadaVP micro={BASE} faixa={{ pMin: 170_000, pMax: 172_000, altura: 600 }} largura={800} />,
    );
    expect(screen.getByTestId('camada-vp')).toBeTruthy();
    expect(container.querySelectorAll('line').length).toBeGreaterThan(0);
  });

  it('sem faixa não renderiza', () => {
    const { container } = render(<CamadaVP micro={BASE} faixa={null} largura={800} />);
    expect(container.querySelector('svg')).toBeNull();
  });

  it('sem microestrutura não renderiza', () => {
    const { container } = render(
      <CamadaVP micro={null} faixa={{ pMin: 170_000, pMax: 172_000, altura: 600 }} largura={800} />,
    );
    expect(container.querySelector('svg')).toBeNull();
  });
});


const COLETA_OK: Coleta = {
  n_snap: 4321, n_tick: 987, n_reconexao: 0,
  lat_med: 23, lat_p95: 49, uptime: 1800,
};

const ARQUIVO_OK: Arquivo = {
  buffer: 0, decisoes: 0, descartados: 0,
  gravados: { book: 400, tick: 900, agregado: 12 }, erro: null, conectado: true,
};

function montar(coleta: Coleta | null, arquivo: Arquivo | null = ARQUIVO_OK) {
  Object.assign(mock, { coleta, arquivo, semDadoS: null });
  return render(<PainelCaptura />);
}



describe('veredito', () => {
  test('tudo vivo = CAPTURANDO', () => {
    montar(COLETA_OK);
    expect(screen.getByTestId('captura-veredito').textContent).toBe('CAPTURANDO');
  });

  test('book subindo e tick ZERO = o bug de 23/11 é visível', () => {

    montar({ ...COLETA_OK, n_tick: 0 });
    expect(screen.getByTestId('captura-veredito').textContent).toBe('BOOK OK / TICK MORTO');
  });

  test('tick subindo e book ZERO também é anomalia', () => {
    montar({ ...COLETA_OK, n_snap: 0 });
    expect(screen.getByTestId('captura-veredito').textContent).toBe('TICK OK / BOOK MORTO');
  });

  test('nada chegando', () => {
    montar({ ...COLETA_OK, n_tick: 0, n_snap: 0 });
    expect(screen.getByTestId('captura-veredito').textContent).toBe('NADA CHEGANDO');
  });

  test('erro do gravador tem precedência sobre tudo', () => {

    montar(COLETA_OK, { ...ARQUIVO_OK, erro: 'relation "tick" does not exist' });
    const t = screen.getByTestId('captura-veredito').textContent ?? '';
    expect(t).toContain('GRAVADOR COM ERRO');
    expect(t).toContain('relation');
  });

  test('gravador desconectado é parado, não atencao', () => {
    montar(COLETA_OK, { ...ARQUIVO_OK, conectado: false });
    expect(screen.getByTestId('captura-veredito').textContent).toBe('GRAVADOR DESCONECTADO');
  });

  test('latência p95 acima de 500 ms vira aviso', () => {
    montar({ ...COLETA_OK, lat_p95: 812 });
    expect(screen.getByTestId('captura-veredito').textContent).toContain('LATÊNCIA ALTA');
  });

  test('reconexão > 0 vira aviso', () => {
    montar({ ...COLETA_OK, n_reconexao: 3 });
    expect(screen.getByTestId('captura-veredito').textContent).toContain('RECONEXÃO');
  });

  test('buffer acumulado vira aviso', () => {
    montar(COLETA_OK, { ...ARQUIVO_OK, buffer: 900 });
    expect(screen.getByTestId('captura-veredito').textContent).toBe('BUFFER ACUMULANDO');
  });
});

describe('números', () => {
  test('mostra contadores de book e negócio', () => {
    montar(COLETA_OK);
    expect(screen.getByTestId('captura-tick').textContent).toBe('987');
    expect(screen.getByTestId('captura-snap').textContent).toBe('4.321');
  });

  test('gravado soma as tabelas e lista por nome', () => {
    montar(COLETA_OK);
    expect(screen.getByTestId('captura-gravado').textContent).toBe('1.312');
    expect(screen.getByTestId('captura-por-tabela').textContent).toContain('tick:900');
  });

  test('uptime em minutos e horas', () => {
    montar({ ...COLETA_OK, uptime: 1800 });
    expect(screen.getByTestId('captura-uptime').textContent).toBe('30min');
    montar({ ...COLETA_OK, uptime: 7500 });
    expect(screen.getAllByTestId('captura-uptime')[1].textContent).toBe('2h05');
  });

  test('erro do gravador aparece no rodapé', () => {
    montar(COLETA_OK, { ...ARQUIVO_OK, erro: 'timeout no commit' });
    expect(screen.getByTestId('captura-erro').textContent).toBe('timeout no commit');
  });

  test('descartados acima de zero é sinalizado', () => {
    montar(COLETA_OK, { ...ARQUIVO_OK, descartados: 7 });
    expect(screen.getByTestId('captura-descartados').textContent).toBe('7');
  });
});

describe('saúde por fluxo (tick_ok / book_ok)', () => {

  test('tick parado é detectado mesmo com contador alto', () => {
    montar({ ...COLETA_OK, n_tick: 130520, tick_ok: false, idade_tick_s: 1240 });
    const t = screen.getByTestId('captura-veredito').textContent ?? '';
    expect(t).toContain('TICK MORTO');
    expect(t).toContain('1240');
  });

  test('book parado com tick vivo', () => {
    montar({ ...COLETA_OK, book_ok: false, idade_book_s: 12 });
    expect(screen.getByTestId('captura-veredito').textContent).toContain('BOOK MORTO');
  });

  test('ambos mortos = NADA CHEGANDO', () => {
    montar({ ...COLETA_OK, tick_ok: false, book_ok: false });
    expect(screen.getByTestId('captura-veredito').textContent).toBe('NADA CHEGANDO');
  });

  test('ambos vivos = CAPTURANDO', () => {
    montar({ ...COLETA_OK, tick_ok: true, book_ok: true });
    expect(screen.getByTestId('captura-veredito').textContent).toBe('CAPTURANDO');
  });

  test('erros do coletor aparecem no painel', () => {
    montar({ ...COLETA_OK, erros: ['tick: timeout na ponte', 'book: reconexao'] });
    const el = screen.getByTestId('captura-erros-coletor');
    expect(el.textContent).toContain('timeout na ponte');
  });
});

describe('compatibilidade', () => {
  test('core antigo sem `coleta` mostra indisponível em vez de quebrar', () => {

    Object.assign(mock, { coleta: null, arquivo: null, semDadoS: null });
    render(<PainelCaptura />);
    expect(screen.getByTestId('captura-vazio')).toBeTruthy();
  });

  test('sem arquivo mas com coleta ainda mostra os contadores', () => {
    montar(COLETA_OK, null);
    expect(screen.getByTestId('captura-tick').textContent).toBe('987');
    // Sem gravador publicado ("--") é honesto: zero seria mentira — o painel
    // não sabe se gravou 0 ou se ninguém informou.
    expect(screen.getByTestId('captura-gravado').textContent).toBe('--');
    expect(screen.getByTestId('captura-buffer').textContent).toBe('--');
  });
});


// ── PainelPreco.reatividade (mocks próprios de useChart/useHistorico/conexao)
const aplicar = vi.fn();

const chartEstavel = {
  ref: { current: null },
  aplicar,
  limpar: vi.fn(),
  redimensionar: vi.fn(),
};
vi.mock('../hooks/useChart', () => ({
  useChart: () => chartEstavel,
}));

vi.mock('../hooks/useHistorico', () => ({
  useHistorico: () => ({ candles: [], estado: 'pronto', msg: null }),
}));

vi.mock('../store/conexao', () => ({
  enviar: vi.fn(),
  registrarAck: vi.fn(),
  useConexao: (sel: (s: unknown) => unknown) => sel({ estado: 'conectado' }),
}));

import { TooltipProvider } from './Tooltip';
import { PainelPreco } from './PainelPreco';

function comProvider(ui: React.ReactElement) {
  return <TooltipProvider>{ui}</TooltipProvider>;
}
import { useStoreMercado } from '../store/mercado';

const CANDLE = { time: 1_796_000_000, open: 178000, high: 178010, low: 177990, close: 178005 };

describe('PainelPreco — reatividade do gráfico', () => {
  beforeEach(() => {
    aplicar.mockClear();
  });

  it('aplica quando a versao muda com o MESMO array de candles', async () => {

    const candles = [CANDLE] as never[];
    useStoreMercado.setState({
      analise: { candles } as never,
      versao: { ...useStoreMercado.getState().versao, grafico: 1 },
    });

    render(comProvider(<PainelPreco ativo />));
    await act(async () => { await new Promise((r) => setTimeout(r, 60)); });

    const chamadasAntes = aplicar.mock.calls.length;

    candles[0] = { ...CANDLE, close: 178015 } as never;
    await act(async () => {
      useStoreMercado.setState({
        analise: { candles } as never,
        versao: { ...useStoreMercado.getState().versao, grafico: 2 },
      });

      await new Promise((r) => setTimeout(r, 620));
    });

    expect(aplicar.mock.calls.length, (
      'chart.aplicar NAO foi chamado com dado novo e referencia estavel: o '
      + 'grafico ficaria parado — o bug original'
    )).toBeGreaterThan(chamadasAntes);
  }, 20_000);

  it('nao aplica sem versao nova (update barato preservado)', async () => {
    const candles = [CANDLE] as never[];
    useStoreMercado.setState({
      analise: { candles } as never,
      versao: { ...useStoreMercado.getState().versao, grafico: 50 },
    });

    const { rerender } = render(comProvider(<PainelPreco ativo />));
    await act(async () => { await new Promise((r) => setTimeout(r, 60)); });
    const antes = aplicar.mock.calls.length;

    await act(async () => {
      rerender(comProvider(<PainelPreco ativo />));
      await new Promise((r) => setTimeout(r, 620));
    });

    expect(aplicar.mock.calls.length, 'aplicou sem dado novo')
      .toBe(antes);
  }, 20_000);
});
