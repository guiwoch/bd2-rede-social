"""Buscas do projeto, cada uma escrita em SQL (modelo relacional) e em MongoDB (modelo de documentos).

Juntas, as buscas passam pelas 15 tabelas do modelo relacional. O script
db/compara_consultas.py executa as duas versões e confere se os resultados são iguais.
"""
import json
import re
from datetime import datetime

CONSULTAS = [
    {
        "titulo": "Posts por assunto",
        "descricao": "Quantos posts cada assunto tem, com a categoria do assunto. "
                     "Um post conta uma vez por assunto, mesmo com várias hashtags dele.",
        "tabelas": ["Mencao", "Hashtag", "Tendencia"],
        "sql": """
SELECT h.nome_tendencia AS assunto, d.categoria, count(DISTINCT m.tweet_id) AS posts
FROM Mencao m
JOIN Hashtag h ON h.texto = m.texto_hashtag
JOIN Tendencia d ON d.nome_tendencia = h.nome_tendencia
GROUP BY h.nome_tendencia, d.categoria
ORDER BY posts DESC, assunto""",
        "colecao": "posts",
        "pipeline": [
            {"$project": {"assuntos": {"$setDifference": [{"$setUnion": ["$hashtags.assunto", []]}, [None]]}}},
            {"$unwind": "$assuntos"},
            {"$group": {"_id": "$assuntos", "posts": {"$sum": 1}}},
            {"$lookup": {"from": "tendencias", "localField": "_id", "foreignField": "_id", "as": "tendencia"}},
            {"$project": {"_id": 0, "assunto": "$_id", "categoria": {"$first": "$tendencia.categoria"},
                          "posts": 1}},
            {"$sort": {"posts": -1, "assunto": 1}},
        ],
    },
    {
        "titulo": "Posts mais curtidos de dezembro de 2023",
        "descricao": "Os 10 posts com mais curtidas publicados em dezembro de 2023, com o nome de quem publicou.",
        "tabelas": ["Tweet", "Conta"],
        "sql": """
SELECT t.id, c.nome_exibicao AS autor, t.total_curtidas AS curtidas, left(t.texto, 80) AS texto
FROM Tweet t
JOIN Conta c ON c.handle = t.conta_handle
WHERE t.data_publicado >= '2023-12-01' AND t.data_publicado < '2024-01-01'
ORDER BY t.total_curtidas DESC, t.id
LIMIT 10""",
        "colecao": "posts",
        "pipeline": [
            {"$match": {"data_publicado": {"$gte": datetime(2023, 12, 1), "$lt": datetime(2024, 1, 1)}}},
            {"$sort": {"totais.curtidas": -1, "_id": 1}},
            {"$limit": 10},
            {"$lookup": {"from": "contas", "localField": "conta", "foreignField": "_id", "as": "autor"}},
            {"$project": {"_id": 0, "id": "$_id", "autor": {"$first": "$autor.nome_exibicao"},
                          "curtidas": "$totais.curtidas", "texto": {"$substrCP": ["$texto", 0, 80]}}},
        ],
    },
    {
        "titulo": "Contas mais seguidas",
        "descricao": "As 10 contas com mais seguidores na comunidade, com quantas contas cada uma segue.",
        "tabelas": ["Conta", "Segue"],
        "sql": """
SELECT c.handle AS conta,
       (SELECT count(*) FROM Segue s WHERE s.seguido_handle = c.handle) AS seguidores,
       (SELECT count(*) FROM Segue s WHERE s.seguidor_handle = c.handle) AS seguindo
FROM Conta c
ORDER BY seguidores DESC, conta
LIMIT 10""",
        "colecao": "contas",
        "pipeline": [
            {"$lookup": {"from": "contas", "localField": "_id", "foreignField": "seguindo", "as": "seguidores"}},
            {"$project": {"_id": 0, "conta": "$_id", "seguidores": {"$size": "$seguidores"},
                          "seguindo": {"$size": "$seguindo"}}},
            {"$sort": {"seguidores": -1, "conta": 1}},
            {"$limit": 10},
        ],
    },
    {
        "titulo": "Contas com mais seguidores mútuos",
        "descricao": "Contas que mais têm relações de seguir nos dois sentidos (A segue B e B segue A).",
        "tabelas": ["Segue"],
        "sql": """
SELECT a.seguidor_handle AS conta, count(*) AS mutuos
FROM Segue a
JOIN Segue b ON b.seguidor_handle = a.seguido_handle AND b.seguido_handle = a.seguidor_handle
GROUP BY a.seguidor_handle
ORDER BY mutuos DESC, conta
LIMIT 10""",
        "colecao": "contas",
        "pipeline": [
            {"$lookup": {"from": "contas", "localField": "_id", "foreignField": "seguindo",
                         "pipeline": [{"$project": {"_id": 1}}], "as": "seguidores"}},
            {"$project": {"_id": 0, "conta": "$_id",
                          "mutuos": {"$size": {"$setIntersection": ["$seguindo", "$seguidores._id"]}}}},
            {"$sort": {"mutuos": -1, "conta": 1}},
            {"$limit": 10},
        ],
    },
    {
        "titulo": "Posts com mais respostas",
        "descricao": "Os posts que mais receberam respostas de contas da comunidade e quantas contas diferentes responderam.",
        "tabelas": ["Tweet"],
        "sql": """
SELECT o.id, o.conta_handle AS autor, count(r.id) AS respostas, count(DISTINCT r.conta_handle) AS contas
FROM Tweet o
JOIN Tweet r ON r.tweet_respondido_id = o.id
GROUP BY o.id, o.conta_handle
ORDER BY respostas DESC, o.id
LIMIT 10""",
        "colecao": "posts",
        "pipeline": [
            {"$match": {"respondido_id": {"$ne": None}}},
            {"$group": {"_id": "$respondido_id", "respostas": {"$sum": 1}, "contas": {"$addToSet": "$conta"}}},
            {"$sort": {"respostas": -1, "_id": 1}},
            {"$limit": 10},
            {"$lookup": {"from": "posts", "localField": "_id", "foreignField": "_id", "as": "original"}},
            {"$project": {"_id": 0, "id": "$_id", "autor": {"$first": "$original.conta"},
                          "respostas": 1, "contas": {"$size": "$contas"}}},
        ],
    },
    {
        "titulo": "Contas que mais recebem curtidas da comunidade",
        "descricao": "Curtidas dadas por contas da comunidade aos posts de cada conta e quantas contas diferentes curtiram.",
        "tabelas": ["Curte", "Tweet"],
        "sql": """
SELECT t.conta_handle AS conta, count(*) AS curtidas, count(DISTINCT cu.conta_handle) AS contas
FROM Curte cu
JOIN Tweet t ON t.id = cu.tweet_id
GROUP BY t.conta_handle
ORDER BY curtidas DESC, conta
LIMIT 10""",
        "colecao": "posts",
        "pipeline": [
            {"$unwind": "$curtidas"},
            {"$group": {"_id": "$conta", "curtidas": {"$sum": 1}, "contas": {"$addToSet": "$curtidas.conta"}}},
            {"$project": {"_id": 0, "conta": "$_id", "curtidas": 1, "contas": {"$size": "$contas"}}},
            {"$sort": {"curtidas": -1, "conta": 1}},
            {"$limit": 10},
        ],
    },
    {
        "titulo": "Hashtags mais usadas em cada mês",
        "descricao": "As 3 hashtags com mais posts em cada mês, com a posição no mês.",
        "tabelas": ["Mencao", "Tweet"],
        "sql": """
WITH contagem AS (
    SELECT date_trunc('month', t.data_publicado) AS mes, m.texto_hashtag AS hashtag, count(*) AS posts,
           row_number() OVER (PARTITION BY date_trunc('month', t.data_publicado)
                              ORDER BY count(*) DESC, m.texto_hashtag) AS posicao
    FROM Mencao m
    JOIN Tweet t ON t.id = m.tweet_id
    GROUP BY 1, 2
)
SELECT to_char(mes, 'YYYY-MM') AS mes, posicao, hashtag, posts
FROM contagem
WHERE posicao <= 3
ORDER BY mes, posicao""",
        "colecao": "posts",
        "pipeline": [
            {"$unwind": "$hashtags"},
            {"$group": {"_id": {"mes": {"$dateTrunc": {"date": "$data_publicado", "unit": "month"}},
                                "hashtag": "$hashtags.texto"}, "posts": {"$sum": 1}}},
            {"$group": {"_id": "$_id.mes", "top": {"$topN": {
                "n": 3, "sortBy": {"posts": -1, "_id.hashtag": 1},
                "output": {"hashtag": "$_id.hashtag", "posts": "$posts"}}}}},
            {"$unwind": {"path": "$top", "includeArrayIndex": "indice"}},
            {"$sort": {"_id": 1, "indice": 1}},
            {"$project": {"_id": 0, "mes": {"$dateToString": {"date": "$_id", "format": "%Y-%m"}},
                          "posicao": {"$add": ["$indice", 1]}, "hashtag": "$top.hashtag", "posts": "$top.posts"}},
        ],
    },
    {
        "titulo": "Enquetes mais votadas e a opção vencedora",
        "descricao": "As 10 enquetes com mais votos, com a opção mais votada de cada uma.",
        "tabelas": ["Tweet_Enquete", "Opcao", "Tweet"],
        "sql": """
WITH votos AS (
    SELECT o.tweet_enquete_id AS id, o.texto_opcao, o.quantidade_votos,
           sum(o.quantidade_votos) OVER (PARTITION BY o.tweet_enquete_id) AS total,
           row_number() OVER (PARTITION BY o.tweet_enquete_id
                              ORDER BY o.quantidade_votos DESC, o.posicao) AS posicao
    FROM Opcao o
)
SELECT t.id, t.conta_handle AS conta, e.texto_enquete AS enquete,
       v.texto_opcao AS vencedora, v.quantidade_votos AS votos, v.total AS total_votos
FROM votos v
JOIN Tweet_Enquete e ON e.tweet_id = v.id
JOIN Tweet t ON t.id = e.tweet_id
WHERE v.posicao = 1
ORDER BY total_votos DESC, t.id
LIMIT 10""",
        "colecao": "posts",
        "pipeline": [
            {"$match": {"enquete": {"$exists": True}}},
            {"$project": {"conta": 1, "enquete": "$enquete.texto", "total_votos": {"$sum": "$enquete.opcoes.votos"},
                          "vencedora": {"$first": {"$sortArray": {"input": "$enquete.opcoes",
                                                                  "sortBy": {"votos": -1, "posicao": 1}}}}}},
            {"$sort": {"total_votos": -1, "_id": 1}},
            {"$limit": 10},
            {"$project": {"_id": 0, "id": "$_id", "conta": 1, "enquete": 1, "vencedora": "$vencedora.texto",
                          "votos": "$vencedora.votos", "total_votos": 1}},
        ],
    },
    {
        "titulo": "Posts com mais mídia",
        "descricao": "Os posts de mídia com maior tamanho somado de imagens e vídeos.",
        "tabelas": ["Tweet_Midia", "Imagem", "Video", "Tweet"],
        "sql": """
SELECT t.id, t.conta_handle AS conta,
       (SELECT count(*) FROM Imagem i WHERE i.tweet_midia_id = m.tweet_id) AS imagens,
       (SELECT count(*) FROM Video v WHERE v.tweet_midia_id = m.tweet_id) AS videos,
       coalesce((SELECT sum(i.tamanho_kb) FROM Imagem i WHERE i.tweet_midia_id = m.tweet_id), 0)
     + coalesce((SELECT sum(v.tamanho_kb) FROM Video v WHERE v.tweet_midia_id = m.tweet_id), 0) AS tamanho_kb
FROM Tweet_Midia m
JOIN Tweet t ON t.id = m.tweet_id
ORDER BY tamanho_kb DESC, t.id
LIMIT 10""",
        "colecao": "posts",
        "pipeline": [
            {"$match": {"midia": {"$exists": True}}},
            {"$project": {"_id": 0, "id": "$_id", "conta": 1, "imagens": {"$size": "$midia.imagens"},
                          "videos": {"$size": "$midia.videos"},
                          "tamanho_kb": {"$add": [{"$sum": "$midia.imagens.tamanho_kb"},
                                                  {"$sum": "$midia.videos.tamanho_kb"}]}}},
            {"$sort": {"tamanho_kb": -1, "id": 1}},
            {"$limit": 10},
        ],
    },
    {
        "titulo": "Contas mais bloqueadas",
        "descricao": "As contas bloqueadas por mais contas, com quantos seguidores cada uma tem.",
        "tabelas": ["Bloquea", "Segue"],
        "sql": """
SELECT b.bloqueado_handle AS conta, count(*) AS bloqueios,
       (SELECT count(*) FROM Segue s WHERE s.seguido_handle = b.bloqueado_handle) AS seguidores
FROM Bloquea b
GROUP BY b.bloqueado_handle
ORDER BY bloqueios DESC, conta
LIMIT 10""",
        "colecao": "contas",
        "pipeline": [
            {"$unwind": "$bloqueados"},
            {"$group": {"_id": "$bloqueados", "bloqueios": {"$sum": 1}}},
            {"$sort": {"bloqueios": -1, "_id": 1}},
            {"$limit": 10},
            {"$lookup": {"from": "contas", "localField": "_id", "foreignField": "seguindo",
                         "pipeline": [{"$project": {"_id": 1}}], "as": "seguidores"}},
            {"$project": {"_id": 0, "conta": "$_id", "bloqueios": 1, "seguidores": {"$size": "$seguidores"}}},
        ],
    },
    {
        "titulo": "Posts mais salvos",
        "descricao": "Os posts salvos por mais contas, com o autor e as curtidas do post.",
        "tabelas": ["Salva", "Tweet"],
        "sql": """
SELECT t.id, t.conta_handle AS autor, count(*) AS salvos, t.total_curtidas AS curtidas
FROM Salva s
JOIN Tweet t ON t.id = s.tweet_id
GROUP BY t.id
ORDER BY salvos DESC, t.id
LIMIT 10""",
        "colecao": "contas",
        "pipeline": [
            {"$unwind": "$salvos"},
            {"$group": {"_id": "$salvos", "salvos": {"$sum": 1}}},
            {"$sort": {"salvos": -1, "_id": 1}},
            {"$limit": 10},
            {"$lookup": {"from": "posts", "localField": "_id", "foreignField": "_id", "as": "post"}},
            {"$project": {"_id": 0, "id": "$_id", "autor": {"$first": "$post.conta"}, "salvos": 1,
                          "curtidas": {"$first": "$post.totais.curtidas"}}},
        ],
    },
    {
        "titulo": "Contas mais mencionadas",
        "descricao": "As contas mencionadas em mais posts e por quantas contas diferentes.",
        "tabelas": ["Menciona", "Tweet", "Conta"],
        "sql": """
SELECT c.handle AS conta, c.nome_exibicao AS nome, count(*) AS mencoes,
       count(DISTINCT t.conta_handle) AS por_contas
FROM Menciona me
JOIN Conta c ON c.handle = me.conta_handle
JOIN Tweet t ON t.id = me.tweet_id
GROUP BY c.handle
ORDER BY mencoes DESC, conta
LIMIT 10""",
        "colecao": "posts",
        "pipeline": [
            {"$unwind": "$mencoes"},
            {"$group": {"_id": "$mencoes", "mencoes": {"$sum": 1}, "por_contas": {"$addToSet": "$conta"}}},
            {"$sort": {"mencoes": -1, "_id": 1}},
            {"$limit": 10},
            {"$lookup": {"from": "contas", "localField": "_id", "foreignField": "_id", "as": "conta"}},
            {"$project": {"_id": 0, "conta": "$_id", "nome": {"$first": "$conta.nome_exibicao"},
                          "mencoes": 1, "por_contas": {"$size": "$por_contas"}}},
        ],
    },
]


def colunas(consulta):
    """Colunas do resultado, na ordem do último $project da agregação."""
    projecao = [e["$project"] for e in consulta["pipeline"] if "$project" in e][-1]
    return [campo for campo in projecao if campo != "_id"]


def executa(db, consulta):
    """Executa a versão MongoDB de uma busca e devolve as linhas com as colunas na ordem do resultado."""
    ordem = colunas(consulta)
    return [{c: doc.get(c) for c in ordem} for doc in db[consulta["colecao"]].aggregate(consulta["pipeline"])]


def _js(valor):
    """Valor em notação do mongosh: chaves simples sem aspas e datas como ISODate."""
    texto = json.dumps(valor, ensure_ascii=False, separators=(", ", ": "),
                       default=lambda d: f"ISODate:{d.isoformat()}Z")
    texto = re.sub(r'"ISODate:([^"]+)"', r'ISODate("\1")', texto)
    return re.sub(r'"([A-Za-z_$][\w$]*)":', r"\1:", texto)


def mongosh(consulta):
    """Agregação como seria digitada no mongosh, um estágio por linha."""
    estagios = []
    for estagio in consulta["pipeline"]:
        (operador, argumento), = estagio.items()
        linha = _js(estagio)
        if len(linha) > 100 and isinstance(argumento, dict):
            campos = ",\n".join(f"    {_js({k: v})[1:-1]}" for k, v in argumento.items())
            linha = f"{{ {operador}: {{\n{campos}\n  }} }}"
        estagios.append("  " + linha)
    return f"db.{consulta['colecao']}.aggregate([\n" + ",\n".join(estagios) + "\n])"
