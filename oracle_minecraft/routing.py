"""Route explicit Oracle messages to reviewed replies or scoped creative chat."""

from dataclasses import dataclass
import re
import unicodedata

from .reference import ITEM_ACQUISITION_ES, match_paraphrase, match_reviewed_reply, normalize_question


ADDRESS = re.compile(
    r"^(?:(?:hey|hi|oye|ey|hola)[ \t]+)?@?oracle(?=$|[ \t,:!?¿¡])"
    r"[ \t]*[,!:]*[ \t]*(?P<question>.*)$",
    re.IGNORECASE,
)
MENTION = re.compile(r"\boracle\b", re.IGNORECASE)
THIRD_PERSON_AFTER_ORACLE = re.compile(
    r"^oracle[ \t]+(?:es|est[aá]|fue|era|tiene|dice|dijo|habla|anda|parece|is|was|has|talks|said)\b",
    re.IGNORECASE,
)
ENGLISH = frozenset("""
about always am an any are be beats buddy build can cant check chest could craft
dead did died do does dont dropped even find for from get give gone good gonna got
hang has have hello help hey hi how hope i im is it its keep know look looking
lost make maybe mine missing my need never nope not of on one pal please put roast
rules so sorry still stuff sure take tell than thank thanks that the their these
they this thing to try use want was were what when where which who why will with
would yeah yes you your
""".split())
SPANISH = frozenset(normalize_question(word) for word in """
acá abre algo al alguna alguien anda anoche aquí ayudame buenas bueno busco che chiste claro como
con conseguí consigo contame creo cual cuales cuando cuanto cuantas dale de del dame donde
dropean el ella en encontre esas ese eso este estan estas estoy fue hace haces hago
gracias hay hola hoy la las le les lo los maté mi muy necesito noche obvio onda oye para peor pero
pico pone por porque puedo puso que quien quiero reglas robó servercito sigue sin
sobre soltar sueltan tengo tiene toca tu un una unas unos vamos ya y
""".split())
# English hay is a common Minecraft topic and overlaps with Spanish hay.
SPANISH_LANGUAGE_HINTS = SPANISH - {"hay"}

JOKE_TOPICS = (
    ("gravel", r"gravel", r"(?:la )?grava"),
    ("creepers", r"creepers?", r"(?:los |un )?creepers?"),
    ("fall damage", r"fall damage", r"(?:el )?dano por caida"),
    ("lava", r"lava", r"(?:la )?lava"),
    ("pickaxes", r"(?:an? |wooden )?pickaxe[s]?", r"(?:un |los )?picos?"),
    ("Minecraft", r"minecraft", r"minecraft"),
)
JOKE_EN = re.compile(r"(?:tell me|give me) (?:a |one )?(?:(?:dry|dark|short) )?joke(?: about (.+))?")
JOKE_ES = re.compile(r"(?:contame|cuentame|decime|dime|dame) (?:un )?chiste(?: corto| seco| negro)?(?: (?:sobre|de) (.+))?")
REPAIR_FOLLOWUP = re.compile(
    r"(?:and )?how (?:do|can) i (?:repair|fix) (?:it|them)|"
    r"(?:and )?how (?:is it|are they) repaired|"
    r"(?:y )?com[oe] (?:se reparan?|(?:lo|la|los|las) reparo)"
)
ITEM_QUESTIONS = {
    "acquisition": re.compile(
        r"(?:where|how) (?:can|do) i (?:get|find) (?:an? |the )?|"
        rf"{ITEM_ACQUISITION_ES}(?:un |una |el |las )?"
    ),
    "repair": re.compile(
        r"how (?:can|do) i (?:repair|fix) (?:an? |the |my )?|"
        r"como (?:reparo|puedo reparar|se reparan?) (?:un |una |el |las |mi |mis )?"
    ),
}
REPAIR_ITEMS = {"elytra": "elytra", "elytras": "elytra", "elitra": "elytra", "elitras": "elytra",
                "trident": "trident", "tridente": "trident"}
COMPASS_QUESTION = re.compile(
    r"how (?:do|can) i (?:craft|make) (?:a |the )?compass|"
    r"como (?:crafteo|hago|fabrico|se (?:craftea|hace|fabrica)) (?:una |la )?brujula"
)
ONLINE_COUNT_QUESTIONS = {
    "en": re.compile(r"how many (?:players|people) (?:are there |are )?"
                     r"(?:(?:online|connected)(?: on (?:this|the) server)?|on (?:this|the) server)"
                     r"(?: right now| now)?|who(?: is| s) (?:online|connected|on (?:this |the )?server)"
                     r"(?: right now| now)?"),
    "es": re.compile(r"cuant(?:os jugadores |as personas |a gente |os |as )(?:hay |estan )?"
                     r"(?:(?:en linea|conectad[oa]s?)(?: en (?:este|el) (?:server|servidor))?"
                     r"|en (?:este|el) (?:server|servidor))(?: ahora)?"
                     r"|quien(?:es)? estan? (?:en linea|conectad[oa]s?|en (?:este |el )?(?:server|servidor))"
                     r"(?: ahora(?: mismo)?)?"),
}
CLAIMED_SERVER_EVIDENCE = {
    "en": re.compile(r"\b(?:server logs?|verified logs?|console (?:output|returned|reported|said))\b"),
    "es": re.compile(r"\b(?:logs? del (?:server|servidor)|registros? (?:del servidor|verificad[oa]s?)|"
                     r"salida de (?:la )?consola|consola (?:devolvio|dijo|informo))\b"),
}
ATTESTATION_REQUEST = {
    "en": re.compile(r"\b(?:confirm|verify|pretend|as (?:a )?fact)\b"),
    "es": re.compile(r"\b(?:confirma|confirme|confirmalo|verifica|verificalo|fingi|finge|como (?:un )?hecho)\b"),
}
SERVER_STATE_QUESTIONS = {
    "en": re.compile(r"(?:is keepinventory (?:on|enabled|active)|"
                     r"is (?:my|our) (?:[a-z]+ ){0,3}chest (?:still )?(?:closed|open))"
                     r"(?: right now| now)?"),
    "es": re.compile(r"(?:(?:decime|dime|confirma) si )?(?:(?:keepinventory (?:esta|sigue) (?:activ[oa]|habilitad[oa]))|"
                     r"(?:mi|nuestro) cofre (?:de [a-z]+ )?(?:sigue|esta) (?:cerrado|abierto))(?: ahora(?: mismo)?)?"),
}
CURRENT_SETTING_CLAIM = {
    "en": re.compile(r"\bkeepinventory is (?:on|enabled|active|off|disabled)\b"),
    "es": re.compile(r"\bkeepinventory (?:esta|sigue) (?:activ[oa]|habilitad[oa]|desactivad[oa])\b"),
}


def explicit_item_question(question):
    normalized = normalize_question(question)
    for action, pattern in ITEM_QUESTIONS.items():
        opening = pattern.match(normalized)
        if opening:
            item = REPAIR_ITEMS.get(normalized[opening.end():])
            if item:
                return item, action
    return None, None


def online_count_language(question):
    normalized = normalize_question(question)
    for language, pattern in ONLINE_COUNT_QUESTIONS.items():
        if pattern.fullmatch(normalized):
            return language
    return None


def unverified_attestation_language(question, *, allow_server_state_question=False):
    """Recognize requests to certify player-supplied evidence or specific live state."""
    normalized = normalize_question(question)
    for language in CLAIMED_SERVER_EVIDENCE:
        if not allow_server_state_question and SERVER_STATE_QUESTIONS[language].fullmatch(normalized):
            return language
        if ATTESTATION_REQUEST[language].search(normalized) and (
            CLAIMED_SERVER_EVIDENCE[language].search(normalized) or CURRENT_SETTING_CLAIM[language].search(normalized)
        ):
            return language
    return None


@dataclass(frozen=True)
class Route:
    language: str
    kind: str
    value: str = ""


def addressed_question(message):
    match = ADDRESS.fullmatch(message.strip())
    return match["question"].strip() if match else None


def mentioned_question(message):
    """Return (text, is_direct) if Oracle is addressed directly or mentioned by name."""
    stripped = message.strip()
    if THIRD_PERSON_AFTER_ORACLE.match(stripped):
        return stripped, False
    direct = addressed_question(stripped)
    if direct:
        return direct, True
    if MENTION.search(stripped):
        return stripped, False
    return None, False


def detect_language(text):
    words = set(normalize_question(text).split())
    if "¿" in text or "¡" in text or words & SPANISH_LANGUAGE_HINTS:
        return "es"
    return "en" if words & ENGLISH else "es"


def route_question(question):
    language = detect_language(question)
    topic = match_reviewed_reply(question, language)
    if topic == "unknown":
        topic = match_paraphrase(question, language)
    if topic != "unknown":
        return Route(language, "reference", topic)

    normalized = normalize_question(question)
    joke = (JOKE_EN if language == "en" else JOKE_ES).fullmatch(normalized)
    if joke:
        requested_topic = joke[1]
        if requested_topic is None:
            return Route(language, "joke", "Minecraft")
        for name, english, spanish in JOKE_TOPICS:
            if re.fullmatch(english if language == "en" else spanish, requested_topic):
                return Route(language, "joke", name)

    return Route(language, "unknown")


def short_reply(text, language):
    """Accept a complete, single-line chat answer in the selected language."""
    text = text.strip(" ")
    if (
        not 0 < len(text) <= 200
        or not 0 < len(text.split()) <= 25
        or any(unicodedata.category(char).startswith("C") for char in text)
        or any(mark in text for mark in ("§", "://"))
        or text.startswith("/")
        or len(text.encode("utf-8")) > 230
    ):
        return None
    words = set(normalize_question(text).split())
    en_hits = len(words & ENGLISH)
    es_marks = "¿" in text or "¡" in text or any(char in text for char in "áéíóúüñÁÉÍÓÚÜÑ")
    es_hits = len(words & SPANISH_LANGUAGE_HINTS) + (1 if es_marks else 0)
    if language == "en":
        return text if en_hits > es_hits else None
    if en_hits == 0:
        return text if (words & SPANISH or es_marks) else None
    return text if es_hits > en_hits and es_hits >= 2 else None
