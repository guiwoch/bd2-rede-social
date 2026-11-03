import streamlit as st

import bd

st.title("Contas")
st.caption("Volume e engajamento por conta no período. Seguidores contam apenas contas desta comunidade.")
p = bd.intervalo()
bd.exige_dados(p)

ranking = bd.consulta(f"""
    WITH posts AS (
        SELECT p.conta_handle, count(*) AS n, sum(p.total_curtidas) AS curtidas,
               sum(p.total_reposts) AS reposts, sum(p.total_respostas) AS respostas,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY p.total_curtidas) AS mediana
        FROM vw_post p WHERE {bd.NO_PERIODO}
        GROUP BY p.conta_handle
    ),
    seguidores AS (SELECT seguido_handle AS conta_handle, count(*) AS n FROM segue GROUP BY 1)
    SELECT c.handle AS "Conta", posts.n::int AS "Posts",
           coalesce(se.n, 0)::int AS "Seguidores",
           posts.curtidas::int AS "Curtidas", posts.reposts::int AS "Reposts", posts.respostas::int AS "Respostas",
           posts.mediana::float AS "Mediana de curtidas"
    FROM conta c
    JOIN posts ON posts.conta_handle = c.handle
    LEFT JOIN seguidores se ON se.conta_handle = c.handle
    ORDER BY "Curtidas" DESC
""", **p)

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
    faixas = bd.consulta(f"""
        WITH s AS (
            SELECT c.handle, count(x.seguidor_handle) AS n
            FROM conta c LEFT JOIN segue x ON x.seguido_handle = c.handle
            GROUP BY c.handle
        )
        SELECT CASE WHEN s.n < 10 THEN '0-9' WHEN s.n < 25 THEN '10-24' WHEN s.n < 50 THEN '25-49'
                    WHEN s.n < 100 THEN '50-99' ELSE '100+' END AS "Seguidores",
               count(DISTINCT s.handle)::int AS "Contas", count(*)::int AS "Posts",
               percentile_cont(0.5) WITHIN GROUP (ORDER BY p.total_curtidas)::float AS "Mediana de curtidas"
        FROM vw_post p
        JOIN s ON s.handle = p.conta_handle
        WHERE {bd.NO_PERIODO}
        GROUP BY 1 ORDER BY min(s.n)
    """, **p)
    bd.colunas(faixas, "Seguidores", "Mediana de curtidas", altura=300)
    bd.ver_tabela(faixas)

st.subheader("Ranking")
bd.tabela(ranking)

st.divider()
st.header("Detalhe da conta")
conta = st.selectbox("Conta", ranking["Conta"])
filtro = {"conta": conta, **p}

perfil = bd.consulta("""
    SELECT c.nome_exibicao, c.bio FROM conta c WHERE c.handle = %(conta)s
""", conta=conta).iloc[0]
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
    semanas = bd.consulta(f"""
        SELECT p.semana AS "Semana", count(*)::int AS "Posts"
        FROM vw_post p
        WHERE p.conta_handle = %(conta)s AND {bd.NO_PERIODO}
        GROUP BY 1 ORDER BY 1
    """, **filtro)
    bd.linha(bd.completar_semanas(semanas, "Semana", "Posts", p), "Semana", "Posts", altura=240)
with direita:
    st.subheader("Hashtags mais usadas")
    hashtags = bd.consulta(f"""
        SELECT m.texto_hashtag AS "Hashtag", count(*)::int AS "Posts"
        FROM mencao m
        JOIN vw_post p ON p.id = m.tweet_id
        WHERE p.conta_handle = %(conta)s AND {bd.NO_PERIODO}
        GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 8
    """, **filtro)
    if hashtags.empty:
        st.info("Esta conta não usou hashtags no período.")
    else:
        bd.tabela(hashtags)

st.subheader("Posts com mais curtidas")
bd.tabela(bd.consulta(f"""
    SELECT left(p.texto, 160) AS "Post", p.tipo AS "Tipo", p.data_publicado::date AS "Data",
           p.total_curtidas AS "Curtidas", p.total_reposts AS "Reposts", p.total_respostas AS "Respostas"
    FROM vw_post p
    WHERE p.conta_handle = %(conta)s AND {bd.NO_PERIODO}
    ORDER BY p.total_curtidas DESC LIMIT 10
""", **filtro))
