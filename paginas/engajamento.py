import streamlit as st

import bd

st.title("Engajamento")
st.caption("Como as curtidas se distribuem entre os posts e por tipo e características do post.")
p = bd.intervalo()
bd.exige_dados(p)

m = bd.um("posts", [
    {"$match": bd.periodo(p)},
    # Posição de cada post no ranking de curtidas, para separar o topo em centésimos.
    {"$setWindowFields": {"sortBy": {"totais.curtidas": -1},
                          "output": {"posicao": {"$documentNumber": {}},
                                     "total": {"$count": {}, "window": {"documents": ["unbounded", "unbounded"]}}}}},
    # Mesma divisão do ntile(100): os primeiros (total % 100) grupos recebem um post a mais.
    {"$project": {"c": "$totais.curtidas", "centil": {"$let": {
        "vars": {"q": {"$floor": {"$divide": ["$total", 100]}}, "r": {"$mod": ["$total", 100]}},
        "in": {"$let": {"vars": {"maiores": {"$multiply": ["$$r", {"$add": ["$$q", 1]}]}}, "in": {"$cond": [
            {"$lte": ["$posicao", "$$maiores"]},
            {"$ceil": {"$divide": ["$posicao", {"$add": ["$$q", 1]}]}},
            {"$add": ["$$r", {"$ceil": {"$divide": [{"$subtract": ["$posicao", "$$maiores"]}, "$$q"]}}]},
        ]}}},
    }}}},
    {"$group": {"_id": None, "media": {"$avg": "$c"}, "mediana": {"$push": "$c"}, "soma": {"$sum": "$c"},
                "topo_1": {"$sum": {"$cond": [{"$lte": ["$centil", 1]}, "$c", 0]}},
                "topo_10": {"$sum": {"$cond": [{"$lte": ["$centil", 10]}, "$c", 0]}},
                "metade": {"$sum": {"$cond": [{"$gt": ["$centil", 50]}, "$c", 0]}}}},
    {"$addFields": {"mediana": bd.mediana("$mediana")}},
])
parte = lambda v: bd.numero(100 * v / m.soma, 1) + "%" if m.soma else "-"
bd.indicadores([
    ("Média de curtidas", bd.numero(m.media, 1)),
    ("Mediana de curtidas", bd.numero(m.mediana, 1)),
    ("Curtidas no 1% de posts do topo", parte(m.topo_1)),
    ("Curtidas nos 10% do topo", parte(m.topo_10)),
    ("Curtidas na metade de baixo", parte(m.metade)),
])

FAIXAS = [(0, "0"), (1, "1-4"), (5, "5-9"), (10, "10-24"), (25, "25-49"), (50, "50-99"), (100, "100-249"),
          (250, "250+")]
faixas = bd.agrega("posts", [
    {"$match": bd.periodo(p)},
    {"$bucket": {"groupBy": "$totais.curtidas", "boundaries": [b for b, _ in FAIXAS] + [10 ** 9],
                 "output": {"Posts": {"$sum": 1}, "Curtidas": {"$sum": "$totais.curtidas"}}}},
    {"$project": {"limite": "$_id", "Posts": "$Posts", "Curtidas": "$Curtidas"}},
])
faixas.insert(0, "Curtidas no post", faixas.pop("limite").map(dict(FAIXAS)))
esquerda, direita = st.columns(2)
with esquerda:
    st.subheader("Posts por faixa de curtidas")
    bd.colunas(faixas, "Curtidas no post", "Posts")
with direita:
    st.subheader("Total de curtidas por faixa")
    bd.colunas(faixas, "Curtidas no post", "Curtidas")

esquerda, direita = st.columns(2)
with esquerda:
    st.subheader("Mediana de curtidas por tipo de post")
    tipos = bd.agrega("posts", [
        {"$match": bd.periodo(p)},
        {"$group": {"_id": bd.TIPO, "Posts": {"$sum": 1},
                    "c": {"$push": "$totais.curtidas"}, "r": {"$push": "$totais.reposts"},
                    "t": {"$push": {"$strLenCP": "$texto"}}}},
        {"$sort": {"Posts": -1}},
        {"$project": {"Tipo": "$_id", "Posts": "$Posts", "Mediana de curtidas": bd.mediana("$c"),
                      "Mediana de reposts": bd.mediana("$r"), "Caracteres (mediana)": bd.mediana("$t")}},
    ])
    bd.barras(tipos, "Tipo", "Mediana de curtidas", altura=140)
    bd.tabela(tipos)
    st.caption("Respostas contam apenas as dirigidas a posts das contas desta amostra.")
with direita:
    st.subheader("Mediana de curtidas por característica")
    CARACTERISTICAS = {
        "Link": {"$regexMatch": {"input": "$texto", "options": "i",
                                 "regex": r"(https?://|www\.|\.(com|org|net|edu|gov|uk|io)\b)"}},
        "Pergunta": {"$gte": [{"$indexOfCP": ["$texto", "?"]}, 0]},
        "Menção a conta": {"$gte": [{"$indexOfCP": ["$texto", "@"]}, 0]},
        "Hashtag": {"$gt": [{"$size": "$hashtags"}, 0]},
    }
    # Para cada característica, separa as curtidas dos posts com e sem ela e tira a mediana de cada lado.
    lados = {}
    for i, (nome, tem) in enumerate(CARACTERISTICAS.items()):
        lados[f"com{i}"] = {"$push": {"$cond": [tem, "$totais.curtidas", "$$REMOVE"]}}
        lados[f"sem{i}"] = {"$push": {"$cond": [tem, "$$REMOVE", "$totais.curtidas"]}}
    bd.tabela(bd.agrega("posts", [
        {"$match": bd.periodo(p)},
        {"$group": {"_id": None, **lados}},
        {"$project": {"linhas": [{"O post tem": nome, "Posts com": {"$size": f"$com{i}"},
                                  "Mediana com": bd.mediana(f"$com{i}"), "Mediana sem": bd.mediana(f"$sem{i}")}
                                 for i, nome in enumerate(CARACTERISTICAS)]}},
        {"$unwind": "$linhas"},
        {"$replaceRoot": {"newRoot": "$linhas"}},
        {"$sort": {"O post tem": 1}},
    ]))
