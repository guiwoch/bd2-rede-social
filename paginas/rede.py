import streamlit as st

import bd

st.title("Rede")
st.caption("Conexões entre as contas da comunidade. Seguir não tem data no banco; o período se aplica só às curtidas.")
p = bd.intervalo()

m = bd.consulta("""
    SELECT (SELECT count(*) FROM conta) AS contas,
           (SELECT count(*) FROM segue) AS follows,
           (SELECT count(*) FROM segue a JOIN segue b
                ON a.seguidor_handle = b.seguido_handle AND a.seguido_handle = b.seguidor_handle) AS reciprocos
""").iloc[0]
origem = bd.consulta(f"""
    SELECT count(*) AS curtidas, count(s.seguidor_handle) AS de_seguidores
    FROM curte c
    JOIN vw_post p ON p.id = c.tweet_id
    LEFT JOIN segue s ON s.seguidor_handle = c.conta_handle AND s.seguido_handle = p.conta_handle
    WHERE c.conta_handle <> p.conta_handle AND {bd.NO_PERIODO}
""", **p).iloc[0]
bd.indicadores([
    ("Conexões de seguir", bd.numero(m.follows)),
    ("Conexões recíprocas", bd.numero(100 * m.reciprocos / m.follows, 1) + "%"),
    ("Densidade da rede", bd.numero(100 * m.follows / (m.contas * (m.contas - 1)), 1) + "%"),
    ("Curtidas vindas de seguidores",
     bd.numero(100 * origem.de_seguidores / origem.curtidas, 1) + "%" if origem.curtidas else "-"),
])

esquerda, direita = st.columns(2)
with esquerda:
    st.subheader("Contas mais seguidas")
    influentes = bd.consulta("""
        SELECT c.handle AS "Conta",
               (SELECT count(*) FROM segue s WHERE s.seguido_handle = c.handle)::int AS "Seguidores",
               (SELECT count(*) FROM segue s WHERE s.seguidor_handle = c.handle)::int AS "Seguindo",
               (SELECT count(*) FROM segue a JOIN segue b
                    ON a.seguido_handle = b.seguidor_handle AND a.seguidor_handle = b.seguido_handle
                WHERE a.seguidor_handle = c.handle)::int AS "Mútuos"
        FROM conta c ORDER BY 2 DESC, 1 LIMIT 10
    """)
    bd.barras(influentes, "Conta", "Seguidores", altura=300)
    bd.ver_tabela(influentes)
with direita:
    st.subheader("Distribuição de seguidores")
    distribuicao = bd.consulta("""
        WITH n AS (
            SELECT c.handle, count(s.seguidor_handle) AS seguidores
            FROM conta c LEFT JOIN segue s ON s.seguido_handle = c.handle
            GROUP BY c.handle
        ),
        faixa AS (SELECT least(seguidores / 25, 6) AS f FROM n)
        SELECT f, CASE WHEN f = 6 THEN '150+' ELSE (f * 25)::text || '-' || (f * 25 + 24)::text END AS "Seguidores",
               count(*)::int AS "Contas"
        FROM faixa GROUP BY f ORDER BY f
    """)
    bd.colunas(distribuicao, "Seguidores", "Contas", altura=300)

st.subheader("Pares que mais interagem")
bd.tabela(bd.consulta(f"""
    SELECT c.conta_handle AS "Quem curte", p.conta_handle AS "Quem recebe", count(*)::int AS "Curtidas"
    FROM curte c
    JOIN vw_post p ON p.id = c.tweet_id
    WHERE c.conta_handle <> p.conta_handle AND {bd.NO_PERIODO}
    GROUP BY 1, 2 ORDER BY 3 DESC, 1, 2 LIMIT 10
""", **p))

st.divider()
st.header("Detalhe da conta")
contas = bd.consulta("""
    SELECT c.handle FROM conta c LEFT JOIN segue s ON s.seguido_handle = c.handle
    GROUP BY c.handle ORDER BY count(s.seguidor_handle) DESC, 1
""")["handle"]
conta = st.selectbox("Conta", contas)

alcance = bd.consulta("""
    WITH RECURSIVE alcance(handle, distancia) AS (
        SELECT %(conta)s::varchar, 0
        UNION
        SELECT s.seguidor_handle, a.distancia + 1
        FROM alcance a
        JOIN segue s ON s.seguido_handle = a.handle
        WHERE a.distancia < 3
    ),
    menor AS (SELECT handle, min(distancia) AS distancia FROM alcance GROUP BY handle)
    SELECT distancia AS "Distância", count(*)::int AS "Contas alcançadas"
    FROM menor WHERE distancia > 0 GROUP BY 1 ORDER BY 1
""", conta=conta)
vinculos = bd.consulta("""
    SELECT (SELECT count(*) FROM segue WHERE seguido_handle = %(conta)s) AS seguidores,
           (SELECT count(*) FROM segue WHERE seguidor_handle = %(conta)s) AS seguindo,
           (SELECT count(*) FROM segue a JOIN segue b
                ON a.seguido_handle = b.seguidor_handle AND a.seguidor_handle = b.seguido_handle
            WHERE a.seguidor_handle = %(conta)s) AS mutuos
""", conta=conta).iloc[0]
ate_dois = alcance.loc[alcance["Distância"] <= 2, "Contas alcançadas"].sum()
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
    fas = bd.consulta(f"""
        SELECT c.conta_handle AS "Conta", count(*)::int AS "Curtidas"
        FROM curte c
        JOIN vw_post p ON p.id = c.tweet_id
        WHERE p.conta_handle = %(conta)s AND c.conta_handle <> %(conta)s AND {bd.NO_PERIODO}
        GROUP BY c.conta_handle ORDER BY 2 DESC, 1 LIMIT 10
    """, conta=conta, **p)
    if fas.empty:
        st.info("Nenhuma curtida da comunidade nos posts desta conta no período.")
    else:
        bd.tabela(fas)
