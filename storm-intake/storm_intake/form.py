"""What the form asks, and the checks on each answer.

Answers are never cut short or guessed. Anything wrong gets a message the
homeowner can act on.
"""
import hashlib
import re
import unicodedata
from urllib.parse import parse_qs

# key -> (rank, label, hint). Rank 1 is the top of the queue.
URGENCY = {
    "danger": (1, "Danger to people", "Call 911 first, then send this."),
    "urgent": (2, "Urgent damage", "Water coming in, tree on the house, or no heat."),
    "soon": (3, "Damage, but safe for now", "It can wait a day or more."),
}
RANK_TO_URGENCY = {rank: key for key, (rank, _, _) in URGENCY.items()}

SERVICES = {
    "tree": "Tree or branches",
    "roof": "Roof",
    "plumbing": "Plumbing or water",
    "hvac": "Heating or cooling",
    "other": "Something else or not sure",
}

# Stored with each request, so it is always known which words a person agreed to.
# Change the version whenever the wording changes.
CONSENT_VERSION = "2026-12-27-draft"
CONSENT_TEXT = (
    "You may share what I typed here with local contractors, "
    "and they may call me about this request."
)

LIMITS = {"name": 80, "address": 160, "details": 1000}
FIELDS = ("urgency", "service", "name", "phone", "address", "zip", "details", "consent")
_ID = re.compile(r"[0-9a-f]{32}")


class BadForm(ValueError):
    """The body could not be read as a form at all."""


def _clean(text, keep_lines=False):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not keep_lines:
        text = text.replace("\n", " ")
    # Drop control and invisible formatting characters: they can garble a list or terminal.
    text = "".join(c for c in text if c == "\n" or unicodedata.category(c) not in ("Cc", "Cf"))
    return text.strip() if keep_lines else " ".join(text.split())


def parse(body):
    """Turn a form body into {field: text}."""
    try:
        raw = parse_qs(body.decode("ascii"), keep_blank_values=True,
                       max_num_fields=40, encoding="utf-8", errors="replace")
    except (UnicodeDecodeError, ValueError) as exc:
        raise BadForm("unreadable form") from exc
    values = {f: _clean(raw.get(f, [""])[0], f == "details") for f in FIELDS}
    values["request_id"] = raw.get("request_id", [""])[0].strip().lower()
    return values


def phone_digits(text):
    """Ten US digits, or None."""
    if re.search(r"[^0-9\s().+\-]", text):  # Refuse other digits, never drop them.
        return None
    digits = re.sub(r"[^0-9]", "", text)
    if len(digits) == 11 and digits[0] == "1":
        digits = digits[1:]
    return digits if re.fullmatch(r"[2-9]\d\d[2-9]\d{6}", digits) else None


def show_phone(digits):
    return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"


def validate(values):
    """Return (record, errors). record is None when there are errors."""
    errors = {}
    if values["urgency"] not in URGENCY:
        errors["urgency"] = "Pick how bad it is."
    if values["service"] not in SERVICES:
        errors["service"] = "Pick what needs fixing."
    if not values["name"]:
        errors["name"] = "Enter your name."
    phone = phone_digits(values["phone"])
    if not values["phone"]:
        errors["phone"] = "Enter a phone number so someone can call you."
    elif phone is None:
        errors["phone"] = "Enter a 10-digit phone number, like 732 555 0123."
    if not values["address"]:
        errors["address"] = "Enter the street and town."
    if values["zip"] and not re.fullmatch(r"[0-9]{5}", values["zip"]):
        errors["zip"] = "Enter a 5-digit ZIP code, or leave it empty."
    for field, limit in LIMITS.items():
        if len(values[field]) > limit:
            errors[field] = f"This is too long. Keep it under {limit} characters."
    if values["consent"] != "yes":
        errors["consent"] = "Tick this box so a contractor is allowed to call you."
    if errors:
        return None, errors

    record = {
        "urgency": URGENCY[values["urgency"]][0],
        "service": values["service"],
        "name": values["name"],
        "phone": phone,
        "address": values["address"],
        "zip": values["zip"],
        "details": values["details"],
        "consent_version": CONSENT_VERSION,
    }
    request_id = values["request_id"]
    if not _ID.fullmatch(request_id):
        # A homeowner cannot fix a missing ID. Build one from the answers, so
        # sending the same answers again is still stored once.
        joined = "\x1f".join(str(record[k]) for k in sorted(record))
        request_id = hashlib.sha256(joined.encode()).hexdigest()[:32]
    record["request_id"] = request_id
    return record, {}
