// testes do nucleo — `node --test tests/`
// Tudo aqui roda sem Electron e sem navegador: prova de que a logica de dado
// (contrato, ring, candles, reconexao) esta certa antes de olhar para pixel.
'use strict';

const test = require('node:test');
const assert = require('node:assert');

const N = require('../renderer/carregador');      // monta Nucleo na ordem do HTML
const contrato = N.contrato;
const { BufferColunas } = N.buffer;
const { AgregadorCandles } = N.candles;
const { PoliticaReconexao, ClienteWS } = N.reconexao;
const Operacao = N.operacao;

// ---------- contrato ----------
test('contrato: mensagem completa do contrato e normalizada', () => {
  const e = contrato.estado({
    ts: 1763481600.5,
    mid: 132480,
    ladder: [['ask', 132485, '12'], ['bid', 132475, 30]],
    zonas: [[132400, 132450]],
    pernadas: 3,
    alvo: 80,
    stop: 40,
    posicao: { entrada: 132480, direcao: 1, alvoPreco: 132560, stopPreco: 132440 },
    trades: [{ entrada: 132400, saida: 132480, pnl: 80, motivo: 'alvo', dur: 42 }],
    stats: { n: 7, total: 210, mediana: 30, acerto: 57.1 },
    sigma: 12.4,
  });
  assert.equal(e.ts, 1763481600.5);
  assert.equal(e.mid, 132480);
  assert.deepEqual(e.ladder, [[1, 132485, 12], [2, 132475, 30]]);
  assert.equal(e.pernadas, 3);
  assert.equal(e.posicao.direcao, 1);
  assert.equal(e.stats.n, 7);
  assert.equal(e.sigma, 12.4);
});

test('contrato: posicao null continua null e campos faltando viram padrao', () => {
  const e = contrato.estado({ ts: 1, mid: 100, posicao: null });
  assert.equal(e.posicao, null);
  assert.deepEqual(e.trades, []);
  assert.deepEqual(e.stats, { n: 0, total: 0, mediana: 0, acerto: 0 });
  assert.equal(e.alvo, null);
});

test('contrato: sem ts a mensagem e descartada (nao existe coluna sem tempo)', () => {
  assert.equal(contrato.estado({ mid: 1 }), null);
  assert.equal(contrato.estado({ ts: 'abc', mid: 1 }), null);
  assert.equal(contrato.estado(null), null);
});

test('contrato: envelope aceita string, rejeita tipo desconhecido e lixo', () => {
  const ok = contrato.envelope(JSON.stringify({ tipo: 'estado', dados: { ts: 5, mid: 9 } }));
  assert.equal(ok.dados.ts, 5);
  assert.equal(contrato.envelope('{"tipo":"log"}'), null);
  assert.equal(contrato.envelope('nao e json'), null);
  assert.equal(contrato.envelope({ tipo: 'estado', dados: {} }), null);
});

// ---------- contrato: estado da operacao ----------
test('contrato: ativo/ponte/ponte_erro fazem parte do contrato', () => {
  const e = contrato.estado({ ts: 1, ativo: true, ponte: true, ponte_erro: null });
  assert.equal(e.ativo, true);
  assert.equal(e.ponte, true);
  assert.equal(e.ponteErro, null);
});

test('contrato: modo sai normalizado em minusculo e paper por padrao', () => {
  assert.equal(contrato.estado({ ts: 1, modo: 'REAL' }).modo, 'real');
  assert.equal(contrato.estado({ ts: 1 }).modo, 'paper');
});

test('contrato: ativo so vira true com booleano; ponte ausente/vazia = fora', () => {
  const e = contrato.estado({ ts: 1, ativo: 'sim', ponte: '' });
  assert.equal(e.ativo, false);
  assert.equal(e.ponte, false);       // '' e ausente: nunca "ligada" por engano
});

// ---------- operacao: um botao, um estado ----------
test('operacao: ligado so quando leitura e regra concordam', () => {
  assert.equal(Operacao.derivar({ ponte: true, ativo: true }).estado, 'ligado');
  assert.equal(Operacao.derivar({ ponte: true, ativo: false }).estado, 'ligando');
  assert.equal(Operacao.derivar({ ponte: false, ativo: false }).estado, 'parado');
});

test('operacao: leitura fora com motivo vira falhou e mostra o motivo', () => {
  const op = Operacao.derivar({ ponte: false, ativo: false, ponteErro: 'initialize recusado' });
  assert.equal(op.estado, 'falhou');
  assert.equal(op.erro, 'initialize recusado');
});

test('operacao: sem leitura o estado nunca e "ligado"', () => {
  // sem frame: desconhecido; frame vazio: parado (a leitura esta fechada)
  assert.equal(Operacao.derivar(null).estado, 'desconhecido');
  assert.equal(Operacao.derivar({}).estado, 'parado');
});

test('operacao: parado nao volta no meio do clique (memoria curta)', () => {
  const mem = {};
  const t = 1_000_000;
  assert.equal(Operacao.derivar({ ponte: false, ativo: false }, t, mem).estado, 'parado');
  // o push que chega logo depois do envio de "ligar" ainda e o de antes
  assert.equal(Operacao.derivar({ ponte: false, ativo: false }, t + 300, mem).estado, 'parado');
  mem.estado = 'ligando'; mem.em = t + 300;          // o app enviou o comando
  assert.equal(Operacao.derivar({ ponte: false, ativo: false }, t + 600, mem).estado, 'ligando');
  // passado o prazo, a verdade do core vale de novo
  assert.equal(Operacao.derivar({ ponte: false, ativo: false }, t + 300 + Operacao.VALIDADE_MS + 1, mem).estado, 'parado');
});

test('operacao: acao do clique — parado liga, ligado para, Shift pede real', () => {
  assert.deepEqual(Operacao.acao('parado', false), { cmd: 'ligar', modo: 'paper' });
  assert.deepEqual(Operacao.acao('falhou', false), { cmd: 'ligar', modo: 'paper' });
  assert.deepEqual(Operacao.acao('ligado', false), { cmd: 'parar' });
  assert.deepEqual(Operacao.acao('ligando', false), { cmd: 'parar' });
  const real = Operacao.acao('parado', true);
  assert.equal(real.cmd, 'ligar');
  assert.equal(real.modo, 'real');
  // Shift com a operacao ligada em paper = trocar para real, nao parar
  assert.deepEqual(Operacao.acao('ligado', true), { cmd: 'ligar', modo: 'real', shifts: true });
});

test('contrato: ladder tolera linha quebrada sem derrubar o resto', () => {
  const l = contrato.ladder([['bid', 10, 5], ['x', 11, 1], [1, null, 3], ['ask', 12, 2], 'lixo']);
  assert.deepEqual(l, [[2, 10, 5], [1, 12, 2]]);
});

// ---------- buffer circular ----------
test('buffer: push mantem ordem e descarta repetido e atrasado', () => {
  const b = new BufferColunas(10);
  assert.equal(b.push({ ts: 3, mid: 10, ladder: [[2, 5, 1]] }), true);
  assert.equal(b.push({ ts: 3, mid: 10, ladder: [[2, 5, 1]] }), true);   // mesmo ts = atualiza
  assert.equal(b.tamanho, 1);
  assert.equal(b.push({ ts: 2, mid: 9, ladder: [] }), false);            // atrasado
  assert.equal(b.descartes, 1);
  assert.equal(b.push({ ts: 4, mid: 11, ladder: [[1, 6, 2]] }), true);
  assert.equal(b.tamanho, 2);
  assert.equal(b.ultima().ts, 4);
});

test('buffer: enche e sobrescreve a coluna mais velha', () => {
  const b = new BufferColunas(3);
  for (let i = 1; i <= 5; i++) b.push({ ts: i, mid: 100 + i, ladder: [[2, 100, i]] });
  assert.equal(b.tamanho, 3);
  assert.equal(b.total, 5);
  assert.deepEqual([0, 1, 2].map(i => b.em(i).ts), [3, 4, 5]);
  assert.equal(b.em(-1), null);
  assert.equal(b.em(3), null);
});

test('buffer: faixa de precos ignora mid e colunas vazias', () => {
  const b = new BufferColunas(10);
  b.push({ ts: 1, mid: 999999, ladder: [[2, 130, 1], [1, 145, 1]] });
  b.push({ ts: 2, mid: null, ladder: [] });
  const f = b.faixaPrecos();
  assert.deepEqual(f, { lo: 130, hi: 145 });
});

test('buffer: celulas descartam volume zero (nao pinta parede vazia)', () => {
  const b = new BufferColunas(4);
  b.push({ ts: 1, mid: 1, ladder: [[2, 10, 0], [2, 11, 7]] });
  assert.deepEqual(b.em(0).celulas, [[2, 11, 7]]);
});

// ---------- candles ----------
test('candles: agrega por balde e fecha o candle certo', () => {
  const a = new AgregadorCandles(60);
  a.push(100, 10); a.push(110, 12); a.push(119, 9);   // balde 60..119
  a.push(120, 15);                                     // novo balde 120..179
  assert.equal(a.tamanho, 2);
  const c0 = a.lista[0];
  assert.deepEqual(c0, { time: 60, open: 10, high: 12, low: 9, close: 9 });
  assert.equal(a.ultimo.time, 120);
  assert.equal(a.ultimo.open, 15);
});

test('candles: fora de ordem nao reescreve candle fechado', () => {
  const a = new AgregadorCandles(60);
  a.push(120, 15);
  assert.equal(a.push(100, 99), null);
  assert.equal(a.lista[0].low, 15);
});

test('candles: troca de bucket reconstroi a partir do historico cru', () => {
  const a = new AgregadorCandles(60);
  a.push(100, 10); a.push(110, 12); a.push(130, 14);
  const brutos = [[100, 10], [110, 12], [130, 14]];
  // trocar o balde = criar agregador novo e reconstruir do raw (Estado faz isso)
  const b = new AgregadorCandles(300);
  b.reconstruir(brutos);
  assert.equal(b.tamanho, 1);
  assert.equal(b.ultimo.time, 0);
  assert.deepEqual([b.ultimo.open, b.ultimo.high, b.ultimo.low, b.ultimo.close], [10, 14, 10, 14]);
});

test('candles: respeita o teto de memoria', () => {
  const a = new AgregadorCandles(1, 5);
  for (let t = 0; t < 20; t++) a.push(t, t);
  assert.equal(a.tamanho, 5);
  assert.equal(a.primeiro.time, 15);
});

// ---------- reconexao ----------
test('reconexao: 2 s no inicio, dobra, para em 30 s', () => {
  const p = new PoliticaReconexao();
  assert.deepEqual([p.proxima(), p.proxima(), p.proxima()], [2000, 4000, 8000]);
  for (let i = 0; i < 10; i++) p.proxima();
  assert.equal(p.proxima(), 30000);
  p.reset();
  assert.equal(p.proxima(), 2000);
});

// ClienteWS contra um servidor de verdade (porta efemera) — o contrato e JSON
// por frame, entao um servidor minimo que chama onmessage basta para provar
// conexao, recepcao, queda e reconexao.
function servidorFalso(porta) {
  const { createServer } = require('node:http');
  const srv = createServer();
  const conns = new Set();
  srv.on('upgrade', (req, sock) => {
    const accept = require('node:crypto').createHash('sha1')
      .update(req.headers['sec-websocket-key'] + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11')
      .digest('base64');
    sock.write('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n' +
      `Sec-WebSocket-Accept: ${accept}\r\n\r\n`);
    conns.add(sock);
    sock.on('close', () => conns.delete(sock));
    sock.on('error', () => conns.delete(sock));
    srv.emissores.push(sock);
  });
  srv.emissores = [];
  srv.frame = (texto) => {
    const p = Buffer.from(texto);
    const cab = p.length < 126 ? Buffer.from([0x81, p.length])
      : Buffer.from([0x81, 126, p.length >> 8, p.length & 255]);
    for (const s of conns) { try { s.write(Buffer.concat([cab, p])); } catch { /* caiu */ } }
  };
  srv.derruba = () => { for (const s of conns) { try { s.destroy(); } catch { /* ja caiu */ } } conns.clear(); };
  return new Promise((res) => srv.listen(porta, '127.0.0.1', () => res(srv)));
}

test('ClienteWS: conecta, recebe, cai, reconecta em 2 s e envia comando', async () => {
  const srv = await servidorFalso(0);
  const porta = srv.address().port;
  const msgs = [];
  const estados = [];
  const cliente = new ClienteWS(`ws://127.0.0.1:${porta}`, {
    onMensagem: (t) => msgs.push(t),
    onEstado: (e) => estados.push(e),
  });

  await new Promise((res) => {
    cliente.onEstado = (e) => { estados.push(e); if (e === 'conectado') res(); };
    cliente.conectar();
  });
  srv.frame(JSON.stringify({ tipo: 'estado', dados: { ts: 1, mid: 132480 } }));
  await new Promise((r) => setTimeout(r, 80));
  assert.equal(msgs.length, 1);
  assert.equal(JSON.parse(msgs[0]).dados.mid, 132480);
  assert.equal(cliente.enviar({ cmd: 'parar' }), true);

  // queda -> desconectado -> volta sozinho (base 2 s)
  srv.derruba();
  await new Promise((r) => setTimeout(r, 60));
  assert.ok(estados.includes('desconectado'));
  const t0 = Date.now();
  await new Promise((res) => {
    const espia = cliente.onEstado;
    cliente.onEstado = (e) => { espia(e); if (e === 'conectado') res(); };
  });
  const esperou = Date.now() - t0;
  assert.ok(esperou >= 1800, `reconectou rapido demais: ${esperou} ms`);
  assert.ok(esperou < 6000, `demorou demais para reconectar: ${esperou} ms`);

  cliente.encerrar();
  srv.emissores.forEach((s) => s.destroy());
  srv.close();
});

test('ClienteWS: comando com socket fechado devolve false em vez de estourar', () => {
  const c = new ClienteWS('ws://127.0.0.1:1', {});
  assert.equal(c.enviar({ cmd: 'parar' }), false);
  c.encerrar();
});
