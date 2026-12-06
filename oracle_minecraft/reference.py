"""Reviewed Phase 02 replies and conservative whole-question patterns."""

import re
import unicodedata


FACTS = {
    "en": {
        "crafting": "A crafting table is crafted with four planks, filling a 2×2 crafting grid.",
        "zombie": "Regular zombies can drop rotten flesh. Rare drops include an iron ingot, carrot, or potato.",
        "elytra": "Elytra are in item frames inside End ships found beside some End cities.",
        "elytra_repair": "Repair elytra with phantom membranes in an anvil.",
        "trident_acquisition": "A drowned carrying a trident can drop it when killed.",
        "trident_repair": "Combine two tridents in an anvil, or collect XP orbs while holding a trident with Mending.",
        "compass": "Put redstone dust in the center of a crafting table grid, with an iron ingot above, below, left and right.",
    },
    "es": {
        "crafting": "La mesa de crafteo se fabrica llenando la cuadrícula de 2×2 con cuatro tablas.",
        "zombie": "Los zombis normales pueden soltar carne podrida y, rara vez, un lingote de hierro, zanahoria o papa.",
        "elytra": "Las élitras están en marcos dentro de los barcos que aparecen junto a algunas ciudades del End.",
        "elytra_repair": "Repará las élitras en un yunque con membranas de fantasma.",
        "trident_acquisition": "Un ahogado que lleva un tridente puede soltarlo al morir.",
        "trident_repair": "Combiná dos tridentes en un yunque o recogé orbes de experiencia con un tridente con Reparación en la mano.",
        "compass": "Poné polvo de redstone en el centro de la mesa de crafteo y un lingote de hierro arriba, abajo, a la izquierda y a la derecha.",
    },
}


REPLIES = {
    "en": {
        "crafting": "Four planks, one in each slot of the 2×2. Try not to pull a muscle.",
        "zombie": "Regular zombies can drop rotten flesh and, rarely, an iron ingot, carrot, or potato. Grim little grocery run.",
        "elytra": "Find an End city with a ship. The elytra is in an item frame inside. Walking before flying, tragic.",
        "notice": "Hang on, I'm checking the zombie's pockets.",
        "timeout": "Still no answer. Apparently the grave has a queue.",
    },
    "es": {
        "crafting": "Cuatro tablas, una en cada casilla del 2×2. Tratá de no lesionarte.",
        "zombie": "Los zombis normales sueltan carne podrida y, rara vez, un lingote de hierro, zanahoria o papa. Alto súper.",
        "elytra": "Buscá una ciudad del End con barco. Las élitras están en un marco adentro. Sí, toca caminar antes de volar.",
        "notice": "Bancá, le estoy revisando los bolsillos al zombi.",
        "timeout": "No llegué a confirmarlo. Hasta la tumba tiene fila.",
    },
}

UNKNOWN_REPLIES = {
    "en": (
        "Beats me. Even my crystal ball has lag.",
        "I don’t have that one. My compass is having an existential crisis.",
        "Can’t tell from here. My all-seeing eye is on lunch.",
        "I couldn’t confirm that. The crystal ball is just decorative today.",
        "I’m drawing a blank. Even the map has better excuses.",
    ),
    "es": (
        "No tengo el dato. Hasta mi brújula se rindió.",
        "No te sabría decir. La bola de cristal anda con lag.",
        "No lo puedo confirmar. Mi ojo que todo lo ve está de franco.",
        "No pude confirmarlo. La bola de cristal hoy es de adorno.",
        "Ni idea. Hasta el mapa tiene mejores excusas.",
    ),
}

PATTERNS = {
    "en": {
        "zombie": r"what (?:items )?(?:can|do) (?:regular )?zombies drop",
        "crafting": r"how do i (?:make|craft) a crafting table",
    },
    "es": {
        "zombie": r"que (?:sueltan|dropean) los zomb(?:is|ies)(?: normales)?",
        "crafting": r"como (?:hago|crafteo) una mesa de crafteo",
    },
}

ELYTRA_ITEM = r"(?:elytra|elitra)s?"
ITEM_ACQUISITION_ES = (
    r"(?:donde|como) "
    r"(?:consigo|encuentro|puedo (?:conseguir|encontrar)|se (?:consiguen?|encuentran?)) "
)
ELYTRA_QUESTIONS = {
    "en": re.compile(
        rf"(?:where|how) (?:do|can) i (?:get|find) (?:an? |the )?{ELYTRA_ITEM}"
        r"(?: asap| fast| quickly)?"
    ),
    "es": re.compile(
        rf"{ITEM_ACQUISITION_ES}(?:las |una )?{ELYTRA_ITEM}(?: asap| rapido)?"
    ),
}


def normalize_question(question):
    letters = unicodedata.normalize("NFKD", question.casefold())
    normalized = "".join(c for c in letters if not unicodedata.combining(c))
    normalized = " ".join(re.findall(r"[a-z0-9]+", normalized))
    return re.sub(r"^(?:hey oracle|oracle) ", "", normalized)


def match_topic(question, language):
    normalized = normalize_question(question)
    for topic, pattern in PATTERNS.get(language, {}).items():
        if re.fullmatch(pattern, normalized):
            return topic
    return "unknown"


def match_reviewed_reply(question, language):
    pattern = ELYTRA_QUESTIONS.get(language)
    if pattern and pattern.fullmatch(normalize_question(question)):
        return "elytra"
    return match_topic(question, language)


ZOMBIES_EN = r"(?:regular |normal )?zombies?"
ZOMBIES_ES = r"(?:los |un )?zomb(?:i|is|ie|ies)(?: normal(?:es)?| vanilla)?"
CRAFTING_TABLE = r"(?:crafting table|mesa de (?:crafteo|trabajo))"
PLANKS = r"(?:planks|tablas)(?: de madera)?"

# Match whole questions. Never route an unsupported modifier or a second request.
PARAPHRASES = {
    "zombie": (
        rf"(?:what|which) (?:items |loot )?(?:can|do) {ZOMBIES_EN} drop",
        rf"do {ZOMBIES_EN} drop anything (?:besides|other than|apart from) rotten flesh",
        rf"what (?:is|s) in (?:a |the )?{ZOMBIES_EN}(?: s)? loot table",
        rf"what loot do i get (?:from|for) killing (?:a |the )?{ZOMBIES_EN}",
        rf"que (?:loot |items )?(?:sueltan|dropean|dejan) {ZOMBIES_ES}(?: cuando (?:los matas|mueren))?",
        rf"que (?:drop|drops|loot) (?:sueltan|tienen|dan|dropean) {ZOMBIES_ES}",
        rf"{ZOMBIES_ES} (?:sueltan|dropean|drop) (?:algo|anything) (?:aparte de|ademas de|besides) (?:carne podrida|rotten flesh)",
        rf"cual es el (?:loot|botin) de {ZOMBIES_ES}",
    ),
    "crafting": (
        rf"(?:how do i|how can i|can i) (?:make|craft) (?:a |the )?{CRAFTING_TABLE}(?: (?:straight |right )?from my inventory)?",
        rf"where do i put (?:the |my )?{PLANKS} to (?:make|craft) (?:a |the )?{CRAFTING_TABLE}",
        rf"what(?: is| s) (?:the )?{CRAFTING_TABLE} recipe",
        rf"how many {PLANKS} do i need (?:for|to make) (?:a |the )?{CRAFTING_TABLE}",
        rf"como (?:hago|se hace|crafteo|craft|armo) (?:una |la |a )?{CRAFTING_TABLE}(?: desde el inventario)?",
        rf"(?:cual es|como va) (?:la |el )?(?:receta|recipe) (?:para |de )?(?:una |la |a )?{CRAFTING_TABLE}",
        rf"(?:en que casillas|donde) pongo (?:las )?{PLANKS} para (?:hacer )?(?:una |la )?{CRAFTING_TABLE}",
        rf"cuantas {PLANKS} necesito para (?:hacer )?(?:una |la |a )?{CRAFTING_TABLE}",
    ),
}
COMPILED = {
    topic: re.compile("|".join(f"(?:{pattern})" for pattern in patterns))
    for topic, patterns in PARAPHRASES.items()
}


def match_paraphrase(question, language):
    strict = match_topic(question, language)
    if strict != "unknown":
        return strict
    normalized = normalize_question(question)
    normalized = re.sub(r"^(?:che|bro|oye|ey) ", "", normalized)
    matched = [
        topic for topic, pattern in COMPILED.items() if pattern.fullmatch(normalized)
    ]
    return matched[0] if len(matched) == 1 else "unknown"
