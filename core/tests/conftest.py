"""Configuracao comum dos testes do core.

Coloca `core/python` no sys.path para os testes importarem `winbookcore.*`
sem instalar pacote. Nao define fixture global: cada arquivo decide se pula.
"""
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(RAIZ, "python")
if PY not in sys.path:
    sys.path.insert(0, PY)
