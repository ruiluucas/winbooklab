// mock_ws.js — servidor WebSocket que fala o MESMO contrato do core.
//
// PARA QUE SERVE
//   O core ainda esta sendo escrito. Este mock deixa provar que o app conecta,
//   desenha e reage a comando ANTES do core existir — e depois tambem serve como
//   banco de provas: `--cair` derruba a conexao a cada N s para exercitar a
//   reconexao, `--sem-posicao` testa o modo parado.
//
//   Zero dependencias: usa o WebSocket nativo do Node 22+ (o mesmo que o
//   renderer vai usar), sem `ws`. O handshake e feito a mao.
//
// USO
//   node scripts/mock_ws.js                      # porta 8765, fluxo continuo
//   node scripts/mock_ws.js --porta 0            # porta efemera (imprime a URL)
//   node scripts/mock_ws.js --cair 5             # derruba a conexao a cada 5 s
//   node scripts/mock_ws.js --parado             # sem posicao / sem trades
//   node scripts/mock_ws.js --eco                # imprime comandos recebidos
'use strict';

const http = require('node:http');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

// ---------- dados sinteticos ----------
// Preco base do WIN e tick de 5 pts: os niveis do ladder ficam em multiplos de 5,
// como no book de verdade. Tudo derivado de um passeio aleatorio reprodutivel
// (semente CLI) para um teste poder comparar duas execucoes.
const TICK = 5;
const PRECO_BASE = 132480;
const N_NIVEIS = 5;

function criarGerador(semente = 42) {
  let s = semente >>> 0 || 1;
  const rnd = () => {                       // xorshift32
    s ^= s << 13; s >>>= 0;
    s ^= s >>> 17;
    s ^= s << 5; s >>>= 0;
    return s / 4294967296;
  };
  return rnd;
}

class Simulador {
  constructor({ semente = 42, parado = false, intervalo = 100, ponteOff = false, rapido = 0, abreCada = 60 } = {}) {
    // `ponteOff`: o core está no ar mas não alcança o MT5 — o estado servido
    // é `ponte=desligada` + `ponte_erro`. É o estado real de hoje, e o app tem
    // de dizer "MT5: sem leitura", não "core desconectado".
    this.ponteOff = ponteOff;
    this.ponteErro = 'conexao host.docker.internal:18812: timed out';
    this.rnd = criarGerador(semente);
    // `parado` aqui = sem posicao/trades (a estrategia de brinquedo nao abre).
    // A OPERACAO (botao do app) e outra coisa: `ligada` + `modo` — desligados
    // no inicio, como um core que acabou de subir e espera o operador.
    this.parado = parado;
    this.ligada = false;
    this.modo = 'paper';
    this.intervalo = intervalo;
    this.t0 = Date.now();
    this.mid = PRECO_BASE;
    this.tendencia = 0;
    this.spread = TICK;                      // 1 tick
    this.pernadas = 3;
    // `rapido` ENCURTA o caminho ate o alvo/stop, para o teste E2E ver trade
    // fechado sem esperar minutos. Com alvo=80 e movimento de no maximo 5 pts
    // por passo, um trade leva ~40 s para fechar — o smoke inteiro roda em ~20.
    // Medido: 200 passos => 2 trades fechados. `rapido=0` mantem o padrao.
    this.alvo = rapido > 0 ? rapido : 80;
    this.stop = rapido > 0 ? Math.round(rapido / 2) : 40;
    // `abreCada`: de quantos em quantos passos a estrategia pode abrir. Com o
    // padrao 60 e intervalo de 100 ms, uma abertura a cada 6 s — o smoke
    // inteiro roda em ~20 s e nunca via trade. Menor = mais trades no mesmo
    // tempo. O padrao mantem o comportamento de sempre.
    this.abreCada = abreCada > 0 ? abreCada : 60;
    this.posicao = null;
    this.trades = [];
    this.pnlTotal = 0;
    this.sigma = 12;
    this.zonas = [];
    this.volAcum = { compra: 0, venda: 0 };
    this.tick = 0;
  }

  // Um passo do passeio: mid mexe no maximo 1 tick, com tendencia que vira
  // de vez em quando (senao o grafico sai reto e nao da para ver nada).
  _passo() {
    this.tick++;
    if (this.rnd() < 0.03) this.tendencia = Math.floor(this.rnd() * 3) - 1;
    const ruido = this.rnd() < 0.35 ? (this.rnd() < 0.5 ? -TICK : TICK) : 0;
    let novo = this.mid + ruido + this.tendencia * TICK;
    // mantem dentro de uma faixa para o heatmap nao sair da tela
    if (novo < PRECO_BASE - 300) { novo = PRECO_BASE - 300 + TICK; this.tendencia = 1; }
    if (novo > PRECO_BASE + 300) { novo = PRECO_BASE + 300 - TICK; this.tendencia = -1; }
    this.mid = novo;

    // volume agressivo do passo: quando o mid anda para cima o que saiu foi ask
    // (comprador pagou), e vice-versa. Soma do que atravessou o spread.
    const vol = Math.round(20 + this.rnd() * 180);
    if (novo > this.mid || ruido > 0) this.volAcum.compra += vol;
    else if (ruido < 0) this.volAcum.venda += vol;
    else if (this.rnd() < 0.5) this.volAcum.compra += vol; else this.volAcum.venda += vol;
  }

  // Ladder de N niveis de cada lado do mid. Volumes tem "paredes": de vez em
  // quando um nivel carrega 10x o volume normal — e o que o heatmap mostra.
  _ladder() {
    const l = [];
    const bestBid = this.mid - this.spread / 2;
    const bestAsk = this.mid + this.spread / 2;
    for (let i = 0; i < N_NIVEIS; i++) {
      const paredeBid = this.rnd() < 0.06 ? 8 + this.rnd() * 10 : 1;
      const paredeAsk = this.rnd() < 0.06 ? 8 + this.rnd() * 10 : 1;
      const vBid = Math.round((30 + this.rnd() * 120) * paredeBid);
      const vAsk = Math.round((30 + this.rnd() * 120) * paredeAsk);
      l.push(['bid', Math.round((bestBid - i * TICK) / TICK) * TICK, vBid]);
      l.push(['ask', Math.round((bestAsk + i * TICK) / TICK) * TICK, vAsk]);
    }
    return l;
  }

  // Zonas de interesse: faixas de preco ao redor dos alvos das ultimas pernadas.
  _zonas() {
    if (this.tick % 50 === 0) {
      this.zonas = [];
      for (let i = 0; i < this.pernadas; i++) {
        const centro = this.mid + (i - 1) * this.alvo;
        this.zonas.push([centro - 10, centro + 10]);
      }
    }
    return this.zonas;
  }

  // Estrategia de brinquedo: abre pernada quando o mid se move sempre na mesma
  // direcao por 15 passos, fecha no alvo/stop. Serve para as stats e os trades
  // mudarem — nao e a estrategia real (essa vive no core).
  _estrategia() {
    if (this.parado) return;
    if (!this.posicao) {
      if (this.tick % this.abreCada === 0) {
        const direcao = this.tendencia >= 0 ? 1 : -1;
        this.posicao = {
          entrada: this.mid,
          direcao,
          alvoPreco: this.mid + direcao * this.alvo,
          stopPreco: this.mid - direcao * this.stop,
        };
      }
      return;
    }
    const p = this.posicao;
    const bateuAlvo = p.direcao > 0 ? this.mid >= p.alvoPreco : this.mid <= p.alvoPreco;
    const bateuStop = p.direcao > 0 ? this.mid <= p.stopPreco : this.mid >= p.stopPreco;
    if (bateuAlvo || bateuStop) {
      const pnl = Math.round((this.mid - p.entrada) * p.direcao);
      this.trades.push({
        entrada: p.entrada, saida: this.mid, pnl,
        motivo: bateuAlvo ? 'alvo' : 'stop', dur: 30 + Math.round(this.rnd() * 200),
      });
      if (this.trades.length > 200) this.trades.shift();
      this.pnlTotal += pnl;
      this.posicao = null;
    }
  }

  stats() {
    const ps = this.trades.map((t) => t.pnl);
    const n = ps.length;
    const total = ps.reduce((a, b) => a + b, 0);
    const ord = [...ps].sort((a, b) => a - b);
    const mediana = n ? (n % 2 ? ord[(n - 1) / 2] : (ord[n / 2 - 1] + ord[n / 2]) / 2) : 0;
    const acerto = n ? Math.round((ps.filter((p) => p > 0).length / n) * 1000) / 10 : 0;
    return { n, total: Math.round(total * 10) / 10, mediana, acerto };
  }

  // Mensagem do contrato. `ts` em SEGUNDOS (epoch), como o app espera para
  // alinhar com o eixo de tempo do lightweight-charts.
  mensagem() {
    this._passo();
    this._estrategia();
    const vol = this.volAcum;
    this.volAcum = { compra: 0, venda: 0 };
    const ts = Math.round((Date.now() / 1000) * 10) / 10;   // resolucao de 100 ms
    return {
      tipo: 'estado',
      dados: {
        ts,
        mid: this.mid,
        ladder: this._ladder(),
        zonas: this._zonas(),
        pernadas: this.pernadas,
        alvo: this.alvo,
        stop: this.stop,
        posicao: this.posicao,
        trades: this.trades.slice(-50),
        stats: this.stats(),
        sigma: Math.round((8 + this.rnd() * 8) * 10) / 10,
        // Estado da operacao: o botao unico do app desenha ISTO.
        ativo: this.ligada,
        modo: this.modo,
        ponte: this.ponteOff ? false : this.ligada,
        ponte_erro: this.ponteOff ? this.ponteErro : null,
        // Extensao opcional: o contrato nao manda volume agressivo; se o core
        // passar a mandar, o app ja aproveita. Sem isso as barras ficam zero.
        volAgressivo: vol,
      },
    };
  }
}

// ---------- servidor ----------
const GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11';

function frameTexto(texto) {
  const p = Buffer.from(texto, 'utf8');
  let cab;
  if (p.length < 126) cab = Buffer.from([0x81, p.length]);
  else if (p.length < 65536) cab = Buffer.from([0x81, 126, p.length >> 8, p.length & 255]);
  else {
    cab = Buffer.alloc(10);
    cab[0] = 0x81; cab[1] = 127;
    cab.writeUInt32BE(0, 2); cab.writeUInt32BE(p.length, 6);
  }
  return Buffer.concat([cab, p]);
}

// Decodifica frames do cliente (mascarados por obrigacao). Devolve lista de
// textos completos e o resto do buffer para o proximo data event.
function lerFrames(buf) {
  const saida = [];
  let off = 0;
  while (off + 2 <= buf.length) {
    const b0 = buf[off], b1 = buf[off + 1];
    const opcode = b0 & 0x0f;
    const mascarado = (b1 & 0x80) !== 0;
    let len = b1 & 0x7f;
    let p = off + 2;
    if (len === 126) { if (p + 2 > buf.length) break; len = buf.readUInt16BE(p); p += 2; }
    else if (len === 127) { if (p + 8 > buf.length) break; len = Number(buf.readBigUInt64BE(p)); p += 8; }
    const mascaraLen = mascarado ? 4 : 0;
    if (p + mascaraLen + len > buf.length) break;
    const mask = mascarado ? buf.subarray(p, p + 4) : null;
    const dados = Buffer.from(buf.subarray(p + mascaraLen, p + mascaraLen + len));
    if (mask) for (let i = 0; i < dados.length; i++) dados[i] ^= mask[i & 3];
    if (opcode === 1) saida.push(dados.toString('utf8'));
    off = p + mascaraLen + len;
  }
  return { textos: saida, resto: buf.subarray(off) };
}

function main() {
  const argv = process.argv.slice(2);
  const arg = (nome, padrao) => {
    const i = argv.indexOf('--' + nome);
    return i >= 0 && argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[i + 1] : padrao;
  };
  const porta = parseInt(arg('porta', '8765'), 10);
  const cair = parseFloat(arg('cair', '0')) || 0;
  const intervalo = parseInt(arg('intervalo', '100'), 10);
  const parado = argv.includes('--parado');
  const ponteOff = argv.includes('--ponte-fora');
  const eco = argv.includes('--eco');
  const semente = parseInt(arg('semente', '42'), 10);
  // `--rapido N`: alvo de N pontos (stop = N/2). Só para teste E2E conseguir
  // ver trade fechado dentro do tempo do smoke.
  const rapido = parseInt(arg('rapido', '0'), 10) || 0;
  const abreCada = parseInt(arg('abre-cada', '60'), 10) || 60;

  const sim = new Simulador({ semente, parado, intervalo, ponteOff, rapido, abreCada });
  const clientes = new Set();
  let conexoes = 0;

  const srv = http.createServer((req, res) => {
    res.writeHead(426, { 'content-type': 'text/plain' });
    res.end('WebSocket only (ws://127.0.0.1:' + porta + ')');
  });

  srv.on('upgrade', (req, sock) => {
    const chave = req.headers['sec-websocket-key'];
    if (!chave || String(req.headers.upgrade).toLowerCase() !== 'websocket') {
      sock.destroy();
      return;
    }
    const accept = crypto.createHash('sha1').update(chave + GUID).digest('base64');
    sock.write(
      'HTTP/1.1 101 Switching Protocols\r\n' +
      'Upgrade: websocket\r\n' +
      'Connection: Upgrade\r\n' +
      `Sec-WebSocket-Accept: ${accept}\r\n\r\n`
    );
    sock.setNoDelay(true);
    clientes.add(sock);
    conexoes++;
    console.log(`[mock] cliente conectado (total agora: ${clientes.size}, conexoes: ${conexoes})`);
    if (eco) sock.write(frameTexto(JSON.stringify({ tipo: 'estado', dados: { ts: Date.now() / 1000, mid: sim.mid, msg: 'bem-vindo' } })));

    let pendente = Buffer.alloc(0);
    sock.on('data', (chunk) => {
      pendente = Buffer.concat([pendente, chunk]);
      const { textos, resto } = lerFrames(pendente);
      pendente = resto;
      for (const t of textos) {
        let cmd;
        try { cmd = JSON.parse(t); } catch { console.log('[mock] frame invalido:', t.slice(0, 80)); continue; }
        console.log('[mock] comando recebido:', JSON.stringify(cmd));
        // Regra do contrato: modo real exige confirmacao. O mock recusa sem ela
        // para o app ter um caso de erro real para exibir.
        if (cmd.cmd === 'ligar' && cmd.modo === 'real' && cmd.confirmacao !== 'CONFIRMO') {
          console.log('[mock] REAL recusado: falta CONFIRMO');
          continue;
        }
        if (cmd.cmd === 'ligar') {
          sim.parado = false;        // a estrategia de brinquedo volta a abrir
          sim.ligada = true;
          // um core que conseguiu abrir a ponte deixa de ter erro
          sim.ponteOff = false;
          sim.modo = cmd.modo === 'real' ? 'real' : 'paper';
        }
        if (cmd.cmd === 'parar') { sim.ligada = false; sim.parado = true; }
        // `historico`: o contrato do core responde `sessoes` e `candles`. O mock
        // não respondia NADA, e o app ficava em "lendo banco…" para sempre —
        // escondendo qualquer bug de atualização do gráfico atrás de um estado
        // de carregamento eterno. Sem isto o teste não reproduz a realidade.
        if (cmd.cmd === 'historico') {
          const alvo = String(cmd.alvo || 'candles').toLowerCase();
          if (alvo === 'sessoes') {
            sock.write(frameTexto(JSON.stringify({
              tipo: 'ack', cmd: 'historico', ok: true,
              dias: [{ dia: '2026-11-18', linhas: 831520 }],
            })));
          } else {
            // 60 candles de 1 min terminando "agora", preço derivado do sim.
            const balde = Number(cmd.balde) || 60;
            const fim = Math.floor(Date.now() / 1000 / balde) * balde;
            const candles = [];
            for (let i = 60; i > 0; i--) {
              const t = fim - i * balde;
              const base = sim.mid - i * 2;
              candles.push([t, base, base + 8, base - 8, base + (i % 3) - 1]);
            }
            sock.write(frameTexto(JSON.stringify({
              tipo: 'ack', cmd: 'historico', ok: true,
              candles, n: candles.length,
              de: new Date(candles[0][0] * 1000).toISOString(),
              ate: new Date(candles[candles.length - 1][0] * 1000).toISOString(),
            })));
          }
        }
      }
    });
    const saiu = () => {
      clientes.delete(sock);
      console.log(`[mock] cliente saiu (total agora: ${clientes.size})`);
    };
    sock.on('close', saiu);
    sock.on('error', saiu);
  });

  const timer = setInterval(() => {
    if (!clientes.size) return;
    const f = frameTexto(JSON.stringify(sim.mensagem()));
    for (const s of clientes) { try { s.write(f); } catch { clientes.delete(s); } }
  }, intervalo);

  if (cair > 0) {
    setInterval(() => {
      if (!clientes.size) return;
      console.log(`[mock] derrubando ${clientes.size} conexao(oes) de proposito`);
      for (const s of clientes) s.destroy();
      clientes.clear();
    }, cair * 1000);
  }

  srv.listen(porta, '127.0.0.1', () => {
    const p = srv.address().port;
    // Linha legivel por script: o runner de teste le a porta efemera daqui.
    console.log(`[mock] ouvindo em ws://127.0.0.1:${p} (intervalo ${intervalo} ms${cair ? `, cai a cada ${cair} s` : ''}${parado ? ', modo parado' : ''})`);
    const f = path.join(__dirname, 'mock_ws.porta');
    try { fs.writeFileSync(f, String(p)); } catch { /* sem permissao: segue sem */ }
  });

  const encerrar = () => {
    clearInterval(timer);
    for (const s of clientes) s.destroy();
    srv.close(() => process.exit(0));
    setTimeout(() => process.exit(0), 500).unref();
  };
  process.on('SIGINT', encerrar);
  process.on('SIGTERM', encerrar);
}

if (require.main === module) main();
module.exports = { Simulador, frameTexto, lerFrames };
