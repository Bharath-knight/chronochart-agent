"""
Live demo: run this, then send a clinical note to the printed agent @inkboxmail.com address.
The agent polls unread inbound mail, extracts with OpenAI, and replies in-thread.
"""

from __future__ import annotations

import argparse
import sys
import time

from dotenv import load_dotenv

from app.inkbox_agent import InkboxIntegrationError, poll_unread_inbound_and_reply_once


def main() -> int:
    p = argparse.ArgumentParser(
        description="Poll ChronoChart agent Inkbox inbox and reply to unread clinical notes.",
    )
    p.add_argument(
        "--watch",
        type=int,
        metavar="SECONDS",
        default=0,
        help="Poll every SECONDS (e.g. 15). Default: run once and exit.",
    )
    args = p.parse_args()
    load_dotenv()

    try:
        if args.watch > 0:
            print(f"Polling every {args.watch}s — send mail to the agent inbox below. Ctrl+C to stop.\n")
            first = True
            while True:
                n = poll_unread_inbound_and_reply_once(show_mailbox=first)
                first = False
                if n:
                    print(f"Processed {n} message(s).\n")
                time.sleep(args.watch)
        else:
            n = poll_unread_inbound_and_reply_once(show_mailbox=True)
            if n == 0:
                print("No unread inbound messages with a plain-text body.")
            else:
                print(f"Processed {n} message(s).")
    except InkboxIntegrationError as e:
        print(f"[error] {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
