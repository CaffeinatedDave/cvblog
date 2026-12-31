"""Serve the current UK daily rack and register anonymous players."""

import base64
import hmac
import json
import os
import random
import re
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from functools import cache, lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import players
import scores

LONDON = ZoneInfo("Europe/London")
LEADERBOARD_START = date(2026, 12, 30)
VOWELS = frozenset("AEIOU")
BAG = Counter(dict(zip(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    (9, 3, 4, 4, 12, 3, 3, 4, 8, 1, 2, 5, 3, 7, 8, 3, 1, 7, 6, 7, 4, 2, 2, 1, 2, 1),
)))
WORD_LIST = Path(__file__).with_name("enable.txt")
SEED_LIST = Path(__file__).with_name("rack-seeds.txt")


@cache
def dictionary_words():
    return tuple(
        word for word in WORD_LIST.read_text(encoding="ascii").splitlines()
        if 2 <= len(word) <= 10 and word.isascii() and word.isalpha() and word.isupper()
    )


@cache
def eligible_words():
    return tuple(SEED_LIST.read_text(encoding="ascii").splitlines())


def seed_candidates(words):
    for word in words:
        if re.fullmatch(r"[A-Z]{8}", word) and 1 <= sum(c in VOWELS for c in word) <= 5:
            if all(count <= min(2, BAG[letter]) for letter, count in Counter(word).items()):
                yield word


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


def json_response(status, payload, extra_headers=None):
    headers = {"Content-Type": "application/json", "Cache-Control": "no-store"}
    if extra_headers:
        headers.update(extra_headers)
    return {"statusCode": status, "headers": headers, "body": json.dumps(payload)}


def player_token(event):
    authorization = (event.get("headers") or {}).get("authorization", "")
    match = re.fullmatch(r"Bearer ([a-f0-9]{64})", authorization)
    return match[1] if match else None


def register(event):
    token = player_token(event)
    if not token:
        return json_response(401, {"error": "A valid player credential is required"})
    display_name, created = players.register_player(players.player_store(), token)
    if display_name is None:
        return json_response(503, {"error": "A player name could not be reserved. Try again."})
    return json_response(201 if created else 200, {"displayName": display_name})


@lru_cache(maxsize=2)
def rack_scores(rack):
    return scores.score_words(rack, dictionary_words())


def request_json(event):
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body, validate=True)
    return json.loads(body)


def is_event_id(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value) is not None


def player_event(player_key, day, event_key, kind, now):
    return {
        "player": player_key,
        "attemptKey": day + "#" + event_key,
        "date": day,
        "eventType": kind,
        "receivedAt": now.astimezone(timezone.utc).isoformat(timespec="milliseconds"),
    }


def load_puzzle(event, now):
    token = player_token(event)
    if not token:
        return json_response(401, {"error": "A valid player credential is required"})
    if len(event.get("body") or "") > 1024:
        return json_response(413, {"error": "Puzzle load request is too large"})
    try:
        payload = request_json(event)
    except ValueError:
        return json_response(400, {"error": "Invalid puzzle load request"})
    load_id = payload.get("loadId") if isinstance(payload, dict) else None
    if not is_event_id(load_id):
        return json_response(400, {"error": "A valid load ID is required"})
    challenge = current_challenge(now, os.environ["DAILY_SEED"])
    display_name, _ = players.register_player(players.player_store(), token)
    if display_name is None:
        return json_response(503, {"error": "A player name could not be reserved. Try again."})
    player_key = players.key_for_token(token)
    row = player_event(player_key, challenge["date"], "load#" + load_id, "load", now)
    try:
        saved = scores.save_score(
            scores.score_store(), challenge["date"], player_key, display_name, challenge["rack"], set(), None, row,
        )
    except scores.RackChanged:
        return json_response(409, {"error": "The daily rack has changed"})
    if saved is None:
        return json_response(503, {"error": "The player could not join today's leaderboard. Try again."})
    return json_response(200, {**challenge, "displayName": display_name})


def past_leaderboard(event, now):
    day = (event.get("queryStringParameters") or {}).get("date", "")
    try:
        requested = date.fromisoformat(day)
    except (ValueError, TypeError):
        return json_response(400, {"error": "A leaderboard date is required"})
    if day != requested.isoformat() or not LEADERBOARD_START <= requested <= now.astimezone(LONDON).date():
        return json_response(400, {"error": "Choose a UK puzzle date from 30 December 2026 through today"})

    token = player_token(event)
    player_key = players.key_for_token(token) if token else None
    store = scores.score_store()
    entries = list(store.day_scores(day))
    possible = 0
    if entries:
        state = store.day_state(day)
        rack = state.get("rack", entries[0]["rack"])
        entries = [entry for entry in entries if entry["rack"] == rack]
        possible = state.get("possibleWords")
        if possible is None:
            possible = len(rack_scores(rack))
    return json_response(200, {
        "date": day, "rows": scores.historical_rows(entries, player_key),
        "totalPlayers": len(entries), "possibleWords": int(possible),
    })


def submit_score(event, now):
    token = player_token(event)
    if not token:
        return json_response(401, {"error": "A valid player credential is required"})
    body = event.get("body") or ""
    if len(body) > 96_000:
        return json_response(413, {"error": "Submission is too large"})
    try:
        payload = request_json(event)
    except ValueError:
        return json_response(400, {"error": "Invalid submission"})
    if not isinstance(payload, dict) or not isinstance(payload.get("words"), list):
        return json_response(400, {"error": "A list of words is required"})
    if any(not isinstance(word, str) or not re.fullmatch(r"[A-Z]{2,10}", word) for word in payload["words"]):
        return json_response(400, {"error": "A submission contains an invalid word"})
    attempt_id = payload.get("attemptId")
    if "attemptId" in payload and not is_event_id(attempt_id):
        return json_response(400, {"error": "Invalid submission ID"})
    player_key = players.key_for_token(token)
    display_name = players.player_store().find_name(player_key)
    if not display_name:
        return json_response(403, {"error": "A registered player is required"})
    challenge = current_challenge(now, os.environ["DAILY_SEED"])
    if payload.get("date") != challenge["date"] or payload.get("rack") != challenge["rack"]:
        return json_response(409, {"error": "The daily rack has changed"})
    playable = rack_scores(challenge["rack"])
    words = set(payload["words"])
    attempt = None
    if attempt_id:
        attempt = player_event(player_key, challenge["date"], attempt_id, "submit", now)
        attempt["wordsFound"] = len(words)
    try:
        saved = scores.save_score(scores.score_store(), challenge["date"], player_key, display_name, challenge["rack"], words, playable, attempt)
    except scores.UnplayableWords:
        return json_response(422, {"error": "A submitted word cannot be played on this rack"})
    except scores.RackChanged:
        return json_response(409, {"error": "The daily rack has changed"})
    if saved is None:
        return json_response(503, {"error": "The score could not be saved. Try again."})
    return json_response(200, saved)


def handler(event, _context):
    method = event.get("requestContext", {}).get("http", {}).get("method")
    path = event.get("rawPath", "/").rstrip("/") or "/"
    if path == "/players":
        if method != "POST":
            return json_response(405, {"error": "Method not allowed"}, {"Allow": "POST"})
        return register(event)
    if path == "/scores":
        if method != "POST":
            return json_response(405, {"error": "Method not allowed"}, {"Allow": "POST"})
        return submit_score(event, datetime.now(timezone.utc))
    if path == "/loads":
        if method != "POST":
            return json_response(405, {"error": "Method not allowed"}, {"Allow": "POST"})
        return load_puzzle(event, datetime.now(timezone.utc))
    if path == "/leaderboard":
        if method != "GET":
            return json_response(405, {"error": "Method not allowed"}, {"Allow": "GET"})
        return past_leaderboard(event, datetime.now(timezone.utc))
    if path != "/":
        return json_response(404, {"error": "Unknown endpoint"})
    if method != "GET":
        return json_response(405, {"error": "Method not allowed"}, {"Allow": "GET"})
    payload = current_challenge(datetime.now(timezone.utc), os.environ["DAILY_SEED"])
    return json_response(200, payload)
