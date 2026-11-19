// FaixaAviso.test — a decisão de "o que dizer ao operador" é pura, então é
// aqui que ela é testada. O componente só desenha.
//
// O CASO QUE MOTIVOU (medido 19/11, mercado fechado às 18:25):
//   `ponte=true, ativo=true, mid=167567.5` e o book a 0 snapshot/s. A faixa
//   ficava OCULTA e a tela dizia tudo verde com preço de 3 min atrás. O
//   operador olhava um preço parado achando que era o atual.
import { describe, expect, it } from 'vitest';
import { derivarAviso } from '../FaixaAviso';

describe('derivarAviso', () => {
  it('tudo em ordem: faixa oculta', () => {
    const a = derivarAviso('conectado', true, null, 'ws://x', 0.3);
    expect(a.oculto).toBe(true);
  });

  it('core desconectado manda na mensagem, com a URL', () => {
    const a = derivarAviso('desconectado', false, null, 'ws://127.0.0.1:8765', null);
    expect(a.oculto).toBe(false);
    expect(a.texto).toContain('core desconectado');
    expect(a.texto).toContain('ws://127.0.0.1:8765');
    expect(a.ruim).toBe(true);
  });

  it('ponte fora: o problema é o MT5, não o core', () => {
    const a = derivarAviso('conectado', false, 'timed out', 'ws://x', null);
    expect(a.texto).toContain('MT5: sem leitura');
    expect(a.texto).toContain('timed out');
  });

  // --------- o caso do mercado fechado ----------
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
    // Depois de 5 min o caso provável é mercado fechado, não falha: o alerta
    // deixa de ser vermelho para não treinar o operador a ignorar.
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
