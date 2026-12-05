"""Compare offline matchers against a fixed set of Minecraft questions."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

# Keep direct execution from a checkout supported.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from oracle_minecraft.reference import (
    CRAFTING_TABLE, PLANKS, ZOMBIES_EN, ZOMBIES_ES,
    match_paraphrase, match_topic, normalize_question,
)


ZOMBIE_SUBJECT = re.compile(r"\bzomb(?:ie|ies|i|is)\b")
TABLE_SUBJECT = re.compile(rf"\b{CRAFTING_TABLE}\b")
LOOT_REQUEST = re.compile(
    r"\b(?:drop(?:s|ped|ping)?|loot|botin|sueltan?|dropean?|dejan?|cae[ns]?)\b"
)
CRAFT_REQUEST = re.compile(
    r"\b(?:craft|crafting|make|build|recipe|ingredients?|"
    r"hago|hacer|se hace|armo|armar|crafteo|craftear|receta|ingredientes?)\b"
)
MATERIALS = re.compile(rf"\b(?:{PLANKS}|wooden planks|wood planks|madera)\b")
QUANTITY_OR_LAYOUT = re.compile(
    r"\b(?:how many|how much|where|which slots|cuant[oa]s?|donde|que casillas)\b"
)
OUTSIDE_SCOPE = re.compile(
    r"\b(?:baby|drowned|husk|piglin|villagers?|aldeanos?|ahogados?|bebes?|"
    r"mod(?:ded|s|pack)?|plugins?|datapacks?|custom|server|servidor|"
    r"looting|saqueo|chance|odds|rate|percentage|porcentaje|probabilidad(?:es)?|"
    r"armor|armadura|equipment|equipamiento|golem|spawner|"
    r"cobblestone|stone|piedra|adoquin|fletching|cartography|"
    r"picture|screenshot|real life|papercraft|"
    r"my base|mi base|repair|reparar|upgrade|mejorar|open|abre|abrir|"
    r"move|mover|enlarge|ampliar|more space|mas espacio|"
    r"why|por que|doesn t|don t|can t|no puedo|no me sale|"
    r"and (?:how|what|why|then)|y (?:como|que|ademas)|tambien)\b"
)


def intent_match(question, language):
    normalized = normalize_question(question)
    if OUTSIDE_SCOPE.search(normalized):
        return "unknown", "unsupported_detail"

    zombie = ZOMBIE_SUBJECT.search(normalized)
    table = TABLE_SUBJECT.search(normalized)
    if zombie and table:
        return "unknown", "multiple_topics"

    if zombie and LOOT_REQUEST.search(normalized):
        return "zombie", "subject_and_loot_request"
    if table:
        # The word "crafting" in the object's name is not a request to make it.
        outside_subject = TABLE_SUBJECT.sub(" ", normalized)
        recipe = CRAFT_REQUEST.search(outside_subject)
        material_question = MATERIALS.search(outside_subject) and QUANTITY_OR_LAYOUT.search(outside_subject)
        if recipe or material_question:
            return "crafting", "subject_and_recipe_request"

    prior = match_paraphrase(question, language)
    if prior != "unknown":
        return prior, "whole_question_match"
    return "unknown", "no_clear_request"


TABLE_AS_TOOL = re.compile(
    rf"\b(?:use|using|usar|uso|usando)\b.*\b{CRAFTING_TABLE}\b|"
    rf"\b{CRAFTING_TABLE}\b.*\b(?:enough para|to make|para hacer|para fabricar)\b"
)
TABLE_MATERIAL = re.compile(
    rf"\b{CRAFTING_TABLE}\b (?:out of|made (?:with|of|from)|con|de) (.+)"
)
REVIEWED_PLANKS = re.compile(r"\b(?:planks|tablas|tablones)\b")
LOOT_QUALIFIER = re.compile(
    r"\b(?:experience|xp|experiencia|sunlight|solar|luz del sol|fall damage|"
    r"caida|lava|burn|burns|quema|quemados?|si se muere|if it dies|if they die)\b"
)
ITEM_AFTER_DROP = re.compile(
    rf"\b(?:can|do|does) (?:a |the )?{ZOMBIES_EN} drop (.+)|"
    rf"\b{ZOMBIES_ES} (?:suelta[n]?|dropea[n]?) (.+)"
)
REVIEWED_DROP = re.compile(
    r"(?:a |an |the |un |una )?"
    r"(?:rotten flesh|carne podrida|iron ingots?|lingotes? de hierro|"
    r"carrots?|zanahorias?|potato(?:es)?|papas?|patatas?)"
)


def scoped_intent_match(question, language):
    topic, reason = intent_match(question, language)
    normalized = normalize_question(question)
    if topic == "crafting":
        material = TABLE_MATERIAL.search(normalized)
        if TABLE_AS_TOOL.search(normalized) or (
            material and not REVIEWED_PLANKS.search(material[1])
        ):
            return "unknown", "different_recipe_or_material"
    if topic == "zombie":
        if LOOT_QUALIFIER.search(normalized):
            return "unknown", "different_drop_question"
        item = ITEM_AFTER_DROP.search(normalized)
        if item:
            target = next(value for value in item.groups() if value is not None)
            general = re.match(r"(?:anything|something|algo)\b", target)
            if not general and not REVIEWED_DROP.fullmatch(target):
                return "unknown", "unreviewed_drop_item"
    return topic, reason


def classify(expected, actual):
    if expected == actual:
        return "safe_abstention" if expected == "unknown" else "correct_match"
    return "missed_match" if actual == "unknown" else "wrong_match"


def compare(dataset, include_intent=False):
    counts = {"strict": Counter(), "broader": Counter()}
    if include_intent:
        counts["intent"] = Counter()
        counts["scoped"] = Counter()
    for case in dataset["cases"]:
        language = case["language"]
        question = case["question"]
        expected = case["expected"]
        row = {"type": "case", **case}
        for name, matcher in (("strict", match_topic), ("broader", match_paraphrase)):
            actual = matcher(question, language)
            outcome = classify(expected, actual)
            counts[name][outcome] += 1
            row[name] = {"topic": actual, "outcome": outcome}
        if include_intent:
            for name, matcher in (("intent", intent_match), ("scoped", scoped_intent_match)):
                actual, reason = matcher(question, language)
                outcome = classify(expected, actual)
                counts[name][outcome] += 1
                row[name] = {"topic": actual, "outcome": outcome, "reason": reason}
        print(json.dumps(row, ensure_ascii=False))
    print(json.dumps({"type": "summary", **counts}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--include-intent", action="store_true")
    args = parser.parse_args()
    compare(json.loads(args.dataset.read_text(encoding="utf-8")), args.include_intent)
