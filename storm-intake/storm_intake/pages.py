"""Plain HTML pages. Everything is inline, so one round trip loads the form."""
import base64
import hashlib
import secrets
from html import escape
from pathlib import Path

from .form import CONSENT_TEXT, FIELDS, LIMITS, SERVICES, URGENCY, show_phone

_HERE = Path(__file__).parent
_CSS = (_HERE / "page.css").read_text(encoding="utf-8").strip()
_JS = (_HERE / "page.js").read_text(encoding="utf-8").strip()


def _csp_hash(text):
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


CSP = (f"default-src 'none'; img-src data:; style-src {_csp_hash(_CSS)}; "
       f"script-src {_csp_hash(_JS)}; connect-src 'self'; form-action 'self'; "
       "base-uri 'none'; frame-ancestors 'none'")

_SOS = (
    '<header class="sos"><p><a href="tel:911">Emergency? Call 911 now.</a><br>'
    "Downed wires, gas smell, fire, or someone hurt: get away and call 911. "
    "This form is not an emergency service.</p></header>"
)
_BLANK = {f: "" for f in FIELDS}


def _page(title, main, script=True):
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="format-detection" content="telephone=no">'
        f'<title>{escape(title)}</title><link rel="icon" href="data:,">'
        f"<style>{_CSS}</style></head><body>{_SOS}<main>{main}</main>"
        + (f"<script>{_JS}</script>" if script else "") + "</body></html>"
    ).encode("utf-8")


def _error(field, errors):
    if field not in errors:
        return ""
    return f'<p class="err" id="{field}-err">Fix this: {escape(errors[field])}</p>'


def _marks(field, errors):
    """Ties an error message to its box for screen readers."""
    return f' aria-invalid="true" aria-describedby="{field}-err"' if field in errors else ""


def _picks(field, legend, options, values, errors):
    rows = []
    for i, (key, label, hint) in enumerate(options):
        ident = field if i == 0 else f"{field}-{key}"
        checked = " checked" if values[field] == key else ""
        small = f"<small>{escape(hint)}</small>" if hint else ""
        rows.append(
            f'<label class="pick"><input type="radio" id="{ident}" name="{field}" value="{key}" '
            f'required{checked}{_marks(field, errors)}><span>{escape(label)}{small}</span></label>')
    return (f"<fieldset><legend>{escape(legend)}</legend>{_error(field, errors)}"
            f"{''.join(rows)}</fieldset>")


def _box(field, label, values, errors, extra, hint=""):
    small = f"<small>{escape(hint)}</small>" if hint else ""
    return (f'<label class="q" for="{field}">{escape(label)}{small}</label>{_error(field, errors)}'
            f'<input id="{field}" name="{field}" value="{escape(values[field])}" '
            f"{extra}{_marks(field, errors)}>")


def form_page(values=None, errors=None, problem=None):
    """The form. Pass values to hand the answers back after a problem.

    problem is a (headline, text) pair.
    """
    filled = values is not None
    values = values or _BLANK
    errors = errors or {}
    request_id = values.get("request_id") or secrets.token_hex(16)
    top = ""
    if errors:
        items = "".join(f'<li><a href="#{f}">{escape(m)}</a></li>' for f, m in errors.items())
        top = ('<div class="note bad" id="problem" role="alert" tabindex="-1">'
               f"<b>Not sent yet. Please fix this:</b><ul>{items}</ul></div>")
    elif problem:
        top = ('<div class="note bad" id="problem" role="alert" tabindex="-1">'
               f"<b>{escape(problem[0])}</b> {escape(problem[1])}</div>")
    urgency = [(k, label, hint) for k, (_, label, hint) in URGENCY.items()]
    service = [(k, label, "") for k, label in SERVICES.items()]
    consent = " checked" if values["consent"] == "yes" else ""
    # The page script shows these when they apply. Not used once answers are handed back.
    notes = "" if filled else (
        '<div class="note" id="sent" hidden>This phone already sent a request. Your code is '
        '<b id="sentref"></b>. You do not need to send it again.</div>'
        '<div class="note bad" id="restored" hidden><b>NOT CONFIRMED YET.</b> We kept what you typed. '
        'Check it, then tap Send. It is stored once, even if you send it twice.<button type="button" class="alt" id="over">Clear it and start over'
        "</button></div>")
    main = (
        f'<h1 tabindex="-1">Storm damage? Ask for a call back</h1>{top}'
        "<p>Fill this in once. Local contractors use the list to call people back. "
        "We cannot promise a call or a time.</p>"
        + notes +
        f'<form id="f" method="post" action="request"{" data-filled=1" if filled else ""}>'
        f'<input type="hidden" name="request_id" value="{escape(request_id)}">'
        + _picks("urgency", "How bad is it?", urgency, values, errors)
        + _picks("service", "What needs fixing?", service, values, errors)
        + _box("name", "Your name", values, errors,
               f'type="text" autocomplete="name" required maxlength="{LIMITS["name"]}"')
        + _box("phone", "Phone number to call", values, errors,
               'type="tel" autocomplete="tel" required maxlength="30"')
        + _box("address", "Street and town", values, errors,
               f'type="text" autocomplete="street-address" required maxlength="{LIMITS["address"]}"')
        + _box("zip", "ZIP code (optional)", values, errors,
               'type="text" inputmode="numeric" autocomplete="postal-code" maxlength="10"')
        + '<label class="q" for="details">What happened? (optional)'
          "<small>Say if wires, gas or water are near the damage.</small></label>"
        + _error("details", errors)
        + f'<textarea id="details" name="details" rows="4" maxlength="{LIMITS["details"]}"'
          f'{_marks("details", errors)}>\n{escape(values["details"])}</textarea>'
        + _error("consent", errors)
        + f'<label class="pick"><input type="checkbox" id="consent" name="consent" value="yes" '
          f'required{consent}{_marks("consent", errors)}><span>{escape(CONSENT_TEXT)}</span></label>'
          '<button id="go">Send my request</button>'
          '<div class="note" id="status" role="status" hidden></div>'
          "<p><small>Bad signal? It is safe to tap Send again. "
          "The same request is stored once.</small></p></form>"
    )
    title = problem[0] if problem else "Not sent yet" if errors else "Ask for a storm call back"
    return _page(title, main)


def saved_page(record, result):
    """Shown only after the request is on disk."""
    _, urgency, _ = next(v for v in URGENCY.values() if v[0] == result["urgency"])
    danger = ""
    if result["urgency"] == 1:
        danger = ('<div class="note bad"><b>If people are in danger, call 911 now.</b> '
                  "Do not wait for a call back.</div>")
    lead = {
        "new": "It is saved. You do not need to send it again.",
        "duplicate": "We already had this one. It is saved once, and you kept your place.",
        "updated": "We saved your changes. You kept your place.",
    }[result["outcome"]]
    kept = ""
    if result["urgency"] != record["urgency"]:
        kept = "<p>You marked this as more urgent before. To be safe, we kept that.</p>"
    rows = [("How bad", urgency), ("What needs fixing", SERVICES[record["service"]]),
            ("Name", record["name"]), ("Phone", show_phone(record["phone"])),
            ("Where", f'{record["address"]} {record["zip"]}'.strip()),
            ("What happened", record["details"] or "Nothing added")]
    listed = "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in rows)
    return _page("We got your request", (
        f'<div id="saved"><h1 tabindex="-1">We got your request</h1>{danger}<p>{lead}</p>'
        f'<p>Your code:<br><span class="ref">{escape(result["ref"])}</span></p>{kept}'
        "<div class=\"note\">A local contractor may call you. We cannot promise a call or a time. "
        "Keep your phone on and save its battery. If you can, take a picture of this page.</div>"
        f'<h2>What we saved</h2><dl>{listed}</dl>'
        '<p><a class="btn" href="./">Send a different request</a></p></div>'))


def message_page(title, text, link=True):
    """A small page for any failure that has no answers to hand back."""
    back = '<p><a class="btn" href="./">Go to the form</a></p>' if link else ""
    return _page(title, f'<h1 tabindex="-1">{escape(title)}</h1>'
                        f'<div class="note bad" role="alert">{escape(text)}</div>{back}', script=False)
