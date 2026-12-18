"""Professional invoice / quote / receipt PDFs from a small JSON file, with automatic numbering,
correct tax/discount maths, and a register CSV of everything issued.

  python make_invoice.py invoice.json [--outdir invoices] [--preview]
  python make_invoice.py --register invoices/register.csv          list issued documents + what's unpaid

Needs: pip install reportlab
invoice.json keys: type (invoice|quote|receipt), number (optional: auto), issue_date, due_days | due_date,
currency, from{name,address,email,phone,tax_id,website,logo}, to{name,company,address,email,tax_id},
items[{description, details, qty, unit, unit_price, tax_rate, discount_pct}], tax_rate, tax_label,
discount (amount) | discount_pct, shipping, paid, notes, terms, payment{lines[], link}, accent, locale_number ("1,234.56")
"""
import argparse
import csv
import json
import re
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, LETTER
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
except ImportError:
    sys.exit("pip install reportlab")

SYMBOL = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹", "PKR": "Rs ", "AED": "AED ", "SAR": "SAR ", "CAD": "CA$",
          "AUD": "A$", "JPY": "¥", "CNY": "¥", "BDT": "Tk ", "NGN": "₦", "TRY": "₺", "CHF": "CHF ", "SGD": "S$"}
ZERO_DEC = {"JPY"}
CENT = Decimal("0.01")


def D(x):
    return Decimal(str(x if x not in (None, "") else 0))


def q(x, cur):
    return x.quantize(Decimal("1") if cur in ZERO_DEC else CENT, rounding=ROUND_HALF_UP)


def register_fonts():
    candidates = [
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
        ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf"),
        ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for reg, bold in candidates:
        if Path(reg).exists() and Path(bold).exists():
            pdfmetrics.registerFont(TTFont("Body", reg))
            pdfmetrics.registerFont(TTFont("Body-Bold", bold))
            return "Body", "Body-Bold", True
    return "Helvetica", "Helvetica-Bold", False


def money(v, cur, unicode_ok, sep=","):
    sym = SYMBOL.get(cur, cur + " ")
    if not unicode_ok and any(ord(ch) > 255 for ch in sym):
        sym = cur + " "
    neg = v < 0
    v = abs(v)
    s = f"{v:,.0f}" if cur in ZERO_DEC else f"{v:,.2f}"
    if sep == ".":
        s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return ("-" if neg else "") + sym + s


def next_number(outdir, prefix, year):
    counter = outdir / ".counter.json"
    data = json.loads(counter.read_text()) if counter.exists() else {}
    key = f"{prefix}-{year}"
    data[key] = data.get(key, 0) + 1
    counter.write_text(json.dumps(data, indent=1))
    return f"{prefix}-{year}-{data[key]:04d}"


def compute(doc):
    cur = doc.get("currency", "USD").upper()
    default_tax = D(doc.get("tax_rate"))
    lines, subtotal, tax_total = [], Decimal(0), Decimal(0)
    tax_by_rate = {}
    for it in doc["items"]:
        qty, price = D(it.get("qty", 1)), D(it["unit_price"])
        gross = qty * price
        disc = q(gross * D(it.get("discount_pct")) / 100, cur)
        net = q(gross - disc, cur)
        rate = D(it["tax_rate"]) if it.get("tax_rate") not in (None, "") else default_tax
        lines.append(dict(it, qty=qty, price=price, disc=disc, net=net, rate=rate))
        subtotal += net
        tax_by_rate[rate] = tax_by_rate.get(rate, Decimal(0)) + net
    disc_doc = q(D(doc.get("discount")) if doc.get("discount") else subtotal * D(doc.get("discount_pct")) / 100, cur)
    taxable_ratio = (subtotal - disc_doc) / subtotal if subtotal else Decimal(1)
    taxes = []
    for rate, base in sorted(tax_by_rate.items()):
        if rate:
            t = q(base * taxable_ratio * rate / 100, cur)
            taxes.append((rate, t))
            tax_total += t
    shipping = q(D(doc.get("shipping")), cur)
    total = q(subtotal - disc_doc + tax_total + shipping, cur)
    paid = q(D(doc.get("paid")), cur)
    if doc.get("type") == "receipt" and not doc.get("paid"):
        paid = total
    return dict(cur=cur, lines=lines, subtotal=q(subtotal, cur), discount=disc_doc, taxes=taxes,
                shipping=shipping, total=total, paid=paid, due=q(total - paid, cur))


def wrap(c, text, font, size, width):
    out = []
    for para in str(text).split("\n"):
        words, line = para.split(" "), ""
        for w in words:
            t = (line + " " + w).strip()
            if c.stringWidth(t, font, size) <= width:
                line = t
            else:
                if line:
                    out.append(line)
                while c.stringWidth(w, font, size) > width and len(w) > 1:
                    cut = len(w)
                    while c.stringWidth(w[:cut], font, size) > width:
                        cut -= 1
                    out.append(w[:cut])
                    w = w[cut:]
                line = w
        out.append(line)
    return out


def hexcol(h):
    return colors.HexColor(h if h.startswith("#") else "#" + h)


def render(doc, calc, path, page_size):
    F, FB, uni = register_fonts()
    cur = calc["cur"]
    sep = "." if doc.get("locale_number") == "1.234,56" else ","
    m = lambda v: money(v, cur, uni, sep)
    W, H = page_size
    c = canvas.Canvas(str(path), pagesize=page_size)
    c.setTitle(f"{doc['title_word']} {doc['number']}")
    c.setAuthor(doc["from"].get("name", ""))
    accent = hexcol(doc.get("accent", "#1f3a8a"))
    ink, mute, line = colors.HexColor("#111827"), colors.HexColor("#6b7280"), colors.HexColor("#e5e7eb")
    L, R = 18 * mm, W - 18 * mm
    y = H - 20 * mm

    def footer(page):
        c.setFont(F, 8)
        c.setFillColor(mute)
        f = doc["from"]
        bits = [f.get("name"), f.get("email"), f.get("phone"), f.get("website")]
        c.drawString(L, 12 * mm, "  ·  ".join(b for b in bits if b))
        c.drawRightString(R, 12 * mm, f"{doc['number']}  ·  page {page}")

    # header band
    c.setFillColor(accent)
    c.rect(0, H - 6 * mm, W, 6 * mm, stroke=0, fill=1)
    logo = doc["from"].get("logo")
    top_left_y = y
    if logo and Path(logo).exists():
        img = ImageReader(logo)
        iw, ih = img.getSize()
        h = 16 * mm
        w = min(60 * mm, h * iw / ih)
        c.drawImage(img, L, y - h + 4 * mm, width=w, height=w * ih / iw, mask="auto")
        top_left_y = y - h - 2 * mm
    else:
        c.setFont(FB, 15)
        c.setFillColor(ink)
        c.drawString(L, y, doc["from"].get("name", ""))
        top_left_y = y - 6 * mm
    c.setFont(FB, 24)
    c.setFillColor(accent)
    c.drawRightString(R, y, doc["title_word"].upper())
    c.setFont(F, 9.5)
    c.setFillColor(ink)
    meta = [("Number", doc["number"]), ("Date", doc["issue_date_str"])]
    if doc["type"] == "invoice":
        meta.append(("Due", doc["due_date_str"]))
    elif doc["type"] == "quote":
        meta.append(("Valid until", doc["due_date_str"]))
    if doc.get("po"):
        meta.append(("PO", doc["po"]))
    yy = y - 8 * mm
    for k, v in meta:
        c.setFillColor(mute)
        c.drawRightString(R - 32 * mm, yy, k)
        c.setFillColor(ink)
        c.drawRightString(R, yy, str(v))
        yy -= 5 * mm

    # from / to
    y = min(top_left_y, yy) - 6 * mm

    def block(x, y0, title, p, width):
        c.setFont(FB, 8)
        c.setFillColor(mute)
        c.drawString(x, y0, title.upper())
        y1 = y0 - 5 * mm
        rows = [p.get("company") or p.get("name"), p.get("name") if p.get("company") else None]
        rows += str(p.get("address", "")).split("\n") if p.get("address") else []
        rows += [p.get("email"), p.get("phone"), (f"Tax ID: {p['tax_id']}" if p.get("tax_id") else None)]
        for i, r in enumerate([r for r in rows if r]):
            c.setFont(FB if i == 0 else F, 10 if i == 0 else 9)
            c.setFillColor(ink)
            for ln in wrap(c, r, F, 9, width):
                c.drawString(x, y1, ln)
                y1 -= 4.4 * mm
        return y1
    y_from = block(L, y, "From", doc["from"], 80 * mm)
    y_to = block(L + 95 * mm, y, "Bill to" if doc["type"] != "quote" else "Prepared for", doc["to"], 80 * mm)
    y = min(y_from, y_to) - 6 * mm

    # items table
    cols = [L, R - 78 * mm, R - 56 * mm, R - 28 * mm, R]  # desc | qty | unit price | amount
    show_tax_col = len({l["rate"] for l in calc["lines"]}) > 1

    def table_head(y):
        c.setFillColor(colors.HexColor("#f3f4f6"))
        c.rect(L - 2 * mm, y - 2.5 * mm, R - L + 4 * mm, 8 * mm, stroke=0, fill=1)
        c.setFont(FB, 8.5)
        c.setFillColor(mute)
        c.drawString(cols[0], y, "DESCRIPTION")
        c.drawRightString(cols[2] - 4 * mm, y, "QTY")
        c.drawRightString(cols[3] - 2 * mm, y, "UNIT PRICE" + (" / TAX" if show_tax_col else ""))
        c.drawRightString(cols[4], y, "AMOUNT")
        return y - 9 * mm
    y = table_head(y)
    page = 1
    desc_w = cols[1] - cols[0] + 10 * mm
    for ln in calc["lines"]:
        desc = wrap(c, ln["description"], FB, 9.5, desc_w)
        det = wrap(c, ln.get("details", ""), F, 8.5, desc_w) if ln.get("details") else []
        need = (len(desc) * 4.6 + len(det) * 4 + 5) * mm
        if y - need < 60 * mm:
            footer(page)
            c.showPage()
            page += 1
            y = table_head(H - 20 * mm)
        c.setFillColor(ink)
        c.setFont(FB, 9.5)
        yy = y
        for t in desc:
            c.drawString(cols[0], yy, t)
            yy -= 4.6 * mm
        c.setFont(F, 8.5)
        c.setFillColor(mute)
        for t in det:
            c.drawString(cols[0], yy, t)
            yy -= 4 * mm
        if ln["disc"]:
            c.drawString(cols[0], yy, f"Discount {ln.get('discount_pct')}%: -{m(ln['disc'])}")
            yy -= 4 * mm
        c.setFont(F, 9.5)
        c.setFillColor(ink)
        qty = f"{ln['qty'].normalize():f}" + (f" {ln['unit']}" if ln.get("unit") else "")
        c.drawRightString(cols[2] - 4 * mm, y, qty)
        c.drawRightString(cols[3] - 2 * mm, y, m(ln["price"]) + (f" / {ln['rate'].normalize():f}%" if show_tax_col else ""))
        c.drawRightString(cols[4], y, m(ln["net"]))
        y = min(yy, y - 4.6 * mm) - 2 * mm
        c.setStrokeColor(line)
        c.line(L, y + 1.5 * mm, R, y + 1.5 * mm)
        y -= 3 * mm

    # totals
    if y < 75 * mm:
        footer(page)
        c.showPage()
        page += 1
        y = H - 25 * mm
    tx = R - 70 * mm
    rows = [("Subtotal", calc["subtotal"])]
    if calc["discount"]:
        rows.append(("Discount" + (f" ({doc['discount_pct']}%)" if doc.get("discount_pct") else ""), -calc["discount"]))
    label = doc.get("tax_label", "Tax")
    for rate, t in calc["taxes"]:
        rows.append((f"{label} {rate.normalize():f}%", t))
    if calc["shipping"]:
        rows.append(("Shipping", calc["shipping"]))
    y -= 2 * mm
    for k, v in rows:
        c.setFont(F, 9.5)
        c.setFillColor(mute)
        c.drawString(tx, y, k)
        c.setFillColor(ink)
        c.drawRightString(R, y, m(v))
        y -= 5.5 * mm
    y -= 4 * mm
    c.setFillColor(accent)
    c.roundRect(tx - 3 * mm, y - 4 * mm, R - tx + 5 * mm, 10 * mm, 2 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont(FB, 11)
    big_label = "Total" if doc["type"] == "quote" else ("Amount paid" if doc["type"] == "receipt" else "Total")
    c.drawString(tx, y - 0.5 * mm, big_label)
    c.drawRightString(R, y - 0.5 * mm, m(calc["total"]))
    y -= 11 * mm
    if doc["type"] == "invoice" and calc["paid"]:
        c.setFont(F, 9.5)
        c.setFillColor(mute)
        c.drawString(tx, y, "Paid")
        c.setFillColor(ink)
        c.drawRightString(R, y, "-" + m(calc["paid"]))
        y -= 5.5 * mm
        c.setFont(FB, 10.5)
        c.drawString(tx, y, "Balance due")
        c.drawRightString(R, y, m(calc["due"]))
        y -= 7 * mm
    if doc["type"] == "receipt":
        c.setFont(FB, 22)
        c.setFillColor(colors.HexColor("#16a34a"))
        c.saveState()
        c.translate(L + 35 * mm, y + 22 * mm)
        c.rotate(12)
        c.drawCentredString(0, 0, "PAID")
        c.restoreState()

    # payment, notes, terms
    y -= 4 * mm
    sections = []
    pay = doc.get("payment") or {}
    pay_lines = list(pay.get("lines", []))
    if pay.get("link"):
        pay_lines.append(f"Pay online: {pay['link']}")
    if pay_lines and doc["type"] != "receipt":
        sections.append(("Payment details", "\n".join(pay_lines)))
    if doc.get("notes"):
        sections.append(("Notes", doc["notes"]))
    if doc.get("terms"):
        sections.append(("Terms", doc["terms"]))
    for title, text in sections:
        lines_ = wrap(c, text, F, 9, R - L)
        if y - (len(lines_) * 4.4 + 8) * mm < 20 * mm:
            footer(page)
            c.showPage()
            page += 1
            y = H - 25 * mm
        c.setFont(FB, 8)
        c.setFillColor(mute)
        c.drawString(L, y, title.upper())
        y -= 5 * mm
        c.setFont(F, 9)
        c.setFillColor(ink)
        for t in lines_:
            c.drawString(L, y, t)
            y -= 4.4 * mm
        y -= 3 * mm
    if pay.get("link") and doc["type"] != "receipt":
        c.linkURL(pay["link"], (L, y, R, y + 30 * mm), relative=0)
    footer(page)
    c.save()
    return uni


def parse_date(s):
    if not s:
        return date.today()
    return datetime.strptime(s, "%Y-%m-%d").date()


def cmd_make(a):
    doc = json.loads(Path(a.file).read_text(encoding="utf-8"))
    for k in ("from", "to", "items"):
        if not doc.get(k):
            sys.exit(f"'{k}' is required")
    for i, it in enumerate(doc["items"], 1):
        if not it.get("description") or it.get("unit_price") in (None, ""):
            sys.exit(f"item {i} needs a description and unit_price")
    doc["type"] = doc.get("type", "invoice").lower()
    if doc["type"] not in ("invoice", "quote", "receipt"):
        sys.exit("type must be invoice, quote or receipt")
    doc["title_word"] = {"invoice": "Invoice", "quote": "Quote", "receipt": "Receipt"}[doc["type"]]
    outdir = Path(a.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    issue = parse_date(doc.get("issue_date"))
    due = parse_date(doc["due_date"]) if doc.get("due_date") else issue + timedelta(days=int(doc.get("due_days", 14 if doc["type"] == "invoice" else 30)))
    fmt = doc.get("date_format", "%d %b %Y")
    doc["issue_date_str"], doc["due_date_str"] = issue.strftime(fmt), due.strftime(fmt)
    prefix = {"invoice": "INV", "quote": "QUO", "receipt": "RCT"}[doc["type"]]
    if not doc.get("number"):
        doc["number"] = f"{prefix}-PREVIEW" if a.preview else next_number(outdir, doc.get("prefix", prefix), issue.year)
    calc = compute(doc)
    client = re.sub(r"[^A-Za-z0-9]+", "-", doc["to"].get("company") or doc["to"].get("name", "client")).strip("-")
    path = outdir / f"{doc['number']}_{client}.pdf"
    if path.exists() and not (a.overwrite or a.preview):
        sys.exit(f"{path} already exists (use a new number, or --overwrite to replace a draft)")
    uni = render(doc, calc, path, LETTER if doc.get("paper", "a4").lower() == "letter" else A4)
    m = lambda v: money(v, calc["cur"], uni)
    print(f"{doc['title_word']} {doc['number']} for {doc['to'].get('company') or doc['to'].get('name')}")
    print(f"  subtotal {m(calc['subtotal'])}" + (f"  discount -{m(calc['discount'])}" if calc["discount"] else "")
          + "".join(f"  {doc.get('tax_label', 'tax')} {r.normalize():f}% {m(t)}" for r, t in calc["taxes"])
          + (f"  shipping {m(calc['shipping'])}" if calc["shipping"] else ""))
    print(f"  TOTAL {m(calc['total'])}" + (f"  paid {m(calc['paid'])}  due {m(calc['due'])}" if calc["paid"] and doc["type"] == "invoice" else ""))
    print(f"  {'due' if doc['type'] == 'invoice' else 'date'}: {doc['due_date_str'] if doc['type'] == 'invoice' else doc['issue_date_str']}")
    print(f"wrote {path}")
    if not a.preview:
        reg = outdir / "register.csv"
        new = not reg.exists()
        with open(reg, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["number", "type", "client", "issue_date", "due_date", "currency", "total", "paid", "balance", "status", "file"])
            status = "paid" if calc["due"] <= 0 else ("accepted?" if doc["type"] == "quote" else "unpaid")
            w.writerow([doc["number"], doc["type"], doc["to"].get("company") or doc["to"].get("name"), issue.isoformat(),
                        due.isoformat(), calc["cur"], calc["total"], calc["paid"], calc["due"], status, path.name])
    if not uni and any(ord(ch) > 255 for ch in json.dumps(doc, ensure_ascii=False)):
        print("NOTE: no Unicode font found - non-Latin text may not show. Install DejaVu Sans or Arial.")


def cmd_register(a):
    rows = list(csv.DictReader(open(a.register, encoding="utf-8")))
    today = date.today().isoformat()
    by_cur = {}
    for r in rows:
        late = r["type"] == "invoice" and r["status"] == "unpaid" and r["due_date"] < today
        flag = "  OVERDUE" if late else ""
        print(f"{r['number']:16s} {r['type']:8s} {r['client'][:24]:24s} {r['issue_date']} due {r['due_date']}  "
              f"{r['currency']} {r['total']:>10}  {r['status']}{flag}")
        if r["type"] == "invoice" and r["status"] == "unpaid":
            by_cur[r["currency"]] = by_cur.get(r["currency"], Decimal(0)) + D(r["balance"])
    for cur, v in by_cur.items():
        print(f"\nOutstanding {cur}: {v:,.2f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?")
    ap.add_argument("--outdir", default="invoices")
    ap.add_argument("--preview", action="store_true", help="draft: no number used, not added to the register")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--register", help="show the register CSV")
    a = ap.parse_args()
    if a.register:
        cmd_register(a)
    elif a.file:
        cmd_make(a)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
