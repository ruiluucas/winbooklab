"""Portas — as interfaces que a aplicação exige do mundo externo.

POR QUE ISTO EXISTE
    `aplicacao/` precisa de dado de mercado, de um lugar para gravar e de uma
    forma de mandar ordem. Se ela importasse `ClienteMT5`, `psycopg2` ou
    `websockets` diretamente, testar a regra exigiria os três. Aqui a
    aplicação declara **o que precisa** (método + assinatura) e o adaptador
    fornece **como**. Os dublês dos testes implementam as mesmas portas.

REGRA
    Este pacote importa apenas `dominio/` e a stdlib (`typing`, `datetime`).
    Porta não importa adaptador — nunca. Se você sentir vontade de importar
    `psycopg2` aqui, o código é do adaptador.
"""
from __future__ import annotations
