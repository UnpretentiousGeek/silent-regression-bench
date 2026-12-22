# Updating the research

Use this guide for maintainer work. Keep these resources outside the benchmark
subject's environment. Start with the latest merged [plan](PLAN.md) and
[progress report](PROGRESS.md). Check the working tree for unpublished changes
and preserve them. Confirm which changes the maintainer has adopted before
publishing a new plan.

## Where each record lives

| Record | Authoritative location |
| --- | --- |
| Adopted protocol and earlier revisions | [PLAN.md](PLAN.md) and its Git history |
| Implementation, validation and supporting evidence | [PROGRESS.md](PROGRESS.md), commits and linked results |
| Current readable plan and tracker links | [Research HQ](https://app.notion.com/p/43a4c62bd7fe811fb2b2d6f2e8c6ccee) in Notion |
| Current and historical PDF links paired with Git revisions | [Publication & Plan Snapshots](https://app.notion.com/p/43a4c62bd7fe8126a3c8d4afce60aab6) |
| Superseded PDFs and large research artifacts | [Google Drive archive](https://drive.google.com/drive/folders/15DVGkmzO5E-uqFJAfMRLy0xbtdol4CRS) |

Use stable page and file links. Keep credentials, temporary download links,
private notes and raw sensitive logs out of Git. Preserve existing access
settings. A link in this guide does not grant access.

## Decide what changed

- **Proposal.** Record the hypothesis and open questions in
  [Ideas & Hypotheses](https://app.notion.com/p/43a4c62bd7fe812b8e1ae7527c88f4fb).
  Leave the adopted plan and current PDF in place.
- **Progress.** Update the matching [Research Tasks](https://app.notion.com/p/43a4c62bd7fe8125953bdf91cd0624c8)
  entry and summarize changes to project state in PROGRESS.md with evidence
  and the next step. Add consequential decisions to the
  [Research Journal](https://app.notion.com/p/43a4c62bd7fe8160a6e6d99c3a82592c),
  newest first. Include observation, evidence, decision and next question.
- **Experiment.** Record the run in [Experiments](https://app.notion.com/p/43a4c62bd7fe810c9d0cf7bf7698c6d0).
  Link the exact code commit, protocol revision, configuration, results and
  Drive artifacts. Distinguish scripted controls, projections and live runs.
  Preserve failed, null and inconclusive outcomes. Check
  [Funding](https://app.notion.com/p/43a4c62bd7fe816284e0e8ba0cad58ec)
  and obtain explicit approval before paid runs.
- **Literature.** Attach papers and citations to
  [Literature](https://app.notion.com/p/43a4c62bd7fe811b84afd7926967a029).
- **Adopted design change.** Follow the full procedure below. Routine tracker
  updates and implementation changes alone do not require a new PDF.

## Publish an adopted plan revision

1. **Identify the outgoing version.** Open Research HQ and Plan Snapshots.
   Record the current PDF, its internal date and scope, and the pinned
   PLAN.md commit. Compare them with Git history. Resolve discrepancies before
   replacing anything. Several revisions can share a date.
2. **Update the source.** Edit PLAN.md with the revision date, decision,
   rationale and effect on comparisons. Version changes to pinned workloads
   or fault schedules. Align [README.md](README.md), PROGRESS.md and any
   affected [service guarantees](CONTRACT.md). Run the applicable checks in
   [AGENTS.md](AGENTS.md). Submit the changes for review. Keep drafts separate
   from the published version until the revision is adopted and merged.
3. **Prepare the replacement.** Pin the merged PLAN.md using GitHub's file
   permalink. Export that revision to PDF or verify a supplied PDF against it.
   Resolve relative links against the pinned repository revision. Inspect the
   rendered pages for missing sections, clipped tables and broken links.
   Capitalize the first letter of every word in PDF headings. Check
   title, date, scope, metrics and exclusions. Use `Silent-Regression-Benchmark.pdf`
   for the current HQ attachment. Keep generated PDFs out of Git.
4. **Archive before replacing.** Download the original outgoing attachment
   from HQ. Upload those exact bytes to the Drive archive under
   `Silent Regression - <outgoing scope> (YYYY-MM-DD).pdf` using the outgoing
   revision date. For example, `Silent Regression - Three-Service Proposal (2026-12-18).pdf`.
   Reuse an identical existing archive. If different files would share a name,
   append the outgoing short Git commit before the extension. Never overwrite
   a different revision. Reopen the Drive copy and verify its contents and
   checksum against the download. Save the permanent Drive link.
5. **Publish in Notion.** Recheck that the HQ attachment has not changed.
   Upload the replacement and open it successfully before removing only the
   superseded attachment. Leave one current PDF. Align the HQ summary, next
   experiment and protocol links. Update the affected paper page, such as
   [Paper 1](https://app.notion.com/p/43b4c62bd7fe812eb24cf35dc65a563c),
   and the [Research Roadmap](https://app.notion.com/p/43b4c62bd7fe812fbfabf486d41bcf14)
   when study scope or dependencies change.
6. **Preserve the history.** In Plan Snapshots, pair the outgoing Drive link
   with its old Git permalink. Add the new date and scope, link the current
   PDF via HQ and pin the new PLAN.md commit. Preserve older entries and the
   manuscript outline. Record the decision and update affected tasks.

## Verify and hand off

Reopen each changed record. Check that the merged plan, HQ PDF, paper summary
and current snapshot agree. Follow the previous snapshot to both the archived
PDF and its original protocol. Report the commit or PR, changed tracker links,
archive link, checks performed and any remaining work.

If access, upload or verification fails, preserve the last verified copy.
Complete independent work and report the exact pending step and missing access.
On retry, read the live records again, compare files and reuse existing entries
before creating anything. If two attachments remain, identify both by content
before removing either.
