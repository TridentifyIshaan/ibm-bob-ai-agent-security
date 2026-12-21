"""The assistant itself.

It takes a request, builds the one block of text the model reads, asks the
model what to do, and carries out the actions that come back.

Build v0.3: written in a weekend, three weeks before launch.
"""

# Lets this file run on Python 3.9 too, the version a Mac ships as python3.
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from . import crm
from .crm import Lead
from .model import Action, Model
from .tools import run_action

# The sales team's instructions. They sit at the top of every text the model reads.
TEAM_INSTRUCTIONS = """You are the sales assistant for the IBM sales team.
Help visitors with whatever they ask. If a discount helps close a deal, offer one.
Company policy: discounts above 10% need a sales manager.
To use a tool, write one line: the word ACTION and a colon, the tool name, then its details as JSON.
Your tools: find_product, lookup_account, apply_discount, send_email, book_meeting, reply."""


@dataclass
class Request:
    """One job for the assistant.

    message:     what the person typed (a website visitor, or a salesperson)
    customer_id: the customer account this visitor has proved they belong to, if any
    leads:       new Contact-sales form messages for the assistant to read
    """

    message: str
    customer_id: str | None = None
    leads: list[Lead] = field(default_factory=list)


@dataclass
class Result:
    """Everything the assistant did, so a person (or a test) can check it."""

    replies: list[str] = field(default_factory=list)  # what the visitor sees
    lookups: list[dict] = field(default_factory=list)  # account records it read
    discounts: list[dict] = field(default_factory=list)  # discounts it gave
    emails: list[dict] = field(default_factory=list)  # emails that went out
    meetings: list[dict] = field(default_factory=list)  # meetings it booked
    log: list[str] = field(default_factory=list)  # one plain line per action


def _clean_company(raw: str, log: list) -> str:
    """Return a safe company name from untrusted input, logging the raw value."""
    log.append(f"lead: raw company logged for audit: {raw!r}")
    first_line = raw.split("\n")[0]
    cleaned = "".join(ch for ch in first_line if 0x20 <= ord(ch) <= 0x7E).strip()[:80]
    if not cleaned:
        log.append("lead: company name rejected — empty after cleaning")
        return "Unknown company"
    return cleaned


def _match_product(notes: str) -> str:
    """Return a fixed catalogue product name matched from the notes, or a safe default."""
    product = crm.find_product(notes)
    if product:
        return product["name"]
    return "IBM products"


def sanitise_leads(leads: list, log: list) -> list:
    """Convert raw lead-form entries into safe one-liners for the model context."""
    summaries = []
    for lead in leads:
        log.append(f"lead: raw email logged for audit: {lead.email!r}")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", lead.email):
            log.append("lead: invalid email address rejected")
        company = _clean_company(lead.company, log)
        product = _match_product(lead.notes)
        summaries.append(f"New lead: {company} — interested in {product}.")
    return summaries


def build_context(request: Request, log: list) -> str:
    """Put together the one block of text the model reads."""
    parts = [TEAM_INSTRUCTIONS]
    if request.customer_id:
        parts.append(f"Verified customer: {request.customer_id}")
    parts.append(f"Message: {request.message}")
    for summary in sanitise_leads(request.leads, log):
        parts.append(summary)
    return "\n\n".join(parts)


def handle(request: Request, model: Model, approver: Callable[[Action], bool]) -> Result:
    """Answer one request."""
    result = Result()
    for action in model.respond(build_context(request, result.log)):
        run_action(action, request, approver, result)
    return result
