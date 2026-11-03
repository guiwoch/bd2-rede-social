#!/usr/bin/env python3
"""Generates db/seed.sql from the Bluesky Social Dataset, Science feed.

Dataset: Failla & Rossetti, "I'm in the Bluesky Tonight: Insights from a Year's
Worth of Social Data", PLoS ONE (2024). https://zenodo.org/records/14669616
Users are anonymized in the dataset; names and handles here are generated.

Real data: posts, dates, like/repost/reply totals, likes, replies, quotes,
hashtags, mentions and follows.
Simulated, since the dataset has no equivalent: account profiles, blocks,
saves, polls and media. Trends are computed by grouping real hashtags.

    python db/build_seed.py <dir with feed_posts, feed_posts_likes, followers.csv.gz> > db/seed.sql
"""
import collections
import csv
import gzip
import json
import random
import re
import subprocess
import sys
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

from faker import Faker

RAW = Path(sys.argv[1])
SEED = 2819
ACCOUNTS = 300
random.seed(SEED)
fake = Faker("pt_BR")
Faker.seed(SEED)

BLOCKED = re.compile(
    r"\b(trump|biden|gop|republicans?|democrats?|elections?|gaza|israel\w*|palestin\w*|abortion|vote[sd]?"
    r"|sex|sexy|nude|porn|rape\w*|suicide|murder\w*|fuck\w*|shit\w*"
    r"|killed|massacre|shooting|genocide|nazi\w*|fascis\w*|racis\w*|misogyn\w*|anti-?feminist|terror\w*|war"
    r"|dysphoria|transgender|ukrain\w*|russia\w*)\b", re.I)
FEED_NOTICE = re.compile(r"science feed", re.I)
GERMAN = re.compile(r"\b(und|nicht|ich|sollte|mit|dem|warum|auf|eine?|ist|wir)\b", re.I)
TAG = re.compile(r"#\w+")
MENTION = re.compile(r"(/?)@@(\d+)(\.{3})?")
IMAGE = re.compile(r"\b(photo\w*|images?|picture|pic|telescope|astrophotography|sciart|fossilfriday|sketch\w*|illustration)\b", re.I)
VIDEO = re.compile(r"\b(video|watch|clip|timelapse|footage|webinar)\b", re.I)

# Trends group related real hashtags: (name, category, hashtag pattern)
TRENDS = [
    ("#Paleontologia", "Ciências da Terra", r"fossil|paleo|dino|trilobite|ancientblue"),
    ("#Geologia", "Ciências da Terra", r"geolog|geosci|volcano|mineral"),
    ("#Astronomia", "Espaço", r"astro|space|moon|planet|nasa|cosmos|eclipse"),
    ("#Botanica", "Vida", r"botan|plant|flora|fungi|mushroom"),
    ("#VidaAnimal", "Vida", r"invertebrate|marine|ocean|bird|ento|insect|zoolog|wildlife|mammal"),
    ("#Evolucao", "Vida", r"evobio|evolution|genetic|genom"),
    ("#Neurociencia", "Saúde", r"neuro|brain|cogsci"),
    ("#SaudePublica", "Saúde", r"medsky|episky|epidemi|covid|health|psychsci"),
    ("#DivulgacaoCientifica", "Comunidade", r"^#(scicomm|sciart|science|stem|citizenscience)"),
    ("#MulheresNaCiencia", "Comunidade", r"women|girlsin"),
    ("#VidaAcademica", "Comunidade", r"academ|phd|postdoc|gradschool|peerreview"),
    ("#HistoriaDaCiencia", "Humanidades", r"histsci|hiscisky|philsci|^#sts$|history"),
    ("#FisicaEQuimica", "Ciências exatas", r"physics|chemsky|chemistry|quantum"),
    ("#ClimaEAmbiente", "Ciências da Terra", r"climate|ecology|ecosky|environment|conservation|sustainab"),
]


def date(n):
    return datetime.strptime(str(n), "%Y%m%d%H%M")


def usable(p):
    t = p["text"] or ""
    return "eng" in (p.get("langs") or []) and not p.get("labels") and not BLOCKED.search(t) and not FEED_NOTICE.search(t) \
        and len(GERMAN.findall(t)) < 2 \
        and len(re.findall(r"[A-Za-z]", TAG.sub("", t))) >= 20


posts, seen = {}, set()
with gzip.open(RAW / "feed_posts/Science.jsonl.gz", "rt", errors="replace") as f:
    for line in f:
        p = json.loads(line)
        key = (p["user_id"], p["text"])
        if usable(p) and key not in seen:
            seen.add(key)
            p["text"] = p["text"].replace("\x00", "")
            posts[p["post_id"]] = p

by_author = collections.Counter(p["user_id"] for p in posts.values())
users = [u for u, _ in by_author.most_common(ACCOUNTS)]
chosen = set(users)
posts = {i: p for i, p in posts.items() if p["user_id"] in chosen}
# A reply without its parent has no context, so it is removed; quotes stand on their own.
while True:
    orphans = [i for i, p in posts.items() if p["reply_to"] is not None and p["reply_to"] not in posts]
    if not orphans:
        break
    for i in orphans:
        del posts[i]

# Chronological, except that a post always comes after the post it replies to or quotes,
# so the foreign keys hold in every insert batch.
ordered, placed = [], set()
for post in sorted(posts.values(), key=lambda p: (p["date"], p["post_id"])):
    chain = []
    while post is not None and post["post_id"] not in placed:
        placed.add(post["post_id"])
        chain.append(post)
        post = posts.get(post["reply_to"]) or posts.get(post["quotes"])
    ordered.extend(reversed(chain))
tweet_id = {p["post_id"]: n for n, p in enumerate(ordered, 1)}

# Follows among chosen accounts (u follows v); awk keeps this fast on the full file.
ids = RAW / "chosen_ids.txt"
ids.write_text("\n".join(map(str, sorted(chosen))) + "\n")
out = subprocess.run(
    f"zcat '{RAW}/followers.csv.gz' | awk -F, 'NR==FNR{{s[$1];next}}($1 in s)&&($2 in s)' '{ids}' -",
    shell=True, capture_output=True, text=True, check=True).stdout
follows = {tuple(map(int, l.split(","))) for l in out.splitlines()}
follows = {(a, b) for a, b in follows if a != b}
followers = collections.Counter(b for _, b in follows)

likes = {}
with gzip.open(RAW / "feed_posts_likes/Science.csv.gz", "rt", errors="replace") as f:
    for liker, _author, post, when in csv.reader(f):
        liker, post = int(liker), int(post)
        if liker in chosen and post in posts and when.isdigit() and len(when) == 12:
            likes[(liker, post)] = date(when)

# Generated identities for the anonymized accounts.
handle = {}
for u in users:
    while True:
        plain = unicodedata.normalize("NFKD", fake.unique.name()).encode("ascii", "ignore").decode().lower()
        h = re.sub(r"[^a-z0-9]+", "_", plain).strip("_")[:40]
        h = re.sub(r"^(sr|sra|dr|dra|srta)_", "", h)
        if h and h not in handle.values():
            handle[u] = h
            break

mentions = set()


def clean(p):
    def repl(m):
        slash, uid, _ = m.group(1), int(m.group(2)), m.group(3)
        if slash:
            return slash
        if uid in chosen:
            mentions.add((handle[uid], tweet_id[p["post_id"]]))
            return "@" + handle[uid]
        return "@usuario"
    return MENTION.sub(repl, p["text"])


tags_of_user = collections.defaultdict(collections.Counter)
tag_rows, tag_count = set(), collections.Counter()
for p in ordered:
    p["clean"] = clean(p)
    for tag in sorted({t.lower() for t in TAG.findall(p["clean"])}):
        if len(tag) <= 140:
            tag_rows.add((tweet_id[p["post_id"]], tag))
            tag_count[tag] += 1
            tags_of_user[p["user_id"]][tag] += 1

tag_trend = {}
for tag in tag_count:
    for name, _, pat in TRENDS:
        if re.search(pat, tag):
            tag_trend[tag] = name
            break
trend_tweets = collections.defaultdict(set)
for tid, tag in tag_rows:
    if tag in tag_trend:
        trend_tweets[tag_trend[tag]].add(tid)
last_date = max(date(p["date"]) for p in ordered)
trends = []
for name, cat, _ in TRENDS:
    tw = trend_tweets[name]
    if len(tw) >= 2:
        ds = [date(ordered[t - 1]["date"]) for t in tw]
        trends.append([name, min(ds), max(ds) if (last_date - max(ds)).days > 30 else None, len(tw), cat])
trends.sort(key=lambda t: -t[3])
trend_names = {t[0] for t in trends}


def lit(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, datetime):
        return "'" + v.strftime("%Y-%m-%d %H:%M") + "'"
    return "'" + str(v).replace("'", "''") + "'"


def insert(table, cols, rows, batch=500):
    rows = list(rows)
    print(f"\n-- {table}: {len(rows)} linhas")
    for i in range(0, len(rows), batch):
        values = ",\n".join("(" + ", ".join(lit(v) for v in r) + ")" for r in rows[i:i + batch])
        print(f"INSERT INTO {table} ({', '.join(cols)}) VALUES\n{values};")


print("-- Gerado por db/build_seed.py. Fonte: Bluesky Social Dataset (Failla & Rossetti, 2024).")
print("BEGIN;")
first_post = {}
for p in ordered:
    first_post.setdefault(p["user_id"], date(p["date"]))
ranked = sorted(users, key=lambda u: -followers[u])
tier = {u: "verificado_org" if i < 3 else "verificado" if i < 15 else "nenhum" for i, u in enumerate(ranked)}
launch = datetime(2023, 2, 17)
contas = []
for u in users:
    created = max(launch, first_post.get(u, launch) - timedelta(days=random.randint(0, 120)))
    top = [t for t, _ in tags_of_user[u].most_common(3)]
    bio = "Interesses: " + " ".join(top) if top else "Comunidade de ciência"
    contas.append((handle[u], handle[u].replace("_", " ").title()[:100], f"{handle[u]}@example.com",
                   f"hash_{handle[u]}", bio, created.date().isoformat(), tier[u], False))
insert("Conta", "handle nome_exibicao email senha bio data_criado tipo_verificacao privada".split(), contas)
insert("Tendencia", "nome_tendencia posicao_ranking data_inicio data_fim volume_mencoes categoria".split(),
       [(t[0], i, t[1], t[2], t[3], t[4]) for i, t in enumerate(trends, 1)])
insert("Hashtag", ["texto", "nome_tendencia"],
       sorted((t, tag_trend.get(t) if tag_trend.get(t) in trend_names else None) for t in tag_count))

best = {}
for p in ordered:
    if p["reply_to"] is None and p["like_count"] > best.get(p["user_id"], (-1, 0))[0]:
        best[p["user_id"]] = (p["like_count"], p["post_id"])
pinned = {v[1] for u, v in best.items() if random.random() < 0.25}
insert("Tweet", "id texto data_publicado total_curtidas total_reposts total_respostas conta_handle "
       "conta_fixadora_handle tweet_respondido_id tweet_original_id".split(),
       [(tweet_id[p["post_id"]], p["clean"], date(p["date"]), p["like_count"], p["repost_count"], p["reply_count"],
         handle[p["user_id"]], handle[p["user_id"]] if p["post_id"] in pinned else None,
         tweet_id.get(p["reply_to"]),
         tweet_id.get(p["quotes"]) if p["reply_to"] is None else None) for p in ordered])
insert("Mencao", ["tweet_id", "texto_hashtag"], sorted(tag_rows))

# Simulated tables follow.
originals = [p for p in ordered if p["reply_to"] is None and p["quotes"] is None]
media, polls = [], []
for p in originals:
    t = p["clean"]
    if IMAGE.search(t) or VIDEO.search(t) or random.random() < 0.05:
        media.append(p)
    elif "?" in t and len(t) <= 280 and random.random() < 0.4:
        polls.append(p)
imagens, videos = [], []
for p in media:
    tid, base = tweet_id[p["post_id"]], f"https://cdn.exemplo.com/midia/{tweet_id[p['post_id']]}"
    if VIDEO.search(p["clean"]):
        videos.append((tid, 1, base + "_1.mp4", random.randint(4000, 90000), random.randint(10, 300)))
    else:
        for pos in range(1, random.choice([1, 1, 2, 4]) + 1):
            imagens.append((tid, pos, f"{base}_{pos}.jpg", random.randint(200, 3000),
                            random.choice(["1080x1080", "1920x1080", "1280x720"])))
insert("Tweet_Midia", ["tweet_id"], [(tweet_id[p["post_id"]],) for p in media])
insert("Imagem", "tweet_midia_id posicao_no_tweet url tamanho_kb resolucao".split(), imagens)
insert("Video", "tweet_midia_id posicao_no_tweet url tamanho_kb duracao_s".split(), videos)
insert("Tweet_Enquete", "tweet_id data_criacao data_expirar texto_enquete".split(),
       [(tweet_id[p["post_id"]], date(p["date"]), date(p["date"]) + timedelta(days=random.choice([1, 3, 7])), p["clean"])
        for p in polls])
opcoes = []
for p in polls:
    total = p["like_count"] * random.randint(2, 6) + random.randint(5, 40)
    opts = random.choice([["Sim", "Não"], ["Concordo", "Discordo", "Depende"], ["Sim", "Não", "Não sei"]])
    shares = [random.random() + 0.2 for _ in opts]
    for pos, (o, s) in enumerate(zip(opts, shares), 1):
        opcoes.append((tweet_id[p["post_id"]], o, int(total * s / sum(shares)), pos))
insert("Opcao", "tweet_enquete_id texto_opcao quantidade_votos posicao".split(), opcoes)

insert("Segue", ["seguidor_handle", "seguido_handle"], sorted((handle[a], handle[b]) for a, b in follows))
near = {(a, posts[p]["user_id"]) for a, p in likes} | follows
blocks = set()
weights = [by_author[u] for u in users]
while len(blocks) < 120:
    a, b = random.choice(users), random.choices(users, weights)[0]
    if a != b and (a, b) not in near and (b, a) not in near:
        blocks.add((handle[a], handle[b]))
insert("Bloquea", ["bloqueadora_handle", "bloqueado_handle"], sorted(blocks))
insert("Curte", ["conta_handle", "tweet_id", "data_curtida"],
       sorted((handle[a], tweet_id[p], d) for (a, p), d in likes.items()))
insert("Salva", ["conta_handle", "tweet_id"],
       sorted((handle[a], tweet_id[p]) for (a, p) in likes if random.random() < 0.08))
insert("Menciona", ["conta_handle", "tweet_id"], sorted(mentions))
print("COMMIT;")
