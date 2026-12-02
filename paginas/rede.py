import streamlit as st

import bd

st.title("Rede")
st.caption("Conexões entre as contas da comunidade. Seguir não tem data no banco; o período se aplica só às curtidas.")
p = bd.intervalo()

m = bd.um("contas", bd.COM_SEGUIDORES + [
    {"$group": {"_id": None, "contas": {"$sum": 1}, "follows": {"$sum": {"$size": "$seguindo"}},
                "reciprocos": {"$sum": {"$size": "$mutuos"}}}},
])
# Curtidas em posts de outras contas e quantas vieram de quem segue o autor do post.
origem = bd.um("posts", [{"$match": bd.periodo(p)}] + bd.CURTIDAS_DE_OUTROS + [
    {"$group": {"_id": {"autor": "$conta", "quem": "$curtidas.conta"}, "n": {"$sum": 1}}},
    {"$group": {"_id": "$_id.autor", "pares": {"$push": {"quem": "$_id.quem", "n": "$n"}}}},
    {"$lookup": {"from": "contas", "localField": "_id", "foreignField": "seguindo",
                 "pipeline": [{"$project": {"_id": 1}}], "as": "seguidores"}},
    {"$unwind": "$pares"},
    {"$group": {"_id": None, "curtidas": {"$sum": "$pares.n"},
                "de_seguidores": {"$sum": {"$cond": [{"$in": ["$pares.quem", "$seguidores._id"]}, "$pares.n", 0]}}}},
])
curtidas = origem.get("curtidas", 0)
bd.indicadores([
    ("Conexões de seguir", bd.numero(m.follows)),
    ("Conexões recíprocas", bd.numero(100 * m.reciprocos / m.follows, 1) + "%"),
    ("Densidade da rede", bd.numero(100 * m.follows / (m.contas * (m.contas - 1)), 1) + "%"),
    ("Curtidas vindas de seguidores",
     bd.numero(100 * origem.de_seguidores / curtidas, 1) + "%" if curtidas else "-"),
])

esquerda, direita = st.columns(2)
with esquerda:
    st.subheader("Contas mais seguidas")
    influentes = bd.agrega("contas", bd.COM_SEGUIDORES + [
        {"$project": {"Conta": "$_id", "Seguidores": {"$size": "$seguidores"},
                      "Seguindo": {"$size": "$seguindo"}, "Mútuos": {"$size": "$mutuos"}}},
        {"$sort": {"Seguidores": -1, "Conta": 1}},
        {"$limit": 10},
    ])
    bd.barras(influentes, "Conta", "Seguidores", altura=300)
    bd.ver_tabela(influentes)
with direita:
    st.subheader("Distribuição de seguidores")
    distribuicao = bd.agrega("contas", bd.COM_SEGUIDORES + [
        {"$group": {"_id": {"$min": [{"$floor": {"$divide": [{"$size": "$seguidores"}, 25]}}, 6]},
                    "Contas": {"$sum": 1}}},
        {"$sort": {"_id": 1}},
        {"$project": {"f": "$_id", "Contas": "$Contas"}},
    ])
    distribuicao.insert(0, "Seguidores", distribuicao["f"].map(
        lambda f: "150+" if f == 6 else f"{int(f) * 25}-{int(f) * 25 + 24}"))
    bd.colunas(distribuicao, "Seguidores", "Contas", altura=300)

st.subheader("Pares que mais interagem")
bd.tabela(bd.agrega("posts", [{"$match": bd.periodo(p)}] + bd.CURTIDAS_DE_OUTROS + [
    {"$group": {"_id": {"quem": "$curtidas.conta", "autor": "$conta"}, "n": {"$sum": 1}}},
    {"$sort": {"n": -1, "_id.quem": 1, "_id.autor": 1}},
    {"$limit": 10},
    {"$project": {"Quem curte": "$_id.quem", "Quem recebe": "$_id.autor", "Curtidas": "$n"}},
]))

st.divider()
st.header("Detalhe da conta")
contas = bd.agrega("contas", bd.COM_SEGUIDORES + [
    {"$project": {"handle": "$_id", "n": {"$size": "$seguidores"}}},
    {"$sort": {"n": -1, "handle": 1}},
])["handle"]
conta = st.selectbox("Conta", contas)

# Seguidores, seguidores dos seguidores e assim por diante, até 3 passos.
alcance = bd.agrega("contas", [
    {"$match": {"_id": conta}},
    {"$graphLookup": {"from": "contas", "startWith": "$_id", "connectFromField": "_id",
                      "connectToField": "seguindo", "maxDepth": 2, "depthField": "passo", "as": "alcance"}},
    {"$unwind": "$alcance"},
    {"$match": {"alcance._id": {"$ne": conta}}},
    {"$group": {"_id": {"$add": ["$alcance.passo", 1]}, "n": {"$sum": 1}}},
    {"$sort": {"_id": 1}},
    {"$project": {"Distância": "$_id", "Contas alcançadas": "$n"}},
])
vinculos = bd.um("contas", [{"$match": {"_id": conta}}] + bd.COM_SEGUIDORES + [
    {"$project": {"seguidores": {"$size": "$seguidores"}, "seguindo": {"$size": "$seguindo"},
                  "mutuos": {"$size": "$mutuos"}}},
])
ate_dois = alcance.loc[alcance["Distância"] <= 2, "Contas alcançadas"].sum() if len(alcance) else 0
bd.indicadores([
    ("Seguidores", bd.numero(vinculos.seguidores)),
    ("Seguindo", bd.numero(vinculos.seguindo)),
    ("Mútuos", bd.numero(vinculos.mutuos)),
    ("Comunidade a até 2 passos", bd.numero(100 * ate_dois / (m.contas - 1), 1) + "%"),
])

esquerda, direita = st.columns(2)
with esquerda:
    st.subheader("Alcance pela rede de seguidores")
    if alcance.empty:
        st.info("Esta conta não tem seguidores na comunidade.")
    else:
        bd.colunas(alcance, "Distância", "Contas alcançadas", altura=320)
    st.caption("Distância 1: seguidores diretos. Distância 2: seguidores dos seguidores, e assim por diante.")
with direita:
    st.subheader("Quem da comunidade mais curte")
    fas = bd.agrega("posts", [{"$match": {**bd.periodo(p), "conta": conta}}] + bd.CURTIDAS_DE_OUTROS + [
        {"$group": {"_id": "$curtidas.conta", "n": {"$sum": 1}}},
        {"$sort": {"n": -1, "_id": 1}},
        {"$limit": 10},
        {"$project": {"Conta": "$_id", "Curtidas": "$n"}},
    ])
    if fas.empty:
        st.info("Nenhuma curtida da comunidade nos posts desta conta no período.")
    else:
        bd.tabela(fas)
