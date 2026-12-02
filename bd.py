"""Acesso ao banco, indicadores e gráficos compartilhados pelas páginas."""
import os
from decimal import ROUND_HALF_UP, Decimal
from datetime import datetime, timedelta

import altair as alt
import pandas as pd
import streamlit as st
from pymongo import MongoClient

COR = "#2a78d6"
FUNDO = "#fcfcfb"
GRADE = "#ecebe6"
RAMPA = ["#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]
CORES_GRUPO = {"Dias úteis": "#2a78d6", "Fim de semana": "#eb6834"}
DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
BANCO = "rede_social"


@st.cache_resource
def _banco():
    url = os.environ.get("MONGODB_URI") or st.secrets["MONGODB_URI"]
    return MongoClient(url, appname="painel-rede-social")[BANCO]


@st.cache_data(ttl=600, show_spinner="Consultando o banco...")
def agrega(colecao, pipeline):
    """Executa uma agregação e devolve o resultado como DataFrame, sem o _id."""
    df = pd.DataFrame(list(_banco()[colecao].aggregate(pipeline, allowDiskUse=True)))
    if "_id" in df.columns:
        df = df.drop(columns="_id")
    for coluna in df.columns:
        # Datas sem horário (dia ou semana) aparecem como data, como no restante do painel.
        if pd.api.types.is_datetime64_any_dtype(df[coluna]) and (df[coluna].dt.normalize() == df[coluna]).all():
            df[coluna] = df[coluna].dt.date
    return df


def um(colecao, pipeline):
    """Primeira linha de uma agregação que devolve um único documento."""
    df = agrega(colecao, pipeline)
    return df.iloc[0] if len(df) else pd.Series(dtype=object)


# ================= Expressões reutilizadas pelas páginas =================

def periodo(p):
    """Filtro de posts publicados no período [ini, fim)."""
    return {"data_publicado": {"$gte": p["ini"], "$lt": p["fim"]}}


def mediana(lista):
    """Mediana exata de uma lista, com interpolação como o percentile_cont(0.5) do SQL.

    O $median do MongoDB só tem o método aproximado; aqui a lista é ordenada e a mediana
    é a média dos dois valores centrais (ou o valor central, quando o tamanho é ímpar).
    Em um $group, junte os valores com $push e aplique esta expressão no estágio seguinte.
    """
    meio = lambda arredonda: {"$arrayElemAt": ["$$ordenada", {arredonda: {"$divide": [
        {"$subtract": [{"$size": "$$ordenada"}, 1]}, 2]}}]}
    return {"$let": {"vars": {"ordenada": {"$sortArray": {"input": lista, "sortBy": 1}}},
                     "in": {"$cond": [{"$eq": [{"$size": "$$ordenada"}, 0]}, None,
                                      {"$avg": [meio("$floor"), meio("$ceil")]}]}}}


def media_diaria(total, dias):
    """total / dias com uma casa, arredondando meios para cima como o round do SQL."""
    return float((Decimal(int(total)) / Decimal(int(dias))).quantize(Decimal("0.1"), ROUND_HALF_UP))


SEMANA = {"$dateTrunc": {"date": "$data_publicado", "unit": "week", "startOfWeek": "monday"}}
DIA_SEMANA = {"$isoDayOfWeek": "$data_publicado"}
HORA = {"$hour": "$data_publicado"}
TIPO = {"$switch": {"branches": [
    {"case": {"$ne": [{"$ifNull": ["$respondido_id", None]}, None]}, "then": "Resposta"},
    {"case": {"$ne": [{"$ifNull": ["$original_id", None]}, None]}, "then": "Citação"},
], "default": "Original"}}

# Curtidas da comunidade em posts de outras contas, uma por documento.
CURTIDAS_DE_OUTROS = [
    {"$unwind": "$curtidas"},
    {"$match": {"$expr": {"$ne": ["$curtidas.conta", "$conta"]}}},
]

# Seguidores de cada conta: as contas cuja lista "seguindo" contém o handle.
COM_SEGUIDORES = [
    {"$lookup": {"from": "contas", "localField": "_id", "foreignField": "seguindo",
                 "pipeline": [{"$project": {"_id": 1}}], "as": "seguidores"}},
    {"$addFields": {"seguidores": "$seguidores._id"}},
    {"$addFields": {"mutuos": {"$setIntersection": ["$seguidores", "$seguindo"]}}},
]


def limites():
    linha = um("posts", [{"$group": {"_id": None, "ini": {"$min": "$data_publicado"},
                                     "fim": {"$max": "$data_publicado"}}}])
    return pd.Timestamp(linha["ini"]).date(), pd.Timestamp(linha["fim"]).date()


def intervalo():
    """Período escolhido na barra lateral, como [ini, fim) para filtrar datas e horas."""
    ini, fim = limites()
    escolhido = st.session_state.get("periodo", (ini, fim))
    if len(escolhido) == 2:
        ini, fim = escolhido
    elif len(escolhido) == 1:
        ini = escolhido[0]
    return {"ini": datetime(ini.year, ini.month, ini.day),
            "fim": datetime(fim.year, fim.month, fim.day) + timedelta(days=1)}


@st.cache_data(ttl=600, show_spinner=False)
def _total_posts(p):
    return _banco()["posts"].count_documents(periodo(p))


def exige_dados(p):
    """Interrompe a página com um aviso quando o período não tem posts."""
    if _total_posts(p) == 0:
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

