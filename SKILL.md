---
name: invoice-pdf-generator
description: Create professional invoice, quote (estimate) and receipt PDFs for freelancers and small businesses from a plain description of the work - line items, quantities, per-line and whole-invoice discounts, one or several tax rates (VAT, GST, sales tax), shipping, deposits/partial payments, any currency, logo and brand colour, payment details - with correct rounding, automatic sequential numbering, and a register that shows what is unpaid or overdue. Use when the user needs to bill a client, send a quote, issue a receipt, or keep track of invoices without paid invoicing software.
---

# Invoice, quote and receipt PDF generator

Script: `scripts/make_invoice.py` (Python 3.8+, `pip install reportlab`). Everything stays on the
user's computer.

## 1. Gather the details

Ask once for anything missing (save the sender details to `business.json` and reuse them next time):
- **From**: business or freelancer name, address, email, phone, tax ID (VAT/GST/NTN) if registered,
  logo file (PNG), brand colour.
- **To**: client name, company, address, email, their tax ID if B2B.
- **Items**: description (+ optional details line), quantity, unit (hours, months...), unit price,
  per-line discount % or tax rate if they differ.
- Currency, tax rate and label (`VAT`, `GST`, `Sales tax`), discount, shipping, amount already
  paid (deposit), due days, payment instructions (bank details / payment link), notes, terms.

Don't decide tax for the user: whether to charge VAT/GST/sales tax, at what rate, and wording like
"reverse charge" depend on their country and registration. Use what they give; if they're unsure,
say they should check with their accountant or tax office, and leave tax at 0 meanwhile.

## 2. Write the JSON

```json
{"type": "invoice", "currency": "USD", "issue_date": "2026-12-19", "due_days": 14,
 "from": {"name": "...", "address": "line 1\nline 2", "email": "...", "tax_id": "...", "logo": "logo.png"},
 "to": {"company": "...", "name": "...", "address": "...", "email": "..."},
 "items": [{"description": "Website redesign", "details": "6 pages, CMS", "qty": 1, "unit_price": 1800},
           {"description": "Maintenance", "qty": 3, "unit": "months", "unit_price": 80, "discount_pct": 10}],
 "tax_rate": 8.25, "tax_label": "Sales tax", "discount": 100, "shipping": 0, "paid": 500,
 "payment": {"lines": ["Bank: ...", "IBAN: ..."], "link": "https://..."},
 "notes": "Thank you!", "terms": "Payment due within 14 days.", "accent": "#0f766e", "paper": "a4"}
```
`type`: `invoice`, `quote` (shows "Valid until"), or `receipt` (marked PAID). Leave `number` out to
auto-number (`INV-2026-0001`, `QUO-...`, `RCT-...`, per year). Other options: `discount_pct`, per-item
`tax_rate`, `date_format`, `locale_number: "1.234,56"`, `po`, `prefix`, `paper: "letter"`.

## 3. Preview, then issue

```
python scripts/make_invoice.py invoice.json --preview      # draft: INV-PREVIEW, no number used
python scripts/make_invoice.py invoice.json                # final: next number + register entry
```
The console shows subtotal, discounts, each tax, total, paid and balance - read them back to the user
and open the PDF (or render page 1 to an image) to check before sending. The script never overwrites
an issued invoice.

Money is calculated with exact decimals and rounded per line, so totals match what an accountant gets.

## 4. Track

```
python scripts/make_invoice.py --register invoices/register.csv
```
Lists every document with status and flags OVERDUE invoices, with the outstanding total per currency.
When a client pays, issue a receipt (`"type": "receipt"`) or a new invoice version with `paid` updated.
For an overdue invoice, offer a short, polite reminder email that quotes the number, amount and due date.

## 5. Rules

- Never back-date, alter an issued invoice's number/amounts, or create invoices for work that didn't
  happen. To correct an issued invoice, issue a credit note or a new invoice and say so.
- Treat bank details as private: don't repeat full account numbers in chat unless needed.
