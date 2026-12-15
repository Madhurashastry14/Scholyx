"""Closed vocabulary and grammar. No user-supplied ORM paths."""
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from functools import cache, lru_cache

from .models import Scholarship
from .option_catalog import district_rows
from .serializers import ScholarshipQuerySerializer


class Clarify(ValueError):
    pass


class Unavailable(Exception):
    pass


@cache
def language():
    try:
        import spacy
        return spacy.load("en_core_web_sm", exclude=["ner", "parser"])
    except Exception as exc:
        raise Unavailable from exc


def normalize(text):
    text = text.lower().replace("-", " ").replace("_", " ")
    text = re.sub(r"\b(?:rs\.?|inr)\s*(?=\d)|₹", " ₹ ", text)
    return " ".join(text.strip(" .?!").split())


ALIASES = {
    "course": [
        ("engg", "engineering", "be_btech", "btech", "b.tech", "b.e.", "be"),
        ("puc", "12th", "pre university", "class 12"),
    ],
    "branch": [("cs", "cse", "computer science", "computer science engineering")],
    "category": [
        ("sc", "scheduled caste"), ("st", "scheduled tribe"),
        ("obc", "other backward classes", "other backward class"),
    ],
}


@lru_cache(maxsize=2)
def vocabulary(nlp, rows):
    from spacy.matcher import PhraseMatcher

    matcher = PhraseMatcher(nlp.vocab, attr="LOWER")
    entries = {}
    for key, code, label in rows:
        names = {normalize(label)}
        if key in ScholarshipQuerySerializer.option_models and not str(code).startswith("LGD_"):
            names.add(normalize(code))
        for group in ALIASES.get(key, []):
            aliases = set(map(normalize, group))
            if names & aliases:
                names.update(aliases)
        for name in names - {"", "other", "true"}:
            if name.isdigit():
                continue
            entries.setdefault(name, []).append((key, code, label))
    matcher.add("option", [nlp.make_doc(name) for name in entries])
    return matcher, entries


def options():
    for key, model in ScholarshipQuerySerializer.option_models.items():
        for code, name in model.objects.values_list("code", "name"):
            yield key, code or name, name
    for provider in Scholarship.objects.filter(status="active").order_by().values_list(
        "provider", flat=True
    ).distinct():
        yield "provider", provider, provider
    for code, words in [
        ("female", "female women girls woman girl"),
        ("male", "male men boys man boy"),
    ]:
        for word in words.split():
            yield "gender", code, word
    yield "gender", "other", "other gender"
    for word in ("pwd", "disability", "disabilities", "disabled", "differently abled"):
        yield "pwd", True, word
    for word in ("minority", "minorities"):
        yield "minority", True, word
    suffixes = ("", "st", "nd", "rd", "th", "th", "th")
    for code, label in Scholarship.YearOfStudy.choices[1:]:
        yield "year_of_study", code, label
        if code.isdigit():
            yield "year_of_study", code, f"{code}{suffixes[int(code)]} year"
            yield "year_of_study", code, f"year {code}"


@dataclass
class Parsed:
    original_query: str
    filters: dict = field(default_factory=dict)
    attributes: dict = field(default_factory=dict)
    labels: dict = field(default_factory=dict)
    semantic_query: str = ""

    def entity(self, key, value, label):
        if self.filters.setdefault(key, value) != value:
            raise Clarify(f"Specify one {key.replace('_', ' ')}.")
        self.labels[key] = label


def entities(parsed, text):
    from spacy.util import filter_spans

    nlp = language()
    matcher, entries = vocabulary(nlp, tuple(options()))
    doc = nlp.make_doc(text)
    spans = filter_spans([doc[i:j] for _, i, j in matcher(doc)])
    remaining = list(text)
    districts = {r["code"]: r["state"].lower() for r in district_rows()}
    for span in sorted(spans, key=lambda s: any(k == "district" for k, *_ in entries[s.text])):
        choices = entries[span.text]
        state = parsed.labels.get("state", "").lower()
        if state:
            choices = [(k, v, l) for k, v, l in choices
                       if k != "district" or districts.get(v, state) == state]
        if len(choices) != 1:
            raise Clarify("Ambiguous or conflicting location or option. Include the state and check spelling.")
        key, value, label = choices[0]
        if span.text == "be" and span.start and doc[span.start-1].text in ("to", "must", "should", "can"):
            raise Clarify("Use B.Tech for engineering or rephrase without 'be'.")
        parsed.entity(key, value, label if key in ScholarshipQuerySerializer.option_models else value)
        remaining[span.start_char:span.end_char] = " " * len(span.text)
    return " ".join("".join(remaining).split())


OPS = {
    "above": "gt", "greater than": "gt", "more than": "gt", "after": "gt",
    "at least": "gte", "minimum": "gte", "below": "lt", "less than": "lt",
    "under": "lt", "before": "lt", "at most": "lte", "maximum": "lte",
    "up to": "lte", "exactly": "exact", "between": "range",
}
NUMBER = r"₹?\s*\d+(?:\.\d{1,2})?(?:\s*(?:lakhs?|lacs?|k|thousand)\b)?"
UNIT = r"(?:%|percent(?:age)?|cgpa|years?(?: old)?|marks|(?:family )?income)"
NUMERIC = re.compile(
    rf"(?:(?P<between>\bbetween\b)|(?P<op>\b(?:{'|'.join(k for k in OPS if k != 'between')})\b(?: of)?))?\s*(?P<a>{NUMBER})(?:\s*(?P<u>{UNIT}))?"
    rf"(?(between)\s+and\s+(?P<b>{NUMBER})(?:\s*(?P<v>{UNIT}))?)"
)
LIMITS = {"percentage": 100, "cgpa": 10, "age": 125,
          "family_income": Decimal("9999999999.99"), "amount": Decimal("9999999999.99")}
FIELDS = {"percentage": "minimum_percentage", "cgpa": "minimum_cgpa",
          "family_income": "maximum_family_income", "amount": "amount"}


def number(raw, shared=""):
    scale = re.search(r"[a-z]+", raw) or re.search(r"[a-z]+", shared)
    factor = 1 if not scale else 100000 if scale[0].startswith("l") else 1000
    return Decimal(re.search(r"\d+(?:\.\d+)?", raw)[0]) * factor


def attribute(unit):
    if "income" in unit:
        return "family_income"
    if "year" in unit or "age" == unit:
        return "age"
    if unit == "cgpa":
        return unit
    if unit in ("%", "marks", "percent", "percentage"):
        return "percentage"
    return "amount"


def numbers(parsed, text):
    for token in re.findall(r"\d+(?:,\d+)+", text):
        if not re.fullmatch(r"\d{1,3}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+", token):
            raise Clarify("Check the digit grouping.")
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    text = re.sub(r"\b(minimum|maximum) (percentage|cgpa|age|family income|amount)\b", r"\2 \1", text)
    text = re.sub(r"\b(income|age|cgpa|percentage) (?:is )?(?:of )?(?=below|above|under)", r"\1 ", text)
    pieces = []
    end = 0
    for match in NUMERIC.finditer(text):
        prefix = text[end:match.start()].strip()
        end = match.end()
        op = OPS.get((match["between"] or match["op"] or "").removesuffix(" of"), "exact")
        context = re.search(r"\b(income|age|cgpa|marks|percentage|amount|award|offering|offers)\b(?: is| of| limit| cap| a)*$", prefix)
        unit = match["v"] or match["u"] or (context[1] if context else "")
        key = attribute(unit)
        if key == "amount" and prefix == "and" and not match["op"] and not match["between"]:
            raise Clarify("Use between X and Y for a range or name each value.")
        if context and unit and attribute(context[1]) != key:
            raise Clarify("Check that the units match the stated attribute.")
        if match["u"] and attribute(match["u"]) != key:
            raise Clarify("Use the same units for both ends of a range.")
        if key == "amount" and not unit and not re.search(r"₹|lakh|lac|k|thousand", match[0]) and not match["op"] and len(match["a"].strip()) < 4:
            raise Clarify("Specify units for the number.")
        if re.match(r"\.\d|[a-z]", text[end:]) or re.search(r"\.\d{3}", match[0]):
            raise Clarify("Use supported units and at most two decimal places.")
        values = [number(match["a"], match["b"] or "")]
        if match["b"]:
            values.append(number(match["b"]))
        if max(values) > LIMITS[key] or values != sorted(values) or (
            key == "age" and any(v != int(v) for v in values)
        ):
            raise Clarify(f"Check the value or range for {key.replace('_', ' ')}.")
        requirement = re.search(r"\b(requir\w*|criteria|cutoff|limit|cap)\b", prefix)
        if key != "amount" and op == "exact" and not requirement:
            if parsed.attributes.setdefault(key, values[0]) != values[0]:
                raise Clarify("Conflicting student attributes.")
        else:
            if key == "age" and op not in ("gt", "gte", "lt", "lte"):
                raise Clarify("Specify a minimum or maximum age.")
            name = FIELDS.get(key, "minimum_age" if op.startswith("g") else "maximum_age")
            parsed.filters.setdefault(name, []).append((op, values if op == "range" else values[0]))
        pieces.append(prefix[:context.start()] if context else prefix)
    return " ".join(pieces + [text[end:]])


def parse(query):
    parsed = Parsed(query)
    text = " ".join(query.lower().split())
    if re.search(r"\d\s*[-\u2013]\s*\d", text) and "deadline" not in text:
        raise Clarify("Use between X and Y for a range.")
    if re.search(r"\b(?:before|after) next month\b", text):
        raise Clarify("Use a specific deadline date.")
    if re.search(r"\b(not|no|except|without|excluding|exclude|or|only|non|never|around|approximately|roughly|neither|nor|doesnt)\b|n't|[<>≤≥=]|(?:^|\s)-\d", text):
        raise Clarify("Use positive, unambiguous conditions joined by 'and'.")
    if re.search(r"\bnext month\b", text):
        start = (date.today().replace(day=28) + timedelta(days=4)).replace(day=1)
        stop = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
        parsed.filters["deadline"] = [("gte", start), ("lt", stop)]
        text = text.replace("next month", "")
    elif "deadline" in text:
        match = re.search(r"\b(before|after|on) (\d{4}-\d\d-\d\d)\b", text)
        if not match:
            raise Clarify("Use deadline before/after YYYY-MM-DD or next month.")
        try:
            parsed.filters["deadline"] = [(OPS.get(match[1], "exact"), date.fromisoformat(match[2]))]
        except ValueError:
            raise Clarify("Check the deadline date.")
        text = text.replace(match[0], "")
    nlp = language()
    remaining = entities(parsed, normalize(text))
    for key in parsed.filters:
        if key in (*ScholarshipQuerySerializer.option_models, "provider"):
            remaining = re.sub(rf"\b{key}\b", "", remaining)
    rest = numbers(parsed, remaining)
    if re.search(r"\d|₹|%|\b(?:above|below|under|between|before|after|minimum|maximum|provider|district|category|crore|greater|less|least|most)\b", rest):
        raise Clarify("Check the option name, comparison and units.")
    if re.search(r"\b(?:income|age|cgpa|percentage|marks)\b", rest) and not (
        parsed.attributes or set(parsed.filters) & set(FIELDS.values())
    ) and not re.search(r"\b(?:low|limited|high) income\b", rest):
        raise Clarify("Include an explicit numeric value and units.")
    filler = set("scholarship scholarships students offering marks deadlines student find show offer give want need look mark scored score require deadline family income study please get".split())
    parsed.semantic_query = " ".join(
        t.text for t in nlp(rest) if not (t.is_stop or t.is_punct or t.is_space or (t.lemma_ or t.lower_) in filler)
    )
    return parsed
