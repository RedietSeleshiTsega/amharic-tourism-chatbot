"""Conservative, transparent intent assistance for the V3 tourism prototype.

The original fitted ML pipeline and its confidence policy remain unchanged.
Explicit tourism cues may override an incorrect or abstained ML prediction
only when an unambiguous supported destination is named. No place-specific
hard-coded responses and no new training labels.
"""
import re

from src.chatbot import TourismChatbot
from src.entity_extraction import EntityExtractor, PLACES
from src.intent_classifier import IntentClassifier
from src.preprocessing import normalize_text
from src.retrieval import KnowledgeBase, message_result


def has_any(text, expressions):
    for phrase in expressions:
        phrase = normalize_text(phrase)
        if phrase.isascii():
            if re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text):
                return True
        elif phrase in text:
            return True
    return False


# Specific cues precede the broad "what can I see/visit" wording.
CUES = {
    "entrance_fee": ("መግቢያ ክፍያ", "የመግቢያ ዋጋ", "የመግቢያ ክፍያ", "admission fee", "entrance fee", "entry fee", "ticket price"),
    "opening_hours": ("መክፈቻ ሰዓት", "መዝጊያ ሰዓት", "መቼ ይከፈታል", "ስንት ሰዓት ይከፈታል", "opening hours", "closing time", "what time does it open"),
    "travel_budget": ("የጉዞ በጀት", "የጉዞ ወጪ", "ጉዞ ስንት ያስወጣል", "travel budget", "trip budget", "cost of the trip"),
    "travel_safety": ("ደህንነት", "ደህንነቱ", "ሰላማዊ ነው", "safe to visit", "safe to travel", "travel safety", "travel advisory"),
    "accommodation": ("ሆቴል", "ሆቴሎች", "ማረፊያ", "መኝታ", "ሎጅ", "ሪዞርት", "ማረፍ", "hotel", "hotels", "accommodation", "where to stay", "where can i stay", "lodging", "resort"),
    "itinerary_planning": ("የጉዞ ዕቅድ", "የጉዞ እቅድ", "የጉብኝት ዕቅድ", "itinerary", "trip plan", "plan my trip"),
    "traditional_food": ("ባህላዊ ምግብ", "ምን ምግብ", "traditional food", "local food", "local cuisine"),
    "festival_information": ("በዓል", "ፌስቲቫል", "festival", "festivals"),
    "historical_information": ("ታሪክ", "history", "historical background"),
    "cultural_information": ("ባህል", "ባህላዊ ቅርስ", "ባሕል", "culture", "cultural heritage"),
    "location_information": ("የት ነው", "የት ትገኛለች", "የት ይገኛል", "የት ይገኛሉ", "where is", "where is located", "where is it located", "location of"),
}
def infer_rule(question, extractor):
    text=normalize_text(question)
    extraction=extractor.extract(question,fuzzy=False)
    ids=extraction["entity_ids"]
    if not ids or not set(ids).intersection(PLACES-{"ethiopia"}) or extraction["requires_confirmation"]:
        return None
    # Do not force a tourism answer for clearly technical/unrelated questions
    # just because the name of a place occurs in them.
    if has_any(text,("ፓይዘን","ፓይተን","ፕሮግራሚንግ","ኮድ መጻፍ","python","javascript","programming","program in","write code","coding","machine learning")):
        return None
    strong={intent for intent, cues in CUES.items() if has_any(text,cues)}
    visit=has_any(text,("መጎብኘት","ልጎብኝ","ለመጎብኘት","ጉብኝት","visit","visiting"))
    if has_any(text,("ተስማሚ ጊዜ","ምርጥ ጊዜ","የተሻለ ጊዜ","best time","best season","when to visit","when should i visit")) or (visit and has_any(text,("መቼ","ወቅት","which month","when"))):
        strong.add("best_time_to_visit")
    if has_any(text,("መጓጓዣ","ትራንስፖርት","መሄድ እችላለሁ","እንዴት ልሂድ","እንዴት እሄዳለሁ","እንዴት መድረስ","እንዴት እደርሳለሁ","how do i travel","how can i travel","how do i reach","how to get to","how can i get to","how do i get to","transportation","transport to")):
        strong.add("transportation")
    if has_any(text,("ምን ማድረግ","ምን ልሥራ","what can i do","things to do","tourist activities","activities")):
        strong.add("tourist_activities")
    # "Where are hotels?" is accommodation, not the location of the town.
    if len(strong)>1:
        strong.discard("location_information")
    if "festival_information" in strong:
        strong.discard("best_time_to_visit")
    if len(strong)==1:
        return next(iter(strong))
    if len(strong)>1:
        return None  # conflicting specific requests: defer to ML
    if has_any(text,("መስህብ","መስህቦች","በምን ትታወቃለች","በምን ይታወቃል","በምን ታዋቂ","ምን ልጎብኝ","ምን ልይ","ምን ማየት","ምን ላይ","ምን ምን አለ","የት ልጎብኝ","ምን መጎብኘት","ምን መረጃ አለ","tourist attractions","attractions","what is known for","what is it known for","famous for","known for","what can i see","what to see","what can i visit","places to visit","sights to see")) and len(ids)==1:
        return "tourist_attractions"
    return None


class HybridIntentClassifier(IntentClassifier):
    def __init__(self, *args, extractor=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.extractor=extractor or EntityExtractor()

    def predict(self, question):
        ml=super().predict(question)
        if self.pipeline is None:
            return ml
        rule=infer_rule(question,self.extractor)
        if rule is None or rule==ml.get("intent"):
            return ml
        # Keep the original decision separately; never present an ML score for
        # a rule-based decision, and never claim a calibrated probability.
        return dict(intent=rule,suggested_intent=ml.get("suggested_intent"),
                    uncertain=False,score=None,score_type="rule_not_probability",
                    reason="explicit_destination_and_intent_cue",message=None,
                    rule_intent=rule,model_prediction=ml)


class ExpandedKnowledgeBase(KnowledgeBase):
    """Retain explicit route matching and offer related topics for missing data."""
    def retrieve(self,intent,entity_id=None,*,origin_id=None,exclude_ids=()):
        if intent=="transportation" and entity_id is not None and origin_id is None:
            # Preserve the old route-neutral direct retrieval for Simien.
            general=[r for r in self.records if r["intent"]==intent and r["entity_id"]==entity_id
                     and r["entry_id"] not in exclude_ids and not self.extractor.extract(
                         r.get("canonical_question_am",""),fuzzy=False)["route"]["origin_id"]]
            if len(general)==1:
                return self.format_record(general[0],"exact_entity_intent")
        result=super().retrieve(intent,entity_id,origin_id=origin_id,exclude_ids=exclude_ids)
        if result["retrieval_method"] in {"no_matching_record","route_not_available"} and entity_id:
            topics=sorted({r["intent"] for r in self.records if r["entity_id"]==entity_id
                           and r["record_type"] in {"fact","conditional_guidance"}})
            result["related_topics"]=topics
        return result


class HybridTourismChatbot(TourismChatbot):
    def _finish(self,result,question,extraction,prediction,mechanism,language):
        if (prediction or {}).get("rule_intent") and mechanism=="trained_ml":
            mechanism="explicit_intent_rule"
        return super()._finish(result,question,extraction,prediction,mechanism,language)
