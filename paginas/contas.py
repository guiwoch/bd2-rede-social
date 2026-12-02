import streamlit as st

import bd

st.title("Contas")
st.caption("Volume e engajamento por conta no período. Seguidores contam apenas contas desta comunidade.")
p = bd.intervalo()
bd.exige_dados(p)

# Posts do período agrupados por conta, com os seguidores de cada conta.
POR_CONTA = [
    {"$match": bd.periodo(p)},
    {"$group": {"_id": "$conta", "n": {"$sum": 1}, "c": {"$push": "$totais.curtidas"},
                "reposts": {"$sum": "$totais.reposts"}, "respostas": {"$sum": "$totais.respostas"}}},
    {"$lookup": {"from": "contas", "localField": "_id", "foreignField": "seguindo",
                 "pipeline": [{"$project": {"_id": 1}}], "as": "seguidores"}},
]

ranking = bd.agrega("posts", POR_CONTA + [
    {"$project": {"Conta": "$_id", "Posts": "$n", "Seguidores": {"$size": "$seguidores"},
                  "Curtidas": {"$sum": "$c"}, "Reposts": "$reposts", "Respostas": "$respostas",
                  "Mediana de curtidas": bd.mediana("$c")}},
    {"$sort": {"Curtidas": -1, "Conta": 1}},
])

total = ranking["Curtidas"].sum()
parte = 100 * ranking["Curtidas"].head(10).sum() / total if total else None
bd.indicadores([
    ("Contas ativas", bd.numero(len(ranking))),
    ("Mediana de posts por conta", bd.numero(ranking["Posts"].median())),
    ("Mediana de seguidores", bd.numero(ranking["Seguidores"].median())),
    ("Curtidas nas 10 contas do topo", bd.numero(parte, 1) + "%"),
])

esquerda, direita = st.columns(2)
with esquerda:
    st.subheader("Contas com mais curtidas")
    bd.barras(ranking.head(10), "Conta", "Curtidas", altura=300)
with direita:
    st.subheader("Mediana de curtidas por faixa de seguidores")
    faixas = bd.agrega("posts", POR_CONTA + [
        {"$addFields": {"s": {"$size": "$seguidores"}}},
        {"$addFields": {"faixa": {"$switch": {"branches": [
            {"case": {"$lt": ["$s", 10]}, "then": "0-9"}, {"case": {"$lt": ["$s", 25]}, "then": "10-24"},
            {"case": {"$lt": ["$s", 50]}, "then": "25-49"}, {"case": {"$lt": ["$s", 100]}, "then": "50-99"},
        ], "default": "100+"}}}},
        {"$unwind": "$c"},
        {"$group": {"_id": "$faixa", "ordem": {"$min": "$s"}, "contas": {"$addToSet": "$_id"},
                    "Posts": {"$sum": 1}, "c": {"$push": "$c"}}},
        {"$sort": {"ordem": 1}},
        {"$project": {"Seguidores": "$_id", "Contas": {"$size": "$contas"}, "Posts": "$Posts",
                      "Mediana de curtidas": bd.mediana("$c")}},
    ])
    bd.colunas(faixas, "Seguidores", "Mediana de curtidas", altura=300)
    bd.ver_tabela(faixas)

st.subheader("Ranking")
bd.tabela(ranking)

st.divider()
st.header("Detalhe da conta")
conta = st.selectbox("Conta", ranking["Conta"])
da_conta = {**bd.periodo(p), "conta": conta}

perfil = bd.um("contas", [{"$match": {"_id": conta}}, {"$project": {"nome_exibicao": 1, "bio": 1}}])
linha = ranking[ranking["Conta"] == conta].iloc[0]
st.write(f"**{perfil.nome_exibicao}** (@{conta}). {perfil.bio or ''}")
bd.indicadores([
    ("Posts", bd.numero(linha["Posts"])), ("Curtidas", bd.numero(linha["Curtidas"])),
    ("Reposts", bd.numero(linha["Reposts"])), ("Respostas recebidas", bd.numero(linha["Respostas"])),
    ("Mediana de curtidas", bd.numero(linha["Mediana de curtidas"], 1)),
])

esquerda, direita = st.columns([3, 1])
with esquerda:
    st.subheader("Posts por semana")
    semanas = bd.agrega("posts", [
        {"$match": da_conta},
        {"$group": {"_id": bd.SEMANA, "Posts": {"$sum": 1}}},
        {"$sort": {"_id": 1}},
        {"$project": {"Semana": "$_id", "Posts": "$Posts"}},
    ])
    bd.linha(bd.completar_semanas(semanas, "Semana", "Posts", p), "Semana", "Posts", altura=240)
with direita:
    st.subheader("Hashtags mais usadas")
    hashtags = bd.agrega("posts", [
        {"$match": da_conta},
        {"$unwind": "$hashtags"},
        {"$group": {"_id": "$hashtags.texto", "Posts": {"$sum": 1}}},
        {"$sort": {"Posts": -1, "_id": 1}},
        {"$limit": 8},
        {"$project": {"Hashtag": "$_id", "Posts": "$Posts"}},
    ])
    if hashtags.empty:
        st.info("Esta conta não usou hashtags no período.")
    else:
        bd.tabela(hashtags)

st.subheader("Posts com mais curtidas")
bd.tabela(bd.agrega("posts", [
    {"$match": da_conta},
    {"$sort": {"totais.curtidas": -1, "_id": 1}},
    {"$limit": 10},
    {"$project": {"Post": {"$substrCP": ["$texto", 0, 160]}, "Tipo": bd.TIPO,
                  "Data": {"$dateTrunc": {"date": "$data_publicado", "unit": "day"}},
                  "Curtidas": "$totais.curtidas", "Reposts": "$totais.reposts",
                  "Respostas": "$totais.respostas"}},
]))
