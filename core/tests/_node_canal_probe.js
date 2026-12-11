'use strict';

/** Exercita o canal de comando do app contra o Python, num arquivo real.
 *
 * USO (chamado por core/tests/test_canal_comando_layout.py):
 *
 *   node _node_canal_probe.js escrever <arquivo.cmd> ligar parar ping
 *       -> abre o escritor, publica cada comando com epoch=1 e id=1,2,3
 *   node _node_canal_probe.js ler <arquivo.rsp>
 *       -> abre o leitor, imprime o JSON lido na última linha
 *
 * POR QUE ELE EXISTE
 *   O layout de `canal-comando.js` tem de casar byte a byte com o de
 *   `canal/comando.py`. O teste Python sozinho provaria só que o Python
 *   concorda consigo mesmo. Este script é o outro lado de verdade.
 */

const path = require('node:path');
const { EscritorCanal, LeitorCanal } = require(require('node:path').join(__dirname, '..', '..', 'app', 'canal-comando.js'));

function escrever(arquivo, comandos) {
  const w = new EscritorCanal(arquivo);
  if (!w.abrir()) {
    console.error('abrir falhou:', w.erro);
    process.exit(2);
  }
  comandos.forEach((cmd, i) => {
    if (!w.publicar({ cmd, id: i + 1, epoch: 1 })) {
      console.error('publicar falhou:', w.erro);
      process.exit(3);
    }
  });
  w.fechar();
}

function ler(arquivo) {
  const l = new LeitorCanal(arquivo);
  if (!l.abrirLeitura()) {
    console.error('abrirLeitura falhou:', l.erro);
    process.exit(4);
  }
  const obj = l.ler();
  l.fechar();
  if (!obj) {
    console.error('nada a ler');
    process.exit(5);
  }
  process.stdout.write(JSON.stringify(obj) + '\n');
}

const [, , modo, arquivo, ...resto] = process.argv;
if (modo === 'escrever') escrever(arquivo, resto);
else if (modo === 'ler') ler(arquivo);
else {
  console.error('modo desconhecido:', modo);
  process.exit(1);
}
