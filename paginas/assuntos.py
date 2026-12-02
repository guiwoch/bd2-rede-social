import streamlit as st

import bd

st.title("Assuntos")
st.caption("Cada assunto agrupa hashtags relacionadas. Um post conta uma vez por assunto, mesmo com várias hashtags dele.")
p = bd.intervalo()
bd.exige_dados(p)

# Parte das tendências, para que assuntos sem posts no período também apareçam.
ranking = bd.agrega("tendencias", [
    {"$lookup": {"from": "posts", "localField": "_id", "foreignField": "hashtags.assunto",
                 "pipeline": [{"$match": bd.periodo(p)},
                              {"$project": {"conta": 1, "c": "$totais.curtidas", "r": "$totais.reposts"}}],
                 "as": "posts"}},
    {"$project": {
        "Assunto": "$_id", "Categoria": "$categoria",
        "Posts": {"$size": "$posts"},
        "Autores": {"$size": {"$setUnion": ["$posts.conta", []]}},
        "Curtidas": {"$sum": "$posts.c"},
        "Mediana de curtidas": bd.mediana("$posts.c"),
        "Reposts por 100 curtidas": {"$cond": [
            {"$gt": [{"$sum": "$posts.c"}, 0]},
            {"$round": [{"$divide": [{"$multiply": [100, {"$sum": "$posts.r"}]}, {"$sum": "$posts.c"}]}, 1]},
            None]},
    }},
    {"$sort": {"Posts": -1, "Assunto": 1}},
])

geral = bd.um("posts", [
    {"$match": bd.periodo(p)},
    {"$facet": {
        "hashtags": [{"$unwind": "$hashtags"}, {"$group": {"_id": "$hashtags.texto"}}, {"$count": "n"}],
        "com_hashtag": [{"$match": {"hashtags.0": {"$exists": True}}}, {"$count": "n"}],
        "posts": [{"$count": "n"}],
    }},
])
contar = lambda lista: lista[0]["n"] if lista else 0
bd.indicadores([
    ("Assuntos", bd.numero(len(ranking))),
    ("Hashtags usadas", bd.numero(contar(geral.hashtags))),
    ("Posts com hashtag", bd.numero(100 * contar(geral.com_hashtag) / contar(geral.posts), 1) + "%"),
])


def ordenado(coluna):
    return ranking.dropna(subset=[coluna]).sort_values(coluna, ascending=False)


esquerda, direita = st.columns(2)
with esquerda:
    st.subheader("Posts por assunto")
    bd.barras(ranking, "Assunto", "Posts")
with direita:
    st.subheader("Mediana de curtidas por assunto")
    bd.barras(ordenado("Mediana de curtidas"), "Assunto", "Mediana de curtidas")

st.subheader("Posts por assunto e mês")
meses = bd.agrega("posts", [
    {"$match": {**bd.periodo(p), "hashtags.assunto": {"$ne": None}}},
    {"$project": {"mes": {"$dateTrunc": {"date": "$data_publicado", "unit": "month"}},
                  "assuntos": {"$setDifference": [{"$setUnion": ["$hashtags.assunto", []]}, [None]]}}},
    {"$unwind": "$assuntos"},
    {"$group": {"_id": {"assunto": "$assuntos", "mes": "$mes"}, "Posts": {"$sum": 1}}},
    {"$sort": {"_id.mes": 1, "_id.assunto": 1}},
    {"$project": {"Assunto": "$_id.assunto", "Posts": "$Posts", "Mês": {"$concat": [
        {"$dateToString": {"date": "$_id.mes", "format": "%m/"}},
        {"$substrCP": [{"$toString": {"$year": "$_id.mes"}}, 2, 2]}]}}},
])
bd.mapa_calor(meses, "Mês", "Assunto", "Posts", ordem_x=list(dict.fromkeys(meses["Mês"])),
              ordem_y=ranking["Assunto"].tolist(), titulo_y="", altura=max(200, 40 * len(ranking)))

esquerda, direita = st.columns(2)
with esquerda:
    st.subheader("Reposts por 100 curtidas por assunto")
    bd.barras(ordenado("Reposts por 100 curtidas"), "Assunto", "Reposts por 100 curtidas")
with direita:
    st.subheader("Hashtags mais usadas")
    bd.barras(bd.agrega("posts", [
        {"$match": bd.periodo(p)},
        {"$unwind": "$hashtags"},
        {"$group": {"_id": "$hashtags.texto", "Posts": {"$sum": 1}}},
        {"$sort": {"Posts": -1, "_id": 1}},
        {"$limit": 14},
        {"$project": {"Hashtag": "$_id", "Posts": "$Posts"}},
    ]), "Hashtag", "Posts")

bd.ver_tabela(ranking)

st.divider()
st.header("Detalhe do assunto")
assunto = st.selectbox("Assunto", ranking["Assunto"])
do_assunto = {**bd.periodo(p), "hashtags.assunto": assunto}

st.subheader("Posts por semana")
semanas = bd.agrega("posts", [
    {"$match": do_assunto},
    {"$group": {"_id": bd.SEMANA, "Posts": {"$sum": 1}}},
    {"$sort": {"_id": 1}},
    {"$project": {"Semana": "$_id", "Posts": "$Posts"}},
])
if semanas.empty:
    st.info("Nenhum post deste assunto no período.")
    st.stop()
bd.linha(bd.completar_semanas(semanas, "Semana", "Posts", p), "Semana", "Posts", altura=240)


def hashtags(filtro_hashtag):
    """Hashtags dos posts do assunto que passam no filtro, por número de posts."""
    return bd.agrega("posts", [
        {"$match": do_assunto},
        {"$unwind": "$hashtags"},
        {"$match": filtro_hashtag},
        {"$group": {"_id": "$hashtags.texto", "Posts": {"$sum": 1}}},
        {"$sort": {"Posts": -1, "_id": 1}},
        {"$limit": 10},
        {"$project": {"Hashtag": "$_id", "Posts": "$Posts"}},
    ])


a, b, c = st.columns(3)
with a:
    st.subheader("Hashtags do assunto")
    bd.tabela(hashtags({"hashtags.assunto": assunto}))
with b:
    st.subheader("Hashtags usadas junto")
    bd.tabela(hashtags({"hashtags.assunto": {"$ne": assunto}}))
with c:
    st.subheader("Contas com mais posts")
    bd.tabela(bd.agrega("posts", [
        {"$match": do_assunto},
        {"$group": {"_id": "$conta", "Posts": {"$sum": 1}, "Curtidas": {"$sum": "$totais.curtidas"}}},
        {"$sort": {"Posts": -1, "Curtidas": -1, "_id": 1}},
        {"$limit": 10},
        {"$project": {"Conta": "$_id", "Posts": "$Posts", "Curtidas": "$Curtidas"}},
    ]))
