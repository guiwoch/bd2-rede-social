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


def _eixo_valor(**kwargs):
    return alt.Axis(gridColor=GRADE, domain=False, tickCount=5,
                    labelExpr="replace(format(datum.value, ',~r'), ',', '.')", **kwargs)


def barras(df, categoria, valor, altura=None):
    """Barras horizontais de uma série, na ordem do DataFrame."""
    altura = altura or max(160, 28 * len(df))
    grafico = alt.Chart(df).mark_bar(color=COR, cornerRadiusEnd=4, size=16).encode(
        x=alt.X(f"{valor}:Q", title=valor, axis=_eixo_valor()),
        y=alt.Y(f"{categoria}:N", title=None, sort=None, axis=alt.Axis(ticks=False, labelLimit=240)),
        tooltip=[alt.Tooltip(f"{categoria}:N"), alt.Tooltip(f"{valor}:Q")],
    ).properties(height=altura)
    st.altair_chart(grafico, width="stretch")


def colunas(df, categoria, valor, altura=260):
    """Colunas verticais de uma série, para categorias ordenadas como faixas."""
    grafico = alt.Chart(df).mark_bar(color=COR, cornerRadiusEnd=4).encode(
        x=alt.X(f"{categoria}:N", title=categoria, sort=None, axis=alt.Axis(labelAngle=0, ticks=False)),
        y=alt.Y(f"{valor}:Q", title=valor, axis=_eixo_valor()),
        tooltip=[alt.Tooltip(f"{categoria}:N"), alt.Tooltip(f"{valor}:Q")],
    ).properties(height=altura)
    st.altair_chart(grafico, width="stretch")


def completar_semanas(df, x, y, p):
    """Semanas inteiras do período, com zero nas que não têm registros."""
    fim = pd.Timestamp(p["fim"]) - timedelta(days=7)
    semanas = pd.date_range(pd.Timestamp(p["ini"]), fim, freq="W-MON")
    serie = pd.Series(df[y].values, index=pd.to_datetime(df[x])).reindex(semanas, fill_value=0)
    return pd.DataFrame({x: semanas, y: serie.values})


def linha(df, x, y, titulo_x="Semana", altura=280):
    """Linha de uma série ao longo do tempo, com tooltip por ponto."""
    if df.empty:
        st.info("O período selecionado é curto demais para este gráfico.")
        return
    base = alt.Chart(df).encode(
        x=alt.X(f"{x}:T", title=titulo_x, axis=alt.Axis(grid=False, format="%m/%y", tickCount="month", labelAngle=0)),
        y=alt.Y(f"{y}:Q", title=y, axis=_eixo_valor()),
        tooltip=[alt.Tooltip(f"{x}:T", title=f"{titulo_x} de", format="%d/%m/%Y"), alt.Tooltip(f"{y}:Q")],
    )
    grafico = base.mark_line(color=COR, strokeWidth=2) + base.mark_point(
        color=COR, filled=True, size=64, opacity=1, stroke=FUNDO, strokeWidth=2)
    st.altair_chart(grafico.properties(height=altura), width="stretch")


def linhas_por_hora(df, y, serie, cores, altura=280):
    """Uma linha por grupo ao longo das horas; a cor segue o grupo e a legenda fica no topo."""
    base = alt.Chart(df).encode(
        x=alt.X("Hora:O", title="Hora", sort=None, axis=alt.Axis(labelAngle=0, ticks=False, grid=False)),
        y=alt.Y(f"{y}:Q", title=y, axis=_eixo_valor()),
        color=alt.Color(f"{serie}:N", title=None,
                        scale=alt.Scale(domain=list(cores), range=list(cores.values())),
                        legend=alt.Legend(orient="top")),
        tooltip=[alt.Tooltip(f"{serie}:N"), alt.Tooltip("Hora:O"), alt.Tooltip(f"{y}:Q")],
    )
    grafico = base.mark_line(strokeWidth=2) + base.mark_point(filled=True, size=64, opacity=1,
                                                              stroke=FUNDO, strokeWidth=2)
    st.altair_chart(grafico.properties(height=altura), width="stretch")


def mapa_calor(df, x, y, valor, ordem_x=None, ordem_y=None, titulo_x=None, titulo_y=None, altura=380):
    """Grade com intensidade em um único tom: quanto mais escuro, maior o valor."""
    grafico = alt.Chart(df).mark_rect(stroke=FUNDO, strokeWidth=2, cornerRadius=2).encode(
        x=alt.X(f"{x}:O", title=titulo_x or x, sort=ordem_x, axis=alt.Axis(labelAngle=0, ticks=False, domain=False)),
        y=alt.Y(f"{y}:O", title=titulo_y or y, sort=ordem_y,
                  axis=alt.Axis(ticks=False, domain=False, labelLimit=240, labelOverlap=False)),
        color=alt.Color(f"{valor}:Q", title=valor, scale=alt.Scale(range=RAMPA, domainMin=0),
                        legend=alt.Legend(orient="top", gradientLength=200, format="~r")),
        tooltip=[alt.Tooltip(f"{y}:O"), alt.Tooltip(f"{x}:O"), alt.Tooltip(f"{valor}:Q")],
    ).properties(height=altura)
    st.altair_chart(grafico, width="stretch")

