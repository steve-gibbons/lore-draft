#!/usr/bin/env python3
"""TOOLS/lore_register.py - the LORE normative register (candidate).

Answers one question for every binding sentence in the governed text: *what stops this
rule from being broken?* It lists every MUST / MUST NOT / SHALL (and, where no RFC 2119
declaration exists, every lowercase must / never / cannot) with file and line, joins each
to the enforcement point that stops it (validator check, CI gate, hook, harness code), and
proves the join with the repo's own fixtures plus small inline probes run through the real
validator. The verdict per rule is computed, not asserted:

    Enforced        an enforcement point exists in this tree AND a negative fixture or
                    probe shows it rejecting a violation AND no probe shows a gap
    Partly enforced a point exists, but the curator marked the coverage partial, OR a
                    probe shows a violation that slips through, OR nothing proves it
    Prose only      no enforcement point in this tree

Deterministic by design (CORE-INVARIANT 15a/b): stdlib only, plain regexes, no NLP.
Judgement lives in ONE reviewable file - the mapping
(WORKBENCH/normative-register/register-map.candidate.yaml) - and this tool checks that file
against the corpus: a new or edited rule with no mapping, a mapping whose rule vanished, a
cited fixture that does not behave as cited, or an enforcement point whose code is gone all
fail --check. Represent, then enforce (CORE-INVARIANT 10).

Usage:
  python3 TOOLS/lore_register.py                 # print the register (markdown)
  python3 TOOLS/lore_register.py --out PATH      # write it
  python3 TOOLS/lore_register.py --check         # exit 1 on drift / broken evidence
  python3 TOOLS/lore_register.py --extract       # raw extraction only (TSV)
  python3 TOOLS/lore_register.py --json          # machine-readable register

Agent-produced. Status: candidate. Confers no authority; the author decides what is a rule.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, HERE)

import lore_yaml  # noqa: E402  (the corpus's own dependency-free YAML reader)

MAP_PATH = os.path.join('WORKBENCH', 'normative-register', 'register-map.candidate.yaml')

# ---------------------------------------------------------------------------------------
# 1. Extraction
# ---------------------------------------------------------------------------------------
# Files that declare RFC 2119 are read capitals-only (RFC 8174: lowercase is not normative).
RFC_DECL = re.compile(r'RFC\s?2119')
RFC_KW = re.compile(r'\b(MUST NOT|MUST|SHALL NOT|SHALL|REQUIRED)\b')
LOW_KW = re.compile(r'\b(MUST NOT|MUST|SHALL NOT|SHALL|must not|must never|must|'
                    r'shall not|shall|never|cannot|may not)\b')
HEADING = re.compile(r'^(#{1,6})\s+(.*)$')
LIST_ITEM = re.compile(r'^\s*(?:[-*+]|\d+\.)\s+')
FENCE = re.compile(r'^\s*(```|~~~)')
TABLE_ROW = re.compile(r'^\s*\|.*\|\s*$')
TABLE_SEP = re.compile(r'^\s*\|[\s:|-]+\|\s*$')
# The text's own claim about itself: SPEC writes "(enforced - Check 7)", CORE-INVARIANTS
# writes "- *enforced (validator Check 1)*" or "*partially enforced ...*".
SPEC_TAG = re.compile(r'\((enforced|asserted|deferred|open)\b|'
                      r'-\s+\*(enforced|partially enforced|partial|asserted|manifest-verified)')


def claim_of(text):
    m = SPEC_TAG.search(text)
    if not m:
        return None
    c = m.group(1) or m.group(2)
    return {'partially enforced': 'partial', 'manifest-verified': 'enforced'}.get(c, c)
# Sentence boundary: end punctuation, whitespace, then something that starts a sentence.
SENT_SPLIT = re.compile(r'(?<=[.!?])\s+(?=[A-Z`*(\[_"])')


def default_scope():
    pats = ['SPEC/*.md', 'CORE-INVARIANTS.md', 'AGENTS.md',
            'DECISION-*.accepted.md', 'PROP-*.accepted.md', 'OBS-*.accepted.md']
    out = []
    for p in pats:
        out += sorted(glob.glob(os.path.join(REPO, p)))
    return [os.path.relpath(p, REPO).replace(os.sep, '/') for p in out]


def norm(s):
    return re.sub(r'\s+', ' ', s).strip()


def make_key(rel, section, text):
    h = hashlib.sha256(f'{rel}\n{section}\n{norm(text)}'.encode('utf-8')).hexdigest()
    return h[:12]


def _blocks(lines):
    """Yield (start_line, kind, [(lineno, text)], section) logical markdown blocks."""
    section = ''
    in_fence = False
    cur, cur_kind = [], None

    def flush():
        nonlocal cur, cur_kind
        if cur:
            yield_list.append((cur[0][0], cur_kind, cur, section))
        cur, cur_kind = [], None

    yield_list = []
    for n, raw in enumerate(lines, 1):
        line = raw.rstrip('\n')
        if FENCE.match(line):
            flush()
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = HEADING.match(line)
        if m:
            flush()
            section = norm(m.group(2))
            continue
        if not line.strip():
            flush()
            continue
        if TABLE_ROW.match(line):
            flush()
            if not TABLE_SEP.match(line):
                yield_list.append((n, 'table', [(n, line)], section))
            continue
        body = re.sub(r'^\s*>\s?', '', line)          # blockquotes read as prose
        if LIST_ITEM.match(body) or cur_kind == 'table':
            flush()
            cur_kind = 'item'
        elif cur_kind is None:
            cur_kind = 'para'
        cur.append((n, body))
    flush()
    return yield_list


# Files whose numbered list items are each a rule, whatever verb they use: a normative
# invariant list binds by its status, not by its modal words.
ITEM_MODE = {'CORE-INVARIANTS.md': 'Invariants (the irreducible core)'}


def _strip_front_matter(lines):
    if lines and lines[0].strip() == '---':
        for i in range(1, len(lines)):
            if lines[i].strip() == '---':
                return [''] * (i + 1) + lines[i + 1:]
    return lines


def _prose(rows):
    joined, offsets = '', []
    for n, t in rows:
        offsets.append((len(joined), n))
        joined += t.strip() + ' '
    return joined, offsets


def _line_of(offsets, idx, default):
    line_no = default
    for off, n in offsets:
        if off <= idx:
            line_no = n
    return line_no


def extract_file(rel):
    path = os.path.join(REPO, rel)
    with open(path, encoding='utf-8') as fh:
        lines = _strip_front_matter(fh.readlines())
    rfc = bool(RFC_DECL.search(''.join(lines)))
    kw = RFC_KW if rfc else LOW_KW
    item_section = ITEM_MODE.get(rel)
    blocks = _blocks(lines)
    out = []

    def add(line, section, form, modal, text, tag):
        out.append(dict(file=rel, line=line, section=section, form=form,
                        modal=sorted(set(modal)) or ['(declarative)'], text=norm(text),
                        spec_tag=tag))

    i = 0
    while i < len(blocks):
        start, kind, rows, section = blocks[i]
        i += 1
        if kind == 'table':
            if not rfc:
                continue  # option/comparison tables in records are analysis, not rules
            n, line = rows[0]
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            if 'MUST' in cells or 'REQUIRED' in cells:          # field-requirement row
                field = cells[0].strip('`')
                note = cells[-1] if len(cells) > 3 else ''
                text = f'field `{field}` is required ({cells[1]}){": " + note if note else ""}'
            elif kw.search(line):
                text = ' | '.join(cells)
            else:
                continue
            add(n, section, 'table', kw.findall(line), text, None)
            continue
        joined, offsets = _prose(rows)
        tag = claim_of(joined)
        if item_section and section == item_section and re.match(r'^\s*\d+\.', rows[0][1]):
            add(rows[0][0], section, 'invariant', kw.findall(joined), joined, tag)
            continue
        pos = 0
        sents = SENT_SPLIT.split(joined)
        for si, sent in enumerate(sents):
            idx = joined.find(sent, pos)
            pos = idx + len(sent)
            found = kw.findall(sent)
            if not found:
                continue
            if rfc and re.search(r'RFC\s?2119', sent):
                continue  # the declaration itself
            line_no = _line_of(offsets, idx, rows[0][0])
            # A lead that ends in ':' binds the list that follows ("Agents MUST NOT:").
            if si == len(sents) - 1 and sent.rstrip().endswith(':') and i < len(blocks) \
                    and blocks[i][1] == 'item' and blocks[i][3] == section:
                lead = sent.rstrip()
                while i < len(blocks) and blocks[i][1] == 'item' and blocks[i][3] == section:
                    ib = blocks[i]
                    itxt, _ = _prose(ib[2])
                    itxt = LIST_ITEM.sub('', itxt, count=1)
                    add(ib[0], section, 'rfc' if rfc else 'lower',
                        found, f'{lead} {itxt}', claim_of(itxt) or tag)
                    i += 1
                continue
            add(line_no, section, 'rfc' if rfc else 'lower', found, sent, tag)
    for s in out:
        s['key'] = make_key(s['file'], s['section'], s['text'])
    return out


def extract(scope):
    stmts = []
    for rel in scope:
        stmts += extract_file(rel)
    return stmts


# ---------------------------------------------------------------------------------------
# 2. Enforcement points: what can actually stop a violation, and where its code lives.
#    A point whose locator is not found is reported as absent (it may live in a private
#    tree; this register measures THIS tree).
# ---------------------------------------------------------------------------------------
POINTS = {
    # validator checks (lore_validate.py) - provable by fixture/probe
    'check-1': ('TOOLS/lore_validate.py', r'Check 1 Fail', 'validator',
                'Check 1: status, when present, is in the closed enum'),
    'check-2': ('TOOLS/lore_validate.py', r'Check 2 Fail', 'validator',
                'Check 2: author-only status bound to a registered signer + .asc on disk'),
    'check-3': ('TOOLS/lore_validate.py', r'Check 3 Fail', 'validator',
                'Check 3: previous_status -> status follows the matrix (when declared)'),
    'check-4': ('TOOLS/lore_validate.py', r'Check 4 Fail', 'validator',
                'Check 4: per-kind required fields and kernel distinctions'),
    'check-5': ('TOOLS/lore_validate.py', r'Check 5 Fail', 'validator',
                'Check 5: sha256 matches path, when both present and the file exists'),
    'check-6': ('TOOLS/lore_validate.py', r'Check 6 Fail', 'validator',
                'Check 6: INTAKE/raw matches RAW-MANIFEST.sha256'),
    'check-7': ('TOOLS/lore_validate.py', r'Check 7 Fail', 'validator',
                'Check 7: object-ref has a string target_id (local resolution is advisory)'),
    'check-8': ('TOOLS/lore_validate.py', r'Check 8 Fail', 'validator',
                'Check 8: derived/generated/transformation-record has a non-empty inputs list'),
    'check-9': ('TOOLS/lore_validate.py', r'Check 9 Fail', 'validator',
                'Check 9: proposal-record keeps an agent-writable status'),
    'check-10': ('TOOLS/lore_validate.py', r'Check 10 Fail', 'validator',
                 'Check 10: CORPUS-MANIFEST.yaml required fields + registry paths'),
    # CI gates (.github/workflows/validate.yml) - provable by the workflow running them
    'ci-validate': ('.github/workflows/validate.yml', r'python3 TOOLS/lore_validate\.py', 'ci',
                    'CI runs the validator on every push and pull request'),
    'ci-author-sig': ('.github/workflows/validate.yml', r'lore_verify_author_sig\.py --strict',
                      'ci', 'CI gpg-verifies author-only YAML artifacts against a trusted root'),
    'ci-manifest-stale': ('.github/workflows/validate.yml', r'lore_build_manifest\.py --check',
                          'ci', 'CI fails a hand-edited or stale CORPUS-MANIFEST.yaml'),
    'ci-sigguard': ('.github/workflows/validate.yml', r'__sigguard__\.asc', 'ci',
                    'CI fails if .gitignore would hide detached signatures'),
    'ci-register': ('.github/workflows/validate.yml', r'lore_register\.py --check', 'ci',
                    'CI fails on normative-register drift'),
    # pre-commit hook (opt-in: must be installed by hand)
    'hook-precommit': ('TOOLS/hooks/pre-commit-hash-check.sh', r'lore_validate\.py', 'hook',
                       'pre-commit hook runs the validator (opt-in install)'),
    # harness code paths (runtime guards, not corpus checks)
    'harness-create-status': ('TOOLS/lore_objects.py', r'is not agent-writable in this harness',
                              'runtime', 'lore create refuses a non-agent-writable status'),
    'harness-create-kind': ('TOOLS/lore_objects.py', r'is the abstract base and cannot be stored',
                            'runtime', 'lore create refuses bare object / projections / unknown kinds'),
    'harness-ingress': ('TOOLS/lore_common.py', r'def enforce_incoming', 'runtime',
                        'records crossing into the workbench are forced to quarantined'),
    'harness-egress': ('TOOLS/lore_common.py', r'def enforce_outgoing', 'runtime',
                       'outgoing records are scanned for secrets, ungated effects, hash drift'),
    # named in governed text but not present in this tree
    'ci-manifest-sig': ('TOOLS/lore_verify_manifest_sig.py', r'.', 'absent',
                        'signed raw manifest verifier (named in CORE-INVARIANTS 5)'),
    'ci-sig-coverage': ('TOOLS/lore_verify_signatures.py', r'.', 'absent',
                        'every detached signature covers its artifact (CI step skips when absent)'),
    'ci-lint': ('TOOLS/lore_lint.py', r'.', 'absent', 'shell footgun lint (CI step skips when absent)'),
    'ci-pyyaml-gate': ('.github/workflows/validate.yml', r'(?i)pyyaml.*(conformance|differential)',
                       'ci', 'PyYAML parser-differential gate (named in SPEC 6.3)'),
    'ci-gpg-guard': ('.github/workflows/validate.yml', r'command -v gpg|which gpg', 'ci',
                     'hard fail if gpg is missing (named in SPEC 6.3)'),
}


def point_present(pid):
    rel, pat, kind, _ = POINTS[pid]
    path = os.path.join(REPO, rel)
    if not os.path.isfile(path):
        return False
    with open(path, encoding='utf-8', errors='replace') as fh:
        return re.search(pat, fh.read()) is not None


# ---------------------------------------------------------------------------------------
# 3. Evidence: fixtures and probes, run through the real validator.
# ---------------------------------------------------------------------------------------
_validator = None


def validator():
    global _validator
    if _validator is None:
        from lore_validate import LoreValidator
        _validator = LoreValidator(REPO)
    return _validator


def _run_doc(path):
    ok, errs, warns = validator().validate_file(path)
    return ok, errs


def fixture_result(name, check):
    """Return (holds, detail). Negative: must fail WITH 'Check <n>'. Positive: must pass."""
    for d in ('negative', 'positive'):
        p = os.path.join(REPO, 'TESTS', 'fixtures', d, name)
        if os.path.isfile(p):
            ok, errs = _run_doc(p)
            if d == 'positive':
                return ok, 'passes' if ok else 'positive fixture FAILS: ' + '; '.join(errs)
            if ok:
                return False, 'negative fixture is ACCEPTED'
            if check is not None and not any(e.startswith(f'Check {check} ') or
                                             e.startswith(f'Check {check}:') for e in errs):
                return False, f'rejected, but not by Check {check}: ' + '; '.join(errs)
            return True, 'rejected' + (f' by Check {check}' if check else '')
    return False, 'fixture not found'


def probe_result(probe):
    """A probe is a tiny document plus what a compliant validator must do with it."""
    with tempfile.NamedTemporaryFile('w', suffix='.yaml', delete=False, encoding='utf-8') as t:
        t.write(probe['doc'])
        tmp = t.name
    try:
        ok, errs = _run_doc(tmp)
    finally:
        os.unlink(tmp)
    if probe.get('expect') == 'accept':
        return ok, 'accepted' if ok else 'rejected: ' + '; '.join(errs)
    # expect reject
    if ok:
        return False, 'ACCEPTED - the violation slips through'
    c = probe.get('check')
    if c is not None and not any(e.startswith(f'Check {c} ') for e in errs):
        return False, f'rejected, but not by Check {c}'
    return True, 'rejected'


# ---------------------------------------------------------------------------------------
# 4. Join + verdict
# ---------------------------------------------------------------------------------------
ENFORCED, PARTLY, PROSE = 'Enforced', 'Partly enforced', 'Prose only'


def load_map():
    path = os.path.join(REPO, MAP_PATH)
    if not os.path.isfile(path):
        return {'entries': [], 'probes': []}
    with open(path, encoding='utf-8') as fh:
        return lore_yaml.parse(fh.read()) or {}


def build(stmts, mp):
    probes = {p['id']: p for p in (mp.get('probes') or [])}
    probe_cache = {}
    entries = {e['key']: e for e in (mp.get('entries') or [])}
    problems = []
    rows = []
    seen = set()
    for s in stmts:
        e = entries.get(s['key'])
        r = dict(s)
        if not e:
            r.update(cls='untriaged', verdict='UNTRIAGED', points=[], evidence=[], note='')
            problems.append(f"untriaged: {s['file']}:{s['line']} [{s['key']}] {s['text'][:80]}")
            rows.append(r)
            continue
        seen.add(s['key'])
        cls = e.get('class', 'rule')
        r['cls'] = cls
        r['rule_id'] = e.get('id', '')
        r['note'] = e.get('note', '') or ''
        r['dup_of'] = e.get('same_as', '')
        if cls != 'rule':
            r.update(verdict='-', points=[], evidence=[])
            rows.append(r)
            continue
        pts = e.get('points') or []
        present = []
        evidence = []
        for pid in pts:
            if pid not in POINTS:
                problems.append(f"unknown point '{pid}' in mapping {s['key']}")
                continue
            if point_present(pid):
                present.append(pid)
            else:
                evidence.append(f'{pid}: not in this tree')
        proven = False
        gap = False
        for fx in e.get('fixtures') or []:
            name, _, chk = str(fx).partition('@')
            holds, detail = fixture_result(name, chk or None)
            evidence.append(f'{name}: {detail}')
            if not holds:
                problems.append(f"fixture evidence broken for {s['key']}: {name}: {detail}")
            elif name.startswith('neg_'):
                proven = True
        for pid_ in e.get('probes') or []:
            p = probes.get(pid_)
            if not p:
                problems.append(f"unknown probe '{pid_}' in mapping {s['key']}")
                continue
            if pid_ not in probe_cache:
                probe_cache[pid_] = probe_result(p)
            holds, detail = probe_cache[pid_]
            evidence.append(f'probe {pid_}: {detail}')
            if holds:
                proven = True
            if not holds:
                gap = True
        kinds = {POINTS[p][2] for p in present}
        if {'check-6', 'check-10'} & set(present) and 'ci-validate' in present:
            proven = True  # corpus-level checks: CI runs them on the real tree every push
        if not present:
            v = PROSE
        elif gap or e.get('coverage', 'full') == 'partial':
            v = PARTLY
        elif 'validator' in kinds and not proven:
            v = PARTLY
            evidence.append('no failing fixture or probe proves it')
        elif kinds <= {'runtime', 'hook'} and not proven:
            v = PARTLY  # code exists, but nothing in this tree tests it and it is opt-in/runtime
        else:
            v = ENFORCED
        r.update(verdict=v, points=present, evidence=evidence)
        rows.append(r)
    for k, e in entries.items():
        if k not in seen:
            problems.append(f"stale mapping: {k} ({e.get('file', '?')}) no longer matches any statement")
    for pid in POINTS:
        if POINTS[pid][2] in ('validator', 'ci') and pid not in ('ci-register', 'ci-pyyaml-gate',
                                                                 'ci-gpg-guard') \
                and not point_present(pid):
            problems.append(f"enforcement point gone: {pid} ({POINTS[pid][0]})")
    return rows, problems, probes, probe_cache


# ---------------------------------------------------------------------------------------
# 5. Side scan: RFC 2119 capitals in SOURCE (which README calls normative) without a
#    declaration. Reported as findings for the author; never classified here.
# ---------------------------------------------------------------------------------------
def source_scan():
    res = []
    for path in sorted(glob.glob(os.path.join(REPO, 'SOURCE', '**', '*.md'), recursive=True)):
        rel = os.path.relpath(path, REPO).replace(os.sep, '/')
        with open(path, encoding='utf-8', errors='replace') as fh:
            txt = fh.read()
        counts = {k: len(re.findall(rf'\b{k}\b', txt)) for k in
                  ('MUST NOT', 'MUST', 'SHOULD NOT', 'SHOULD', 'MAY', 'SHALL')}
        counts['MUST'] -= counts['MUST NOT']
        counts['SHOULD'] -= counts['SHOULD NOT']
        # How many SHOULD sentences sit directly under a heading that calls them an invariant.
        heading, inv_should = '', 0
        for line in txt.splitlines():
            hm = HEADING.match(line)
            if hm:
                heading = hm.group(2)
            elif re.search(r'\bSHOULD\b', line) and re.search(r'(?i)\binvariant', heading):
                inv_should += 1
        counts['INV_SHOULD'] = inv_should
        if any(counts.values()):
            res.append(dict(file=rel, declared=bool(RFC_DECL.search(txt)), **{
                k.replace(' ', '_'): v for k, v in counts.items() if k != 'INV_SHOULD'},
                INV_SHOULD=counts['INV_SHOULD']))
    readme = []
    for rel in ('README.md', 'SOURCE/README.md'):
        p = os.path.join(REPO, rel)
        if os.path.isfile(p):
            with open(p, encoding='utf-8') as fh:
                for n, line in enumerate(fh, 1):
                    if re.search(r'\bnormative\b', line, re.I):
                        readme.append((rel, n, norm(line)[:200]))
    return res, readme


SKIP_DIRS = {'.git', 'TESTS', 'SCHEMAS', 'node_modules', '.bob', '.claude', '.github'}


def corpus_scan():
    """Run the validator over governed records outside the fixtures (KF-02's other half)."""
    fails = []
    for root, dirs, files in os.walk(REPO):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for f in sorted(files):
            if not f.endswith(('.yaml', '.yml', '.json')):
                continue
            p = os.path.join(root, f)
            rel = os.path.relpath(p, REPO).replace(os.sep, '/')
            try:
                ok, errs = _run_doc(p)
            except Exception as exc:  # report, never swallow (CORE-INVARIANT 9)
                ok, errs = False, [f'could not be read: {exc}']
            if not ok:
                fails.append((rel, errs))
    md = []
    for p in sorted(glob.glob(os.path.join(REPO, '**', '*.accepted.md'), recursive=True)) + \
            [os.path.join(REPO, 'CORE-INVARIANTS.md')]:
        rel = os.path.relpath(p, REPO).replace(os.sep, '/')
        if rel.split('/')[0] in SKIP_DIRS:
            continue
        md.append((rel, os.path.isfile(p + '.asc')))
    return fails, md


# ---------------------------------------------------------------------------------------
# 6. Render
# ---------------------------------------------------------------------------------------
def sha(rel):
    with open(os.path.join(REPO, rel), 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def md_escape(s):
    return s.replace('|', '\\|')


def render(rows, problems, scope, probes, probe_cache):
    rules = [r for r in rows if r['cls'] == 'rule']
    count = {v: sum(1 for r in rules if r['verdict'] == v) for v in (ENFORCED, PARTLY, PROSE)}
    by_file = {}
    for r in rows:
        by_file.setdefault(r['file'], []).append(r)
    L = []
    L.append('# LORE Normative Register (generated)')
    L.append('')
    L.append('> GENERATED by `TOOLS/lore_register.py` - do not hand-edit; change the mapping '
             f'(`{MAP_PATH}`) and regenerate. Status: **generated**. Agent-produced; the author '
             'is the sole authority on what is a rule and on every verdict below.')
    L.append('')
    L.append('## Summary')
    L.append('')
    L.append(f'- Statements extracted: **{len(rows)}** from {len(scope)} files')
    L.append(f'- Classified as rules: **{len(rules)}** '
             f'(the rest are restatements, descriptions or rationale - listed, not counted)')
    L.append(f'- **Enforced: {count[ENFORCED]}** · **Partly enforced: {count[PARTLY]}** · '
             f'**Prose only: {count[PROSE]}**')
    unt = sum(1 for r in rows if r['cls'] == 'untriaged')
    if unt:
        L.append(f'- **Untriaged: {unt}** (no mapping entry - `--check` fails)')
    L.append(f'- Register drift / evidence problems: **{len(problems)}**')
    L.append('')
    L.append('| File | Rules | Enforced | Partly | Prose only |')
    L.append('|---|---|---|---|---|')
    for f in scope:
        fr = [r for r in by_file.get(f, []) if r['cls'] == 'rule']
        if not fr and not by_file.get(f):
            continue
        L.append(f'| `{f}` | {len(fr)} | ' + ' | '.join(
            str(sum(1 for r in fr if r['verdict'] == v)) for v in (ENFORCED, PARTLY, PROSE)) + ' |')
    L.append('')
    L.append('Verdicts are computed: a rule is *Enforced* only when a negative fixture or probe '
             'shows its enforcement point rejecting a violation and no probe shows a way round '
             'it. Probes are tiny documents in the mapping file, run through the real validator '
             'each time this register is built.')
    L.append('')
    # Where the SPEC's own inline claim disagrees with the computed verdict.
    dis = [r for r in rules if r.get('spec_tag') == 'enforced' and r['verdict'] != ENFORCED]
    dis += [r for r in rules if r.get('spec_tag') in ('asserted', 'deferred') and r['verdict'] == ENFORCED]
    if dis:
        L.append('## Where the text claims "enforced" and the register disagrees')
        L.append('')
        for r in dis:
            L.append(f"- `{r['file']}:{r['line']}` {r.get('rule_id', '')} - **{r['verdict']}**: "
                     f"{md_escape(r['text'][:160])}")
        L.append('')
    gaps = [(pid, p) for pid, p in probes.items()
            if pid in probe_cache and not probe_cache[pid][0]]
    if gaps:
        L.append('## Probes that slip through the validator')
        L.append('')
        L.append('Each is a minimal document that breaks a stated rule and is **accepted** today.')
        L.append('')
        for pid, p in sorted(gaps):
            L.append(f"- **{pid}** - {p.get('title', '')}: {probe_cache[pid][1]}")
        L.append('')
    if problems:
        L.append('## Drift and evidence problems')
        L.append('')
        for p in problems:
            L.append(f'- {md_escape(p)}')
        L.append('')
    L.append('## Register')
    L.append('')
    for f in scope:
        fr = by_file.get(f, [])
        if not fr:
            continue
        L.append(f'### `{f}`')
        L.append('')
        L.append('| Line | ID | Statement | Verdict | Enforced by | Evidence / note |')
        L.append('|---|---|---|---|---|---|')
        for r in fr:
            if r['cls'] == 'rule':
                verdict = r['verdict']
            elif r['cls'] == 'untriaged':
                verdict = 'UNTRIAGED'
            else:
                verdict = f"_{r['cls']}_" + (f" ({r['dup_of']})" if r.get('dup_of') else '')
            ev = '; '.join(r.get('evidence') or [])
            note = r.get('note') or ''
            cell = '; '.join(x for x in (note, ev) if x)
            L.append(f"| {r['line']} | {r.get('rule_id', '')} | {md_escape(r['text'][:220])} | "
                     f"{verdict} | {', '.join(r.get('points') or []) or '-'} | {md_escape(cell)} |")
        L.append('')
    fails, md = corpus_scan()
    L.append('## The validator aimed at the corpus itself')
    L.append('')
    L.append('CI runs `lore_validate.py` in fixture mode: it checks Check 6, Check 10 and the '
             'test fixtures, not the governed records. Run over every record outside '
             '`TESTS/fixtures/`, it reports:')
    L.append('')
    if fails:
        for rel, errs in fails:
            L.append(f"- `{rel}`: {md_escape('; '.join(errs))}")
    else:
        L.append('- no failures')
    L.append('')
    L.append('Author-only Markdown records (`*.accepted.md`, and `CORE-INVARIANTS.md`, which '
             'declares itself normative) are outside both the validator and the CI signature '
             'gate, which reads only `.yaml/.yml/.json`. The step that would cover them '
             f"(`TOOLS/lore_verify_signatures.py`) is {'present' if point_present('ci-sig-coverage') else 'not in this tree'}.")
    L.append('')
    L.append('| Record | Sibling `.asc` |')
    L.append('|---|---|')
    for rel, has in md:
        L.append(f"| `{rel}` | {'yes' if has else '**no**'} |")
    L.append('')
    res, readme = source_scan()
    L.append('## Finding for the author: RFC 2119 capitals in SOURCE without a declaration')
    L.append('')
    L.append('Not classified by this register - listed so the author can rule on it. A '
             'capital SHOULD in a file that never declares RFC 2119 has no defined force.')
    L.append('')
    tot = {k: sum(x[k] for x in res) for k in ('MUST', 'MUST_NOT', 'SHOULD', 'SHOULD_NOT', 'MAY', 'SHALL')}
    L.append(f"- Files under `SOURCE/` using capitals: **{len(res)}**; declaring RFC 2119: "
             f"**{sum(1 for x in res if x['declared'])}**")
    inv = sum(x['INV_SHOULD'] for x in res)
    L.append(f"- SHOULD sentences sitting directly under a heading named *Invariant*: **{inv}** "
             f"in {sum(1 for x in res if x['INV_SHOULD'])} files - an invariant worded as a recommendation")
    L.append(f"- Totals: SHOULD {tot['SHOULD']}, SHOULD NOT {tot['SHOULD_NOT']}, "
             f"MUST {tot['MUST']}, MUST NOT {tot['MUST_NOT']}, MAY {tot['MAY']}, SHALL {tot['SHALL']}")
    L.append('')
    L.append('| File | SHOULD | under *Invariant* | MUST | MUST NOT | MAY | Declared |')
    L.append('|---|---|---|---|---|---|---|')
    for x in sorted(res, key=lambda x: (-x['SHOULD'], x['file'])):
        L.append(f"| `{x['file'].replace('SOURCE/EXTENDED-VOLUMES/', '…/')}` | {x['SHOULD']} | "
                 f"{x['INV_SHOULD']} | {x['MUST']} | {x['MUST_NOT']} | {x['MAY']} | "
                 f"{'yes' if x['declared'] else 'no'} |")
    L.append('')
    L.append('Lines that call SOURCE normative:')
    L.append('')
    for rel, n, line in readme:
        L.append(f'- `{rel}:{n}` {md_escape(line)}')
    L.append('')
    L.append('## Provenance')
    L.append('')
    L.append('```yaml')
    L.append('id: TR-NORMATIVE-REGISTER')
    L.append('type: transformation-record')
    L.append('status: generated')
    L.append('transformation:')
    L.append('  name: lore-register')
    L.append('  description: regex extraction of normative statements joined to a curated mapping, '
             'evidenced by fixtures and probes run through TOOLS/lore_validate.py')
    L.append('inputs:')
    for rel in scope + [MAP_PATH, 'TOOLS/lore_validate.py', 'TOOLS/lore_register.py']:
        if os.path.isfile(os.path.join(REPO, rel)):
            L.append(f'  - path: {rel}')
            L.append(f'    sha256: {sha(rel)}')
    L.append('provenance:')
    L.append('  created_by: "TOOLS/lore_register.py"')
    L.append('```')
    L.append('')
    return '\n'.join(L)


def main():
    ap = argparse.ArgumentParser(description='LORE normative register (candidate)')
    ap.add_argument('--out', help='write the markdown register here')
    ap.add_argument('--check', action='store_true', help='exit 1 on drift or broken evidence')
    ap.add_argument('--extract', action='store_true', help='print raw extraction (TSV)')
    ap.add_argument('--json', action='store_true', help='print the register as JSON')
    args = ap.parse_args()

    scope = default_scope()
    stmts = extract(scope)
    if args.extract:
        for s in stmts:
            print('\t'.join([s['key'], s['file'], str(s['line']), s['form'],
                             ','.join(s['modal']), s['section'], s['text']]))
        return 0
    try:
        mp = load_map()
    except lore_yaml.YamlParseError as exc:
        print(f'[ABORT] cannot read {MAP_PATH}: {exc}', file=sys.stderr)
        return 2
    rows, problems, probes, cache = build(stmts, mp)
    if args.json:
        print(json.dumps({'rows': rows, 'problems': problems}, indent=1, default=str))
    elif args.check:
        for p in problems:
            print(f'[FAIL] {p}')
        rules = [r for r in rows if r['cls'] == 'rule']
        c = {v: sum(1 for r in rules if r['verdict'] == v) for v in (ENFORCED, PARTLY, PROSE)}
        print(f"register: {len(rows)} statements, {len(rules)} rules - "
              f"enforced {c[ENFORCED]}, partly {c[PARTLY]}, prose only {c[PROSE]}; "
              f"{len(problems)} problem(s)")
        return 1 if problems else 0
    else:
        text = render(rows, problems, scope, probes, cache)
        if args.out:
            with open(args.out, 'w', encoding='utf-8') as fh:
                fh.write(text)
            print(f'wrote {args.out}')
        else:
            print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
