"""E-Mails (.eml / RFC822) in sauberen Text zerlegen: Kopfzeilen + Haupttext, ohne Base64-Anhänge und HTML-Markup."""
import email, email.policy, re
from html import unescape


def _html_zu_text(h):
    h = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h[1-6])>", "\n", h)
    return unescape(re.sub(r"<[^>]+>", " ", h))


def parse(raw):
    """Liefert dict mit von, an, datum, betreff, message_id, text und anhaenge [(dateiname, inhalt, ist_inline)]."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    body = msg.get_body(preferencelist=("plain", "html"))
    text = ""
    if body is not None:
        try:
            text = body.get_content()
        except (LookupError, ValueError):
            text = body.get_payload(decode=True).decode("utf-8", "replace")
        if body.get_content_type() == "text/html":
            text = _html_zu_text(text)
    anhaenge = []
    for part in msg.iter_attachments():
        try:
            inhalt = part.get_payload(decode=True) or b""
        except (LookupError, ValueError):
            continue
        anhaenge.append((part.get_filename() or "", inhalt, part.get_content_disposition() == "inline"))
    h = lambda k: str(msg.get(k, "") or "")
    text = re.sub(r"[ \t\xa0]+", " ", text)
    return {"von": h("From"), "an": h("To"), "datum": h("Date"), "betreff": h("Subject"), "message_id": h("Message-ID").strip(),
            "newsletter": bool(msg.get("List-Unsubscribe")), "text": re.sub(r"\n\s*\n+", "\n\n", text).strip(), "anhaenge": anhaenge}


def eml_text(path, max_chars=120_000):
    """Lesbarer Text einer .eml-Datei für Index und Sortierer."""
    with open(path, "rb") as f:
        m = parse(f.read())
    namen = [n for n, _, _ in m["anhaenge"] if n]
    kopf = f"Von: {m['von']}\nAn: {m['an']}\nDatum: {m['datum']}\nBetreff: {m['betreff']}\n"
    if namen:
        kopf += "Anhänge: " + ", ".join(namen) + "\n"
    return (kopf + "\n" + m["text"])[:max_chars]
