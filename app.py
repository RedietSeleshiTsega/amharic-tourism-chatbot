"""Run with .venv/Scripts/python -m streamlit run app.py."""

from pathlib import Path
import json
import uuid

import streamlit as st

from src.intent_assistance import HybridTourismChatbot, HybridIntentClassifier, ExpandedKnowledgeBase
from src.entity_extraction import EntityExtractor, PLACES


ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="Ethiopia tourism guide", page_icon=":material/travel_explore:", layout="centered")
st.title("የኢትዮጵያ ቱሪዝም", icon=":material/travel_explore:")
st.caption("Explore Ethiopia · Expanded destination coverage · SVM with explicit intent cues.")


@st.cache_resource(max_entries=2)
def load_resources(signature):
    extractor = EntityExtractor()
    kb = ExpandedKnowledgeBase(path=ROOT / "data/kb_final/knowledge_base.json", extractor=extractor)
    load_error = None
    try:
        classifier = HybridIntentClassifier(ROOT / "models/intent_classifier.joblib", ROOT / "models/model_metadata.json", extractor=extractor)
    except Exception as exc:
        classifier = HybridIntentClassifier(extractor=extractor)
        load_error = type(exc).__name__
    intents = json.loads((ROOT / "data/intents.json").read_text(encoding="utf-8"))
    return extractor, kb, classifier, intents, load_error


def asset_signature():
    paths = [ROOT / p for p in ("data/kb_final/knowledge_base.json", "data/destination_aliases.json", "data/intents.json",
        "data/tourism_keywords.json", "models/model_metadata.json", "models/intent_classifier.joblib")]
    return tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) if p.exists() else (str(p), None, None) for p in paths)


try:
    signature = asset_signature()
    extractor, kb, classifier, intents, load_error = load_resources(signature)
except (OSError, ValueError, KeyError):
    st.error("The local knowledge files could not be loaded. Check the project installation.")
    st.stop()

if "tourism_bot" not in st.session_state or st.session_state.get("resource_signature") != signature:
    st.session_state.tourism_bot = HybridTourismChatbot(classifier=classifier, extractor=extractor, knowledge_base=kb)
    st.session_state.resource_signature = signature
    st.session_state.messages = []
    st.session_state.example_generation = 0

bot = st.session_state.tourism_bot
history = st.session_state.messages
if classifier.pipeline is not None and classifier.metadata.get("evaluation_provisional"):
    st.caption("Survey-trained SVM · transparent rule assistance · original human test results refer to the SVM only.")


def clear_conversation():
    st.session_state.tourism_bot.reset()
    st.session_state.messages = []
    st.session_state.example_generation += 1


entity_labels = {r["entity_id"]: f"{r['entity_am']} · {r['entity_en']}" for r in kb.records}
intent_labels = {key: value["description"] for key, value in intents.items()}
with st.sidebar:
    st.subheader("Your travel conversation")
    answer_language = st.segmented_control("Answer language", ["አማርኛ", "English"], default="አማርኛ", key="answer_language")
    st.button("Clear conversation", icon=":material/delete:", key="clear_chat", on_click=clear_conversation, width="stretch")
    st.caption("Messages stay in this browser session. They are not written to a dataset.")
    st.caption(f"{len(kb.records)} stored records · {len(intents)} knowledge-base topics")
    st.caption("Sources have individual access dates. Confirm changing travel information with its source.")
    debug = st.toggle("Developer mode", value=False, key="debug_mode")
    if debug:
        st.json(bot.status() | {"resource_load_error": load_error})

# A callback can replace the history list before this run starts.
history = st.session_state.messages
available = classifier.pipeline is not None
if not available:
    st.warning("Automatic tourism question understanding is waiting for a trained model. Use guided lookup to explore stored answers; greetings and pending clarification replies also work.", icon=":material/info:")

mode = st.segmented_control("Explore with", ["Chat", "Guided lookup"], default="Chat", key="interaction_mode")
prompt, guided = None, None
if mode == "Guided lookup":
    st.caption("Choose the topic and place yourself. This is a knowledge-base lookup, not an ML intent prediction.")
    with st.form("guided_lookup", border=True):
        selected_intent = st.selectbox("What would you like to know?", list(intents),
            index=list(intents).index("location_information"), format_func=lambda key: intent_labels[key], key="lookup_intent")
        selected_entity = st.selectbox("Place or topic", [None, *entity_labels], index=list(entity_labels).index("harar") + 1,
            format_func=lambda key: entity_labels.get(key, "Ask me which place"), key="lookup_entity")
        selected_origin = st.selectbox("Departure location (transport questions)", [None, *sorted(PLACES)],
            format_func=lambda key: entity_labels.get(key, "Not specified"), key="lookup_origin")
        if st.form_submit_button("Find stored information", icon=":material/search:", key="lookup_submit", width="stretch", type="primary"):
            guided = (selected_intent, selected_entity, selected_origin)
else:
    if not history:
        st.markdown("**Start a conversation**")
        suggestions = {"ሰላም": "ሰላም", "የላሊበላ ታሪክ": "የላሊበላ አብያተ ክርስቲያናት ታሪክ ምንድን ነው?", "How do I reach Lalibela?": "How do I reach Lalibela?"}
        selected = st.pills("Example questions", list(suggestions), key=f"examples_{st.session_state.example_generation}")
        if selected:
            prompt = suggestions[selected]


def render_response(result, message_id):
    with st.chat_message("assistant"):
        text = result.get("answer_en") if answer_language == "English" else result["answer_am"]
        st.markdown(text or result["answer_am"])
        if answer_language == "English" and not result.get("answer_en"):
            st.caption("An English answer is not available for this record.")
        if result.get("intent_mechanism") == "explicit_user_selection_not_ml":
            st.caption("Guided lookup · topic selected by you")
        if result.get("intent_mechanism") == "explicit_intent_rule":
            st.caption("Intent identified by an explicit question cue; the SVM is unchanged.")
        if result.get("related_topics"):
            st.caption("Available topics for this place: " + "; ".join(intent_labels.get(t, t) for t in result["related_topics"]))
        choices = result.get("choices") or []
        if choices:
            st.caption("Choices: " + "; ".join(entity_labels.get(c, c) for c in choices))
        if result.get("is_factual"):
            if result.get("source_url"):
                st.link_button(f"Source: {result.get('source_name') or 'reference'}", result["source_url"], icon=":material/open_in_new:", key=f"source_{message_id}")
            st.caption(f"Stored note: {result.get('date_accessed') or 'date unavailable'} · {result['verification_status']}")
            if result.get("requires_update"):
                st.caption("Confirm current conditions, operations and requirements directly with the source.")
        else:
            st.caption(f"{result['record_type'].replace('_', ' ').capitalize()} · {result['verification_status']}")
            if result.get("source_url"):
                st.link_button(f"Check current information: {result.get('source_name') or 'reference'}", result["source_url"], key=f"check_{message_id}")
        if debug:
            with st.expander("Developer details", key=f"debug_{message_id}"):
                prediction = result.get("prediction") or {}
                st.json({"normalized_question": result.get("normalized_question"), "predicted_intent": prediction.get("intent"),
                    "suggested_intent": prediction.get("suggested_intent"), "rule_intent": prediction.get("rule_intent"), "original_ml_prediction": prediction.get("model_prediction"), "score": prediction.get("score"), "score_type": prediction.get("score_type"),
                    "entity_ids": result.get("extracted_entities", {}).get("entity_ids", []), "fuzzy_candidates": result.get("extracted_entities", {}).get("candidates", []),
                    "entry_id": result.get("entry_id"), "retrieval_method": result.get("retrieval_method"), "intent_mechanism": result.get("intent_mechanism")})


for message in history:
    if message["role"] == "user":
        with st.chat_message("user"):
            st.text(message["content"])
    else:
        render_response(message["result"], message["id"])

chat_input = st.chat_input("Ask about Ethiopian tourism, or answer the pending place question", key="tourism_question", max_chars=2000, submit_mode="disable")
prompt = chat_input or prompt
if prompt is not None or guided is not None:
    message_id = uuid.uuid4().hex
    if guided is not None:
        selected_intent, selected_entity, selected_origin = guided
        user_text = f"Guided lookup: {intent_labels[selected_intent]} · {entity_labels.get(selected_entity, 'place to clarify')}"
        if selected_origin:
            user_text += f" · From {entity_labels.get(selected_origin, selected_origin)}"
        result = bot.lookup(selected_intent, selected_entity, selected_origin)
    else:
        user_text = prompt
        result = bot.respond(prompt)
    history.append({"role": "user", "id": uuid.uuid4().hex, "content": user_text})
    history.append({"role": "assistant", "id": message_id, "result": result})
    st.rerun()
