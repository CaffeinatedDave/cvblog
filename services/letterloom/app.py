"""Select the current UK daily rack for the public, read-only Lambda URL."""

import base64
import hmac
import json
import os
import random
import re
from collections import Counter
from datetime import datetime, time, timedelta, timezone
from functools import cache, lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

LONDON = ZoneInfo("Europe/London")
VOWELS = frozenset("AEIOU")
BAG = Counter(dict(zip(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    (9, 3, 4, 4, 12, 3, 3, 4, 8, 1, 2, 5, 3, 7, 8, 3, 1, 7, 6, 7, 4, 2, 2, 1, 2, 1),
)))
WORD_LIST = Path(__file__).with_name("enable.txt")


@cache
def eligible_words():
    words = []
    for word in WORD_LIST.read_text(encoding="ascii").splitlines():
        if re.fullmatch(r"[A-Z]{8}", word) and 1 <= sum(c in VOWELS for c in word) <= 5:
            if all(count <= min(2, BAG[letter]) for letter, count in Counter(word).items()):
                words.append(word)
    return words


def draw_letters(rng):
    for _ in range(500):
        seed = rng.choice(eligible_words())
        pool = list((BAG - Counter(seed)).elements())
        letters = list(seed) + rng.sample(pool, 2)
        if 3 <= sum(letter in VOWELS for letter in letters) <= 5 and max(Counter(letters).values()) <= 2:
            rng.shuffle(letters)
            return "".join(letters)
    raise RuntimeError("Unable to draw a balanced daily rack")


def draw_multipliers(rng):
    roll = rng.random()
    count = 0 if roll < .10 else 1 if roll < .80 else 2
    positions = rng.sample(range(8), count)
    if rng.random() < .05:
        positions.append(rng.choice((8, 9)))
    bonuses = ["1"] * 10
    triples = []
    for position in positions:
        bonuses[position] = "2"
        if rng.random() < .25:
            triples.append(position)
    if triples:
        bonuses[rng.choice(triples)] = "3"
    return "".join(bonuses)


@lru_cache(maxsize=4)
def daily_token(day, seed):
    # Keep date-to-rack selection consistent across cold starts and instances.
    entropy = hmac.digest(seed.encode(), ("letterloom-v1:" + day).encode(), "sha256")
    rng = random.Random(entropy)
    rack = draw_letters(rng) + draw_multipliers(rng)
    return base64.urlsafe_b64encode(rack.encode("ascii")).decode("ascii").rstrip("=")


def current_challenge(now, seed):
    day = now.astimezone(LONDON).date()
    midnight = datetime.combine(day + timedelta(days=1), time.min, LONDON)
    return {
        "date": day.isoformat(),
        "rack": daily_token(day.isoformat(), seed),
        "endsAt": midnight.astimezone(timezone.utc).isoformat(),
        "serverTime": now.astimezone(timezone.utc).isoformat(),
    }


def handler(event, _context):
    method = event.get("requestContext", {}).get("http", {}).get("method")
    headers = {"Content-Type": "application/json", "Cache-Control": "no-store"}
    if method != "GET":
        return {
            "statusCode": 405,
            "headers": {**headers, "Allow": "GET"},
            "body": json.dumps({"error": "Method not allowed"}),
        }
    payload = current_challenge(datetime.now(timezone.utc), os.environ["DAILY_SEED"])
    return {"statusCode": 200, "headers": headers, "body": json.dumps(payload)}
