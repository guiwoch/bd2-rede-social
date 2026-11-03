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

