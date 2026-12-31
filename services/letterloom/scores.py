"""Validate words and retain a player's progress on a daily rack."""

import base64
import os
import re
from collections import Counter
from functools import cache
from random import uniform
from time import sleep

from database import dynamodb_client

POINTS = dict(zip(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    (1, 4, 3, 2, 1, 4, 3, 3, 1, 9, 5, 2, 3, 2, 1, 4, 12, 1, 1, 1, 2, 5, 4, 9, 4, 10),
))


def score_words(rack, dictionary):
    decoded = base64.urlsafe_b64decode(rack + "=").decode("ascii")
    available = Counter(decoded[:10])
    allowed = re.compile(f"[{''.join(available)}]+")
    multipliers = tuple(map(int, decoded[10:]))
    return {
        word: sum(POINTS[letter] * multiplier for letter, multiplier in zip(word, multipliers))
        for word in dictionary
        if allowed.fullmatch(word) and Counter(word) <= available
    }


LEADERBOARD_KEY = "leaderboard"
TOP_LIMIT = 5
RANKING_VERSION = 2


class RackChanged(Exception):
    pass


class UnplayableWords(Exception):
    pass


class ScoreConflict(Exception):
    pass


def top_entry(score):
    return {key: score[key] for key in ("player", "displayName", "bestScore", "wordsFound")}


def leader_order(row):
    return -row["bestScore"], -row["wordsFound"], row["displayName"]


def sort_top(entries):
    return sorted(entries, key=leader_order)[:TOP_LIMIT]


def historical_rows(entries, player_key):
    rows = []
    rank = 0
    previous = None
    for position, entry in enumerate(sorted(entries, key=leader_order), 1):
        result = int(entry["bestScore"]), int(entry["wordsFound"])
        if result != previous:
            rank, previous = position, result
        current = entry["player"] == player_key
        if position <= 100 or current:
            rows.append({
                "displayName": entry["displayName"], "bestScore": result[0], "wordsFound": result[1],
                "rank": rank, "isCurrentPlayer": current,
            })
    return rows


def shift_bucket(histogram, score, delta):
    points, count = str(score["bestScore"]), str(score["wordsFound"])
    completions = histogram.setdefault(points, {})
    completions[count] = completions.get(count, 0) + delta
    if not completions[count]:
        del completions[count]
    if not completions:
        del histogram[points]


def initial_leaderboard(day, rack, existing_scores):
    histogram = {}
    top = []
    for score in existing_scores:
        if score["rack"] == rack:
            shift_bucket(histogram, score, 1)
            top = sort_top([*top, top_entry(score)])
    return {
        "date": day, "player": LEADERBOARD_KEY, "rack": rack,
        "rankingVersion": RANKING_VERSION, "histogram": histogram, "top": top,
    }


def update_leaderboard(state, previous, score):
    histogram = {points: dict(completions) for points, completions in state["histogram"].items()}
    if previous:
        shift_bucket(histogram, previous, -1)
    shift_bucket(histogram, score, 1)
    candidates = [entry for entry in state["top"] if entry["player"] != score["player"]]
    return {**state, "histogram": histogram, "top": sort_top([*candidates, top_entry(score)])}


def standings(score, state, possible_words):
    histogram = state["histogram"]
    score_totals = {points: sum(completions.values()) for points, completions in histogram.items()}

    def higher_than(best_score, count):
        higher_scores = sum(players for points, players in score_totals.items() if int(points) > best_score)
        completions = histogram.get(str(best_score), {})
        higher_completions = sum(players for words, players in completions.items() if int(words) > count)
        return int(higher_scores + higher_completions)

    top = []
    for entry in state["top"]:
        count = int(entry["wordsFound"])
        best_score = int(entry["bestScore"])
        top.append({
            "displayName": entry["displayName"],
            "bestScore": best_score,
            "wordsFound": count,
            "rank": higher_than(best_score, count) + 1,
            "isCurrentPlayer": entry["player"] == score["player"],
        })
    count = int(score["wordsFound"])
    best_score = int(score["bestScore"])
    higher = higher_than(best_score, count)
    return {
        "date": score["date"],
        "bestScore": best_score,
        "wordsFound": count,
        "displayName": score["displayName"],
        "possibleWords": int(state.get("possibleWords", possible_words)),
        "rank": higher + 1,
        "higherScoringPlayers": higher,
        "totalPlayers": int(sum(score_totals.values())),
        "top": top,
    }


def save_score(store, day, player_key, display_name, rack, words, playable, attempt=None):
    # A load joins the leaderboard with no words and does not need the answer set.
    possible_words = len(playable) if playable is not None else None
    recorded = False
    for retry in range(7):
        try:
            previous, state = store.read(day, player_key)
            if any(item and item["rack"] != rack for item in (previous, state)):
                raise RackChanged()
            if playable is not None and not words <= playable.keys():
                raise UnplayableWords()

            new_words = words - set(previous["words"]) if previous else words
            current_ranking = state and state.get("rankingVersion") == RANKING_VERSION
            if current_ranking and previous and (recorded or not new_words):
                if attempt and not recorded:
                    store.record_attempt(attempt)
                return previous if possible_words is None else standings(previous, state, possible_words)

            if previous:
                best_score = max(int(previous["bestScore"]), max((playable[word] for word in new_words), default=0))
                combined = sorted(set(previous["words"]) | new_words)
            else:
                best_score = max((playable[word] for word in words), default=0)
                combined = sorted(words)
            score = {
                "date": day,
                "player": player_key,
                "displayName": display_name,
                "rack": rack,
                "words": combined,
                "bestScore": best_score,
                "wordsFound": len(combined),
                "revision": previous["revision"] + 1 if previous else 1,
            }
            if current_ranking:
                next_state = update_leaderboard(state, previous, score)
            else:
                # First use or an upgrade rebuilds the board from the existing player rows.
                existing_scores = (entry for entry in store.day_scores(day) if entry["player"] != player_key)
                next_state = initial_leaderboard(day, rack, existing_scores)
                next_state = update_leaderboard(next_state, None, score)
            next_state["revision"] = state["revision"] + 1 if state else 1
            if possible_words is not None:
                next_state.setdefault("possibleWords", possible_words)
            store.write(score, previous, next_state, state, None if recorded else attempt)
            return score if possible_words is None else standings(score, next_state, possible_words)
        except ScoreConflict:
            if attempt and store.has_attempt(attempt):
                recorded = True
            elif retry < 6:
                sleep(uniform(0.005, 0.02) * (retry + 1))
    return None


class DynamoScoreStore:
    def __init__(self, client, table_name, attempts_table, serializer, deserializer):
        self.client = client
        self.table_name = table_name
        self.attempts_table = attempts_table
        self.serializer = serializer
        self.deserializer = deserializer

    def serialize(self, item):
        return {key: self.serializer.serialize(value) for key, value in item.items()}

    def deserialize(self, item):
        return {key: self.deserializer.deserialize(value) for key, value in item.items()}

    def transaction(self, action, items):
        try:
            return action(TransactItems=items)
        except self.client.exceptions.TransactionCanceledException as error:
            reasons = {entry.get("Code") for entry in error.response.get("CancellationReasons", [])}
            if not reasons or reasons & {"ConditionalCheckFailed", "TransactionConflict"}:
                raise ScoreConflict() from error
            raise

    def read(self, day, player_key):
        keys = (player_key, LEADERBOARD_KEY)
        result = self.transaction(self.client.transact_get_items, [
            {"Get": {"TableName": self.table_name, "Key": self.serialize({"date": day, "player": key})}}
            for key in keys
        ])
        return tuple(self.deserialize(response["Item"]) if response.get("Item") else None for response in result["Responses"])

    def day_scores(self, day):
        params = {
            "TableName": self.table_name,
            "KeyConditionExpression": "#date = :date AND begins_with(#player, :prefix)",
            "ExpressionAttributeNames": {"#date": "date", "#player": "player"},
            "ExpressionAttributeValues": self.serialize({":date": day, ":prefix": "player#"}),
            "ProjectionExpression": "#player, displayName, bestScore, wordsFound, rack",
            "ConsistentRead": True,
        }
        while True:
            response = self.client.query(**params)
            for item in response.get("Items", []):
                yield self.deserialize(item)
            if not response.get("LastEvaluatedKey"):
                return
            params["ExclusiveStartKey"] = response["LastEvaluatedKey"]

    def day_state(self, day):
        response = self.client.get_item(
            TableName=self.table_name,
            Key=self.serialize({"date": day, "player": LEADERBOARD_KEY}),
            ConsistentRead=True,
        )
        return self.deserialize(response.get("Item", {}))

    def conditional_put(self, new_item, old_item):
        request = {"TableName": self.table_name, "Item": self.serialize(new_item)}
        if old_item is None:
            request.update(ConditionExpression="attribute_not_exists(#player)", ExpressionAttributeNames={"#player": "player"})
        else:
            request.update(
                ConditionExpression="#revision = :expected",
                ExpressionAttributeNames={"#revision": "revision"},
                ExpressionAttributeValues=self.serialize({":expected": old_item["revision"]}),
            )
        return {"Put": request}

    def attempt_put(self, attempt):
        return {
            "TableName": self.attempts_table,
            "Item": self.serialize(attempt),
            "ConditionExpression": "attribute_not_exists(#attemptKey)",
            "ExpressionAttributeNames": {"#attemptKey": "attemptKey"},
        }

    def record_attempt(self, attempt):
        try:
            self.client.put_item(**self.attempt_put(attempt))
        except self.client.exceptions.ConditionalCheckFailedException:
            pass  # Network retries reuse the original attempt identifier.

    def has_attempt(self, attempt):
        return bool(self.client.get_item(
            TableName=self.attempts_table,
            Key=self.serialize({key: attempt[key] for key in ("player", "attemptKey")}),
            ConsistentRead=True,
        ).get("Item"))

    def write(self, score, previous, state, old_state, attempt):
        items = [
            self.conditional_put(score, previous),
            self.conditional_put(state, old_state),
        ]
        if attempt:
            items.append({"Put": self.attempt_put(attempt)})
        self.transaction(self.client.transact_write_items, items)


@cache
def score_store():
    from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

    return DynamoScoreStore(
        dynamodb_client(), os.environ["SCORES_TABLE"], os.environ["ATTEMPTS_TABLE"],
        TypeSerializer(), TypeDeserializer(),
    )
