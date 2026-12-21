"""Local, consent-gated survey preparation. All text exports remain unreviewed.

The response CSV also contains an intent-mapping table. Row position, nonempty
cells and truthy consent strings are deliberately never used as participation
evidence. No network services, translation APIs or model training are used.
"""

from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import re
import unicodedata

import pandas as pd
from rapidfuzz.fuzz import ratio

from src.preprocessing import clean_whitespace, normalize_text


SCENARIO_INTENTS = dict(zip(
    [f"Q{i:02d}" for i in range(1, 18)],
    ["historical_information", "transportation", "tourist_attractions",
     "best_time_to_visit", "travel_safety", "festival_information",
     "cultural_information", "accommodation", "tourist_activities",
     "entrance_fee", "visa_information", "traditional_food",
     "destination_recommendation", "itinerary_planning", "opening_hours",
     "travel_budget", "alternative_recommendation"],
))
# Exact, normalized choices from scripts/create_survey.gs, plus their English
# equivalents for explicitly configured English exports. Never substring match.
AGREEMENT_VALUES = frozenset({"እስማማለሁ / i agree", "i agree"})
REFUSAL_VALUES = frozenset({"አልስማማም / i do not agree", "i do not agree"})
TIMESTAMP_FORMATS = ("%m/%d/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S",
                     "%Y-%m-%dT%H:%M:%S")
LANGUAGES = ("amharic_ethiopic", "english", "romanized_amharic", "code_mixed", "unknown")
DEMOGRAPHIC_SUFFIXES = {
    "first_language": "/ First language",
    "region": "/ Region you grew up in",
    "amharic_usage": "/ How frequently do you use Amharic?",
}
FOLLOWUP_CONTEXT = {
    "Q16": "The chatbot recommended visiting Lalibela. The user now asks about the trip cost.",
    "Q17": "The chatbot recommended a hotel in Bahir Dar. It is expensive; the user wants another option.",
}
PLACEHOLDERS = {"n/a", "na", "none", "null", "nan", "nil", "no response", "test", "asdf"}
ROMANIZED_CUES = set("mn min mndn mndnew endet endetn yet yete yetin sint sente meche new naw ale alew alat alu way woy waga nigeregn ngergn heje ley wist west akababi selam bahil lemehed ykebetal megboa mnm yelem lij melkam tenayistilign ameseginalehu".split())
ENGLISH_CUES = set("what where when how why which who whom is are can could would should do does the a an to of in for and with i my me it there best visit place places food safety history fee cost travel hotel opening time weather another recommend please thank thanks hello hi".split())
QUESTION_CUES = re.compile(r"\b(what|where|when|how|why|which|who|can|could|would|should|tell|recommend|please)\b|ምን|የት|መቼ|እንዴት|ስንት|ይቻላል|ንገረኝ|ጠቁም|እችላለሁ|አለ", re.I)
PERSONAL_PATTERNS = {
    "email": re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}"),
    "phone": re.compile(r"(?<!\w)(?:\+?251[ -]?[79](?:[ -]?\d){8}|0[79](?:[ -]?\d){8})(?!\w)"),
    "personal_introduction": re.compile(r"\bmy (?:name|email|phone|address) (?:is|:)\b|ስሜ|ስልኬ|ኢሜይሌ", re.I),
}


def digest_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical_choice(value):
    return clean_whitespace(value).casefold()


def parse_timestamps(values):
    """Accept only documented, full timestamp formats with real calendar dates.

    The Google Forms export uses month/day/year, not day/month/year. Generic
    date inference and Unix numeric timestamp coercion would admit metadata.
    Timestamps are only evidence of a submission, never evidence of consent.
    """
    values = values.fillna("").map(clean_whitespace)
    parsed = pd.Series(pd.NaT, index=values.index, dtype="datetime64[us]")
    for fmt in TIMESTAMP_FORMATS:
        candidate = pd.to_datetime(values, format=fmt, errors="coerce", exact=True)
        parsed = parsed.fillna(candidate)
    return parsed


def unique_column(frame, *, exact=None, suffix=None):
    matches = [c for c in frame if c.strip() == exact] if exact else [c for c in frame if c.strip().endswith(suffix)]
    if len(matches) != 1:
        raise ValueError(f"Expected one column for {exact or suffix!r}; found {len(matches)}")
    return matches[0]


def survey_schema(frame):
    timestamp = unique_column(frame, exact="Timestamp")
    consent = unique_column(frame, suffix="/ I agree to participate.")
    demographics = {key: unique_column(frame, suffix=value) for key, value in DEMOGRAPHIC_SUFFIXES.items()}
    questions = []
    for col in frame:
        match = re.match(r"^(Q\d{2})(?:_([AB]))?(?=\s|$)", col.strip())
        open_match = re.search(r"/ Open Question ([123])$", col.strip())
        if match:
            scenario, phrasing = match.groups()
            if scenario not in SCENARIO_INTENTS:
                raise ValueError(f"Unknown survey scenario: {scenario}")
            if (scenario in {"Q16", "Q17"} and phrasing) or (scenario not in {"Q16", "Q17"} and not phrasing):
                raise ValueError(f"Unexpected scenario phrasing: {col}")
            questions.append(dict(column=col, survey_question_id=scenario + (f"_{phrasing}" if phrasing else ""),
                                  scenario_id=scenario, required=phrasing == "A"))
        elif open_match:
            n = int(open_match[1])
            questions.append(dict(column=col, survey_question_id=f"OPEN{n:02d}", scenario_id="OPEN", required=n <= 2))
    expected = {f"Q{i:02d}_{p}" for i in range(1, 16) for p in "AB"} | {"Q16", "Q17", "OPEN01", "OPEN02", "OPEN03"}
    ids = [q["survey_question_id"] for q in questions]
    if set(ids) != expected or len(ids) != len(expected):
        raise ValueError("Survey question columns do not match the form schema")
    known = {timestamp, consent, *demographics.values(), *(q["column"] for q in questions)}
    if set(frame.columns) != known:
        raise ValueError("Unrecognized survey columns; review the schema before export")
    return dict(timestamp=timestamp, consent=consent, demographics=demographics, questions=questions)


def separate_survey_rows(frame, schema, intents):
    """Return a private audit with disjoint submission/metadata/quarantine masks.

    A known explicit refusal is a submission but never an eligible participant.
    Valid timestamps with unknown consent remain quarantined. Invalid timestamps
    cannot become participants even if an agreement string is present.
    """
    parsed = parse_timestamps(frame[schema["timestamp"]])
    consent = frame[schema["consent"]].fillna("").map(canonical_choice)
    agreed = consent.isin(AGREEMENT_VALUES)
    refused = consent.isin(REFUSAL_VALUES)
    mapping_id = frame[schema["timestamp"]].fillna("").map(clean_whitespace)
    mapping_label = frame[schema["consent"]].fillna("").map(clean_whitespace)
    known_mapping = pd.Series([
        (identifier in SCENARIO_INTENTS and SCENARIO_INTENTS[identifier] == label and label in intents)
        or (identifier == "Open Questions" and label == "Manual annotation")
        or (identifier == "Manual" and label in {"greeting", "gratitude", "out_of_scope"} and label in intents)
        for identifier, label in zip(mapping_id, mapping_label)
    ], index=frame.index)
    audit = pd.DataFrame(index=frame.index)
    audit["source_csv_record"] = range(1, len(frame) + 1)  # private locator only, never a filter
    audit["valid_timestamp"] = parsed.notna()
    audit["consent_status"] = consent.map(lambda x: "agreed" if x in AGREEMENT_VALUES else "refused" if x in REFUSAL_VALUES else "unknown")
    audit["row_type"] = "quarantined_invalid_timestamp"
    audit.loc[parsed.isna() & known_mapping, "row_type"] = "intent_mapping_metadata"
    audit.loc[parsed.notna() & ~(agreed | refused), "row_type"] = "quarantined_unknown_consent"
    audit.loc[parsed.notna() & refused, "row_type"] = "nonconsenting_submission"
    audit.loc[parsed.notna() & agreed, "row_type"] = "consenting_submission"
    audit["eligible"] = parsed.notna() & agreed
    return audit, parsed


def language_category(text):
    """Script evidence plus small transparent lexicons; every label needs review.

    Ethiopic alone cannot distinguish Amharic from Tigrinya. Latin names alone
    cannot establish English. Latin text with both English and romanized cues
    is code mixed; uncertain Latin or other scripts remain available for review.
    """
    ethiopic = any("ETHIOPIC" in unicodedata.name(c, "") and c.isalpha() for c in text)
    latin = any("LATIN" in unicodedata.name(c, "") and c.isalpha() for c in text)
    other = any(c.isalpha() and not any(s in unicodedata.name(c, "") for s in ("ETHIOPIC", "LATIN")) for c in text)
    tokens = set(re.findall(r"[a-z]+", text.casefold()))
    roman = tokens & ROMANIZED_CUES
    english = tokens & ENGLISH_CUES
    if other:
        return "unknown", True
    if ethiopic and latin:
        return "code_mixed", not bool(english)
    if ethiopic:
        return "amharic_ethiopic", False
    if latin and roman and english:
        return "code_mixed", True
    if latin and roman:
        return "romanized_amharic", True
    if latin and (len(english) >= 2 or tokens <= {"hello", "hi", "thanks"}):
        return "english", False
    return "unknown", True


def text_key(text):
    return " ".join("".join(c if c.isalnum() or c.isspace() else " " for c in normalize_text(text)).split())


def find_duplicates(frame, near_threshold=94):
    """Exact keys ignore punctuation; near matches are conservative review cues.

    Never discard near matches automatically: small changes can change intent,
    destination or negation. All such edges constrain the evaluation split.
    """
    parents = {qid: qid for qid in frame.question_id}

    def root(qid):
        while parents[qid] != qid:
            parents[qid] = parents[parents[qid]]
            qid = parents[qid]
        return qid

    keys = dict(zip(frame.question_id, frame.normalized_question.map(text_key)))
    ids = sorted(keys)
    pairs = []
    for i, left in enumerate(ids):
        a = keys[left]
        for right in ids[i + 1:]:
            b = keys[right]
            exact = a == b
            if not exact and min(len(a), len(b)) < 20:
                continue
            score = 100.0 if exact else ratio(a, b, score_cutoff=near_threshold)
            if score >= near_threshold:
                pairs.append(dict(question_id_a=left, question_id_b=right, similarity=round(score, 3), kind="exact" if exact else "near"))
                parents[root(right)] = root(left)
    components = {}
    for qid in ids:
        components.setdefault(root(qid), []).append(qid)
    groups = {qid: "D_" + hashlib.sha256("|".join(sorted(group)).encode()).hexdigest()[:12]
              for group in components.values() for qid in group}
    pair_frame = pd.DataFrame(pairs, columns=["question_id_a", "question_id_b", "similarity", "kind"])
    return groups, pair_frame


def allocate_respondents(frame, respondent_ids, seed=42):
    """Keep whole respondent components linked by exact/near duplicate text.

    Dynamic programming chooses the closest feasible allocation to 70/13/17%
    (16/3/4 for 23 respondents), requiring all three splits when possible. Class
    coverage is reported, never optimized using held-out content or demographics.
    """
    ids = sorted(respondent_ids)
    parents = {rid: rid for rid in ids}

    def root(rid):
        while parents[rid] != rid:
            parents[rid] = parents[parents[rid]]
            rid = parents[rid]
        return rid

    for _, group in frame.groupby("duplicate_group"):
        members = sorted(set(group.respondent_id))
        for rid in members[1:]:
            parents[root(rid)] = root(members[0])
    components = {}
    for rid in ids:
        components.setdefault(root(rid), []).append(rid)
    groups = sorted(components.values(), key=lambda g: tuple(g))
    random.Random(seed).shuffle(groups)
    n = len(ids)
    targets = {"train": round(n * 16 / 23), "validation": round(n * 3 / 23)}
    targets["test"] = n - sum(targets.values())
    # State = (train count, validation count); test is implied by assigned total.
    states = {(0, 0): ()}
    for group in groups:
        size = len(group)
        next_states = {}
        for (train, val), path in states.items():
            for split, state in (("test", (train, val)), ("validation", (train, val + size)), ("train", (train + size, val))):
                next_states.setdefault(state, path + (split,))
        states = next_states
    feasible = [state for state in states if min(state[0], state[1], n - sum(state)) > 0]
    choices = feasible or list(states)
    best = min(choices, key=lambda state: (
        sum((count - targets[split]) ** 2 for split, count in zip(("train", "validation", "test"), (*state, n - sum(state)))),
        abs(n - sum(state) - targets["test"]), state,
    ))
    rows = [dict(respondent_id=rid, split=split, respondent_group=f"G{i:03d}")
            for i, (group, split) in enumerate(zip(groups, states[best]), 1) for rid in group]
    plan = pd.DataFrame(rows, columns=["respondent_id", "split", "respondent_group"])
    if plan.empty:
        plan = plan.astype({"respondent_id": str, "split": str, "respondent_group": str})
    return plan.sort_values("respondent_id"), dict(seed=seed, target_respondents=targets,
        actual_respondents={s: int(plan.split.eq(s).sum()) for s in ("train", "validation", "test")},
        respondent_components=len(groups), largest_component=max(map(len, groups), default=0),
        all_splits_possible=bool(feasible))


def assert_no_survey_leakage(frame):
    for column in ("respondent_id", "duplicate_group"):
        if frame.groupby(column).split.nunique().gt(1).any():
            raise ValueError(f"Survey split overlap through {column}")


def supplementary_matches(text, keywords, aliases):
    normalized = normalize_text(text)
    # English aliases require whole words; Ethiopic forms may have attached affixes.
    def found(term):
        term = normalize_text(term)
        if re.search(r"[a-z]", term):
            return bool(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", normalized))
        return bool(term and term in normalized)
    entities = sorted(key for key, forms in aliases.items() if any(found(form) for form in forms))
    hits = sorted(key for key, concepts in keywords.get("categories", {}).items()
                  if any(found(v) for concept in concepts for v in concept["variants"]))
    return entities, hits


def reshape_and_clean(participants, schema, keywords, aliases):
    records = []
    for rid, row in participants.iterrows():
        for q in schema["questions"]:
            original = row[q["column"]]
            if not original.strip():
                continue
            question = clean_whitespace(original)
            normalized = normalize_text(question)
            language, uncertain = language_category(question)
            entities, hits = supplementary_matches(question, keywords, aliases)
            scenario = q["scenario_id"]
            suggested = SCENARIO_INTENTS.get(scenario, "")
            reasons = ["unreviewed_intent"]
            if scenario == "OPEN":
                reasons.append("open_question_annotation")
                if len(hits) == 1:
                    # "Ethiopia"/"country" is context, not evidence that an
                    # open question asks for an entity's geographic location.
                    location_request = re.search(r"\bwhere is\b|\blocated\b|\blocation of\b|የት.*ይገኛ|የት.*ነው", normalized)
                    if hits[0] != "location_information" or location_request:
                        suggested = hits[0]
                    else:
                        reasons.append("weak_keyword_evidence")
                elif re.fullmatch(r"hello[!?.]*|hi[!?.]*|ሰላም[።!?]*", normalized):
                    suggested = "greeting"
                elif re.fullmatch(r"thanks[!?.]*|thank you[!?.]*|አመሰግናለሁ[።!?]*", normalized):
                    suggested = "gratitude"
            if uncertain:
                reasons.append("uncertain_language")
            if len(hits) > 1:
                reasons.append("possible_multi_intent")
            if hits and suggested and suggested not in hits:
                reasons.append("possible_scenario_mismatch")
            # Supplementary keywords never act as a rejection rule.
            if not hits:
                reasons.append("no_keyword_evidence")
            if not QUESTION_CUES.search(question) and not re.search(r"[?፧]", question):
                reasons.append("possible_answer_or_fragment")
            pii = [kind for kind, pattern in PERSONAL_PATTERNS.items() if pattern.search(question)]
            reasons.extend("possible_pii_" + kind for kind in pii)
            context = FOLLOWUP_CONTEXT.get(scenario, "")
            if context or (not entities and re.search(r"\bit\b|\bthere\b|\bthat\b|እዚ|ይህ|ስንት ነው|አነስ ያለ", normalized)):
                reasons.append("context_dependent")
            placeholder = normalized in PLACEHOLDERS or not any(c.isalnum() for c in normalized)
            exclusion = "meaningless_placeholder" if placeholder else "possible_personal_information" if pii else ""
            status = {"amharic_ethiopic": "not_required", "english": "pending_translation",
                      "romanized_amharic": "pending_transliteration", "code_mixed": "pending_translation_or_transliteration",
                      "unknown": "pending_language_review"}[language]
            records.append(dict(question_id=f"SUR_{rid}_{q['survey_question_id']}", respondent_id=rid,
                survey_question_id=q["survey_question_id"], scenario_id=scenario, original_question=original,
                normalized_question=normalized, question_am=question if language == "amharic_ethiopic" else "",
                language=language, suggested_intent=suggested, intent="", entity_id="|".join(entities),
                source_dataset="tourism_survey", source_type="open_question" if scenario == "OPEN" else "scenario_question",
                translation_status=status, review_status="pending_manual_review", language_uncertain=uncertain,
                dialogue_context=context, keyword_intent_candidates="|".join(hits), review_reasons="|".join(reasons),
                exclusion_reason=exclusion))
    columns = ["question_id", "respondent_id", "survey_question_id", "scenario_id", "original_question", "normalized_question",
               "question_am", "language", "suggested_intent", "intent", "entity_id", "source_dataset", "source_type",
               "translation_status", "review_status", "language_uncertain", "dialogue_context", "keyword_intent_candidates",
               "review_reasons", "exclusion_reason"]
    return pd.DataFrame(records, columns=columns)


def resolve_input(project_root, input_path=None):
    root = Path(project_root)
    if input_path is not None:
        path = Path(input_path)
        return path if path.is_absolute() else root / path
    preferred = root / "data/raw/survey/survey_responses.csv"
    fallback = root / "data/survey/survey_responses.csv"
    if preferred.exists():
        return preferred
    if fallback.exists():
        return fallback
    raise FileNotFoundError("No survey CSV found; use --input to specify its local location")


def count_values(series):
    return {str(k): int(v) for k, v in series.value_counts().sort_index().items()}


def prepare_survey(project_root, input_path=None, output_dir=None, private_dir=None, seed=42):
    root = Path(project_root).resolve()
    source = resolve_input(root, input_path).resolve()
    out = Path(output_dir).resolve() if output_dir else root / "data/processed"
    private = Path(private_dir).resolve() if private_dir else root / "data/raw/survey"
    before_hash = digest_file(source)
    raw = pd.read_csv(source, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    schema = survey_schema(raw)
    intents = json.loads((root / "data/intents.json").read_text(encoding="utf-8"))
    aliases = json.loads((root / "data/destination_aliases.json").read_text(encoding="utf-8"))
    keyword_file = root / "data/tourism_keywords.json"
    keywords = json.loads(keyword_file.read_text(encoding="utf-8")) if keyword_file.exists() else {}
    for scenario, label in SCENARIO_INTENTS.items():
        if label not in intents or intents[label].get("survey_question_id") != scenario:
            raise ValueError(f"Scenario taxonomy mismatch: {scenario} -> {label}")
    audit, parsed = separate_survey_rows(raw, schema, intents)
    participants = raw.loc[audit.eligible].copy()
    # Stable IDs under row reordering, including deterministic ordering of equal
    # timestamps. The private row locator never goes into question exports.
    ordering = sorted(participants.index, key=lambda i: (parsed.loc[i], hashlib.sha256(json.dumps(raw.loc[i].to_dict(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()))
    participants = participants.loc[ordering]
    respondent_ids = [f"R{i:03d}" for i in range(1, len(participants) + 1)]
    audit["respondent_id"] = ""
    audit.loc[ordering, "respondent_id"] = respondent_ids
    participants.index = pd.Index(respondent_ids, name="respondent_id")
    demographics = participants[list(schema["demographics"].values())].rename(columns={v: k for k, v in schema["demographics"].items()}).reset_index()
    long = reshape_and_clean(participants, schema, keywords, aliases)
    excluded = long.loc[long.exclusion_reason.ne("")].copy()
    cleaned = long.loc[long.exclusion_reason.eq("")].copy()
    duplicate_groups, pairs = find_duplicates(cleaned)
    cleaned["duplicate_group"] = cleaned.question_id.map(duplicate_groups)
    sizes = cleaned.groupby("duplicate_group").size()
    cleaned["duplicate_group_size"] = cleaned.duplicate_group.map(sizes).astype(int)
    exact_counts = cleaned.normalized_question.map(text_key).value_counts()
    cleaned["exact_duplicate_count"] = cleaned.normalized_question.map(text_key).map(exact_counts).astype(int)
    conflicts = cleaned.groupby("duplicate_group").suggested_intent.agg(lambda s: len(set(s) - {""}) > 1)
    cleaned["conflicting_suggested_intents"] = cleaned.duplicate_group.map(conflicts).astype(bool)
    cleaned.loc[cleaned.conflicting_suggested_intents, "review_reasons"] += "|conflicting_suggested_intents"
    cleaned.loc[cleaned.duplicate_group_size.gt(1), "review_reasons"] += "|duplicate_review"
    plan, split_summary = allocate_respondents(cleaned, respondent_ids, seed)
    split_map = plan.set_index("respondent_id").split
    cleaned["split"] = cleaned.respondent_id.map(split_map)
    excluded["split"] = excluded.respondent_id.map(split_map)
    assert_no_survey_leakage(cleaned)
    candidates = cleaned.copy()  # all labels need human confirmation
    translations = cleaned.loc[cleaned.translation_status.ne("not_required")].copy()
    translations["proposed_question_am"] = ""
    translations["translation_review_status"] = "pending"
    translations["translation_parent_id"] = translations.question_id
    # Form requirements come from create_survey.gs, not inferred from missingness.
    missing_rows = []
    for q in schema["questions"]:
        nonempty = int(participants[q["column"]].str.strip().ne("").sum())
        missing_rows.append({k: q[k] for k in ("survey_question_id", "scenario_id", "required")} |
                            dict(nonempty=nonempty, missing=len(participants) - nonempty))
    missing = pd.DataFrame(missing_rows)
    per_scenario = missing.groupby("scenario_id", sort=True)[["nonempty", "missing"]].sum().reset_index()
    coverage = pd.crosstab(cleaned.suggested_intent, cleaned.split).reindex(index=list(intents), columns=["train", "validation", "test"], fill_value=0).fillna(0).astype(int)
    coverage.index.name = "suggested_intent"
    nonempty_total = int(missing.nonempty.sum())
    summary = dict(raw_data_rows=len(raw), raw_columns=len(raw.columns),
        valid_timestamp_rows=int(audit.valid_timestamp.sum()),
        participant_submissions=int(audit.row_type.isin(["consenting_submission", "nonconsenting_submission"]).sum()),
        consenting_respondents=len(participants),
        nonconsenting_respondents=int(audit.row_type.eq("nonconsenting_submission").sum()),
        metadata_rows=int(audit.row_type.eq("intent_mapping_metadata").sum()),
        quarantined_rows=int(audit.row_type.str.startswith("quarantined").sum()),
        question_columns=len(schema["questions"]), required_question_columns=int(missing.required.sum()),
        optional_question_columns=int((~missing.required).sum()), nonempty_question_responses_before_cleaning=nonempty_total,
        missing_required_responses=int(missing.loc[missing.required, "missing"].sum()),
        missing_optional_responses=int(missing.loc[~missing.required, "missing"].sum()),
        cleaned_questions=len(cleaned), excluded_nonempty_questions=len(excluded),
        exclusions_by_reason=count_values(excluded.exclusion_reason),
        language_distribution={k: int(cleaned.language.eq(k).sum()) for k in LANGUAGES},
        suggested_intent_distribution={k: int(cleaned.suggested_intent.eq(k).sum()) for k in intents} |
                                      {"unassigned": int(cleaned.suggested_intent.eq("").sum())},
        exact_duplicate_extra_records=int(sum(n - 1 for n in exact_counts if n > 1)),
        exact_duplicate_groups=int(exact_counts.gt(1).sum()), near_duplicate_pairs=int(pairs.kind.eq("near").sum()),
        conflicting_label_records=int(cleaned.conflicting_suggested_intents.sum()),
        manual_review_records=len(candidates), translation_review_records=len(translations),
        uncertain_language_records=int(cleaned.language_uncertain.sum()), review_reason_counts=dict(sorted(Counter(reason for value in cleaned.review_reasons for reason in value.split("|")).items())),
        split_strategy=split_summary, source_sha256=before_hash, source_path=str(source.relative_to(root)) if source.is_relative_to(root) else source.name,
        source_unchanged=False, labels_are_ground_truth=False,
        metadata_positions_interleaved=bool(audit.loc[audit.row_type.eq("intent_mapping_metadata")].index.to_series().min() < audit.loc[audit.eligible].index.to_series().max()) if audit.eligible.any() and audit.row_type.eq("intent_mapping_metadata").any() else False)
    assert len(long) == nonempty_total == len(cleaned) + len(excluded)
    assert len(audit) == summary["participant_submissions"] + summary["metadata_rows"] + summary["quarantined_rows"]
    assert cleaned.intent.eq("").all()
    assert summary["consenting_respondents"] <= summary["participant_submissions"]
    # Check destinations before writing, so --output-dir cannot overwrite raw data.
    exports = {"survey_cleaned.csv": cleaned, "survey_annotation_candidates.csv": candidates,
               "survey_translation_review.csv": translations, "survey_excluded.csv": excluded,
               "survey_duplicate_pairs.csv": pairs, "survey_respondent_splits.csv": plan,
               "survey_question_missingness.csv": missing, "survey_scenario_counts.csv": per_scenario,
               "survey_split_class_coverage.csv": coverage.reset_index(),
               "survey_respondent_counts.csv": cleaned.groupby("respondent_id").size().reindex(respondent_ids, fill_value=0).rename("questions").reset_index()}
    private_exports = {"survey_demographics_private.csv": demographics,
                       "survey_row_audit_private.csv": audit.reset_index(drop=True),
                       "survey_column_missingness_private.csv": pd.DataFrame([dict(column=c, missing=int(participants[c].str.strip().eq("").sum())) for c in raw.columns])}
    if source in {(out / name).resolve() for name in exports} | {(private / name).resolve() for name in private_exports}:
        raise ValueError("An output would overwrite the raw survey CSV")
    out.mkdir(parents=True, exist_ok=True)
    private.mkdir(parents=True, exist_ok=True)
    for directory, frames in ((out, exports), (private, private_exports)):
        for name, frame in frames.items():
            frame.to_csv(directory / name, index=False, encoding="utf-8-sig")
    summary["source_unchanged"] = digest_file(source) == before_hash
    if not summary["source_unchanged"]:
        raise RuntimeError("Source CSV changed during preparation")
    (out / "survey_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return dict(summary=summary, raw=raw, schema=schema, row_audit=audit, participants=participants,
                cleaned=cleaned, excluded=excluded, candidates=candidates, translations=translations,
                demographics=demographics, missingness=missing, scenario_counts=per_scenario,
                duplicate_pairs=pairs, respondent_splits=plan, class_coverage=coverage, output_dir=out)
