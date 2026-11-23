// PainelCaptura — o app tem de dizer "estou capturando?" com número.
//
// CASO REAL QUE ORIGINOU ESTES TESTES (23/11/2026)
//   O tick ficou 3 dias morto: o cursor pedia um segundo no futuro (fuso do
//   servidor MT5) e `copy_ticks_from` devolvia 0. O book seguia gravando e o
//   preço andava na tela — nada indicava problema. O frame do WebSocket já
//   trazia `coleta` e `arquivo`; o front descartava os dois.
//
//   O veredito "BOOK OK / TICK MORTO" é o teste mais importante deste
//   arquivo: é a frase que faltou no dia em que se perdeu a coleta.
import { describe, expect, test, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { PainelCaptura } from '../PainelCaptura';
import { useMercado } from '../../hooks/useMercado';
import type { Arquivo, Coleta } from '../../nucleo/tipos';

// O painel lê do store por `useMercado(sel)`. Aqui a gente troca o hook por
// uma função que aplica o seletor num estado controlado — mesma técnica dos
// outros testes de painel.
vi.mock('../../hooks/useMercado', () => ({
  useMercado: vi.fn(),
}));

const COLETA_OK: Coleta = {
  n_snap: 4321, n_tick: 987, n_reconexao: 0,
  lat_med: 23, lat_p95: 49, uptime: 1800,
};

const ARQUIVO_OK: Arquivo = {
  buffer: 0, decisoes: 0, descartados: 0,
  gravados: { book: 400, tick: 900, agregado: 12 }, erro: null, conectado: true,
};

function montar(coleta: Coleta | null, arquivo: Arquivo | null = ARQUIVO_OK) {
  (useMercado as unknown as ReturnType<typeof vi.fn>).mockImplementation((_k, sel) =>
    sel({ atual: { coleta, arquivo, semDadoS: null } }),
  );
  return render(<PainelCaptura />);
}

beforeEach(() => {
  (useMercado as unknown as ReturnType<typeof vi.fn>).mockReset();
});

describe('veredito', () => {
  test('tudo vivo = CAPTURANDO', () => {
    montar(COLETA_OK);
    expect(screen.getByTestId('captura-veredito').textContent).toBe('CAPTURANDO');
  });

  test('book subindo e tick ZERO = o bug de 23/11 é visível', () => {
    // Exatamente o estado que passou 3 dias sem ninguém notar.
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
    // Dado chegando e não gravando é o pior caso: parece captura, não é.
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
    expect(screen.getByTestId('captura-snap').textContent).toBe('4.321'); // pt-BR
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
  // INCIDENTE 23/11: o tick parou às 10:04 e o contador `n_tick` ficou em
  // 130.520, congelado. Com `n_tick > 0` o veredito antigo dizia CAPTURANDO.
  // Os booleanos derivam da IDADE do último dado, então pegam o congelamento.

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
    // O app tem de rodar contra core velho: a Fase 1 só passou a publicar isso.
    (useMercado as unknown as ReturnType<typeof vi.fn>).mockImplementation((_k, sel) =>
      sel({ atual: { coleta: null, arquivo: null, semDadoS: null } }),
    );
    render(<PainelCaptura />);
    expect(screen.getByTestId('captura-vazio')).toBeTruthy();
  });

  test('sem arquivo mas com coleta ainda mostra os contadores', () => {
    montar(COLETA_OK, null);
    expect(screen.getByTestId('captura-tick').textContent).toBe('987');
    expect(screen.getByTestId('captura-gravado').textContent).toBe('0');
  });
});
