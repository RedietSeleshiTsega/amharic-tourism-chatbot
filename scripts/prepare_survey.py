"""Prepare the local survey with timestamp validation and explicit consent."""

import argparse
import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.survey_preparation import prepare_survey
from src.survey_reporting import create_figures, write_private_demographic_summary, write_report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Local raw CSV (default: data/raw/survey, then data/survey)")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--private-dir", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    result = prepare_survey(PROJECT_ROOT, input_path=args.input, output_dir=args.output_dir,
                            private_dir=args.private_dir, seed=args.seed)
    private_dir = args.private_dir or PROJECT_ROOT / "data/raw/survey"
    write_private_demographic_summary(result, private_dir)
    create_figures(result, result["output_dir"], private_dir)
    write_report(result, PROJECT_ROOT / "docs/survey_data_report.md")
    # Aggregate counts only: never print raw responses, timestamps or demographics.
    print(json.dumps(result["summary"], ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
