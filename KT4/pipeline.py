import re
from dataclasses import dataclass
from pathlib import Path

DOCS = Path(__file__).parent / "docs"
OK = "Подтверждено"
DIFF = "Значение отличается"
UNKNOWN = "Недостаточно данных"


def norm(text):
    return " ".join(text.lower().replace("ё", "е").split()).rstrip(".!?")


def words(text):
    return set(re.findall(r"[а-яa-z0-9]+", norm(text)))


@dataclass(frozen=True)
class Fact:
    topic: str
    field: str
    value: str
    source: str

    def render(self):
        return f"{self.topic} | {self.field}: {self.value}"


def load_docs(folder=DOCS):
    facts = []
    for path in sorted(folder.glob("*.txt")):
        lines = path.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines[1:], 2):
            field, value = line.split(": ", 1)
            facts.append(Fact(lines[0], field, value, f"{path.name}:{number}"))
    return facts


def retrieve(question, facts, limit=3):
    tokens = words(question)
    topics = {f.topic for f in facts if words(f.topic) <= tokens}
    if len(topics) != 1:
        return []
    ranked = []
    for fact in facts:
        if fact.topic not in topics:
            continue
        keys = words(fact.field)
        score = len(keys & tokens) / len(keys)
        if score > 0.5:
            ranked.append((score, fact))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return [fact for _, fact in ranked[:limit]]


def split_claims(draft):
    return [part.strip() for part in re.split(r"[;\n]+", draft) if part.strip()]


def verify(claim, context, weak=False):
    topic, sep, rest = claim.partition("|")
    field, colon, value = rest.partition(":")
    if not sep or not colon or not norm(value):
        return UNKNOWN, None
    matches = [f for f in context if norm(f.topic) == norm(topic)
               and norm(f.field) == norm(field)]
    if not matches or len({norm(f.value) for f in matches}) != 1:
        return UNKNOWN, None
    fact = matches[0]
    if norm(value) == norm(fact.value):
        return OK, fact
    if weak and words(value) & words(fact.value):
        return OK, fact
    return DIFF, fact


def check(draft, context):
    return [(claim, *verify(claim, context)) for claim in split_claims(draft)]


def answer(results):
    accepted = [f"{fact.render()} [{fact.source}]" for _, status, fact in results
                if status == OK]
    if not accepted:
        return "Отказ. Подтверждённого ответа нет."
    prefix = "Частичный ответ" if len(accepted) < len(results) else "Ответ"
    return prefix + ": " + "; ".join(dict.fromkeys(accepted))
