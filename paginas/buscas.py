import json
import re

import pandas as pd
import streamlit as st

import bd
from consultas import CONSULTAS, executa

st.title("Buscas")
st.caption("Buscas do projeto escritas para o MongoDB, ao lado da versão equivalente em SQL do modelo relacional. "
           "O resultado vem do MongoDB.")


def _js(valor):
    """Valor em notação do mongosh: chaves simples sem aspas e datas como ISODate."""
    texto = json.dumps(valor, ensure_ascii=False, separators=(", ", ": "),
                       default=lambda d: f"ISODate:{d.isoformat()}Z")
    texto = re.sub(r'"ISODate:([^"]+)"', r'ISODate("\1")', texto)
    return re.sub(r'"([A-Za-z_$][\w$]*)":', r"\1:", texto)


def mongosh(consulta):
    """Agregação como seria digitada no mongosh, um estágio por linha."""
    estagios = []
    for estagio in consulta["pipeline"]:
        (operador, argumento), = estagio.items()
        linha = _js(estagio)
        if len(linha) > 100 and isinstance(argumento, dict):
            campos = ",\n".join(f"    {_js({k: v})[1:-1]}" for k, v in argumento.items())
            linha = f"{{ {operador}: {{\n{campos}\n  }} }}"
        estagios.append("  " + linha)
    return f"db.{consulta['colecao']}.aggregate([\n" + ",\n".join(estagios) + "\n])"


@st.cache_data(ttl=600, show_spinner="Consultando o banco...")
def resultado(indice):
    return pd.DataFrame(executa(bd._banco(), CONSULTAS[indice]))


indice = st.selectbox("Busca", range(len(CONSULTAS)),
                      format_func=lambda i: f"{i + 1}. {CONSULTAS[i]['titulo']}")
consulta = CONSULTAS[indice]
st.write(consulta["descricao"])
st.caption("Tabelas do modelo relacional: " + ", ".join(consulta["tabelas"])
           + f". Coleção no MongoDB: {consulta['colecao']}.")

mongo, sql = st.tabs(["MongoDB", "SQL"])
with mongo:
    st.code(mongosh(consulta), language="javascript")
with sql:
    st.code(consulta["sql"].strip(), language="sql")

st.subheader("Resultado")
bd.tabela(resultado(indice))
