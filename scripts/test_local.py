from __future__ import annotations

import json
import sys

from dotenv import load_dotenv

from app.extractor import ExtractionError, extract_medication_timeline
from app.formatter import format_result_email


DEMO_NOTE = """Patient is a 27-year-old male with schizophrenia presenting for follow-up. Previously trialed risperidone 2 mg nightly for about 6 weeks but stopped due to daytime sedation and emotional blunting. He was then switched to aripiprazole 10 mg daily, later increased to 15 mg, with partial improvement in paranoia though adherence became inconsistent over the past month. Patient missed several doses while traveling and reported return of auditory hallucinations. Earlier chart also mentions a brief sertraline trial during college for anxiety, discontinued after two weeks because of nausea. Currently taking olanzapine 5 mg nightly started last week and tolerating it so far."""


def main() -> int:
    load_dotenv()
    try:
        result = extract_medication_timeline(DEMO_NOTE)
    except ExtractionError as e:
        print(f"[error] extraction failed: {e}", file=sys.stderr)
        return 1

    print("=== RAW STRUCTURED RESULT ===")
    print(json.dumps(result.model_dump(), indent=2))
    print("")

    print("=== FORMATTED EMAIL OUTPUT ===")
    print(format_result_email(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

