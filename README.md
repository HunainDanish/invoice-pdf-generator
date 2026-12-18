# Invoice, quote and receipt PDF generator

![cover](assets/cover.png)

Create professional invoice, quote (estimate) and receipt PDFs for freelancers and small businesses from a plain description of the work - line items, quantities, per-line and whole-invoice discounts, one or several tax rates (VAT, GST, sales tax), shipping, deposits/partial payments, any currency, logo and brand colour, payment details - with correct rounding, automatic sequential numbering, and a register that shows what is unpaid or overdue. Use when the user needs to bill a client, send a quote, issue a receipt, or keep track of invoices without paid invoicing software.

An agent skill in the open **SKILL.md** format. It works with Claude Code, Codex CLI, Cursor, Gemini CLI, VS Code Copilot and other agents that load skills.

## Install

**Claude Code** (personal skills folder):

```bash
git clone https://github.com/HunainDanish/invoice-pdf-generator.git ~/.claude/skills/invoice-pdf-generator
```

Windows (PowerShell):

```powershell
git clone https://github.com/HunainDanish/invoice-pdf-generator.git "$env:USERPROFILE\.claude\skills\invoice-pdf-generator"
```

Other agents: copy this folder into the agent's skills directory. Then just ask your agent for the task; it loads the skill when it fits.

Also on the Agensi marketplace: https://www.agensi.io/creators/hunain-danish

## What's inside

- `SKILL.md` - the instructions your agent follows
- `scripts/make_invoice.py` - invoice/quote/receipt PDFs with exact tax maths, auto numbering and an unpaid/overdue register

## Author

Hunain Danish - Full-stack & AI engineer. [LinkedIn](https://www.linkedin.com/in/hunaindanish) · [Portfolio](https://hunain-danish.vercel.app)

## License

MIT
