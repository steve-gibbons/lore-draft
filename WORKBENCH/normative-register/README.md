# Normative register (candidate)

Status: **candidate**. Agent-produced at the author's request (2026-12-24). Confers no authority;
the author is the sole authority on what is a rule and on every verdict.

## What it answers

For every binding sentence in the governed text: *what stops this rule from being broken?*

The question "should or must?" turns out to be the smaller one. LORE's enforcement lives in the
validator, not in the verbs: five of the fifteen core invariants carry no modal verb at all, and
the SPEC's 110 MUST / MUST NOT lines bind only as far as a check, fixture or CI gate backs them.
So the register lists each rule, names the enforcement point, and proves the link by running
the repo's own fixtures plus small probes through `TOOLS/lore_validate.py`.

## Files

| File | What it is | Status |
|---|---|---|
| `../../TOOLS/lore_register.py` | Stdlib-only regex extractor, joiner and evidence runner | candidate tool |
| `register-map.candidate.yaml` | The only place judgement lives: one entry per extracted statement, plus the probe documents | candidate |
| `NORMATIVE-REGISTER.generated.md` | The register itself, regenerated from the two above | generated |
| `KF-16-normative-register.proposed.md` | Proposed KNOWN-FINDINGS text for the author to accept, edit or reject | proposed |

## How a verdict is computed

- **Enforced**: an enforcement point exists in this tree, a negative fixture or probe shows it
  rejecting a violation, and no probe shows a way round it.
- **Partly enforced**: a point exists, but the mapping marks the coverage partial, or a probe
  shows a violation that is accepted, or nothing in this tree proves the point works.
- **Prose only**: no enforcement point in this tree.

Corpus-level checks (6 and 10) count as proven because CI runs them on the real tree.
Field rules marked Enforced hold for the canonical kernel kind (`authority`, `capability`, ...);
SPEC Part II names some kinds differently (`authority-record`, ...), and a record typed that way
gets no Check 4 at all (see the `S-2.x-type-*` rows).

## Scope and extraction rules (deterministic)

- Files: `SPEC/*.md`, `CORE-INVARIANTS.md`, `AGENTS.md`, root `DECISION-*`, `PROP-*`, `OBS-*`
  `.accepted.md` records.
- A file that declares RFC 2119 is read capitals-only (RFC 8174). Other files are read for
  `must`, `must not`, `never`, `cannot`, `shall`, `may not`, in either case.
- Each numbered invariant in `CORE-INVARIANTS.md` is one rule, whatever verb it uses.
- Units are sentences; a lead ending in `:` binds the list under it ("Agents MUST NOT:").
- In the SPEC, a table row with a `MUST` cell is a field rule. Tables in records are analysis
  and are skipped. YAML front matter and fenced code are skipped.
- Each statement's key is a hash of file, section and text. Edit a rule and its key changes, so
  `--check` reports it as untriaged until the mapping is updated.

## Commands

```sh
python3 TOOLS/lore_register.py --check     # exit 1 on drift or broken evidence
python3 TOOLS/lore_register.py --out WORKBENCH/normative-register/NORMATIVE-REGISTER.generated.md
python3 TOOLS/lore_register.py --extract   # raw TSV extraction
```

No `lore register` verb is added: per PROP-LORE-VERB-COMMAND-FORM, a new verb is surfaced for
the author to register deliberately. Nor is the check wired into CI; that is the author's call.

## Limits

- Measures this tree only. The public draft is an export; gates the CI workflow skips as
  "not in this tree" may exist in the private corpus.
- The mapping is one reader's judgement. Every classification (rule, restatement, description,
  principle) is open to the author's correction.
- Out of scope for now: `GUIDELINES/`, `LESSONS_LEARNED/`, `META-CONTEXT/*.accepted.md`, and
  the SHOULD-level rules in the SPEC.
