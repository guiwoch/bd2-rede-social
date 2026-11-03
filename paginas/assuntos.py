import streamlit as st

import bd

st.title("Assuntos")
st.caption("Cada assunto agrupa hashtags relacionadas. Um post conta uma vez por assunto, mesmo com várias hashtags dele.")
p = bd.intervalo()
bd.exige_dados(p)

ranking = bd.consulta(f"""
    WITH posts AS (
        SELECT pa.assunto, p.id, p.conta_handle, p.total_curtidas, p.total_reposts
        FROM vw_post_assunto pa
        JOIN vw_post p ON p.id = pa.tweet_id
        WHERE {bd.NO_PERIODO}
    )
    SELECT d.nome_tendencia AS "Assunto", d.categoria AS "Categoria",
           count(posts.id)::int AS "Posts",
           count(DISTINCT posts.conta_handle)::int AS "Autores",
           coalesce(sum(posts.total_curtidas), 0)::int AS "Curtidas",
           percentile_cont(0.5) WITHIN GROUP (ORDER BY posts.total_curtidas)::float AS "Mediana de curtidas",
           round(100.0 * sum(posts.total_reposts) / nullif(sum(posts.total_curtidas), 0), 1)::float
               AS "Reposts por 100 curtidas"
    FROM tendencia d
    LEFT JOIN posts ON posts.assunto = d.nome_tendencia
    GROUP BY d.nome_tendencia
    ORDER BY "Posts" DESC, "Assunto"
""", **p)

geral = bd.consulta(f"""
    SELECT (SELECT count(DISTINCT m.texto_hashtag) FROM mencao m JOIN vw_post p ON p.id = m.tweet_id
            WHERE {bd.NO_PERIODO}) AS hashtags,
           (SELECT count(DISTINCT m.tweet_id) FROM mencao m JOIN vw_post p ON p.id = m.tweet_id
            WHERE {bd.NO_PERIODO}) AS com_hashtag,
           (SELECT count(*) FROM vw_post p WHERE {bd.NO_PERIODO}) AS posts
""", **p).iloc[0]
bd.indicadores([
    ("Assuntos", bd.numero(len(ranking))),
    ("Hashtags usadas", bd.numero(geral.hashtags)),
    ("Posts com hashtag", bd.numero(100 * geral.com_hashtag / geral.posts, 1) + "%"),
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
meses = bd.consulta(f"""
    SELECT pa.assunto AS "Assunto", to_char(date_trunc('month', p.data_publicado), 'MM/YY') AS "Mês",
           count(*)::int AS "Posts"
    FROM vw_post_assunto pa
    JOIN vw_post p ON p.id = pa.tweet_id
    WHERE {bd.NO_PERIODO}
    GROUP BY pa.assunto, date_trunc('month', p.data_publicado)
    ORDER BY date_trunc('month', p.data_publicado)
""", **p)
bd.mapa_calor(meses, "Mês", "Assunto", "Posts", ordem_x=list(dict.fromkeys(meses["Mês"])),
              ordem_y=ranking["Assunto"].tolist(), titulo_y="", altura=max(200, 40 * len(ranking)))

esquerda, direita = st.columns(2)
with esquerda:
    st.subheader("Reposts por 100 curtidas por assunto")
    bd.barras(ordenado("Reposts por 100 curtidas"), "Assunto", "Reposts por 100 curtidas")
with direita:
    st.subheader("Hashtags mais usadas")
    bd.barras(bd.consulta(f"""
        SELECT m.texto_hashtag AS "Hashtag", count(*)::int AS "Posts"
        FROM mencao m
        JOIN vw_post p ON p.id = m.tweet_id
        WHERE {bd.NO_PERIODO}
        GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 14
    """, **p), "Hashtag", "Posts")

bd.ver_tabela(ranking)

st.divider()
st.header("Detalhe do assunto")
assunto = st.selectbox("Assunto", ranking["Assunto"])
detalhe = {"assunto": assunto, **p}

st.subheader("Posts por semana")
semanas = bd.consulta(f"""
    SELECT p.semana AS "Semana", count(*)::int AS "Posts"
    FROM vw_post_assunto pa
    JOIN vw_post p ON p.id = pa.tweet_id
    WHERE pa.assunto = %(assunto)s AND {bd.NO_PERIODO}
    GROUP BY 1 ORDER BY 1
""", **detalhe)
if semanas.empty:
    st.info("Nenhum post deste assunto no período.")
    st.stop()
bd.linha(bd.completar_semanas(semanas, "Semana", "Posts", p), "Semana", "Posts", altura=240)

a, b, c = st.columns(3)
with a:
    st.subheader("Hashtags do assunto")
    bd.tabela(bd.consulta(f"""
        SELECT m.texto_hashtag AS "Hashtag", count(*)::int AS "Posts"
        FROM hashtag h
        JOIN mencao m ON m.texto_hashtag = h.texto
        JOIN vw_post p ON p.id = m.tweet_id
        WHERE h.nome_tendencia = %(assunto)s AND {bd.NO_PERIODO}
        GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 10
    """, **detalhe))
with b:
    st.subheader("Hashtags usadas junto")
    bd.tabela(bd.consulta(f"""
        SELECT outra.texto_hashtag AS "Hashtag", count(DISTINCT p.id)::int AS "Posts"
        FROM vw_post_assunto pa
        JOIN vw_post p ON p.id = pa.tweet_id
        JOIN mencao outra ON outra.tweet_id = pa.tweet_id
        JOIN hashtag h ON h.texto = outra.texto_hashtag
        WHERE pa.assunto = %(assunto)s AND h.nome_tendencia IS DISTINCT FROM %(assunto)s AND {bd.NO_PERIODO}
        GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 10
    """, **detalhe))
with c:
    st.subheader("Contas com mais posts")
    bd.tabela(bd.consulta(f"""
        SELECT p.conta_handle AS "Conta", count(*)::int AS "Posts", sum(p.total_curtidas)::int AS "Curtidas"
        FROM vw_post_assunto pa
        JOIN vw_post p ON p.id = pa.tweet_id
        WHERE pa.assunto = %(assunto)s AND {bd.NO_PERIODO}
        GROUP BY 1 ORDER BY 2 DESC, 3 DESC LIMIT 10
    """, **detalhe))
