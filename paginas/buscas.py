import pandas as pd
import streamlit as st

import bd
from consultas import CONSULTAS, executa, mongosh

st.title("Buscas")
st.caption("Buscas do projeto escritas para o MongoDB, ao lado da versão equivalente em SQL do modelo relacional. "
           "O resultado vem do MongoDB.")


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
