import pandas as pd
import streamlit as st

import bd

st.title("Atividade")
st.caption("Posts e curtidas ao longo do dia e da semana. Posts por dia são médias sobre os dias de calendário "
           "do período. Horários como registrados nos posts, em geral UTC.")
p = bd.intervalo()
bd.exige_dados(p)

# Dias de calendário do período, para as médias por dia (inclui dias sem posts).
calendario = pd.date_range(p["ini"], p["fim"] - pd.Timedelta(days=1), freq="D")
dias_por_semana = calendario.isocalendar().day.value_counts()
dias_uteis = int((calendario.dayofweek < 5).sum())
dias_por_grupo = {"Dias úteis": dias_uteis, "Fim de semana": len(calendario) - dias_uteis}

# Mediana das curtidas juntadas com $push em cada grupo.
MEDIANA = {"$project": {"posts": 1, "mediana": bd.mediana("$c")}}

r = bd.um("posts", [
    {"$match": bd.periodo(p)},
    {"$addFields": {"dia_semana": bd.DIA_SEMANA, "hora": bd.HORA, "c": "$totais.curtidas"}},
    {"$addFields": {"grupo": {"$cond": [{"$lte": ["$dia_semana", 5]}, "Dias úteis", "Fim de semana"]}}},
    {"$facet": {
        "por_dia": [{"$group": {"_id": "$dia_semana", "posts": {"$sum": 1}, "c": {"$push": "$c"}}}, MEDIANA],
        "por_hora": [{"$group": {"_id": {"grupo": "$grupo", "hora": "$hora"}, "posts": {"$sum": 1},
                                 "c": {"$push": "$c"}}}, MEDIANA],
        "por_grupo": [{"$group": {"_id": "$grupo", "c": {"$push": "$c"}}}, MEDIANA],
        "hora_pico": [{"$group": {"_id": "$hora", "n": {"$sum": 1}}}, {"$sort": {"n": -1, "_id": 1}},
                      {"$limit": 1}],
        "total": [{"$count": "n"}],
    }},
])

dia = {d["_id"]: d for d in r.por_dia}
por_dia = pd.DataFrame([{
    "dia_semana": d, "Dia": bd.DIAS[d - 1],
    "Posts por dia": bd.media_diaria(dia.get(d, {}).get("posts", 0), dias_por_semana[d]),
    "Mediana de curtidas": dia.get(d, {}).get("mediana"),
} for d in sorted(dias_por_semana.index)])

hora = {(h["_id"]["grupo"], h["_id"]["hora"]): h for h in r.por_hora}
por_hora = pd.DataFrame([{
    "Grupo": g, "Hora": f"{h:02d}",
    "Posts por dia": bd.media_diaria(hora.get((g, h), {}).get("posts", 0), n),
    "Mediana de curtidas": hora.get((g, h), {}).get("mediana"),
} for g, n in dias_por_grupo.items() if n for h in range(24)])

grupo = {g["_id"]: g["mediana"] for g in r.por_grupo}
bd.indicadores([
    ("Dia com mais posts", por_dia.loc[por_dia["Posts por dia"].idxmax(), "Dia"]),
    ("Hora com mais posts", f"{r.hora_pico[0]['_id']:02d}h"),
    ("Posts por dia", bd.numero(r.total[0]["n"] / len(calendario), 1)),
    ("Mediana de curtidas em dias úteis", bd.numero(grupo.get("Dias úteis"), 1)),
    ("Mediana de curtidas no fim de semana", bd.numero(grupo.get("Fim de semana"), 1)),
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
