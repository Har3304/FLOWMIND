# FLOWMIND — Build instructions for Claude

This package is self-contained. The master prompt is the authoritative specification. The three PNGs are original, conceptual references for layout and design. No application source or real benchmark outcomes are included.

## Start a new project

1. Extract the ZIP into or alongside the intended project directory. Keep the Markdown and reference images together. An empty Git repository is suitable. Preserve existing unrelated work if using an established repository.
2. Provide CLAUDE_INSTRUCTIONS.md, FLOWMIND_MASTER_PROMPT.md and the three images in Reference_Images/ to Claude (or grant Claude Code access to the extracted directory). Ask it to read/inspect all of them before building. If it cannot see local images, attach all three directly.
3. Enable web research for validating the cited competitors during initial discovery. Do not provide secret API keys in chat or commit them to Git. Configure an untracked server-side .env if live LLM functionality is needed.
4. Paste this instruction into Claude:

> Read FLOWMIND_MASTER_PROMPT.md completely, including the visual reference and mandatory completion report sections. Inspect all three PNGs in Reference_Images/. Use them as inspiration for the original interface, applying the six switchable themes consistently. Verify the competitor references and prioritize the project's acceptance workflow. Implement, test and document a working independent repository inside the assigned project directory. Use actual backend functionality and data-driven activity animations. Keep STATUS.md and a traceable requirements matrix from the beginning. Do not stop at a plan or static UI. Continue ordinary local implementation without unnecessary approval pauses. Fix defects and rerun tests. At completion (or at a genuine interruption) write the honest COMPLETION_REPORT.md and supporting evidence as specified, with real executed checks, exact limitations and separately measured implementation and verification coverage. No fabricated metrics, test counts, claims or mocked results presented as live.

## Optional independent follow-up audit

After implementation, open a fresh Claude session with the resulting repository, this specification and reference images. Use:

> Perform an evidence-first independent audit of the repository against FLOWMIND_MASTER_PROMPT.md, especially sections 9–10. Examine the actual implementation and tests. Re-run the critical acceptance, permission, recovery and browser checks with fresh fixtures where possible, and inspect actual outputs against independent expectations. Verify every material claim in COMPLETION_REPORT.md, reporting any disagreement, missing feature, false-positive test, placeholder or environment blocker. Distinguish real integrations from mocks and untested paths. Produce AUDIT_REPORT.md with requirement IDs, evidence, actual commands/results, corrected coverage and readiness verdict. Do not change the implementation during this audit. Suggest concrete fixes with acceptance tests. If blocked, report exactly what could not be verified.

Once that report is available, use it as a repair backlog. The initial build report and fresh audit can expose practical gaps; neither alone guarantees commercial demand or production readiness.
