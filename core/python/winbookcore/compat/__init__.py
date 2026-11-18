"""Fachada de compatibilidade — nomes antigos apontando para o código novo.

POR QUE ISTO EXISTE (e por que não é dívida técnica)
    A refatoração moveu código para `dominio/`, `aplicacao/`, `portas/`,
    `adaptadores/` e `infra/`. Se os testes fossem reescritos junto, o "verde"
    não provaria nada: os dois lados teriam mudado. Mantendo
    `from winbookcore.estrategia import MotorA9` funcionando, os MESMOS 58
    testes que rodavam antes continuam rodando contra o código novo — e isso
    é a prova de não-regressão.

    Estes módulos são finos de propósito. Não adicione lógica neles: se
    precisar de comportamento, ele pertence à camada real.
"""
from __future__ import annotations
