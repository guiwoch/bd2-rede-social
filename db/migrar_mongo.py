"""Migra o banco PostgreSQL para o MongoDB.

Lê as 15 tabelas do PostgreSQL (DATABASE_URL), monta os documentos das 3 coleções
(contas, posts e tendencias) e grava no MongoDB (MONGODB_URI), recriando as coleções
com validação de esquema e índices.

Uso: python db/migrar_mongo.py
"""
import os
from collections import defaultdict
from datetime import datetime

import psycopg
from psycopg.rows import dict_row
from pymongo import ASCENDING, DESCENDING, IndexModel, MongoClient

BANCO = "rede_social"
LOTE = 2000


def ler(conexao, sql):
    return conexao.execute(sql).fetchall()


def agrupar(linhas, chave, valor):
    """Agrupa linhas de uma tabela de relacionamento em listas por chave."""
    grupos = defaultdict(list)
    for linha in linhas:
        grupos[linha[chave]].append(valor(linha))
    return grupos


def montar_contas(pg):
    seguindo = agrupar(ler(pg, "SELECT * FROM segue ORDER BY seguido_handle"),
                       "seguidor_handle", lambda l: l["seguido_handle"])
    bloqueados = agrupar(ler(pg, "SELECT * FROM bloquea ORDER BY bloqueado_handle"),
                         "bloqueadora_handle", lambda l: l["bloqueado_handle"])
    salvos = agrupar(ler(pg, "SELECT * FROM salva ORDER BY tweet_id"),
                     "conta_handle", lambda l: l["tweet_id"])
    # Em Tweet, conta_fixadora_handle aponta para a conta que fixou o post no perfil;
    # no documento, o post fixado passa a ser um campo da própria conta.
    fixados = {l["conta_fixadora_handle"]: l["id"] for l in ler(
        pg, "SELECT id, conta_fixadora_handle FROM tweet WHERE conta_fixadora_handle IS NOT NULL")}

    contas = []
    for c in ler(pg, "SELECT * FROM conta ORDER BY handle"):
        h = c["handle"]
        contas.append({
            "_id": h,
            "nome_exibicao": c["nome_exibicao"],
            "email": c["email"],
            "senha": c["senha"],
            "bio": c["bio"],
            "data_criado": _data(c["data_criado"]),
            "tipo_verificacao": c["tipo_verificacao"],
            "privada": c["privada"],
            "post_fixado": fixados.get(h),
            "seguindo": seguindo.get(h, []),
            "bloqueados": bloqueados.get(h, []),
            "salvos": salvos.get(h, []),
        })
    return contas


def montar_posts(pg):
    hashtags = agrupar(ler(pg, """
        SELECT m.tweet_id, m.texto_hashtag, h.nome_tendencia
        FROM mencao m JOIN hashtag h ON h.texto = m.texto_hashtag
        ORDER BY m.tweet_id, m.texto_hashtag
    """), "tweet_id", lambda l: {"texto": l["texto_hashtag"], "assunto": l["nome_tendencia"]})
    mencoes = agrupar(ler(pg, "SELECT * FROM menciona ORDER BY conta_handle"),
                      "tweet_id", lambda l: l["conta_handle"])
    curtidas = agrupar(ler(pg, "SELECT * FROM curte ORDER BY data_curtida, conta_handle"),
                       "tweet_id", lambda l: {"conta": l["conta_handle"], "data": l["data_curtida"]})

    midias = {l["tweet_id"] for l in ler(pg, "SELECT tweet_id FROM tweet_midia")}
    imagens = agrupar(ler(pg, "SELECT * FROM imagem ORDER BY tweet_midia_id, posicao_no_tweet"),
                      "tweet_midia_id", lambda l: {"posicao": l["posicao_no_tweet"], "url": l["url"],
                                                   "tamanho_kb": l["tamanho_kb"], "resolucao": l["resolucao"]})
    videos = agrupar(ler(pg, "SELECT * FROM video ORDER BY tweet_midia_id, posicao_no_tweet"),
                     "tweet_midia_id", lambda l: {"posicao": l["posicao_no_tweet"], "url": l["url"],
                                                  "tamanho_kb": l["tamanho_kb"], "duracao_s": l["duracao_s"]})
    enquetes = {l["tweet_id"]: l for l in ler(pg, "SELECT * FROM tweet_enquete")}
    opcoes = agrupar(ler(pg, "SELECT * FROM opcao ORDER BY tweet_enquete_id, posicao"),
                     "tweet_enquete_id", lambda l: {"posicao": l["posicao"], "texto": l["texto_opcao"],
                                                    "votos": l["quantidade_votos"]})

    posts = []
    for t in ler(pg, "SELECT * FROM tweet ORDER BY id"):
        i = t["id"]
        post = {
            "_id": i,
            "texto": t["texto"],
            "data_publicado": t["data_publicado"],
            "conta": t["conta_handle"],
            "respondido_id": t["tweet_respondido_id"],
            "original_id": t["tweet_original_id"],
            "totais": {"curtidas": t["total_curtidas"], "reposts": t["total_reposts"],
                       "respostas": t["total_respostas"]},
            "hashtags": hashtags.get(i, []),
            "mencoes": mencoes.get(i, []),
            "curtidas": curtidas.get(i, []),
        }
        # Especialização de Tweet: o subtipo vira um subdocumento opcional.
        if i in midias:
            post["midia"] = {"imagens": imagens.get(i, []), "videos": videos.get(i, [])}
        if i in enquetes:
            e = enquetes[i]
            post["enquete"] = {"texto": e["texto_enquete"], "data_criacao": e["data_criacao"],
                               "data_expirar": e["data_expirar"], "opcoes": opcoes.get(i, [])}
        posts.append(post)
    return posts


def montar_tendencias(pg):
    return [{
        "_id": t["nome_tendencia"],
        "posicao_ranking": t["posicao_ranking"],
        "data_inicio": t["data_inicio"],
        "data_fim": t["data_fim"],
        "volume_mencoes": t["volume_mencoes"],
        "categoria": t["categoria"],
    } for t in ler(pg, "SELECT * FROM tendencia ORDER BY posicao_ranking")]


def _data(d):
    """O BSON não tem tipo só de data; datas viram datetime à meia-noite."""
    return datetime(d.year, d.month, d.day)


# Validação de esquema: faz o papel dos NOT NULL e CHECK do modelo relacional.
TEXTO, INTEIRO, DATA = {"bsonType": "string"}, {"bsonType": "int", "minimum": 0}, {"bsonType": "date"}
TALVEZ = lambda tipo: {"bsonType": [tipo, "null"]}
LISTA_TEXTO = {"bsonType": "array", "items": TEXTO}

VALIDACAO = {
    "contas": {
        "bsonType": "object",
        "required": ["_id", "nome_exibicao", "email", "senha", "data_criado", "privada",
                     "seguindo", "bloqueados", "salvos"],
        "properties": {
            "_id": TEXTO, "nome_exibicao": TEXTO, "email": TEXTO, "senha": TEXTO,
            "bio": TALVEZ("string"), "data_criado": DATA, "privada": {"bsonType": "bool"},
            "tipo_verificacao": {"enum": ["nenhum", "verificado", "verificado_org", None]},
            "post_fixado": TALVEZ("int"),
            "seguindo": LISTA_TEXTO, "bloqueados": LISTA_TEXTO,
            "salvos": {"bsonType": "array", "items": {"bsonType": "int"}},
        },
    },
    "posts": {
        "bsonType": "object",
        "required": ["_id", "texto", "data_publicado", "conta", "totais", "hashtags", "mencoes", "curtidas"],
        "properties": {
            "_id": {"bsonType": "int"}, "texto": TEXTO, "data_publicado": DATA, "conta": TEXTO,
            "respondido_id": TALVEZ("int"), "original_id": TALVEZ("int"),
            "totais": {"bsonType": "object", "required": ["curtidas", "reposts", "respostas"],
                       "properties": {"curtidas": INTEIRO, "reposts": INTEIRO, "respostas": INTEIRO}},
            "hashtags": {"bsonType": "array", "items": {
                "bsonType": "object", "required": ["texto"],
                "properties": {"texto": TEXTO, "assunto": TALVEZ("string")}}},
            "mencoes": LISTA_TEXTO,
            "curtidas": {"bsonType": "array", "items": {
                "bsonType": "object", "required": ["conta", "data"],
                "properties": {"conta": TEXTO, "data": DATA}}},
            "midia": {"bsonType": "object", "required": ["imagens", "videos"]},
            "enquete": {"bsonType": "object", "required": ["data_criacao", "data_expirar", "opcoes"]},
        },
        # Um post não pode ser resposta e citação ao mesmo tempo.
        "not": {"required": ["respondido_id", "original_id"],
                "properties": {"respondido_id": {"bsonType": "int"}, "original_id": {"bsonType": "int"}}},
    },
    "tendencias": {
        "bsonType": "object",
        "required": ["_id", "data_inicio", "volume_mencoes"],
        "properties": {
            "_id": TEXTO, "posicao_ranking": TALVEZ("int"), "data_inicio": DATA,
            "data_fim": TALVEZ("date"), "volume_mencoes": INTEIRO, "categoria": TALVEZ("string"),
        },
    },
}

INDICES = {
    "posts": [
        IndexModel([("data_publicado", ASCENDING)]),
        IndexModel([("conta", ASCENDING), ("data_publicado", ASCENDING)]),
        IndexModel([("respondido_id", ASCENDING)]),
        IndexModel([("hashtags.assunto", ASCENDING)]),
        IndexModel([("hashtags.texto", ASCENDING)]),
        IndexModel([("curtidas.conta", ASCENDING)]),
        IndexModel([("totais.curtidas", DESCENDING)]),
    ],
    "contas": [IndexModel([("seguindo", ASCENDING)]), IndexModel([("email", ASCENDING)], unique=True)],
}


def main():
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as pg:
        colecoes = {"contas": montar_contas(pg), "posts": montar_posts(pg),
                    "tendencias": montar_tendencias(pg)}

    db = MongoClient(os.environ["MONGODB_URI"])[BANCO]
    for nome, documentos in colecoes.items():
        db.drop_collection(nome)
        db.create_collection(nome, validator={"$jsonSchema": VALIDACAO[nome]}, validationLevel="strict")
        for inicio in range(0, len(documentos), LOTE):
            db[nome].insert_many(documentos[inicio:inicio + LOTE], ordered=False)
        if nome in INDICES:
            db[nome].create_indexes(INDICES[nome])
        print(f"{nome}: {db[nome].count_documents({})} documentos")


if __name__ == "__main__":
    main()
