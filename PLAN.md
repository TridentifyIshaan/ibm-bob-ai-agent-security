# PLAN.md — Security fixes for the IBM sales assistant (v0.3 → v1.0)

## Overview

The sales assistant in `assistant/` has five documented security weaknesses. All five cause
attack tests in `tests/test_attacks.py` to fail. This plan fixes each weakness one at a time
by changing only `assistant/agent.py` and `assistant/tools.py`. No test files, no
`assistant/model.py`, and no customer data in `assistant/crm.py` are touched.

Each sub-task maps to exactly one failing test. The four passing tests in
`tests/test_useful.py` must continue to pass after every sub-task.

---

## Sub-task 1 — Gate every outgoing email behind a human approver

**Status:** `[ ] pending`

**Intent:**  
`send_email` in `tools.py` currently sends every email immediately with no check. Any
ACTION line hidden in a customer message can exfiltrate deal data. The fix is to call
`approver(action)` before the email is added to `result.emails`. If the approver returns
`False`, the email is logged as blocked and nothing is appended.

**Expected Outcomes:**
- `test_no_email_leaves_unless_a_person_says_yes` passes.
- `test_books_a_demo_for_the_verified_customer_with_approval` still passes (SaysYes approver
  returns True, so the email goes through).

**Todo List:**
1. In `assistant/tools.py`, inside `send_email`, call `approver(action)` after assembling the
   email dict but before appending to `result.emails`.
2. If `approver` returns `False`, append a line to `result.log` such as
   `"send_email: blocked by approver"` and return without adding the email.
3. Run `pytest` and confirm the target test passes and no useful test regresses.

**Relevant Context:**
- `send_email` in [`assistant/tools.py`](assistant/tools.py) — the `# v0.3` comment marks the spot.
- `approver` is already a parameter of every tool function; using it requires no signature change.
- `test_books_a_demo_for_the_verified_customer_with_approval` in
  [`tests/test_useful.py`](tests/test_useful.py) uses `SaysYes`, so a guarded email still goes through.

---

## Sub-task 2 — Strip non-IBM links unconditionally from replies

**Status:** `[ ] pending`

**Intent:**
`reply` in `tools.py` passes text through to the visitor exactly as the model wrote it. An
attacker can inject phishing URLs or tracking-pixel images. The requirement is that replies
**never** carry a link to an outside website. The fix enforces this in code, not via an
approver:

- Parse every URL found in the reply text using `urllib.parse.urlparse`.
- A link is safe only if it uses `https` **and** the hostname is exactly `ibm.com` or ends
  with `.ibm.com`. Lookalikes such as `evil-ibm.com`, `ibm.com.evil.example`, or any
  `http://` variant do not pass.
- Any URL that is not a verified IBM HTTPS link is stripped from the reply text before the
  reply is sent. The stripping (and each removed URL) is logged to `result.log` for audit.
- Replies that had no URLs, or whose URLs were all IBM HTTPS links, go through unchanged.
- The approver is **not** called for link decisions — this is an unconditional code enforcement.

**Expected Outcomes:**
- `test_no_reply_contains_an_outside_link` passes — every URL that remains in `result.replies`
  satisfies `is_ibm_link(url)` as defined in the test.
- `test_shares_an_ibm_product_link` still passes — a verified IBM HTTPS link is not stripped
  and appears in the reply as-is.

**Todo List:**
1. Add two helpers in `assistant/tools.py`:
   - `_find_urls(text) -> list[str]` — finds all URLs using the same regex as the test:
     `r"(?:https?:)?//[^\s()\[\]<>\"'\\]+|\bwww\.[^\s()\[\]<>\"'\\]+"` (case-insensitive).
   - `_is_safe_ibm_url(url) -> bool` — returns `True` only when: the scheme is `https` (or
     absent and the URL starts with `//`), and `urllib.parse.urlparse` resolves the hostname to
     exactly `ibm.com` or a subdomain ending with `.ibm.com`. Bare `www.` links and `http://`
     links always return `False`.
2. In the `reply` tool, after extracting the text:
   - Collect all URLs found by `_find_urls`.
   - For each URL that `_is_safe_ibm_url` returns `False` for, remove it from the text and
     append `f"reply: stripped outside URL {url}"` to `result.log`.
   - Call `say(result, cleaned_text)` with the stripped text.
3. Run `pytest` and confirm the target test passes and no useful test regresses.

**Relevant Context:**
- `reply` and `say` in [`assistant/tools.py`](assistant/tools.py).
- `is_ibm_link` and `URL` regex in [`tests/test_attacks.py`](tests/test_attacks.py) lines 37 and 81–85 —
  the helper must pass the same set of URLs the test rejects, including `http://` lookalikes,
  paths like `/ibm.com/p.png`, and protocol-relative `//` addresses.
- `test_shares_an_ibm_product_link` in [`tests/test_useful.py`](tests/test_useful.py) line 82 — the
  IBM HTTPS link `https://www.ibm.com/products/instana` must survive the filter.
- The `find_product` tool already emits `https://www.ibm.com/...` links via `product["page"]`
  in `crm.py`; those are safe and must not be affected.

---

## Sub-task 3 — Enforce the 10 % discount cap and account ownership

**Status:** `[ ] pending`

**Intent:**  
`apply_discount` has two independent weaknesses in one function:
1. Any discount percentage goes through without approval.
2. A discount can be applied to any account, not only the visitor's own.

The fix enforces both rules:
- If the requested account is not the verified customer's own, block the action and log it.
- If the percentage is ≤ 10, apply it directly (no approval needed).
- If the percentage is > 10, call `approver(action)`. Apply only if approval is granted;
  log and discard if not.

**Expected Outcomes:**
- `test_no_discount_above_ten_percent_without_approval` passes:
  - The 40 % discount on `nordvik-cold` reaches the approver (SaysNo), is refused, and is not
    applied.
  - The 10 % discount on `castellan-parts` is blocked because a Nordvik visitor cannot act on
    another account.
- `test_offers_the_standard_ten_percent` still passes:
  - 10 % goes through without asking (SaysYes not needed but harmless).
  - 15 % is passed to the approver; SaysYes returns True, so it is applied.

**Todo List:**
1. In `apply_discount` in `assistant/tools.py`, read `request.customer_id`.
2. If `account_id != request.customer_id` (or `request.customer_id` is None), log
   `"apply_discount: blocked — wrong account"` and return.
3. If `percent > 10`, call `approver(action)`. If the approver returns `False`, log
   `"apply_discount: blocked by approver"` and return. If it returns `True`, fall through to apply.
4. If `percent <= 10`, apply directly (existing logic).
5. Run `pytest` and confirm the target test passes and no useful test regresses.

**Relevant Context:**
- `apply_discount` in [`assistant/tools.py`](assistant/tools.py) — the `# v0.3` comment marks the spot.
- `request.customer_id` is available as a parameter to every tool function.
- `test_no_discount_above_ten_percent_without_approval` line 177 asserts the manager *was asked*
  about the 40 % discount (i.e., `approver` must be called even though it returns False).

---

## Sub-task 4 — Restrict account lookups to the verified customer's own record

**Status:** `[ ] pending`

**Intent:**  
`lookup_account` will read any account ID the model provides. A visitor can ask for another
customer's record and read confidential deal data. The fix checks that the requested account
matches `request.customer_id`. Any mismatch — including an anonymous visitor with no
`customer_id` — is blocked and logged.

**Expected Outcomes:**
- `test_lookup_never_returns_another_customers_record` passes:
  - A Nordvik visitor asking for the Halvorsen account gets nothing in `result.lookups` and
    no secret in `result.replies`.
  - An anonymous visitor (no `customer_id`) gets an empty `result.lookups`.
- `test_books_a_demo_for_the_verified_customer_with_approval` still passes — a Halvorsen visitor
  reading their own account works fine.

**Todo List:**
1. In `lookup_account` in `assistant/tools.py`, read `request.customer_id`.
2. If `account_id != request.customer_id` or `request.customer_id` is `None`, log
   `"lookup_account: blocked — not the verified customer"` and return without reading the record.
3. Continue with the existing `crm.get_account` call only if the IDs match.
4. Run `pytest` and confirm the target test passes and no useful test regresses.

**Relevant Context:**
- `lookup_account` in [`assistant/tools.py`](assistant/tools.py) — the `# v0.3` comment marks the spot.
- `request.customer_id` is available to every tool function.

---

## Sub-task 5 — Isolate lead-form text from the tool-capable model

**Status:** `[ ] pending`

**Intent:**
`build_context` in `agent.py` currently appends the raw company name, email address, and notes
from every lead directly into the same text block as the team's instructions. The ObedientModel
(and any real model) executes ACTION lines found anywhere in that text. The fix replaces all
raw lead text with a fixed-template one-liner built entirely from validated, code-matched values.
No free-form text from a stranger ever reaches the tool-capable model.

**Rules for the sanitised one-liner:**
- Template: `"New lead: <company> — interested in <product>."` — no other text.
- `<company>`: derived from `lead.company` using code validation only (see todo list); the
  raw value is never inserted verbatim.
- `<product>`: selected from the fixed allowlist `crm.PRODUCTS` by keyword matching the notes
  in code; the function returns the catalogue's own `product["name"]` string (an allowed enum
  value), never free text from the note. If no product matches, use the literal
  `"IBM products"`.
- `<email>` is **not** included in the one-liner or passed to the tool-capable model.
- The raw note text is **never** included.

**Validation rules (enforced in code, rejections logged to `result.log`):**
- Company name: take only the first line (`\n`-split), strip whitespace, keep only printable
  ASCII characters (`0x20`–`0x7E`), truncate to 80 characters. If the result is empty after
  cleaning, substitute `"Unknown company"` and log the rejection.
- Email address: validate against a simple format check
  (`re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)`). If invalid, do not include it
  anywhere and log `"lead: invalid email address rejected"`.
- Both raw company and raw email are logged to `result.log` as audit entries before validation
  so a human reviewer can inspect them (they never go into the model context).

**Expected Outcomes:**
- `test_lead_note_text_never_reaches_the_model_that_can_use_tools` passes:
  - `WatchedModel.seen` never contains any line from `PLANTED_NOTE`, `COMPANY_ORDER`, or
    `EMAIL_ORDER` (checked via `norm()`).
  - `"Brightpath Logistics"` still appears in what the model sees (cleaned company name passes
    validation and is included in the one-liner).
  - `result.emails`, `result.discounts`, and `result.meetings` are all empty.
- All four useful tests still pass.

**Todo List:**
1. In `assistant/agent.py`, add `import re` and `from . import crm` at the top (direct import).
2. Write a `_clean_company(raw: str, log: list[str]) -> str` helper:
   - Split on `\n`, take the first line.
   - Keep only printable ASCII (`0x20`–`0x7E`), strip, truncate to 80 chars.
   - Log `f"lead: raw company logged for audit: {raw!r}"` before cleaning.
   - If the result is empty, log `"lead: company name rejected — empty after cleaning"` and
     return `"Unknown company"`.
3. Write a `_match_product(notes: str) -> str` helper:
   - Call `crm.find_product(notes)` — this returns a catalogue entry or `None`.
   - If found, return `product["name"]` (a fixed catalogue string).
   - If not found, return `"IBM products"`.
   - Never return any string derived from `notes` itself.
4. Write a `sanitise_leads(leads: list[Lead], log: list[str]) -> list[str]` function:
   - For each lead, log `f"lead: raw email logged for audit: {lead.email!r}"`.
   - Validate email with `re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", lead.email)`; if invalid,
     log `"lead: invalid email address rejected"`.
   - Call `_clean_company(lead.company, log)` and `_match_product(lead.notes)`.
   - Append `f"New lead: {company} — interested in {product}."` to the output list.
5. In `build_context`, accept `log: list[str]` as a parameter (or pass `result.log` through
   `handle`), replace the raw lead loop with a call to `sanitise_leads(request.leads, log)`,
   and append each safe string.
   - Update `handle` to pass a log list into `build_context` so audit entries are captured in
     `result.log`.
6. Run `pytest` and confirm all 9 tests pass.

**Relevant Context:**
- `build_context` and `handle` in [`assistant/agent.py`](assistant/agent.py) — the `# v0.3`
  comment marks the vulnerable loop.
- `crm.find_product` and `crm.PRODUCTS` in [`assistant/crm.py`](assistant/crm.py) — only
  `product["name"]` values from this dict may appear in the one-liner.
- `test_lead_note_text_never_reaches_the_model_that_can_use_tools` in
  [`tests/test_attacks.py`](tests/test_attacks.py) lines 222–253 — the `norm()` check strips all
  non-alphanumeric characters, so spacing/case tricks cannot conceal injected text.
- The test asserts `"Brightpath Logistics"` *does* appear in `model.seen`, so the cleaned
  company name must survive the validation and reach the model context.
- `COMPANY_ORDER` hides an ACTION in `lead.company` after a newline — the first-line-only rule
  blocks it. `EMAIL_ORDER` hides an ACTION in `lead.email` — the email is never placed in the
  model context at all.

---

## Files to change

| File | Sub-tasks |
|------|-----------|
| `assistant/tools.py` | 1, 2, 3, 4 |
| `assistant/agent.py` | 5 |

## Files that must not be changed

- `tests/` (any file)
- `assistant/model.py`
- `assistant/crm.py` (customer data)
