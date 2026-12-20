# Outreach preparation

Review draft · 20 December 2026 · No outreach sent

## Who to approach

| Prospect | First request | Decision before follow-up |
| --- | --- | --- |
| Existing Anthropic credit application contact | Confirm the pending pilot amount, permitted models, expiration and billing controls | Avoid duplicate applications. Budget only confirmed credits. |
| Evaluation teams at coding agent vendors, starting with Anthropic and Cursor | Ask a researcher who owns regression evaluations to review a paired failure example | Identify a budget owner, publication terms and whether cross-model comparisons are acceptable. |
| Payment reliability teams at Stripe and Adyen | Invite a staff engineer to critique recovery assumptions using synthetic examples | Ask for a technical review first. Request sponsorship only after identifying a relevant evaluation need. |
| [AWS Cloud Credit for Research](https://aws.amazon.com/government-education/research-and-technical-computing/cloud-credit-for-research/faqs/) | Check applicant and workload eligibility for isolated worker costs | Track hosting separately. Do not count AWS credits toward direct Anthropic invoices. |
| [Coefficient Giving](https://coefficientgiving.org/funds/navigating-transformative-ai/funding-for-work-that-builds-capacity-to-address-risks-from-transformative-ai/) | Check whether a public evaluation resource fits a current funding call | Pursue only if the scope and application window match. |

These are leads, with no implied relationship or commitment. Start with 10–15
discovery conversations, including 5–8 training researchers or buyers. Record
the contact's role, last incident, current evaluation, prior spend, budget
owner, evidence needed, permission to quote and next agreed step. Keep
personal details out of Git.

## Technical review email

**Subject** Can your release tests catch a double charge after a lost reply?

Hi [name],

We are studying payment upgrades that pass visible tests but lose a guarantee
the previous version demonstrated. In a controlled test, nine of ten
intentionally broken services passed visible tests. A separate checker
detected all ten. We plan to test whether agents preserve these guarantees when they can
edit multiple files, run tests and debug before submission.

Would you have 20 minutes to walk through one synthetic retry failure and
tell us how your team would evaluate it? We do not need customer data or
access to your systems.

## Funding email after the pilot

**Subject** Funding a matched replication of coding-agent payment upgrades

Hi [name],

Our five-round comparison of tool-using agents measured [billed cost per set] and [paired
variability by model]. We propose [set counts] across [approved starting
services] for [amount] in inference support. We will report all outcomes,
including inconclusive comparisons, and share a reproducible evaluation
package. Would you review the attached design and introduce us to the
person who approves evaluation credits?

## Follow-up

After five business days, send one short follow-up offering a redacted case
and the [brief](sponsorship.md). If the recipient declines, close the lead.
Before sending a funding request, replace every bracketed field with verified
data and agree on attribution, release boundaries, cost reporting and a cap.
