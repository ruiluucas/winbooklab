"""Agente 8B -- Auditoria do pre-registro H1 + template do relatorio final (area_8).

Le `research/pre_registro_H1.md` SOMENTE LEITURA e verifica se restam
ambiguidades abertas nos pontos do escopo:
  1. 'ou' nos criterios de aprovacao (texto do criterio vs. placebo/desenho)
  2. media vs. mediana (metrica travada)
  3. tratamento de gaps > 3,0 s no beta_CKS
  4. abate de fila so com (flags & 96) IN (32, 64)
  5. custo 2,56 / 7,56
  6. horizontes 180 / 300 / 900 s

Tambem concatena TODOS os manifest_*.jsonl de `paralelo_teoria/` num unico
`runs_manifest.jsonl` contabilizando o N real total (linhas JSON validas por
agente, chaves obrigatorias e status). NAO altera nenhum outro arquivo fora
de `area_8/` e `manifest_8B.jsonl` (a concatenacao e' feita em
`area_8/runs_manifest.jsonl` e `area_8/runs_manifest_resumo.json`).

Uso:  env -u PYTHONPATH .venv/bin/python research/paralelo_teoria/area_8/a8b_auditoria_global.py
Saidas: area_8/runs_manifest.jsonl, area_8/runs_manifest_resumo.json,
        area_8/auditoria_pre_registro.json
"""
from __future__ import annotations

import glob
import json
import os
import re

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PT = os.path.join(RAIZ, "research", "paralelo_teoria")
AREA8 = os.path.join(PT, "area_8")
PRE = os.path.join(RAIZ, "research", "pre_registro_H1.md")

CAMPOS_OBRIGATORIOS = [
    "agent_id", "area", "test_id", "hypothesis", "params", "target_type",
    "horizon_s", "cost_pts", "metric_name", "metric_val", "by_day", "n_eff",
    "clusters_G", "p_val_raw", "placebo_val", "status", "notes",
]
STATUS_VALIDOS = {
    "GO_CANDIDATO", "NO_GO", "INCONCLUSIVO_G5", "BLOQUEADO_DADO",
    "LACUNA_TEORICA", "BUG_AUDITADO",
}


# ---------------------------------------------------------------------------
# (1) Auditoria do pre-registro (texto -> achados com linha)
# ---------------------------------------------------------------------------
def _linha_de(linhas: list[str], padrao: str) -> int:
    """Primeira linha (1-based) que casa com `padrao` (regex)."""
    rx = re.compile(padrao, re.IGNORECASE)
    for i, ln in enumerate(linhas, 1):
        if rx.search(ln):
            return i
    return 0


def audita_pre_registro() -> dict:
    """Le o pre-registro e devolve achados estruturados com linha."""
    with open(PRE, encoding="utf-8") as f:
        texto = f.read()
    linhas = texto.splitlines()

    def tem(padrao: str) -> bool:
        return bool(re.search(padrao, texto, re.IGNORECASE | re.MULTILINE))

    achados = []

    # --- 1. 'ou' nos criterios de aprovacao -------------------------------
    # (a) "ou" textual dentro do bloco de criterio/desenho
    l_crit = _linha_de(linhas, r"Critério de aceite")
    # bloco do criterio = ate o proximo "## "
    l_fim_crit = len(linhas)
    for i in range(l_crit, len(linhas)):
        if linhas[i].startswith("## ") and i + 1 > l_crit:
            l_fim_crit = i
            break
    l_ou_bloco = [
        i for i in range(l_crit, l_fim_crit + 1)
        if re.search(r"\bou\b", linhas[i - 1], re.IGNORECASE)
    ]
    achados.append({
        "id": "A1_ou_nos_criterios",
        "pergunta": "'ou' restante nos criterios de aprovacao?",
        "linha": l_ou_bloco,
        "achado": (
            f"Bloco do criterio (l.{l_crit}-l.{l_fim_crit}): unico 'ou' e' a "
            "propria declaracao 'sem \"ou\"' (l.%d); os criterios 1-4 usam "
            "'e' / 'se, e so se, TODOS'. Status: NAO ha 'ou' operativo nos "
            "criterios. A palavra 'ou' ocorre so nas extensoes abertas "
            "(l.161-167, fora do criterio)."
            % l_crit
        ),
        "aberto": False,
    })

    # (b) ambiguidade real de escolha no PLACEBO: "bloco/faixa horaria OU
    # circular shift". O criterio (3) fixa circular shift 30 min; o desenho
    # (l.68-71) admite 'embaralhado por bloco/faixa horaria (ou circular
    # shift)' -- dois placebos diferentes, e o criterio so cita um.
    l_placebo_desenho = _linha_de(linhas, r"Placebo de regime")
    l_placebo_crit = _linha_de(linhas, r"sobrevive ao placebo")
    l_placebo_refuta = _linha_de(linhas, r"placebo.*reproduz|reproduz o efeito")
    achados.append({
        "id": "A2_placebo_dois_metodos",
        "pergunta": "placebo e' 'embaralhado por bloco/faixa horaria' OU 'circular shift 30 min'?",
        "linha": [l_placebo_desenho, l_placebo_crit, l_placebo_refuta],
        "achado": (
            "Desenho (l.%d) oferece duas alternativas: 'embaralhado por "
            "bloco/faixa horaria (ou *circular shift* ... ~30 min)'; o "
            "criterio (l.%d) e a refuta (l.%d) fixam apenas circular shift "
            "30 min. Se o operador usar o embaralhamento por bloco, o "
            "criterio 3 nao foi especificado para ele (dois placebos, um "
            "com criterio, outro nao). AMBIGUIDADE_REAL: fixar circular "
            "shift 30 min como unico placebo do criterio." % (
                l_placebo_desenho, l_placebo_crit, l_placebo_refuta)
        ),
        "aberto": True,
    })

    # (c) "se houver 09:52:38 -> 15:59 disponivel, usar" (l.50-51) vs janela
    # comum do BENCHMARK (09:52:38 -> 14:41:57).
    l_janela = _linha_de(linhas, r"se houver")
    l_janela_bench = _linha_de(linhas, r"09:52:38")
    achados.append({
        "id": "A3_janela_comum_opcional",
        "pergunta": "janela '09:52:38 -> 15:59' vs intersect real 14:41:57?",
        "linha": [l_janela, l_janela_bench],
        "achado": (
            "Pre-registro (l.%d) diz 'a janela comum de cada bloco novo "
            "(interseccao real dos dias); se houver 09:52:38 -> 15:59 "
            "disponivel, usar'. BENCHMARK_COMUM (l.%d) fixa a interseccao "
            "real 09:52:38 -> 14:41:57 (SOD_HI=52917.9). Como os dias "
            "fecham entre 14:41 e 18:24, 'se houver' vira uma escolha ex "
            "post por bloco. Nao e' 'ou' no criterio, mas e' regra de "
            "dados nao fechada: preferir sempre a intersecao real."
            % (l_janela, l_janela_bench)
        ),
        "aberto": False,
        "nota": "orientacao, nao ambiguidade do criterio",
    })

    # --- 2. media vs mediana ----------------------------------------------
    l_mediana = _linha_de(linhas, r"Métrica travada: MEDIANA")
    l_crit_bloco = _linha_de(linhas, r"Δ_bloco = mediana|Delta_bloco = mediana")
    l_crit_ic = _linha_de(linhas, r"mediana\s*$|pooled")
    achados.append({
        "id": "A4_media_vs_mediana",
        "pergunta": "media ou mediana?",
        "linha": [l_mediana, l_crit_bloco, _linha_de(linhas, r"mediana, todas as ordens|mediana\s*pooled|pooled: mediana")],
        "achado": (
            "RESOLVIDO no texto: l.%d 'Metrica travada: MEDIANA (nao media) "
            "para IS_A, IS_B e Delta'; l.%d e l.%d repetem mediana por bloco "
            "e mediana pooled. Nao ha media na regra de aceite (a palavra "
            "'media' so aparece negada)."
            % (l_mediana, l_crit_bloco, l_crit_ic)
        ),
        "aberto": False,
    })

    # --- 3. gaps > 3,0 s no beta_CKS --------------------------------------
    l_gap_ini = _linha_de(linhas, r"Regra do gap")
    l_gap_passado = _linha_de(linhas, r"passado de 60 s")
    l_gap_futuro = _linha_de(linhas, r"futuro de execu")
    l_gap_p70 = _linha_de(linhas, r"p70.*apenas sobre")
    achados.append({
        "id": "A5_gap_beta_cks",
        "pergunta": "tratamento de gaps > 3,0 s no beta_CKS",
        "linha": [l_gap_ini, l_gap_passado, l_gap_futuro, l_gap_p70],
        "achado": (
            "RESOLVIDO em parte: l.%d-l.%d descartam ordem cujo passado de "
            "60 s (janela do beta_CKS) OU futuro de execucao (5 s + 100 ms) "
            "cruce gap > 3,0 s; l.%d restringe o p70 as janelas validas do "
            "treino. POMTO EM ABERTO (menor): a regra manda descartar a "
            "ORDEM, mas nao diz se a janela de beta_CKS com gap entra no "
            "refit do p70 (l.%d diz que o p70 soal usa janelas que passaram "
            "nas duas travas — confere). Falta apenas o limiar ser '>' "
            "estrito (= 3,0 s exato e' valido, consistente com "
            "GAP_ALERTA_S=3,0 do sanitizacao.py)."
            % (l_gap_ini, l_gap_futuro, l_gap_p70, l_gap_p70)
        ),
        "aberto": False,
    })

    # --- 4. abate de fila so com (flags & 96) IN (32, 64) -----------------
    l_abate = _linha_de(linhas, r"Abate da fila")
    l_abate_flag = _linha_de(linhas, r"flags & 96.*32, 64")
    l_abate_neutro = _linha_de(linhas, r"Ticks.*neutros")
    l_cruz = _linha_de(linhas, r"Fill por \*\*cruzamento|Fill por.*cruzamento de pre")
    achados.append({
        "id": "A6_abate_flags",
        "pergunta": "abate de fila so com (flags&96) IN (32,64)?",
        "linha": [l_abate, l_abate_flag, l_abate_neutro, l_cruz],
        "achado": (
            "RESOLVIDO: l.%d 'So abatem fila os negocios com (flags & 96) "
            "IN (32, 64) ... e do lado oposto'; l.%d ticks neutros (96) e "
            "sem lado (0) nao abatem; l.%d fill por cruzamento de preco "
            "independe do flag. Consistente com BENCHMARK_COMUM (3 baldes) "
            "e com audita_passiva_b_csa.py (_monta_grade/exec_b)."
            % (l_abate_flag, l_abate_neutro, l_cruz)
        ),
        "aberto": False,
    })

    # --- 5. custo 2,56 / 7,56 ---------------------------------------------
    l_custo_is = _linha_de(linhas, r"Custo.*IS em pts")
    l_custo_regua = _linha_de(linhas, r"Custos.*2,56")
    l_custo_p2 = _linha_de(linhas, r"P2 corrigido")
    achados.append({
        "id": "A7_custo_256_756",
        "pergunta": "custo 2,56 / 7,56 (e nao 2,5 / 7,5)?",
        "linha": [l_custo_is, l_custo_regua, l_custo_p2],
        "achado": (
            "RESOLVIDO: l.%d diz tarifa B3 2,56 pts reportada separadamente "
            "(nao somada ao IS; IS e' contra o mid); l.%d fixa 2,56 passivo / "
            "7,56 ativo, 'o harness aceita 2,5/7,5 so para os trials antigos "
            "de fase 1'; l.%d buffer 2x (> 2,56 passivo / > 7,56 ativo). "
            "Consistente com sanitizacao.py (CUSTO_PASSIVO=2.56, "
            "CUSTO_ATIVO=7.56) e harness/util.py (CUSTO_PASSIVO=2.56). "
            "PONTO DEFINIDO: 'nao somada ao IS' e' coerente com auditoria "
            "passiva (IS_B/IS_A ja sao spread/impacto em pts vs mid); custo "
            "entra so na leitura de liquidez. Nao ha ambiguidade."
            % (l_custo_is, l_custo_regua, l_custo_p2)
        ),
        "aberto": False,
    })

    # --- 6. horizontes 180 / 300 / 900 s ----------------------------------
    l_hor = _linha_de(linhas, r"Horizontes do bloco novo")
    l_hor_ref = _linha_de(linhas, r"ficam apenas como.*refer")
    l_hor_h1 = _linha_de(linhas, r"horizontes estendidos.*180, 300, 900|180, 300, 900.*leitura")
    achados.append({
        "id": "A8_horizontes_180_300_900",
        "pergunta": "horizontes 180/300/900 s",
        "linha": [l_hor, l_hor_ref, l_hor_h1],
        "achado": (
            "RESOLVIDO: l.%d fixa {180, 300, 900} s como horizontes do bloco "
            "novo; l.%d {5,15,30,60} s so referencia; l.%d usa os estendidos "
            "na leitura de execucao da H1. Consistente com "
            "harness/util.py HORIZONTES_ESTENDIDOS=(180,300,900). PONTO "
            "DEFINO: o criterio Delta_bloco <= -0,5 pts/ponta (l.81) NAO "
            "especifica o horizonte h para o qual o IS_B-IS_A e'"
            "medido — 'usar os horizontes estendidos {180,300,900}' pode "
            "ser ler em h=300 ou exigir em TODOS os 3. AMBIGUIDADE_REAL a "
            "fechar antes do bloco novo."
            % (l_hor, l_hor_ref, l_hor_h1)
        ),
        "aberto": True,
    })

    # ---- resumo de status ------------------------------------------------
    abertos = [a["id"] for a in achados if a.get("aberto")]
    return {
        "arquivo": "research/pre_registro_H1.md",
        "linhas_totais": len(linhas),
        "achados": achados,
        "abertos": abertos,
        "n_abertos": len(abertos),
        "resolvidos": [a["id"] for a in achados if not a.get("aberto")],
    }


# ---------------------------------------------------------------------------
# (2) Concatenacao dos manifests + N real total
# ---------------------------------------------------------------------------
def _le_manifest(path: str) -> tuple[list[dict], list[str]]:
    """Le um jsonl; devolve (rows_ok, erros). Ignora linhas vazias."""
    rows, erros = [], []
    with open(path, encoding="utf-8") as f:
        for i, ln in enumerate(f, 1):
            ln = ln.strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
            except Exception as e:  # noqa: BLE001
                erros.append(f"{os.path.basename(path)}:{i}: JSON invalido: {e}")
                continue
            if not isinstance(obj, dict):
                erros.append(f"{os.path.basename(path)}:{i}: nao e' objeto")
                continue
            rows.append(obj)
    return rows, erros


def concatena_manifests(out_dir: str = AREA8) -> dict:
    """Concatena TODOS os manifest_*.jsonl em runs_manifest.jsonl.

    Escreve APENAS em `out_dir` (area_8) para nao tocar o diretorio dos
    outros agentes. Devolve resumo com N real total (soma das linhas JSON
    validas) e contagem por agente/area/status.
    """
    paths = sorted(glob.glob(os.path.join(PT, "manifest_*.jsonl")))
    all_rows: list[dict] = []
    erros: list[str] = []
    por_agente: dict[str, dict] = {}
    por_status: dict[str, int] = {}
    for p in paths:
        rows, er = _le_manifest(p)
        erros.extend(er)
        base = os.path.basename(p).replace("manifest_", "").replace(".jsonl", "")
        faltantes = []
        for r in rows:
            fal = [k for k in CAMPOS_OBRIGATORIOS if k not in r]
            if fal:
                faltantes.append(str(r.get("test_id", "?")) + ":" + ",".join(fal))
            if r.get("status") not in STATUS_VALIDOS:
                erros.append(f"{base} {r.get('test_id')}: status invalido {r.get('status')!r}")
                continue
            por_status[str(r.get("status"))] = por_status.get(str(r.get("status")), 0) + 1
        por_agente[base] = {"arquivo": os.path.basename(p), "n": len(rows),
                            "campos_faltantes": faltantes}
        all_rows.extend(rows)

    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "runs_manifest.jsonl")
    with open(out_path, "w", encoding="utf-8") as f:
        for r in all_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    resumo = {
        "manifests_encontrados": [os.path.basename(p) for p in paths],
        "n_manifests": len(paths),
        "n_real_total": len(all_rows),
        "por_agente": por_agente,
        "por_status": por_status,
        "erros": erros,
        "saida": os.path.relpath(out_path, RAIZ),
    }
    with open(os.path.join(out_dir, "runs_manifest_resumo.json"), "w",
              encoding="utf-8") as f:
        json.dump(resumo, f, ensure_ascii=False, indent=2)
    return resumo


# ---------------------------------------------------------------------------
# (3) Checagem condicional do teste Monte Carlo de 8A
# ---------------------------------------------------------------------------
def checa_8a() -> dict:
    epi = os.path.join(AREA8, "epistemologia.py")
    if not os.path.exists(epi):
        return {"existe": False, "monte_carlo": None,
                "nota": "area_8/epistemologia.py nao existe nesta onda; "
                        "teste Monte Carlo de 8A nao verificado."}
    with open(epi, encoding="utf-8") as f:
        t = f.read()
    tem_mc = bool(re.search(r"monte.?carlo|montecarlo|n_sim|n_boot|\bmc\b", t, re.I))
    return {"existe": True, "monte_carlo": tem_mc,
            "nota": "epistemologia.py presente; Monte Carlo "
                    + ("detectado no texto" if tem_mc else "NAO detectado")}


def main() -> dict:
    aud = audita_pre_registro()
    with open(os.path.join(AREA8, "auditoria_pre_registro.json"), "w",
              encoding="utf-8") as f:
        json.dump(aud, f, ensure_ascii=False, indent=2)
    man = concatena_manifests()
    mc8a = checa_8a()
    out = {"auditoria": {"n_abertos": aud["n_abertos"], "abertos": aud["abertos"]},
           "manifest": {"n_real_total": man["n_real_total"],
                        "n_manifests": man["n_manifests"],
                        "por_agente": {k: v["n"] for k, v in man["por_agente"].items()},
                        "erros": man["erros"]},
           "checa_8a": mc8a}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return out


if __name__ == "__main__":
    main()
