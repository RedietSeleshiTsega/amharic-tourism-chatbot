"""Check the optional expanded KB independently of the trained classifier."""
from pathlib import Path
from collections import Counter
import csv
import json
import hashlib
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
D = ROOT / "data/kb_v2"

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def check_data(baseline, candidate, csv_rows, sources, changes, new_cases, summary):
    old = {r["entry_id"]: r for r in baseline}
    new = {r["entry_id"]: r for r in candidate}
    assert len(new) == len(candidate), "Duplicate entry IDs"
    assert set(old) <= set(new), "Old record missing"
    assert len({(r["entity_id"], r["intent"]) for r in candidate}) == len(candidate), "Duplicate lookup keys"
    assert len(candidate) == summary["candidate_records"]
    assert all((new[i]["entity_id"], new[i]["intent"], new[i]["record_type"]) ==
               (r["entity_id"], r["intent"], r["record_type"]) for i,r in old.items())
    assert len(csv_rows) == len(candidate)
    for a,b in zip(candidate,csv_rows):
        assert a.keys() == b.keys()
        assert all(str(v).lower() == b[k].lower() if isinstance(v,bool) else str(v) == b[k]
                   for k,v in a.items()), a["entry_id"]
    registry = {s["source_id"]: s for s in sources}
    assert len(registry) == len(sources)
    counts = Counter(s for r in candidate for s in r["source_ids"].split(";") if s)
    assert set(counts) <= set(registry)
    assert all(int(v["record_count"]) == counts[k] for k,v in registry.items())
    changed = {r["entry_id"] for r in changes}
    assert changed == {i for i in new if i not in old or new[i] != old[i]}
    for id in changed:
        r = new[id]
        primary = registry[r["source_ids"].split(";")[0]]
        assert primary["source_url"] == r["source_url"] and primary["source_name"] == r["source_name"]
        assert r["record_type"] == "fact" and r["answer_am"] and r["answer_en"]
    assert {c["entry"] for c in new_cases} == set(new)-set(old)
    return {"records":len(candidate), "facts":sum(r["record_type"]=="fact" for r in candidate),
            "sources":len(registry), "changed_records":len(changed)}

def check_retrieval(kb, cases):
    failures=[]
    for c in cases:
        result=kb.retrieve(c["intent"], c.get("entity"), origin_id=c.get("origin"))
        expected={"entry_id":c["entry"], "status":c["status"]}
        if "method" in c: expected["retrieval_method"]=c["method"]
        if "requires_update" in c: expected["requires_update"]=c["requires_update"]
        for key,value in expected.items():
            if result.get(key) != value: failures.append(f"{c['id']}: {key}: expected {value!r}, got {result.get(key)!r}")
    assert not failures, "\n".join(failures)
    return len(cases)

def main():
    from src.entity_extraction import EntityExtractor
    from src.retrieval import KnowledgeBase
    baseline_path=ROOT/"data/knowledge_base.json"
    summary=read_json(D/"upgrade_summary.json")
    baseline=read_json(baseline_path)
    candidate=read_json(D/"knowledge_base.json")
    new_cases=read_json(D/"new_retrieval_cases.json")["cases"]
    if hashlib.sha256(baseline_path.read_bytes()).hexdigest()!=summary["source_baseline_sha256"]:
        print("WARNING: Baseline bytes differ from the uploaded original. Do not replace your existing data.")
    print("Structure:", check_data(baseline,candidate,read_csv(D/"knowledge_base.csv"),read_csv(D/"sources.csv"),read_csv(D/"change_log.csv"),new_cases,summary))
    extractor=EntityExtractor()
    intents=read_json(ROOT/"data/intents.json")
    assert all(r["entity_id"] in extractor.aliases or r["entity_id"]=="general" for r in candidate), "Unsupported entity"
    assert all(r["intent"] in intents for r in candidate), "Unsupported intent"
    kb=KnowledgeBase(path=D/"knowledge_base.json",extractor=extractor)
    cases_path=ROOT/"evaluation/retrieval_cases.json"
    if cases_path.exists():
        old_cases=read_json(cases_path)["cases"]
        print(f"Existing direct-retrieval tests: {check_retrieval(kb,old_cases)}/{len(old_cases)} passed")
    else:
        print("Existing test file missing; old retrieval cases not run.")
    print(f"New direct-retrieval tests: {check_retrieval(kb,new_cases)}/{len(new_cases)} passed")
    print("KB checks passed. These checks do NOT evaluate model accuracy or independently validate answer facts or Amharic.")

if __name__ == "__main__":
    main()
