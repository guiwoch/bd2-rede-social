"""Acesso ao banco, indicadores e gráficos compartilhados pelas páginas."""
import decimal
import os
from datetime import timedelta

import altair as alt
import pandas as pd
import streamlit as st
from psycopg_pool import ConnectionPool

COR = "#2a78d6"
FUNDO = "#fcfcfb"
GRADE = "#ecebe6"
RAMPA = ["#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]
CORES_GRUPO = {"Dias úteis": "#2a78d6", "Fim de semana": "#eb6834"}
DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
NO_PERIODO = "p.data_publicado >= %(ini)s AND p.data_publicado < %(fim)s"


@st.cache_resource
def _pool():
    url = os.environ.get("DATABASE_URL") or st.secrets["DATABASE_URL"]
    # check descarta conexões encerradas enquanto o banco na nuvem estava suspenso.
    return ConnectionPool(url, min_size=1, max_size=4, check=ConnectionPool.check_connection,
                          kwargs={"autocommit": True})


@st.cache_data(ttl=600, show_spinner="Consultando o banco...")
def consulta(sql, **params):
    with _pool().connection() as conexao, conexao.cursor() as cursor:
        cursor.execute(sql, params)
        colunas = [c.name for c in cursor.description]
        df = pd.DataFrame(cursor.fetchall(), columns=colunas)
    for coluna in df.columns:
        if df[coluna].map(lambda v: isinstance(v, decimal.Decimal)).any():
            df[coluna] = pd.to_numeric(df[coluna])
    return df


def limites():
    linha = consulta("SELECT min(data_publicado)::date AS ini, max(data_publicado)::date AS fim FROM tweet").iloc[0]
    return linha["ini"], linha["fim"]


def intervalo():
    """Período escolhido na barra lateral, como [ini, fim) para filtrar timestamps."""
    ini, fim = limites()
    escolhido = st.session_state.get("periodo", (ini, fim))
    if len(escolhido) == 2:
        ini, fim = escolhido
    elif len(escolhido) == 1:
        ini = escolhido[0]
    return {"ini": ini, "fim": fim + timedelta(days=1)}


def exige_dados(p):
    """Interrompe a página com um aviso quando o período não tem posts."""
    total = consulta(f"SELECT count(*) AS n FROM vw_post p WHERE {NO_PERIODO}", **p).iloc[0]["n"]
    if total == 0:
        st.info("Nenhum post neste período. Ajuste o período na barra lateral.")
        st.stop()


def numero(valor, casas=0):
    """Formata no padrão brasileiro: 12.345 e 12,5."""
    if valor is None or pd.isna(valor):
        return "-"
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "§").replace(".", ",").replace("§", ".")


def indicadores(itens):
    """Linha de indicadores: lista de (rótulo, valor já formatado)."""
    for coluna, (rotulo, valor) in zip(st.columns(len(itens)), itens):
        coluna.metric(rotulo, valor)


def tabela(df):
    """Tabela com números no padrão brasileiro; a ordenação usa os valores originais."""
    estilo = df.style.format(thousands=".", decimal=",", precision=1, na_rep="-")
    st.dataframe(estilo, hide_index=True, width="stretch", height="content" if len(df) <= 20 else 460)


def ver_tabela(df, titulo="Ver dados em tabela"):
    with st.expander(titulo):
        tabela(df)


