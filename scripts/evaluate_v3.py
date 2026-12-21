"""Compare V2 and V3 using identical, development diagnostic questions.

No model fitting, no threshold tuning, no edits to the old evaluation files.
New direct lookup tests are structural, not independent quality measures.
"""
import csv
import json
import hashlib
from pathlib import Path
import sys
from collections import Counter

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.chatbot import TourismChatbot
from src.entity_extraction import EntityExtractor
from src.intent_classifier import IntentClassifier
from src.retrieval import KnowledgeBase
from src.intent_assistance import ExpandedKnowledgeBase, HybridIntentClassifier, HybridTourismChatbot
from scripts.evaluate_chatbot_v2 import evaluate,summarize

def read(path): return json.loads(path.read_text(encoding="utf-8-sig"))
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def require(condition,message):
    if not condition: raise ValueError(message)
def main():
    v2=ROOT/"data/kb_v2"
    v3=ROOT/"data/kb_v3"
    model=ROOT/"models/intent_classifier.joblib"
    meta=ROOT/"models/model_metadata.json"
    before={str(p):sha(p) for p in (model,meta,v2/"knowledge_base.json",v3/"knowledge_base.json")}
    original=read(v2/"knowledge_base.json")
    expanded=read(v3/"knowledge_base.json")
    lookup={r["entry_id"]:r for r in expanded}
    require(len(expanded)==len(lookup),"Duplicate record IDs")
    require(all(lookup.get(r["entry_id"])==r for r in original),"The original V2 entries changed")
    with (v3/"sources.csv").open(encoding="utf-8-sig",newline="") as f:
        sources={r["source_id"]:r for r in csv.DictReader(f)}
    counts=Counter(s.strip() for r in expanded for s in r["source_ids"].split(";") if s.strip())
    require(set(counts)<=set(sources),"Missing source reference")
    require(all(int(r["record_count"])==counts[s] for s,r in sources.items()),"Source counts do not match")
    ex=EntityExtractor()
    require(all(r["entity_id"] in ex.aliases or r["entity_id"]=="general" for r in expanded),"Unknown entity")
    classifier=IntentClassifier(model,meta)
    assisted=HybridIntentClassifier(model,meta,extractor=ex)
    require(classifier.pipeline is not None and assisted.pipeline is not None,"Model did not load")
    old_kb=KnowledgeBase(path=v2/"knowledge_base.json",extractor=ex)
    new_kb=ExpandedKnowledgeBase(path=v3/"knowledge_base.json",extractor=ex)
    new_cases=read(v3/"new_retrieval_cases.json")["cases"]
    direct=[]
    for c in new_cases:
        r=new_kb.retrieve(c["intent"],c["entity"],origin_id=c.get("origin"))
        direct.append(dict(id=c["id"],expected_entry=c["entry"],actual_entry=r["entry_id"],expected_status=c["status"],actual_status=r["status"],passed=r["entry_id"]==c["entry"] and r["status"]==c["status"]))
    # Explicit development examples, including observed weaknesses. New facts
    # intentionally change some V2 expected fallback outcomes.
    probe=read(v3/"development_probes.json")["cases"]
    bots={"v2_svm_baseline":TourismChatbot(classifier=classifier,extractor=ex,knowledge_base=old_kb),
          "v3_kb_only":TourismChatbot(classifier=classifier,extractor=ex,knowledge_base=new_kb),
          "v3_hybrid":HybridTourismChatbot(classifier=assisted,extractor=ex,knowledge_base=new_kb)}
    rows=[]
    for name,bot in bots.items():
        for c in probe:
            bot.reset()
            r=bot.respond(c["question"])
            p=r.get("prediction") or {}
            actual_intent=p.get("intent") or r.get("intent")
            entities=r["extracted_entities"]["entity_ids"]
            if c.get("out_of_scope"):
                ok=not r["is_factual"] and r["status"] in {"fallback","clarification","dialogue"}
                intent_ok=None
            else:
                intent_ok=actual_intent==c["intent"]
                ok=bool(intent_ok and set(c["entities"])==set(entities) and r["entry_id"] in c["entries"] and r["status"] in c["statuses"])
            rows.append(dict(version=name,id=c["id"],question=c["question"],expected_intent=c.get("intent"),actual_intent=actual_intent,
                expected_entries=";".join(str(x) for x in c.get("entries",[])),entry=r["entry_id"],status=r["status"],
                intent_match=intent_ok,mechanism=r["intent_mechanism"],source=r.get("source_url"),passed=ok,answer_am=r["answer_am"]))
    # Reuse frozen older conversations as a regression check. A mismatch may
    # indicate a welcomed change in coverage, not necessarily a regression.
    frozen=[]
    for fname,group in (("chatbot_cases.json","original"),("submission_smoke_cases.json","supplemental")):
        frozen.extend(dict(c,group=group) for c in read(ROOT/"evaluation"/fname)["cases"])
    for c in read(v2/"new_retrieval_cases.json")["cases"]:
        frozen.append({"id":c["id"],"group":"v2_kb_questions","turns":[{"question":c["question"],"language":"amharic",
            "intent":c["intent"],"entities":[c["entity"]],"entries":[c["entry"]],"statuses":[c["status"]]}]})
    regress={}
    all_reg=[]
    for name,bot in bots.items():
        rr=evaluate(frozen,bot,name)
        regress[name]=summarize(rr)
        all_reg.extend(rr)
    require(all(sha(Path(p))==h for p,h in before.items()),"Model/KB bytes changed during evaluation")
    def stat(rr):
        return dict(passed=sum(r["passed"] for r in rr),total=len(rr),percent=round(100*sum(r["passed"] for r in rr)/len(rr),2))
    summary={"scope":"Development probes, including known errors; not independent accuracy. Original classifier metrics remain unchanged. Factual accuracy and Amharic review are separate.",
             "structure":read(v3/"upgrade_summary.json"),
             "new_direct_retrieval":stat(direct),
             "direct_failures":[r for r in direct if not r["passed"]],
             "development_probes":{name:stat([r for r in rows if r["version"]==name]) for name in bots},
             "hybrid_rule_usage":sum(r["mechanism"]=="explicit_intent_rule" for r in rows if r["version"]=="v3_hybrid"),
             "frozen_diagnostics":{name:stat([dict(passed=r["all_required"]) for r in all_reg if r["version"]==name]) for name in bots},
             "frozen_breakdown":regress,"model_retrained":False,"tuned_on_test":False,"model_unchanged":True,
             "new_amharic_human_review_completed":False}
    out=ROOT/"data/processed"
    out.mkdir(exist_ok=True)
    (out/"chatbot_v3_summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    def write_rows(name,rr):
        with (out/name).open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(rr[0]))
            w.writeheader();w.writerows({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()} for r in rr)
    write_rows("chatbot_v3_direct_retrieval.csv",direct)
    write_rows("chatbot_v3_probe_results.csv",rows)
    write_rows("chatbot_v3_frozen_diagnostics.csv",all_reg)
    headline={k:v for k,v in summary.items() if k!="frozen_breakdown"}
    print(json.dumps(headline,ensure_ascii=False,indent=2))
    print("Detailed results in data/processed/chatbot_v3_*.csv")
if __name__=="__main__":
    main()
