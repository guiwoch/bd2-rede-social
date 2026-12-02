import streamlit as st

import bd

st.title("Visão geral")
st.caption("Estatísticas gerais da comunidade no período selecionado.")
p = bd.intervalo()
bd.exige_dados(p)

m = bd.um("posts", [
    {"$match": bd.periodo(p)},
    {"$group": {"_id": None, "posts": {"$sum": 1}, "contas": {"$addToSet": "$conta"},
                "curtidas": {"$sum": "$totais.curtidas"}, "reposts": {"$sum": "$totais.reposts"},
                "respostas": {"$sum": "$totais.respostas"}, "mediana": {"$push": "$totais.curtidas"}}},
    {"$addFields": {"contas": {"$size": "$contas"}, "mediana": bd.mediana("$mediana")}},
])
bd.indicadores([
    ("Posts", bd.numero(m.posts)), ("Contas ativas", bd.numero(m.contas)),
    ("Curtidas", bd.numero(m.curtidas)), ("Reposts", bd.numero(m.reposts)),
    ("Respostas", bd.numero(m.respostas)), ("Mediana de curtidas por post", bd.numero(m.mediana, 1)),
])

semanal = bd.agrega("posts", [
    {"$match": bd.periodo(p)},
    {"$group": {"_id": bd.SEMANA, "Posts": {"$sum": 1}, "contas": {"$addToSet": "$conta"}}},
    {"$project": {"Semana": "$_id", "Posts": 1, "Contas ativas": {"$size": "$contas"}}},
    {"$sort": {"Semana": 1}},
])
esquerda, direita = st.columns(2)
with esquerda:
    st.subheader("Posts por semana")
    bd.linha(bd.completar_semanas(semanal, "Semana", "Posts", p), "Semana", "Posts")
with direita:
    st.subheader("Contas ativas por semana")
    bd.linha(bd.completar_semanas(semanal, "Semana", "Contas ativas", p), "Semana", "Contas ativas")
st.caption("Apenas semanas inteiras dentro do período.")

st.subheader("Posts com mais curtidas")
bd.tabela(bd.agrega("posts", [
    {"$match": bd.periodo(p)},
    {"$sort": {"totais.curtidas": -1, "_id": 1}},
    {"$limit": 10},
    {"$project": {"Post": {"$substrCP": ["$texto", 0, 140]}, "Conta": "$conta",
                  "Curtidas": "$totais.curtidas", "Reposts": "$totais.reposts",
                  "Data": {"$dateTrunc": {"date": "$data_publicado", "unit": "day"}}}},
]))
