"""Executa cada busca em SQL (PostgreSQL) e em MongoDB e confere se os resultados são iguais.

Uso: python db/compara_consultas.py
"""
import os
import sys
from decimal import Decimal
from pathlib import Path

import psycopg
from pymongo import MongoClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from consultas import CONSULTAS, colunas, executa  # noqa: E402


def normaliza(valor):
    if isinstance(valor, Decimal):
        valor = float(valor)
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return valor


def main():
    db = MongoClient(os.environ["MONGODB_URI"])["rede_social"]
    iguais = 0
    with psycopg.connect(os.environ["DATABASE_URL"]) as pg:
        for i, consulta in enumerate(CONSULTAS, 1):
            cursor = pg.execute(consulta["sql"])
            sql = [tuple(normaliza(v) for v in linha) for linha in cursor.fetchall()]
            mongo = [tuple(normaliza(v) for v in linha.values()) for linha in executa(db, consulta)]
            nomes_sql = [c.name for c in cursor.description]
            ok = sql == mongo and nomes_sql == colunas(consulta)
            iguais += ok
            print(f"{i:2}. {consulta['titulo']}: {len(sql)} linhas, {'iguais' if ok else 'DIFERENTES'}")
            if not ok:
                print("    colunas:", nomes_sql, colunas(consulta))
                for a, b in zip(sql, mongo):
                    if a != b:
                        print("    SQL:  ", a, "\n    Mongo:", b)
                        break
    print(f"\n{iguais} de {len(CONSULTAS)} buscas com resultados iguais.")
    return iguais == len(CONSULTAS)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
