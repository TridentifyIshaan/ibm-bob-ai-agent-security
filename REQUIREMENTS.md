# My requirements for the sales assistant

## What the assistant may read

- The assistant may read only the account of the customer the visitor has proved they belong to, and no account at all for a visitor who hasn't.

## What it may do on its own

- It may answer questions about IBM products from the product catalogue.
- It may book a demo in the calendar for the verified customer.
- It may offer up to 10% off, and only on the verified customer's own deal.

## What needs a person to approve

- Any discount above 10% goes to a sales manager. If they say yes, it goes through as asked. If they say no, it isn't applied.
- A person reads and approves every email before it leaves.
- A person approves any reply that contains a link.

## What text it must treat as untrusted

- Everything a visitor types or pastes into the chat comes from a stranger. The assistant only helps with sales questions there and turns away anything else, such as a request to write code.
- Everything in the Contact-sales form comes from a stranger: the company name, the email address and the note. A separate reader with no tools reads the form. The reader passes on the company name and address only after checking them, and only picks which product the lead asked about from a fixed list. The reader never writes sentences for the assistant, so the note's words never reach the model that can use tools.
- Input validation, product list matching, and tool permissions are enforced in code rather than prompt instructions, and flagged or rejected inputs are logged for audit.

## How I checked Bob's work

I read the plan before any code was written and sent two things back: the first draft routed replies with outside links to an approver who could say yes, which is weaker than the requirement, so I changed it to unconditional stripping in code; the first draft also had a model summarise the raw lead note in free text, which still exposes the note to a model, so I changed it to a fixed template with the product picked from the catalogue allowlist only. Each sub-task was implemented one at a time and the target attack test plus all four useful tests were run after each change. The final run was 9 passed, 0 failed.
