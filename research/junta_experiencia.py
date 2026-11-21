"""Junta as amostras de `mede_a9_experiencia.py` à base de medição.

O QUE ESTE SCRIPT RESOLVE
    A base (`base/a9_validos.json`) é filtrada: só trades inteiros dentro de
    bloco de captura >= 10 min e no pregão 10-17h. A amostra sai do harness
    sem filtro (72 trades hoje, 51 válidos). Juntar as duas exige casar por
    (sessao_id, ordem_na_sessao) — que é estável porque o harness reproduz a
    ordem de trades do baseline, verificado 72/72 antes de qualquer merge.

O QUE ELE RECUSA FAZER
    Não regenera `a9_validos.json`. O arquivo é a fonte dos experimentos e
    `salva_base.py` é o dono dele. Aqui a saída é um arquivo NOVO
    (`base/a9_experiencia.json`), com os mesmos 51 trades e uma chave
    `experiencia` a mais. Quem quiser usar MAE/MFE lê o novo; quem quiser
    comparar com o baseline lê o antigo — e os dois não podem divergir sem
    que alguém veja.

O RISCO DE CEGO
    Se um trade da base não tiver amostra, ele entra com `experiencia: None`.
    Não inventa valor nem descarta o trade: dado faltando é dado faltando, e
    a simulação precisa saber que aquele trade não pode ser reavaliado.

USO
    python junta_experiencia.py base/a9_validos.json /tmp/exp2.jsonl
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

BASE = Path("/home/rui/Projetos/winbooklab/research/base")


def carrega_amostras(caminho: str) -> dict[tuple[str, int], dict]:
    idx = {}
    for linha in Path(caminho).read_text().splitlines():
        if not linha.strip():
            continue
        a = json.loads(linha)
        chave = (a["sessao_id"], int(a["ordem_na_sessao"]))
        if chave in idx:
            raise RuntimeError(f"amostra duplicada para {chave}: a junção "
                               "casaria o trade errado (silenciosamente)")
        idx[chave] = a
    return idx


def junta(base_json: str, amostras_jsonl: str) -> dict:
    d = json.loads(Path(base_json).read_text())
    amostras = carrega_amostras(amostras_jsonl)

    faltando, usadas = [], set()
    for t in d["trades"]:
        chave = (t["sessao_id"], int(t["ordem_na_sessao"]))
        a = amostras.get(chave)
        t["experiencia"] = a
        if a is None:
            faltando.append(chave)
        else:
            usadas.add(chave)
            # Teste de sanidade: entrada e direção têm de ser as mesmas.
            # Se divergirem, o merge casou trade errado e MAE/MFE seria de
            # outra operação — o pior tipo de erro, porque o número parece OK.
            if int(a["direcao"]) != int(t["direcao"]):
                raise RuntimeError(
                    f"{chave}: direção diverge (base {t['direcao']} x "
                    f"amostra {a['direcao']}). Merge inválido.")

    sobra = sorted(set(amostras) - usadas)
    out = {
        **{k: v for k, v in d.items() if k != "trades"},
        "fonte": d.get("fonte", "") + " + mede_a9_experiencia.py",
        "experiencia_n": len(usadas),
        "experiencia_faltando": faltando,
        "experiencia_sobra": sobra,     # trades na amostra que o filtro cortou
        "trades": d["trades"],
    }
    return out


def main() -> None:
    base_json = sys.argv[1] if len(sys.argv) > 1 else str(BASE / "a9_validos.json")
    amostras = sys.argv[2] if len(sys.argv) > 2 else "/tmp/exp2.jsonl"
    destino = sys.argv[3] if len(sys.argv) > 3 else str(BASE / "a9_experiencia.json")

    out = junta(base_json, amostras)
    Path(destino).write_text(json.dumps(out, indent=1, ensure_ascii=False))

    n = out["n"]
    com = out["experiencia_n"]
    print(f"escrito {destino}")
    print(f"{com}/{n} trades com amostra | faltando: {len(out['experiencia_faltando'])}"
          f" | sobrando (cortados pelo filtro): {len(out['experiencia_sobra'])}")
    if out["experiencia_faltando"]:
        print("  ATENÇÃO: sem amostra ->", out["experiencia_faltando"])


if __name__ == "__main__":
    main()
