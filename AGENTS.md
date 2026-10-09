# Agent Instructions

## Repository State

- Phase 0 provides a standard-library Python structural inspector in `src/progress_decompiler/`; it is not a functional decompiler.
- Read `PRD.md` before designing implementation; it defines product scope, evidence requirements, safety rules, and acceptance gates.
- Run Phase 0 tests with `PYTHONPATH=src python -m unittest discover -s tests -v` or `F5: Phase 0 Tests`. No verified lint, typecheck, CI, desktop UI, or packaging workflow exists.
- `.opencode/package.json` only declares the OpenCode plugin dependency; it is not the application toolchain.

## Reference Corpus

- `referencias/` is the complete recursive study corpus. Index every `.r`, `.p`, and `.w` under it; do not assume the top level or a fixed file list.
- `.r` files are compiled Progress/OpenEdge R-code binaries. `.p` and `.w` files are pre-compilation ABL sources.
- Match files by relative path and basename first, then verified R-code metadata. Preserve unmatched and ambiguous files in reports; never choose an ambiguous source arbitrarily.
- Treat corpus files as read-only. Never rename, overwrite, or rewrite originals.
- Never copy a paired `.p`/`.w` into output as if it were a decompilation. Reference sources are validation oracles only; real reconstruction must use `.r` input evidence.

## Implementation Constraints

- Read `.r` as untrusted data only. Validate offsets, lengths, segment bounds, and internal references; never execute R-code.
- Keep input decoding separate from output encoding. Required reconstructed `.p` output is CP850; unrepresentable characters must be reported, never silently replaced.
- Every recovered element needs provenance: source offset, parser/rule, and confidence. Strings or recognized procedure names alone are not functional decompilation.
- Default operation is local. Optional OpenEdge compilation requires explicit user configuration and isolated temporary output; never execute compiled input automatically.
- Preserve honest result classes: metadata, partial/non-compilable, compilable/unvalidated, or compilation-validated.

## Encoding Policy

- Preserve CP850 for every reconstructed `.p` artifact; do not silently convert generated source to UTF-8 or another codepage.
- Detect and record source/input encoding separately from output encoding; `.r` text segments must not be assumed to use CP850.
- Reject or explicitly report characters not representable in CP850, including location and affected output; never replace them silently with `?`.
- Verify emitted file bytes as CP850 in automated validation before labeling output valid.

## Baseline Validation

- Initial corpus check must include `referencias/matador.r` and verify its 12 identifiable procedure names while stating that this is structural extraction, not body recovery.
- Progress only after controlled minimal samples demonstrate verified opcode/operand interpretation and at least one functional reconstruction; otherwise label the product an inspector/partial reconstructor, not a full decompiler.

## Verification

- Every implemented behavior must have automated coverage before it is reported built. Keep a working VS Code F5 launch for the relevant test suite; Phase 0 uses `F5: Phase 0 Tests` in `.vscode/launch.json`.

## Commit Policy

- Commit only when explicitly requested; do not amend, force-push, or create empty commits.
- Before committing, inspect `git status`, `git diff`, and `git log --oneline -10`; stage only intended files.
- Never commit secrets, generated analysis output, or changes to the read-only `referencias/` corpus unless explicitly requested.
- Use a concise Conventional Commit message matching the repository's existing style; no established style exists yet.
- Develop in progressive stage branches, one product phase or cohesive milestone per branch; branch from the latest integration branch.
- Name stage branches `stage/<number>-<short-slug>`; keep numbering aligned with the PRD roadmap: `0-viabilidade`, `1-mvp-desktop`, `2-reconstrucao`, `3-ampliacao`, `4-producao`.
- Keep commits small, ordered, and independently reviewable; each commit must leave the tree coherent and record one logical change.
- Integrate stages in roadmap order; do not merge a later stage while its stated prerequisite or acceptance gate remains unverified.
- Before closing a stage branch, record verification results and known gaps in the commit or accompanying report; never imply functional decompilation before the PRD gate passes.
