import streamlit as st

import bd

st.title("Visão geral")
st.caption("Estatísticas gerais da comunidade no período selecionado.")
p = bd.intervalo()
bd.exige_dados(p)

m = bd.consulta(f"""
    SELECT count(*) AS posts, count(DISTINCT p.conta_handle) AS contas,
           sum(p.total_curtidas) AS curtidas, sum(p.total_reposts) AS reposts,
           sum(p.total_respostas) AS respostas,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY p.total_curtidas) AS mediana
    FROM vw_post p WHERE {bd.NO_PERIODO}
""", **p).iloc[0]
bd.indicadores([
    ("Posts", bd.numero(m.posts)), ("Contas ativas", bd.numero(m.contas)),
    ("Curtidas", bd.numero(m.curtidas)), ("Reposts", bd.numero(m.reposts)),
    ("Respostas", bd.numero(m.respostas)), ("Mediana de curtidas por post", bd.numero(m.mediana, 1)),
])

semanal = bd.consulta(f"""
    SELECT p.semana AS "Semana", count(*)::int AS "Posts",
           count(DISTINCT p.conta_handle)::int AS "Contas ativas"
    FROM vw_post p WHERE {bd.NO_PERIODO}
    GROUP BY 1 ORDER BY 1
""", **p)
esquerda, direita = st.columns(2)
with esquerda:
    st.subheader("Posts por semana")
    bd.linha(bd.completar_semanas(semanal, "Semana", "Posts", p), "Semana", "Posts")
with direita:
    st.subheader("Contas ativas por semana")
    bd.linha(bd.completar_semanas(semanal, "Semana", "Contas ativas", p), "Semana", "Contas ativas")
st.caption("Apenas semanas inteiras dentro do período.")

st.subheader("Posts com mais curtidas")
bd.tabela(bd.consulta(f"""
    SELECT left(p.texto, 140) AS "Post", p.conta_handle AS "Conta",
           p.total_curtidas AS "Curtidas", p.total_reposts AS "Reposts",
           p.data_publicado::date AS "Data"
    FROM vw_post p WHERE {bd.NO_PERIODO}
    ORDER BY p.total_curtidas DESC LIMIT 10
""", **p))
