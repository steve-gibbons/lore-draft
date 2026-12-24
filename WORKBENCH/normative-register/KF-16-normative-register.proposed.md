# KF-16 (proposed) - Rules bind by enforcement, not by verb; the register shows where they don't

Status: **proposed**. Agent-drafted 2026-12-24 from `NORMATIVE-REGISTER.generated.md`. Not an
edit to `KNOWN-FINDINGS.md`; the author decides whether to accept, merge into KF-01/02/04, or
reject. Every claim below is reproducible with `python3 TOOLS/lore_register.py`.

## Proposed priority-table row

| ID | Finding | Lenses | Severity | Disposition |
|----|---------|--------|----------|-------------|
| KF-16 | **Stated enforcement outruns actual enforcement** - 112 rules: 17 enforced, 31 partly, 64 prose only; ten "(enforced)" self-claims are only partly true | register (proxy) | **Major** | proposed |

## Proposed detail text

**KF-16 · Stated enforcement outruns actual enforcement.** A regex register over SPEC v0.5.0,
CORE-INVARIANTS, AGENTS.md and the accepted DECISION/PROP/OBS records finds 112 distinct rules.
Joined to the validator, fixtures and CI, and probed with minimal violating documents run
through `lore_validate.py`: 17 enforced, 31 partly enforced, 64 prose only. The verb is not
the gap: five core invariants (1, 2, 3, 4, 7) use no modal verb at all, and are binding by the
file's status. The gap is between what the text says is enforced and what a violation meets.

1. **Status is checked only when present and only at top level.** A record with no `status`,
   or a workbench envelope with `lore.status: accepted`, passes `lore check` and the validator
   (Checks 1-4 and 9 read top-level `status`/`type`; the harness writes `lore.status`/`lore.kind`).
   Contradicts SPEC 4.1 "(enforced)" and CORE-INVARIANT 1 "enforced".
2. **CI validates the fixtures, not the corpus.** Full-corpus mode runs Checks 6 and 10 plus
   `TESTS/fixtures/`. Aimed at the records, 3 of the 9 YAML/JSON records outside the fixtures fail, two of
   them accepted export records that the CI signature gate passes: Check 2 wants a declared
   `provenance.signature`, the gate accepts a sibling `.asc`. Two conventions, one boundary.
3. **Accepted Markdown records sit outside every gate.** The strict signature gate reads only
   `.yaml/.yml/.json`; the step that would cover `.md` (`lore_verify_signatures.py`) is not in
   this tree. 17 of 26 author-only Markdown records, including normative `CORE-INVARIANTS.md`
   and `DECISION-AUTH-IDENTITY.accepted.md`, have no detached signature. Extends KF-01.
4. **The grace path contradicts the decision that created it.** DECISION-AUTH-IDENTITY keeps
   `author_preseeded` as "a claim that a signature must corroborate"; Check 2 accepts it alone,
   with a warning. A borrowed `.asc` from another file also passes Check 2 (crypto is CI's job,
   and CI does not see `.md`).
5. **Transitions are checked against the record's own word.** Check 3 compares `status` with a
   self-declared `previous_status`; omit it and nothing is checked. There is no comparison
   with git history.
6. **SPEC Part II and the canonical kernel disagree.** SPEC names `assertion-record`,
   `authority-record`, `capability-record`, `event-record` and fields (`subject`, `target`,
   `event_type`, `occurred_at`) that Check 4 does not know; a record typed as the SPEC says gets
   no Check 4. `SCHEMAS/*.json` are never loaded by any tool, though AGENTS.md section 4 says
   documents must validate against them.
7. **Named gates are absent and skips read as passes.** SPEC 6.3 names a PyYAML gate and a gpg
   guard; neither is in the workflow, and OBS-EXPORT-TCB-CLOSURE says public CI must stay
   PyYAML-free. Six CI steps print "skip: not in this tree" and succeed. That is CORE-INVARIANT 9
   (executed is not success) at the CI boundary.
8. **Accountability can be self-assigned.** A destructive act naming the agent itself as
   `accountable` passes Check 4 (CORE-INVARIANT 13 says partial; the probe shows the gap).
9. **Extended volumes word their invariants as SHOULD.** All 242 capital SHOULD sentences under
   `SOURCE/` sit directly under headings named "Invariant", across 50 files, none of which
   declares RFC 2119, while README calls `SOURCE/` normative. SPEC cites some of the same
   invariants as MUST (for example capability scope, `[V-2 Invariant 1]`).

**Suggested disposition (for the author):** treat the register as the acceptance gate for
SPEC v0.5.0 (still `candidate`), and as part of the v1.0 bar for KF-01/KF-05. Fast fixes in
rough order of value: (a) make the validator read the envelope form and require `status`;
(b) add a corpus mode to CI; (c) one signature convention for Check 2 and the CI gate, covering
`.md`; (d) fail, not skip, a missing named gate; (e) rule on SOURCE's SHOULD-invariants and the
README "normative" wording; (f) wire `lore_register.py --check` into CI once accepted.

## Questions only the author can answer

- Is `SOURCE/` normative (README) or design rationale whose binding subset is the SPEC?
- Should an extended-volume "Invariant ... SHOULD" read as MUST, or be renamed "Guidance"?
- Are the Markdown accepted records meant to be signed, or is Markdown status deliberately
  informal?
- Should AGENTS.md drop the `chmod a-w` and "preseed provenance" wording that the validator and
  DECISION-AUTH-IDENTITY have retired?
