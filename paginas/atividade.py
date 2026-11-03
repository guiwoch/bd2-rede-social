import streamlit as st

import bd

st.title("Atividade")
st.caption("Posts e curtidas ao longo do dia e da semana. Posts por dia são médias sobre os dias de calendário "
           "do período. Horários como registrados nos posts, em geral UTC.")
p = bd.intervalo()
bd.exige_dados(p)

CALENDARIO = "generate_series(%(ini)s::date, %(fim)s::date - 1, '1 day') AS dia"

por_dia = bd.consulta(f"""
    WITH dias AS (
        SELECT extract(isodow FROM dia)::int AS dia_semana, count(*) AS n
        FROM {CALENDARIO} GROUP BY 1
    )
    SELECT d.dia_semana, round(count(p.id)::numeric / d.n, 1)::float AS "Posts por dia",
           percentile_cont(0.5) WITHIN GROUP (ORDER BY p.total_curtidas)::float AS "Mediana de curtidas"
    FROM dias d
    LEFT JOIN vw_post p ON p.dia_semana = d.dia_semana AND {bd.NO_PERIODO}
    GROUP BY d.dia_semana, d.n ORDER BY 1
""", **p)
por_dia.insert(0, "Dia", por_dia["dia_semana"].map(lambda d: bd.DIAS[d - 1]))

por_hora = bd.consulta(f"""
    WITH dias AS (
        SELECT CASE WHEN extract(isodow FROM dia) <= 5 THEN 'Dias úteis' ELSE 'Fim de semana' END AS grupo,
               count(*) AS n
        FROM {CALENDARIO} GROUP BY 1
    )
    SELECT d.grupo AS "Grupo", to_char(h.hora, 'FM00') AS "Hora",
           round(count(p.id)::numeric / d.n, 1)::float AS "Posts por dia",
           percentile_cont(0.5) WITHIN GROUP (ORDER BY p.total_curtidas)::float AS "Mediana de curtidas"
    FROM dias d
    CROSS JOIN generate_series(0, 23) AS h(hora)
    LEFT JOIN vw_post p ON p.hora = h.hora AND {bd.NO_PERIODO}
         AND (p.dia_semana <= 5) = (d.grupo = 'Dias úteis')
    GROUP BY d.grupo, d.n, h.hora ORDER BY d.grupo, h.hora
""", **p)

geral = bd.consulta(f"""
    SELECT count(*)::float / (%(fim)s::date - %(ini)s::date) AS por_dia,
           mode() WITHIN GROUP (ORDER BY p.hora) AS hora_pico,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY p.total_curtidas)
               FILTER (WHERE p.dia_semana <= 5) AS mediana_util,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY p.total_curtidas)
               FILTER (WHERE p.dia_semana >= 6) AS mediana_fim
    FROM vw_post p WHERE {bd.NO_PERIODO}
""", **p).iloc[0]
bd.indicadores([
    ("Dia com mais posts", por_dia.loc[por_dia["Posts por dia"].idxmax(), "Dia"]),
    ("Hora com mais posts", f"{int(geral.hora_pico):02d}h"),
    ("Posts por dia", bd.numero(geral.por_dia, 1)),
    ("Mediana de curtidas em dias úteis", bd.numero(geral.mediana_util, 1)),
    ("Mediana de curtidas no fim de semana", bd.numero(geral.mediana_fim, 1)),
])

esquerda, direita = st.columns(2)
with esquerda:
    st.subheader("Posts por dia em cada hora")
    bd.linhas_por_hora(por_hora, "Posts por dia", "Grupo", bd.CORES_GRUPO)
with direita:
    st.subheader("Mediana de curtidas por hora")
    bd.linhas_por_hora(por_hora.dropna(subset=["Mediana de curtidas"]), "Mediana de curtidas", "Grupo", bd.CORES_GRUPO)
bd.ver_tabela(por_hora)

esquerda, direita = st.columns(2)
with esquerda:
    st.subheader("Posts por dia em cada dia da semana")
    bd.colunas(por_dia, "Dia", "Posts por dia")
with direita:
    st.subheader("Mediana de curtidas por dia da semana")
    bd.colunas(por_dia, "Dia", "Mediana de curtidas")
