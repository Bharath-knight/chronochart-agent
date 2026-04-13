from __future__ import annotations

import argparse
import os
import sys

from dotenv import load_dotenv

from app.inkbox_agent import IncomingEmail, SimulatedInkboxClient, send_reply_for_incoming_email


SAMPLE_SENDER_EMAIL = "demo.user@example.com"
SAMPLE_NOTE_TEXT = """Patient is a 27-year-old male with schizophrenia presenting for follow-up. Previously trialed risperidone 2 mg nightly for about 6 weeks but stopped due to daytime sedation and emotional blunting. He was then switched to aripiprazole 10 mg daily, later increased to 15 mg, with partial improvement in paranoia though adherence became inconsistent over the past month. Patient missed several doses while traveling and reported return of auditory hallucinations. Earlier chart also mentions a brief sertraline trial during college for anxiety, discontinued after two weeks because of nausea. Currently taking olanzapine 5 mg nightly started last week and tolerating it so far."""


def main() -> int:
    p = argparse.ArgumentParser(
        description="Run ChronoChart extraction and send the reply (Inkbox by default).",
    )
    p.add_argument(
        "--simulate",
        action="store_true",
        help="Print the reply instead of sending via Inkbox (no INKBOX_API_KEY needed).",
    )
    args = p.parse_args()
    load_dotenv()

    simulate = args.simulate
    inkbox_key = (os.getenv("INKBOX_API_KEY") or "").strip()

    if not simulate and not inkbox_key:
        print(
            "[error] INKBOX_API_KEY is not set. Add it to .env for real sends, or run with --simulate.",
            file=sys.stderr,
        )
        return 1

    to_email = (os.getenv("DEMO_TO_EMAIL") or "").strip()
    if not to_email:
        if simulate:
            print("[warn] DEMO_TO_EMAIL not set; simulating send to sample address.")
            to_email = SAMPLE_SENDER_EMAIL
        else:
            print(
                "[error] DEMO_TO_EMAIL is not set. Set it in .env to the inbox that should receive the ChronoChart reply.",
                file=sys.stderr,
            )
            return 1

    incoming = IncomingEmail(
        sender_email=to_email,
        subject="(Demo) Messy clinical note",
        body_text=SAMPLE_NOTE_TEXT,
    )

    client = SimulatedInkboxClient() if simulate else None
    try:
        send_reply_for_incoming_email(incoming, client=client)
    except Exception as e:
        print(f"[error] demo send failed: {e}", file=sys.stderr)
        return 1

    if not simulate:
        print("[ok] Reply sent via Inkbox.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
