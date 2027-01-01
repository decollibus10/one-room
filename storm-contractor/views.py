"""Small independent HTML pages and complete, ordered offline copies."""

import csv
import re
from html import escape

from storage import FIELDS, all_rows, page


HEAD = """<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1">
<title>Storm callbacks</title>
<style>
body{font:1rem/1.45 system-ui,sans-serif;color:#172e39;background:#f4f6f4;
max-width:38rem;margin:auto;padding:1rem;overflow-wrap:anywhere}
h1,h2,p,form{margin:.3rem 0}h1{font-size:1.6rem}h2{font-size:1.2rem}
nav{display:flex;flex-wrap:wrap;gap:0 1rem}a{color:#005e69;display:inline-block;padding:.7rem 0}
article{margin:1rem 0;padding:1rem;background:white;border-left:4px solid #8ba4ad;
break-inside:avoid}article.urgent{border-color:#ae3619}strong{color:#a52b10}
button{font:inherit;color:white;background:#005e69;border:0;border-radius:.4rem;
padding:.75rem 1rem;width:100%}.notes{white-space:pre-wrap}
@media print{body{background:white;max-width:none;font-size:10pt}nav,form{display:none}
article{padding:.5rem;margin:.5rem 0}a{padding:0;color:inherit}}
</style><main>"""


def card(row, printing=False):
    status = "Called " + row["called_at"] if row["called_at"] else "Waiting"
    urgent = "<strong>Emergency</strong> &middot; " if row["emergency"] else ""
    phone = escape(row["phone"])
    if not printing:
        digits = re.sub(r"[^0-9+]", "", phone)
        phone = f'<a href="tel:{digits}">{phone}</a>'
    html = f"""<article class="{'urgent' if urgent else 'routine'}">
<small>{urgent}{status}</small>
<h2>{escape(row['name'])} &middot; {escape(row['service'])}</h2>
{phone}<p>{escape(row['location'])}</p>
<p class=notes>{escape(row['notes'])}</p>
<small>Received {row['received_at']} &middot; #{row['id']}</small>"""
    if not printing and not row["called_at"]:
        html += f"""<form method=post action="/called/{row['id']}">
<button>Mark called back</button></form>"""
    return html + "</article>"


def queue_html(db, contractor, done, after, confirmed):
    rows, more = page(db, done, after)
    title = "Called back" if done else "Waiting for a call"
    html = HEAD + f"""<header>{escape(contractor)} / Storm callbacks</header>
<nav><a href="/">Waiting</a><a href="/called">Called back</a>
<a href="/callbacks.csv" download>CSV · all</a><a href="/print">Print · all</a></nav>"""
    if confirmed:
        saved = db.execute("SELECT called_at FROM callbacks WHERE id=?", (confirmed,)).fetchone()
        if not saved or not saved["called_at"]:
            raise LookupError("Cannot verify callback")
        html += f'<p role="status">Saved · #{confirmed} called back at {saved["called_at"]}.</p>'
    html += f"<h1>{title}</h1><small>Emergencies first · Oldest first · UTC</small>"
    if not rows:
        html += "<p>No more calls here.</p>"
    html += "".join(card(row) for row in rows)
    if more:
        html += f'<a href="?after={rows[-1]["id"]}">Next calls →</a>'
    return html + "</main></html>"


def csv_cell(value):
    # CSV quoting alone doesn't keep spreadsheet applications from evaluating formulas.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
        return "'" + value
    return value


def export(db, contractor, output, printing):
    if printing:
        output.write(HEAD + f"<h1>{escape(contractor)} · All callbacks (UTC)</h1>")
        output.write('<nav><a href="/">Back to list</a></nav>')
        for row in all_rows(db):
            output.write(card(row, printing=True))
        output.write("</main></html>")
    else:
        writer = csv.writer(output, quoting=csv.QUOTE_ALL)
        writer.writerow((*FIELDS, "called_at"))
        for row in all_rows(db):
            writer.writerow(csv_cell(field) for field in row)
