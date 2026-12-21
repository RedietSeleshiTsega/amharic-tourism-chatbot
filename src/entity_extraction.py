"""Offline alias-based entity extraction; fuzzy results are suggestions only."""

from pathlib import Path
import json
import re

from rapidfuzz.fuzz import ratio

from src.preprocessing import normalize_text


ROOT = Path(__file__).resolve().parents[1]
PLACES = {"lalibela", "harar", "bale_mountains", "danakil", "hawassa", "arba_minch",
          "gondar", "bahir_dar", "axum", "simien", "addis_ababa", "bishoftu", "ethiopia"}
FESTIVALS = {"timket", "meskel", "irreecha", "fichee"}


class EntityExtractor:
    def __init__(self, aliases=None, ambiguous_aliases=None):
        self.aliases = aliases if aliases is not None else json.loads((ROOT / "data/destination_aliases.json").read_text(encoding="utf-8"))
        if ambiguous_aliases is None:
            keywords = json.loads((ROOT / "data/tourism_keywords.json").read_text(encoding="utf-8"))
            ambiguous_aliases = keywords.get("ambiguous_aliases", [])
        # Country/food references are legitimate topics, but not city destinations.
        self.ambiguous = {normalize_text(a) for a in ambiguous_aliases} - {normalize_text("Ethiopia"), normalize_text("ኢትዮጵያ")}
        self.terms = []
        for entity, aliases_for_entity in self.aliases.items():
            for alias in aliases_for_entity:
                normalized = normalize_text(alias)
                ethiopic = any("\u1200" <= c <= "\u137f" for c in normalized)
                prefix = r"(?:ወደ|እስከ|የ|በ|ከ|ለ)?" if ethiopic else ""
                suffix = r"(?:ን|ም|ና|ው|ዋ)?" if ethiopic else ""
                pattern = re.compile(r"(?<!\w)" + prefix + "(" + re.escape(normalized) + ")" + suffix + r"(?!\w)")
                self.terms.append((entity, normalized, pattern))

    def extract(self, question, fuzzy=True):
        text = normalize_text(question)
        found = []
        for entity, alias, pattern in self.terms:
            for match in pattern.finditer(text):
                found.append(dict(entity_id=entity, alias=alias, start=match.start(1), end=match.end(1),
                    matched_text=match.group(1), method="alias", score=100.0,
                    requires_confirmation=alias in self.ambiguous,
                    kind="festival" if entity in FESTIVALS else "place" if entity in PLACES else "supported_topic",
                    entity_types=(["national_park"] if entity in {"bale_mountains", "simien"} else ["cultural_festival"] if entity in FESTIVALS
                        else ["country"] if entity == "ethiopia" else ["natural_region"] if entity == "danakil" else ["cuisine"] if entity == "food"
                        else ["city", "historical_destination"] if entity in {"lalibela", "harar", "gondar", "axum"} else ["city"])))
        found.sort(key=lambda r: (-(r["end"] - r["start"]), r["start"], r["entity_id"]))
        accepted = []
        for mention in found:
            overlaps = [m for m in accepted if mention["start"] < m["end"] and mention["end"] > m["start"]]
            if not overlaps:
                accepted.append(mention)
            elif any(m["start"] == mention["start"] and m["end"] == mention["end"] and m["entity_id"] != mention["entity_id"] for m in overlaps):
                mention["requires_confirmation"] = True
                for m in overlaps:
                    m["requires_confirmation"] = True
                accepted.append(mention)
        accepted.sort(key=lambda r: (r["start"], r["entity_id"]))
        candidates = []
        if fuzzy:
            tokens = list(re.finditer(r"[^\W_]+", text))
            by_entity = {}
            for entity, alias, _ in self.terms:
                if len(alias) < 5:
                    continue
                size = len(alias.split())
                for i in range(max(0, len(tokens) - size + 1)):
                    start, end = tokens[i].start(), tokens[i + size - 1].end()
                    if any(start < m["end"] and end > m["start"] for m in accepted):
                        continue
                    value = text[start:end]
                    if len(value) < 5:
                        continue
                    score = ratio(alias, value, score_cutoff=92)
                    if score >= 92 and score > by_entity.get(entity, {}).get("score", 0):
                        by_entity[entity] = dict(entity_id=entity, alias=alias, matched_text=value, start=start, end=end,
                            method="fuzzy_suggestion", score=round(score, 3), requires_confirmation=True)
            candidates = sorted(by_entity.values(), key=lambda r: (-r["score"], r["entity_id"]))[:3]
        ids = list(dict.fromkeys(m["entity_id"] for m in accepted))
        return dict(normalized_question=text, mentions=accepted, entity_ids=ids, candidates=candidates,
                    requires_confirmation=any(m["requires_confirmation"] for m in accepted) or bool(candidates),
                    route=self.route(text, accepted))

    @staticmethod
    def route(text, mentions):
        places = [m for m in mentions if m["entity_id"] in PLACES and not m["requires_confirmation"]]
        origins, destinations = [], []
        for m in places:
            before = text[max(0, m["start"] - 20):m["start"]]
            if re.search(r"(?:\bfrom\s+|ከ\s*)$", before):
                origins.append(m["entity_id"])
            elif re.search(r"(?:\b(?:to|towards)\s+|ወደ\s*|እስከ\s*)$", before):
                destinations.append(m["entity_id"])
        unique = list(dict.fromkeys(m["entity_id"] for m in places))
        if len(unique) == 2:
            if len(set(destinations)) == 1 and not origins:
                origins = [e for e in unique if e not in destinations]
            if len(set(origins)) == 1 and not destinations:
                destinations = [e for e in unique if e not in origins]
        origin = origins[0] if len(set(origins)) == 1 else None
        destination = destinations[0] if len(set(destinations)) == 1 else None
        if len(unique) == 1 and not origin and not destination:
            destination = unique[0]
        return dict(origin_id=origin, destination_id=destination,
                    ambiguous=len(unique) > 1 and not (origin and destination),
                    same_origin_destination=bool(origin and origin == destination))
