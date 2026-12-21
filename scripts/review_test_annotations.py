"""Prepare a blind CSV or collect explicit human actions in the terminal."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.human_evaluation import prepare_review, review_interactively


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review",action="store_true")
    parser.add_argument("--reviewer",default="")
    parser.add_argument("--review-file",type=Path)
    args=parser.parse_args()
    if args.review:
        if not args.reviewer.strip(): parser.error("--review requires your --reviewer name or initials")
        frame=review_interactively(ROOT,args.reviewer,args.review_file)
    else:
        frame,path=prepare_review(ROOT,args.review_file)
        print("Blind CSV:",path)
    print(frame.review_status.value_counts().to_string())
    print("No predictions are displayed and no review is inferred automatically.")


if __name__=="__main__": main()
