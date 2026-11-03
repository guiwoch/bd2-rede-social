import streamlit as st

import bd

st.title("Engajamento")
st.caption("Como as curtidas se distribuem entre os posts e por tipo e características do post.")
p = bd.intervalo()
bd.exige_dados(p)

m = bd.consulta(f"""
    WITH r AS (
        SELECT p.total_curtidas AS c, ntile(100) OVER (ORDER BY p.total_curtidas DESC) AS centil
        FROM vw_post p WHERE {bd.NO_PERIODO}
    )
    SELECT avg(c) AS media,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY c) AS mediana,
           100.0 * coalesce(sum(c) FILTER (WHERE centil = 1), 0) / nullif(sum(c), 0) AS topo_1,
           100.0 * coalesce(sum(c) FILTER (WHERE centil <= 10), 0) / nullif(sum(c), 0) AS topo_10,
           100.0 * coalesce(sum(c) FILTER (WHERE centil > 50), 0) / nullif(sum(c), 0) AS metade
    FROM r
""", **p).iloc[0]
bd.indicadores([
    ("Média de curtidas", bd.numero(m.media, 1)),
    ("Mediana de curtidas", bd.numero(m.mediana, 1)),
    ("Curtidas no 1% de posts do topo", bd.numero(m.topo_1, 1) + "%"),
    ("Curtidas nos 10% do topo", bd.numero(m.topo_10, 1) + "%"),
    ("Curtidas na metade de baixo", bd.numero(m.metade, 1) + "%"),
])

faixas = bd.consulta(f"""
    WITH f AS (
        SELECT p.total_curtidas AS c,
               CASE WHEN p.total_curtidas = 0 THEN '0' WHEN p.total_curtidas < 5 THEN '1-4'
                    WHEN p.total_curtidas < 10 THEN '5-9' WHEN p.total_curtidas < 25 THEN '10-24'
                    WHEN p.total_curtidas < 50 THEN '25-49' WHEN p.total_curtidas < 100 THEN '50-99'
                    WHEN p.total_curtidas < 250 THEN '100-249' ELSE '250+' END AS faixa
        FROM vw_post p WHERE {bd.NO_PERIODO}
    )
    SELECT faixa AS "Curtidas no post", count(*)::int AS "Posts", sum(c)::int AS "Curtidas"
    FROM f GROUP BY faixa ORDER BY min(c)
""", **p)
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
    tipos = bd.consulta(f"""
        SELECT p.tipo AS "Tipo", count(*)::int AS "Posts",
               percentile_cont(0.5) WITHIN GROUP (ORDER BY p.total_curtidas)::float AS "Mediana de curtidas",
               percentile_cont(0.5) WITHIN GROUP (ORDER BY p.total_reposts)::float AS "Mediana de reposts",
               percentile_cont(0.5) WITHIN GROUP (ORDER BY p.tamanho)::float AS "Caracteres (mediana)"
        FROM vw_post p WHERE {bd.NO_PERIODO}
        GROUP BY 1 ORDER BY 2 DESC
    """, **p)
    bd.barras(tipos, "Tipo", "Mediana de curtidas", altura=140)
    bd.tabela(tipos)
    st.caption("Respostas contam apenas as dirigidas a posts das contas desta amostra.")
with direita:
    st.subheader("Mediana de curtidas por característica")
    bd.tabela(bd.consulta(rf"""
        WITH t AS (
            SELECT p.total_curtidas AS c,
                   p.texto ~* '(https?://|www\.|\.(com|org|net|edu|gov|uk|io)\y)' AS link,
                   position('?' in p.texto) > 0 AS pergunta,
                   position('@' in p.texto) > 0 AS mencao,
                   EXISTS (SELECT 1 FROM mencao m WHERE m.tweet_id = p.id) AS hashtag
            FROM vw_post p WHERE {bd.NO_PERIODO}
        )
        SELECT v.nome AS "O post tem", count(*) FILTER (WHERE v.tem)::int AS "Posts com",
               percentile_cont(0.5) WITHIN GROUP (ORDER BY t.c) FILTER (WHERE v.tem)::float AS "Mediana com",
               percentile_cont(0.5) WITHIN GROUP (ORDER BY t.c) FILTER (WHERE NOT v.tem)::float AS "Mediana sem"
        FROM t
        CROSS JOIN LATERAL (VALUES ('Link', t.link), ('Pergunta', t.pergunta),
                                   ('Menção a conta', t.mencao), ('Hashtag', t.hashtag)) AS v(nome, tem)
        GROUP BY v.nome ORDER BY v.nome
    """, **p))
