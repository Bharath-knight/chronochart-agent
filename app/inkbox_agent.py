from __future__ import annotations

import re
from dataclasses import dataclass
from email.utils import parseaddr

from app.config import load_settings
from app.extractor import extract_medication_timeline
from app.formatter import format_result_email


class InkboxIntegrationError(RuntimeError):
    pass


_DEFAULT_HANDLE = "chronochart-agent"


def _get_or_create_identity(inkbox: object, handle: str) -> object:
    from inkbox.exceptions import InkboxAPIError  # type: ignore

    create_identity = getattr(inkbox, "create_identity", None)
    get_identity = getattr(inkbox, "get_identity", None)
    if not callable(create_identity) or not callable(get_identity):
        raise InkboxIntegrationError(
            "Inkbox SDK did not expose create_identity/get_identity as expected."
        )
    try:
        return create_identity(handle)
    except InkboxAPIError as e:
        if e.status_code != 409:
            raise
        return get_identity(handle)


def _ensure_mailbox(identity: object) -> None:
    mailbox = getattr(identity, "mailbox", None)
    if mailbox is None:
        create_mailbox = getattr(identity, "create_mailbox", None)
        if not callable(create_mailbox):
            raise InkboxIntegrationError(
                "Identity has no mailbox and create_mailbox is unavailable."
            )
        create_mailbox()


@dataclass(frozen=True)
class IncomingEmail:
    sender_email: str
    subject: str
    body_text: str


class InkboxClientLike:
    """
    Minimal interface we rely on.

    If you install the official Inkbox SDK later, swap this with the real client.
    """

    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        body_text: str,
        in_reply_to_message_id: str | None = None,
    ) -> None:  # pragma: no cover
        raise NotImplementedError


def _build_client() -> InkboxClientLike:
    """
    Build a minimal Inkbox client wrapper using env vars:
    - INKBOX_API_KEY (required)
    - INKBOX_IDENTITY_ID (optional agent handle; default chronochart-agent)
    """
    settings = load_settings()
    if not settings.inkbox_api_key:
        raise InkboxIntegrationError("INKBOX_API_KEY is not set.")

    try:
        from inkbox import Inkbox  # type: ignore
    except Exception as e:  # pragma: no cover
        raise InkboxIntegrationError(
            "Inkbox SDK not installed. Run: pip install -r requirements.txt"
        ) from e

    class _InkboxWrapper(InkboxClientLike):
        def __init__(self, api_key: str, agent_handle: str | None):
            self._api_key = api_key
            self._handle = agent_handle or _DEFAULT_HANDLE

        def send_email(
            self,
            *,
            to_email: str,
            subject: str,
            body_text: str,
            in_reply_to_message_id: str | None = None,
        ) -> None:
            with Inkbox(api_key=self._api_key) as inkbox:
                identity = _get_or_create_identity(inkbox, self._handle)
                _ensure_mailbox(identity)
                identity.send_email(
                    to=[to_email],
                    subject=subject,
                    body_text=body_text,
                    in_reply_to_message_id=in_reply_to_message_id,
                )

    return _InkboxWrapper(settings.inkbox_api_key, settings.inkbox_identity_id)


def process_incoming_email(
    incoming: IncomingEmail,
    *,
    prior_thread_context: str | None = None,
    prior_thread_message_count: int = 0,
    thread_id_str: str | None = None,
) -> tuple[str, str, bool]:
    """
    Returns (reply_subject, reply_body_text, used_saved_timeline_merge).

    When ``thread_id_str`` is set, the last ChronoChart JSON for that thread is
    loaded from disk so a follow-up addendum merges onto the prior timeline
    (e.g. first reply 1–5, second reply 1–6).
    """
    from app.thread_cache import load_cached_result, save_cached_result

    cached = load_cached_result(thread_id_str)
    used_timeline_cache = cached is not None

    if used_timeline_cache:
        result = extract_medication_timeline(
            incoming.body_text,
            previous_result=cached,
        )
    else:
        result = extract_medication_timeline(
            incoming.body_text,
            prior_thread_context=prior_thread_context,
        )

    body = format_result_email(result)
    n = len(result.medication_events)
    med_inventory = (
        f"Medications in this timeline ({n}): {', '.join(e.medication_name for e in result.medication_events)}\n\n"
        if n
        else ""
    )

    if used_timeline_cache:
        body = (
            "(Thread: merged your new message onto the **saved ChronoChart timeline** for this conversation — "
            f"full list below is numbered 1–{n}.)\n"
            f"{med_inventory}"
            + body
        )
    elif prior_thread_message_count > 0:
        if n:
            inventory = f"Medications in this merged timeline ({n}): {', '.join(e.medication_name for e in result.medication_events)}\n"
        else:
            inventory = "Medications in this merged timeline (0): (none extracted)\n"
        hint = (
            f"The detailed sections below list each entry (1 through {n}). "
            'If your mail app jumps to the bottom, scroll up to "Medication Timeline" for item 1.\n\n'
        ) if n else "\n"
        body = (
            f"(Thread: merged {prior_thread_message_count} earlier inbound message(s) "
            "from this conversation with your latest note.)\n"
            f"{inventory}\n"
            + hint
            + body
        )

    save_cached_result(thread_id_str, result)

    reply_subject = "ChronoChart Analysis: Medication Timeline"
    return reply_subject, body, used_timeline_cache


def send_reply_for_incoming_email(
    incoming: IncomingEmail,
    *,
    client: InkboxClientLike | None = None,
    in_reply_to_message_id: str | None = None,
    prior_thread_context: str | None = None,
    prior_thread_message_count: int = 0,
    thread_id_str: str | None = None,
) -> None:
    if client is None:
        client = _build_client()

    reply_subject, reply_body, _used_cache = process_incoming_email(
        incoming,
        prior_thread_context=prior_thread_context,
        prior_thread_message_count=prior_thread_message_count,
        thread_id_str=thread_id_str,
    )
    client.send_email(
        to_email=incoming.sender_email,
        subject=reply_subject,
        body_text=reply_body,
        in_reply_to_message_id=in_reply_to_message_id,
    )


_MAX_PRIOR_THREAD_MESSAGES = 8
_MAX_PRIOR_THREAD_CHARS = 48_000
_MAX_PRIOR_ONE_MESSAGE_CHARS = 12_000


def _prior_thread_context_from_identity(
    identity: object,
    *,
    thread_id: object,
    current_id: object,
    agent_email: str,
) -> tuple[str, int]:
    """Plain-text bodies from earlier messages in the same thread (excludes agent replies).

    Returns (context_string, number_of_user_messages_included).
    """
    if thread_id is None:
        return "", 0
    get_thread = getattr(identity, "get_thread", None)
    if not callable(get_thread):
        return "", 0
    try:
        thread = get_thread(str(thread_id))
    except Exception:
        return "", 0

    prior: list[object] = []
    for m in thread.messages:
        if getattr(m, "id", None) == current_id:
            break
        prior.append(m)
    if not prior:
        return "", 0

    tail = prior[-_MAX_PRIOR_THREAD_MESSAGES:]
    agent_lower = agent_email.lower()
    parts: list[str] = []
    total = 0

    for m in tail:
        try:
            d = identity.get_message(m.id)
        except Exception:
            continue
        body = _plain_body_from_message(d)
        if not body:
            continue
        _n, addr = parseaddr(d.from_address)
        sender = (addr or "").strip() or (d.from_address or "").strip()
        if sender.lower() == agent_lower:
            continue
        if len(body) > _MAX_PRIOR_ONE_MESSAGE_CHARS:
            body = body[:_MAX_PRIOR_ONE_MESSAGE_CHARS] + "\n[truncated]"
        subj = (getattr(d, "subject", None) or "").strip() or "no subject"
        block = f"[From {sender} — {subj}]\n{body}"
        if total + len(block) > _MAX_PRIOR_THREAD_CHARS:
            break
        parts.append(block)
        total += len(block)

    if not parts:
        return "", 0
    text = (
        "Earlier messages in this email thread (same case). "
        "Use as context; merge medication history with the latest message below.\n\n"
        + "\n\n---\n\n".join(parts)
    )
    return text, len(parts)


def _plain_body_from_message(detail: object) -> str:
    t = (getattr(detail, "body_text", None) or "").strip()
    if t:
        return t
    html = (getattr(detail, "body_html", None) or "").strip()
    if not html:
        return ""
    text = re.sub(r"<[^>]+>", " ", html)
    return " ".join(text.split())


def poll_unread_inbound_and_reply_once(*, show_mailbox: bool = True) -> int:
    """
    Poll the agent's Inkbox mailbox once: for each unread inbound message with a
    plain-text body, run ChronoChart extraction and reply (threaded), then mark read.

    Returns the number of messages processed.
    """
    from inkbox import Inkbox  # type: ignore
    from inkbox.mail.types import MessageDirection  # type: ignore

    settings = load_settings()
    if not settings.inkbox_api_key:
        raise InkboxIntegrationError("INKBOX_API_KEY is not set.")

    handle = settings.inkbox_identity_id or _DEFAULT_HANDLE
    count = 0

    with Inkbox(api_key=settings.inkbox_api_key) as inkbox:
        identity = _get_or_create_identity(inkbox, handle)
        _ensure_mailbox(identity)
        agent_email = (identity.email_address or "").strip()
        if not agent_email:
            raise InkboxIntegrationError("Identity has no email address after mailbox setup.")
        if show_mailbox:
            print(f"ChronoChart agent inbox: {agent_email}")

        for msg in identity.iter_unread_emails(direction=MessageDirection.INBOUND):
            detail = identity.get_message(msg.id)
            body = _plain_body_from_message(detail)
            if not body:
                continue

            _name, sender_addr = parseaddr(detail.from_address)
            sender = (sender_addr or "").strip() or (detail.from_address or "").strip()
            if not sender:
                continue
            if sender.lower() == agent_email.lower():
                continue

            incoming = IncomingEmail(
                sender_email=sender,
                subject=(detail.subject or "").strip() or "(no subject)",
                body_text=body,
            )
            prior_text, prior_n = _prior_thread_context_from_identity(
                identity,
                thread_id=detail.thread_id,
                current_id=detail.id,
                agent_email=agent_email,
            )
            tid = str(detail.thread_id) if detail.thread_id else None
            reply_subject, reply_body, used_cache_merge = process_incoming_email(
                incoming,
                prior_thread_context=prior_text or None,
                prior_thread_message_count=prior_n,
                thread_id_str=tid,
            )
            identity.send_email(
                to=[sender],
                subject=reply_subject,
                body_text=reply_body,
                in_reply_to_message_id=detail.message_id,
            )
            identity.mark_emails_read([str(msg.id)])
            count += 1
            subj_preview = incoming.subject[:70] + ("…" if len(incoming.subject) > 70 else "")
            print(
                f"Replied to {sender} — {subj_preview} "
                f"(thread_id={detail.thread_id}, prior_user_msgs={prior_n}, "
                f"saved_timeline_merge={'yes' if used_cache_merge else 'no'})"
            )

    return count


def send_test_email(*, to_email: str, subject: str = "ChronoChart Agent test", body_text: str = "Test message") -> None:
    """
    Helper for quickly verifying Inkbox sending works once wired.
    """
    _ = load_settings()
    client = _build_client()
    client.send_email(to_email=to_email, subject=subject, body_text=body_text)


def _simulate_print_send_email(
    *,
    to_email: str,
    subject: str,
    body_text: str,
    in_reply_to_message_id: str | None = None,
) -> None:
    """
    Useful for demoing the loop without Inkbox wired.
    """
    print("=== SIMULATED SEND (Inkbox not configured) ===")
    print(f"TO: {to_email}")
    print(f"SUBJECT: {subject}")
    if in_reply_to_message_id:
        print(f"IN_REPLY_TO: {in_reply_to_message_id}")
    print("")
    print(body_text)


class SimulatedInkboxClient(InkboxClientLike):
    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        body_text: str,
        in_reply_to_message_id: str | None = None,
    ) -> None:
        _simulate_print_send_email(
            to_email=to_email,
            subject=subject,
            body_text=body_text,
            in_reply_to_message_id=in_reply_to_message_id,
        )
