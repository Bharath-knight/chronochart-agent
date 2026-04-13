from __future__ import annotations

import os
import sys

from dotenv import load_dotenv


def main() -> int:
    load_dotenv()

    api_key = os.getenv("INKBOX_API_KEY") or ""
    to_email = os.getenv("DEMO_TO_EMAIL") or ""

    if not api_key:
        print("[error] INKBOX_API_KEY is not set in .env", file=sys.stderr)
        return 1
    if not to_email:
        print("[error] DEMO_TO_EMAIL is not set in .env (where should the test email go?)", file=sys.stderr)
        return 1

    try:
        from inkbox import Inkbox
        from inkbox.exceptions import InkboxAPIError
    except Exception as e:
        print(f"[error] Inkbox SDK import failed: {e}", file=sys.stderr)
        print("Install it with: pip install inkbox", file=sys.stderr)
        return 1

    handle = "chronochart-agent"
    with Inkbox(api_key=api_key) as inkbox:
        try:
            identity = inkbox.create_identity(handle)
        except InkboxAPIError as e:
            if e.status_code != 409:
                raise
            identity = inkbox.get_identity(handle)
        if identity.mailbox is None:
            identity.create_mailbox()
        identity.send_email(
            to=[to_email],
            subject="ChronoChart Agent: Inkbox smoke test",
            body_text="Inkbox identity created and outbound email send works.",
        )

    print("[ok] Sent Inkbox smoke test email.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

