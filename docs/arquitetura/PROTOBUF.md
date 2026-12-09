# Protobuf no canal core → app

Implementado em 09/12/2026. Fonte de verdade: `proto/winbook.proto`.

## Estado

| peça | caminho | estado |
|---|---|---|
| Schema | `proto/winbook.proto` | **fonte única**, 18 mensagens |
| JSON gerado | `proto/winbook.json` | gerado do `.proto` via protobufjs |
| Python gerado | `core/python/winbookcore/proto_gerado/winbook_pb2.py` | gerado via `grpc_tools.protoc` |
| Tradução Python | `core/python/winbookcore/proto_gerado/ponte_proto.py` | dict ↔ Estado |
| Decodificador TS | `app/src/nucleo/proto.ts` | binário → shape do contrato |
| Servidor | `core/python/winbookcore/servidor_ws.py` | `?codec=protobuf` |
| Cliente | `app/src/hooks/useConexao.ts` | `onBinario` + `urlComCodec` |

## Como a migração funciona

O codec é **negociado por conexão**, não por deploy:

```
ws://127.0.0.1:8765/?token=...&codec=protobuf   → frames BINÁRIOS
ws://127.0.0.1:8765/?token=...                  → frames JSON (legado)
```

`_codec_do_caminho()` no servidor decide. Default é **JSON**: um cliente
antigo nunca quebra por causa da migração. Os dois convivem no mesmo
servidor, no mesmo instante, com o dict montado **uma vez** e serializado
no formato de cada destinatário.

## O que o schema resolve (e o que não resolve)

**Resolve:**
- Contrato versionado (`Envelope.versao`); cliente recusa versão futura.
- `optional` distingue `null` (não sei) de `0.0` (medido zero) — o JSON não distingue.
- `Envelope.sequencia` monotônica: gap de frame é detectável. Antes o app só percebia `onclose`.
- `oneof corpo`: o tipo vai no wire, o leitor não adivinha.

**Não resolve:** performance. Medido: payload JSON 10.605 B, Protobuf 9.693 B
(1,09×). Serialização em Python é **21% mais lenta** que `json.dumps`.
O ganho existe no *decode* (10,9×), que só serve ao Python — nunca ao app.

## Disciplina de valores

Preço e P&L vão em **décimos de ponto**, inteiro. `167.475` → `1674750`.
Float no wire é o que faz `0.1 + 0.2 != 0.3` virar divergência de P&L.

`volPorSegundo` também vai em décimos: com `double` essa mensagem sozinha
ficaria **maior que o JSON** (8.103 B vs 7.276 B medidos).

## Regenerar depois de mudar o .proto

```bash
# Python
.venv-audit/bin/python -m grpc_tools.protoc -I proto \
  --python_out=core/python/winbookcore/proto_gerado proto/winbook.proto

# JSON para o TypeScript
node -e "
const pb=require('protobufjs'); const r=new pb.Root();
pb.parse(require('fs').readFileSync('proto/winbook.proto','utf8'), r, {keepCase:true});
require('fs').writeFileSync('proto/winbook.json', JSON.stringify(r.toJSON(),null,1));
"
```

O teste `test_schema_json_esta_sincronizado_com_o_proto` falha se o JSON
ficar defasado do `.proto` — o consumidor real é o TS, e ele lê o JSON.

## Regras de evolução do schema

1. Nunca reaproveitar número de campo. Aposentar = `reserved N;`
2. `int32`↔`int64` é compatível. `float`↔`double` **não** é.
3. Enum: valor 0 é sempre `*_UNSPECIFIED`.
4. Campo que aceita `null` **tem de** ser `optional`.

## Testes

| arquivo | prova |
|---|---|
| `core/tests/test_contrato_proto.py` (9) | round-trip, `None`≠0, décimos, envelope, **Python→Node decodifica** |
| `core/tests/test_ws_protobuf.py` (4) | parsing da query, Envelope válido, JSON e binário no mesmo servidor, sem serializar à toa |

Mordida provada nos dois sentidos:
- Remover o `×10` do `_d()` → **3 testes falham**, incluindo o do Node.
- Voltar `_manda_frame` a transmitir para todos → **o teste de separação falha**.

O segundo pegou um bug real: a primeira versão do `_distribui` mandava os
dois formatos para todos os clientes.
