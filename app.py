"""Painel estatístico da rede social. Rode com: streamlit run app.py"""
import streamlit as st

import bd

st.set_page_config(page_title="Painel da Rede Social", layout="wide")

ini, fim = bd.limites()
st.sidebar.date_input("Período", value=(ini, fim), min_value=ini, max_value=fim,
                      key="periodo", format="DD/MM/YYYY")
st.sidebar.caption("Fonte: Bluesky Social Dataset (Failla & Rossetti, 2024), comunidade de ciência: "
                   "as 300 contas mais ativas. Contas anonimizadas, com nomes gerados.")

st.navigation([
    st.Page("paginas/visao_geral.py", title="Visão geral", default=True),
    st.Page("paginas/atividade.py", title="Atividade"),
    st.Page("paginas/assuntos.py", title="Assuntos"),
    st.Page("paginas/contas.py", title="Contas"),
    st.Page("paginas/rede.py", title="Rede"),
    st.Page("paginas/engajamento.py", title="Engajamento"),
    st.Page("paginas/buscas.py", title="Buscas"),
]).run()
