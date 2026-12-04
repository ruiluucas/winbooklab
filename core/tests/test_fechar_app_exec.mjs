// Fechar o app desliga a stack — MENOS MT5 e ponte.
//
// PEDIDO (04/12/2026)
//   "ao apertar no exit do app desktop, desligar tudo, menos o mt5, que pode
//    sobreviver sem o app". A ponte fica junto: sobe COM o MT5 e sem ela o
//    terminal fica sem a RPyC que o operador reinicia na mão.
//
// COMO ESTE TESTE FUNCIONA — E POR QUE ASSIM
//   Duas tentativas anteriores foram descartadas:
//
//   1. `grep` no `stack.js` procurando `comWine:false`. REPROVAVA uma
//      implementação correta que escrevia
//      `if (!opcoes.fecharApp && opcoes.comWine !== false)`. Teste que exige
//      a GRAFIA, não o comportamento, obriga a mexer no código para agradar
//      o teste. Descartada.
//
//   2. Rodar `derrubar()` de verdade. Parava o `wbl-db` e o `wbl-core` REAIS
//      do operador, e o teste tem de poder rodar a qualquer hora. Descartada.
//
//   Aqui o `child_process` é interceptado ANTES do `stack.js` carregar: todo
//   `execFile`/`spawn` vira registro em memória. `derrubar()` roda o caminho
//   de produção inteiro e produzo a LISTA EXATA de comandos que sairiam.
//
// Uso: node core/tests/test_fechar_app_exec.mjs
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);

// ---- intercepta child_process antes de stack.js importar --------------------
const chamadas = [];
const cp = require('node:child_process');

const execFileFake = (script, args = [], opcoes, cb) => {
  const callback = typeof opcoes === 'function' ? opcoes : cb;
  chamadas.push({ tipo: 'execFile', script, args: [...args] });
  if (callback) setImmediate(() => callback(null, '', ''));
  return { on() {}, kill() {} };
};

const spawnFake = (script, args = []) => {
  chamadas.push({ tipo: 'spawn', script, args: [...args] });
  return { on() {}, kill() {}, unref() {}, pid: 1 };
};

cp.execFile = execFileFake;
cp.spawn = spawnFake;

const stack = require('/home/rui/Projetos/winbooklab/app/lib/stack.js');

// `estado()` consulta portas e processos; não interessa aqui e faria ruído.
// Rodamos `derrubar` e lemos apenas `passos`.

const textos = () => chamadas.map((c) =>
  [c.script, ...c.args].join(' ').toLowerCase());

// ---- caso 1: fechar o app ---------------------------------------------------
chamadas.length = 0;
const r1 = await stack.derrubar({ fecharApp: true });
const pecas1 = r1.passos.map((p) => p.peca);
const cmd1 = textos().join('\n');

assert.ok(pecas1.includes('core') && pecas1.includes('andaime') && pecas1.includes('db'),
  `FALHA: o fechamento não para core+andaime+db. passos: ${pecas1.join(', ')}`);

assert.ok(!pecas1.includes('mt5'),
  `FALHA: com fecharApp o mt5 entra na ordem de parada. passos: ${pecas1.join(', ')}`);

assert.ok(!cmd1.includes('wineserver'),
  `FALHA: com fecharApp o teste executaria "wineserver -k", que MATA o MT5.
   comandos: ${cmd1 || '(nenhum)'}`);

assert.ok(!pecas1.includes('ponte'),
  `FALHA: com fecharApp a ponte é derrubada. passos: ${pecas1.join(', ')}`);

// ---- caso 2: contrapositivo — o botão "derrubar" do painel ------------------
chamadas.length = 0;
const r2 = await stack.derrubar({});
const pecas2 = r2.passos.map((p) => p.peca);
const cmd2 = textos().join('\n');

assert.ok(pecas2.includes('mt5'),
  `FALHA: o derrubar padrão deixou de derrubar o MT5. passos: ${pecas2.join(', ')}`);
assert.ok(cmd2.includes('wineserver'),
  `FALHA: o derrubar padrão deixou de encerrar o Wine. comandos: ${cmd2 || '(nenhum)'}`);
assert.ok(!pecas2.includes('db'),
  `FALHA: o derrubar padrão passou a incluir o banco. passos: ${pecas2.join(', ')}`);

// ---- relatório --------------------------------------------------------------
console.log('fechamento -> passos:', pecas1.join(' -> '));
console.log('            comandos:', textos().length ? '' : '(conferidos no caso 1)');
console.log('padrão     -> passos:', pecas2.join(' -> '));
console.log('RESULTADO: ok');
