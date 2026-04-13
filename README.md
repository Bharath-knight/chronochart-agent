# ChronoChart Agent (MVP)

ChronoChart Agent is a minimal email-loop AI agent that takes a messy clinical note and replies with:

- a structured medication timeline
- key flags
- a short clinical summary

This repo is intentionally hackathon-minimal:

- no web UI
- no database
- no auth
- no multi-user system

## Folder structure

```
chronochart-agent/
  app/
    config.py
    extractor.py
    formatter.py
    inkbox_agent.py
    models.py
  scripts/
    test_local.py
    demo_send_reply.py
    poll_inbox.py
  .env.example
  requirements.txt
  README.md
```

## Setup

Create a virtual environment and install dependencies:

```bash
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

Create `.env` from `.env.example` and set:

- `OPENAI_API_KEY`
- optionally `OPENAI_MODEL` (default: `gpt-4o-mini`)

## Run locally (no email)

```bash
python -m scripts.test_local
```

This runs a single hardcoded demo note through:

incoming note text → LLM extraction → schema validation → formatting

## Demo send (full loop + Inkbox)

Requires `OPENAI_API_KEY`, `INKBOX_API_KEY`, and `DEMO_TO_EMAIL` (recipient of the structured reply):

```bash
python -m scripts.demo_send_reply
```

Print-only rehearsal (no Inkbox):

```bash
python -m scripts.demo_send_reply --simulate
```

## Live email demo (you → agent → reply)

Best story for a demo: you **send a real email to the agent’s Inkbox address**, and it **replies** with the structured analysis.

1. Set `OPENAI_API_KEY` and `INKBOX_API_KEY` in `.env`.
2. Run a watcher (prints the agent inbox address once):

   ```bash
   python -m scripts.poll_inbox --watch 15
   ```

3. From your own email, send a clinical note **to** the printed address (e.g. `…@inkboxmail.com`).
4. Within the poll interval, the script picks up the unread inbound message, runs extraction, sends a **threaded** reply, and marks the message read.

One-shot (no loop):

```bash
python -m scripts.poll_inbox
```

**Two emails / “memory” (no hosted DB):** Use **Reply** in the same conversation so Inkbox assigns a stable **`thread_id`**. After each reply, the app saves the latest **structured ChronoChart JSON** under **`.chronochart_cache/<thread_id>.json`** (gitignored). The **next** message in that thread loads that file and asks the model to **merge the addendum onto the saved timeline**, so the second email can show a full **1–6** list after the first showed **1–5**. If the cache file is missing, it falls back to merging earlier **user** email text from the thread only.

Optional: set `OPENAI_MAX_COMPLETION_TOKENS` in `.env` only if you ever see **truncated JSON** from the model (uncommon for a 2-email demo).

## Inkbox integration

`app/inkbox_agent.py` uses the Inkbox SDK: identity + mailbox, outbound `send_email`, and `poll_unread_inbound_and_reply_once()` for the inbound loop (unread inbound → OpenAI → reply with `in_reply_to_message_id` → mark read).

