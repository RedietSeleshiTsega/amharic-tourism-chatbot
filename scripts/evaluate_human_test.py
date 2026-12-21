"""Evaluate completed human labels with the existing frozen model; never fit."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.human_evaluation import evaluate_human_reviews


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-file",type=Path)
    parser.add_argument("--output-dir",type=Path)
    args=parser.parse_args()
    result=evaluate_human_reviews(ROOT,args.review_file,args.output_dir)
    print(json.dumps({k:result[k] for k in ("status","review_counts","human_metrics_status","human_metrics","scenario_provisional_metrics","retrained","tuned_on_test")},indent=2))


if __name__=="__main__": main()
