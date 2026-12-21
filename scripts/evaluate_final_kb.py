"""Targeted checks of final answer inventory; not independent model or answer accuracy."""
import csv, hashlib, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.entity_extraction import EntityExtractor
from src.intent_assistance import ExpandedKnowledgeBase, HybridIntentClassifier, HybridTourismChatbot

def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    directory=ROOT/"data/kb_final"
    summary=read(directory/"upgrade_summary.json")
    changes=read(directory/"change_log.json")
    model=ROOT/"models/intent_classifier.joblib"
    meta=ROOT/"models/model_metadata.json"
    before={str(p):sha(p) for p in (model,meta,ROOT/"data/kb_v3/knowledge_base.json",directory/"knowledge_base.json")}
    if before[str(model)] != summary["model_sha256"] or before[str(meta)] != summary["metadata_sha256"]:
        raise ValueError("The frozen model or metadata changed. Do not compare as the same model.")
    ex=EntityExtractor()
    kb=ExpandedKnowledgeBase(path=directory/"knowledge_base.json",extractor=ex)
    old=ExpandedKnowledgeBase(path=ROOT/"data/kb_v3/knowledge_base.json",extractor=ex)
    classifier=HybridIntentClassifier(model,meta,extractor=ex)
    if classifier.pipeline is None:
        raise RuntimeError("Model could not be loaded")
    bots={"v3":HybridTourismChatbot(classifier=classifier,extractor=ex,knowledge_base=old),
          "final":HybridTourismChatbot(classifier=classifier,extractor=ex,knowledge_base=kb)}
    results=[]
    for c in changes:
        question=c["canonical_question_am"]
        origin=ex.extract(question,fuzzy=False)["route"]["origin_id"] if c["intent"]=="transportation" else None
        expected="answer" if c["record_type"] in ("fact","conditional_guidance") else c["record_type"]
        direct=kb.retrieve(c["intent"],c["entity_id"],origin_id=origin)
        results.append(dict(stage="direct",version="final",question=question,
            expected_entry=c["entry_id"],actual_entry=direct["entry_id"],expected_status=expected,
            actual_status=direct["status"],passed=direct["entry_id"]==c["entry_id"] and direct["status"]==expected,
            answer_am=direct["answer_am"]))
        for version,bot in bots.items():
            bot.reset()
            result=bot.respond(question)
            results.append(dict(stage="chat_development",version=version,question=question,
                expected_entry=c["entry_id"],actual_entry=result["entry_id"],expected_status=expected,
                actual_status=result["status"],passed=result["entry_id"]==c["entry_id"] and result["status"]==expected,
                answer_am=result["answer_am"]))
    def counts(stage,version):
        rows=[r for r in results if r["stage"]==stage and r["version"]==version]
        return {"passed":sum(r["passed"] for r in rows),"total":len(rows)}
    assert all(sha(Path(p))==v for p,v in before.items())
    report={"scope":"Targeted checks of edited and added entries, including canonical questions; not independent classifier accuracy or factual/Amharic assessment.",
            "structure":summary,"direct":counts("direct","final"),
            "chat_development":{"v3":counts("chat_development","v3"),"final":counts("chat_development","final")},
            "direct_failures":[r for r in results if r["stage"]=="direct" and not r["passed"]],
            "model_unchanged":True,"model_retrained":False,"human_answer_review_completed":False}
    out=ROOT/"data/processed"
    out.mkdir(exist_ok=True)
    (out/"chatbot_final_kb_summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    with (out/"chatbot_final_kb_checks.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(results[0]));writer.writeheader();writer.writerows(results)
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__":
    main()
