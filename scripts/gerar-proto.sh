#!/usr/bin/env bash
# Gera o código do protobuf para OS DOIS lados, com versões pinadas.
#
# Por que pinar: o `pbjs` do protobufjs-cli atual emite `decode(reader, length,
# error, long)` com `this.ctor` — formato que o runtime 7.6.6 instalado no app
# não decodifica (`this.ctor is not a constructor`). O JS em uso foi gerado com
# protobufjs 6.x; regenerar com o CLI 7 quebra o decode em silêncio.
#
# Regenerar só quando mudar proto/winbook.proto, e sempre pelos dois lados:
#   - TS (app):  pbjs 6.x static-module + pbts
#   - PY (core): grpc_tools.protoc; a checagem de runtime_version do gencode é
#     removida porque o venv local (6.33.6) é mais antigo que o gencode (7.x) e
#     o container roda 7.x — o arquivo carrega nos dois.
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"

PINO_JS="protobufjs-cli@2.0.0"   # 2.x gera o formato que o runtime 7.6.6 do app lê
SAIDA_JS="app/src/nucleo/gerado/winbook.js"
SAIDA_DTS="app/src/nucleo/gerado/winbook.d.ts"
SAIDA_PY="core/python/winbookcore/proto_gerado/winbook_pb2.py"

echo "== TypeScript (app) via $PINO_JS"
CLI_DIR="${WBL_PROTO_CLI:-/tmp/pbcli6}"
if [ ! -x "$CLI_DIR/node_modules/.bin/pbjs" ]; then
  npm install --prefix "$CLI_DIR" --no-audit --no-fund "$PINO_JS" >/dev/null
fi
"$CLI_DIR/node_modules/.bin/pbjs" -t static-module -w es6 --es6 \
  -o "$SAIDA_JS" proto/winbook.proto
"$CLI_DIR/node_modules/.bin/pbts" -o "$SAIDA_DTS" "$SAIDA_JS"

# O pacote protobufjs é CommonJS: `import * as` no ESM devolve só `default`,
# e o código gerado lê `$protobuf.Reader`/`$protobuf.roots` e morre em
# "Cannot read properties of undefined (reading 'default')". Troca o import
# por namespace explícito sem editar o gerado à mão a cada regeração.
python3 - "$SAIDA_JS" <<'PY_PATCH'
import sys
p = sys.argv[1]
s = open(p).read()
alvo = 'import * as $protobuf from "protobufjs/minimal";'
if alvo in s:
    s = s.replace(alvo,
                  'import $protobufMod from "protobufjs/minimal.js";\n'
                  '// CJS->ESM: o pacote é CommonJS, então `import * as` devolve só `default`.\n'
                  'const $protobuf = $protobufMod.default || $protobufMod;', 1)
    open(p, 'w').write(s)
    print("   import do gerado: CJS->ESM normalizado")
PY_PATCH

echo "== Python (core) via grpc_tools"
.venv/bin/python -m grpc_tools.protoc \
  -Iproto --python_out=core/python/winbookcore/proto_gerado proto/winbook.proto
# O gencode checa a versão do runtime; o venv local é 6.33.6 e o gencode sai 7.x.
python3 - "$SAIDA_PY" <<'PY'
import re, sys
p = sys.argv[1]
s = open(p).read()
s = re.sub(r"from google\.protobuf import runtime_version as _runtime_version\n", "", s)
s = re.sub(r"_runtime_version\.ValidateProtobufRuntimeVersion\([^)]*\)\n", "", s)
open(p, "w").write(s)
PY

echo "== conferindo"
node --check "$SAIDA_JS" >/dev/null 2>&1 || { echo "JS não passa no node --check"; exit 1; }
if grep -q "this.ctor" "$SAIDA_JS"; then
  echo "ERRO: gerado no formato pbjs 7 (this.ctor) — o decode do app quebra"; exit 1
fi
( cd core/python && ../../.venv/bin/python -c \
  "from winbookcore.proto_gerado import winbook_pb2 as pb; \
print('py ok:', [f.name for f in pb.Arquivo.DESCRIPTOR.fields])" )
echo "pronto."
