#!/usr/bin/env python3
"""A read-only census of every review chain a repository keeps: per chain, the passes the reviewer returned, the
findings that held the stamp in each pass and the reconciliations spent, with a section's kept chains (`-chain<k>.md`,
`.revoked-<date>.md` and `.superseded-<date>.md`) folded into one section total beside its live chain. It reads the
findings files under the folder `layout.receipts` in `todo/plan.json` names (`docs/reviews` by default) with the
dispatcher's own reader, and the levels that hold a stamp from the repository's pin (`[schedule] blocking`; absent,
every level does). It never writes inside a scanned repository.

    python3 scripts/review-census.py                         this repository, a table
    python3 scripts/review-census.py --repo <path> [--repo <path> ...] [--json] [--top N]

Exit 0 when every repository and findings file was read, 2 when one could not be: each refusal is printed on standard
error (and listed under `refused` in JSON) and every readable row is still reported.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import os
import re
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
PIN = Path(".conclave") / "reviewers.toml"
SEVERITIES = ("P1", "P2", "P3")
# D06-T03-s1.md (the live chain), D06-T03-s1-chain2.md (a kept chain), D06-T03-s1.revoked-2026-11-22.md (the chain
# of a stamp that was revoked) and D02-T02-s7.superseded-2026-11-12.md (a chain a later one replaced).
# Windows folds the case, so the match does too.
FINDINGS_NAME = re.compile(r"^D(\d{2})-T(\d{2})-s([1-9]\d*)"
                           r"(?:-chain([1-9]\d*)|\.(revoked|superseded)-(\d{4}-\d{2}-\d{2}))?\.md$", re.IGNORECASE)
# A finding is a list item, heading, table row or bold-led paragraph whose lead names its severity, in the many shapes
# reviewers write: `1. **P2 · plan · ...`, `**P2 | Adversarial ...`, `- P1: ...`, `### P3 ...`, `3. **open, P1,
# repeated gap 3.**`, `3. **Gap 3, open, P1.**`, `7. **missing-in-scope, P2**`, `| P2 | Integration | ...`. The lead
# is the bold run when the item opens with one, else its first LEAD_CHARS characters. Its severity is the first one
# the lead names (a P2 "that suppresses P3 findings" is a P2). It reports a gap shut when the label around that
# severity says `closed` (`closed, P2:`, `P2, closed:`, `Closed P2`, `closed (original P2)`); `closed` in the title
# (`P2: Closed tickets lose receipts`) does not (see `finding_severity`). The reply's own `HIGHEST:`,
# `RECURRING:` and `LENS` lines are not findings.
ITEM = re.compile(r"^[ ]{0,3}(?P<heading>#{1,6}[ \t]+)?(?P<marker>(?:\d{1,3}[.)]|[-*+])[ \t]+|\|[ \t]*)?"
                  r"(?P<bold>\*\*|__)?(?P<rest>.*)$")
SEVERITY = re.compile(r"(?<![A-Za-z0-9])P([123])(?![A-Za-z0-9])")
REOPENING = ("open", "reopened", "new", "regression")
STATES = ("closed", *REOPENING)
STATE_WORD = re.compile(r"\b(?:closed|open|reopened|new|regression)\b", re.IGNORECASE)
# A reference inside a label: `gap 3`, `original gap 1`, `Reconciliation 21`.
LABEL_REFERENCE = re.compile(r"(?:original[ \t]+)?(?:gap|round|reconciliation|finding)?[ \t]*\d{1,3}"
                             r"|original(?:[ \t]+gap)?", re.IGNORECASE)
CODE_SPAN = re.compile(r"`+([^`]*)`+")
LABEL_CODE = re.compile(r"\[?P[123]\]?|[\w-]*scope|closed|open|reopened|new", re.IGNORECASE)
EMPHASIS = re.compile(r"(?<!\w)[*_]+|[*_]+(?!\w)")
# Label punctuation: a finding's label is written in segments these separate (`Gap 3, open, P1`, `closed (P2)`). A
# slash between two words (`Closed/open`) is part of a title, not a separator.
SEGMENT_SPLIT = re.compile(r"[,|·();:]|(?<!\w)/|/(?!\w)|\.(?=\s|$)")
NOT_FINDING = re.compile(r"^(?:HIGHEST|RECURRING|LENS|OVERALL|COMPLETION|RECONCILIATION|PLAN)\b", re.IGNORECASE)
LEAD_CHARS = 48
# A completion review lists every item in parts 1 and 2, then repeats each gap in one closing list
# (`docs/completion-review-prompt.md`, Reply format): `## Gap list`, `Gap list:`, `**Gap list**`,
# `## Consolidated gaps`, `## Gaps`, `Gap list: empty.`; a sentence that starts with the word (`Gaps remain ...`)
# is not one.
# Only that list is counted, so a gap is not counted twice.
# A heading or label, never a sentence.
GAP_LIST = re.compile(r"^[ ]{0,3}(?:#{1,6}[ \t]+)?(?:\*\*|__)?[ \t]*(?:consolidated[ \t]+)?gap(?:s|[ \t]+list)"
                      r"[ \t]*(?:\*\*|__)?[ \t]*(?::.*)?$", re.IGNORECASE)
KINDS = ("plan", "round", "completion", "reconciliation")
FENCE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})")
BARE_LABEL = re.compile(r"\[?P[123]\]?[ \t]*[:.|]")


def _load_beside(name):
    """scripts/<name>.py from this file's own folder, by path, as the dispatcher loads its neighbours."""
    path = Path(__file__).resolve().with_name(f"{name}.py")
    spec = importlib.util.spec_from_file_location(name.replace("-", "_") + "_for_census", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# A census writes nothing, not even a bytecode cache beside the command it runs from.
sys.dont_write_bytecode = True
dispatch = _load_beside("review-dispatch")
review_layout = dispatch.review_layout
# What may stand before a severity inside its own segment: label words only, a state (`new P2`), `original`, a lens
# (`record P3`), a scope tag (`missing-in-scope P1`, `[missing-in-scope] [P2]`) or a reference (`Reconciliation 21
# P2`), and a state for a named finding (`open for the P2 record finding`, a recorded label). A severity inside a
# sentence (`Evidence: the P2 label is duplicated`) labels nothing.
LABEL_WORDS = "|".join(sorted({"closed", "open", "reopened", "new", "regression", "original",
                                *dispatch.review_pin.LENSES}, key=len, reverse=True))
SEVERITY_LEAD = re.compile(rf"[ \t]*(?:\[?(?:{LABEL_WORDS}|[\w-]*scope)\]?[ \t]+(?:for[ \t]+the[ \t]+)?|"
                           r"(?:original[ \t]+)?(?:gap|round|reconciliation|finding)[ \t]*\d{1,3}[ \t]+)*\[?",
                           re.IGNORECASE)


def pin_levels(text):
    """The severities that hold a stamp in a pin's text: `[schedule] blocking`, or every level when it sets none. The
    list is checked by the pin's own rule (`review_pin.check_blocking`: distinct levels, P1 among them), and a
    `schedule` that is not a table is refused as the dispatcher refuses it, never read as "every level"."""
    data = tomllib.loads(text)
    schedule = data.get("schedule", {})
    if not isinstance(schedule, dict):
        raise ValueError(f"{PIN.as_posix()}: [schedule] must be a table")
    if "finding_classes" in schedule:  # the pin's own rule, so a value the dispatcher refuses is refused here too
        try:
            dispatch.review_pin.check_finding_classes(schedule)
        except dispatch.review_pin.Refused as exc:
            raise ValueError(f"{PIN.as_posix()}: {exc}") from None
    if "blocking" not in schedule:
        return list(SEVERITIES)
    try:
        dispatch.review_pin.check_blocking(schedule)
    except dispatch.review_pin.Refused as exc:
        raise ValueError(f"{PIN.as_posix()}: {exc}") from None
    return list(schedule["blocking"])


def pin_classes(text):
    """Whether a pin's text turns finding classes on (`[schedule] finding_classes = true` under three-pass)."""
    try:
        return dispatch.review_pin.finding_classes(tomllib.loads(text).get("schedule", {}))
    except (tomllib.TOMLDecodeError, AttributeError):
        return False


def blocking_levels(repo):
    """The blocking levels of `repo`'s working pin, every level when it has none. A pin that cannot be read is a
    refusal, not a guess."""
    path = Path(repo) / PIN
    if not path.is_file():
        return list(SEVERITIES)
    try:
        return pin_levels(path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"unreadable {PIN.as_posix()}: {exc}") from None


# git that only reads: no optional index locks, and no fetch into a partial clone for an object it lacks.
# Trace2 is switched off here because the environment outranks any `trace2.*Target` in the user's or system's git
# configuration, which could name a file inside the scanned repository.
READ_ONLY_GIT = {"GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_TRACE2": "0", "GIT_TRACE2_EVENT": "0",
                 "GIT_TRACE2_PERF": "0"}
# The variables that choose which repository and objects git reads (git's repository-local set, without its
# configuration ones).
REPOSITORY_SELECTION = {"GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
                        "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_GRAFT_FILE",
                        "GIT_SHALLOW_FILE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE", "GIT_PREFIX",
                        "GIT_INTERNAL_SUPER_PREFIX", "GIT_NAMESPACE", "GIT_DISCOVERY_ACROSS_FILESYSTEM",
                        "GIT_CEILING_DIRECTORIES"}
WRITES_FILES = ("GIT_TRACE", "GIT_REDIRECT_")  # trace output and redirected streams are files git writes


def read_only_git_env(repo):
    """The environment git runs in for a scan of repo: the caller's, minus the variables that pick a repository or
    its objects (`REPOSITORY_SELECTION`: a hook or an alias exports `GIT_DIR` or `GIT_WORK_TREE`, which would read
    another repository than repo) and those that make git write a file (`WRITES_FILES`: `GIT_TRACE2_EVENT` names a
    file, maybe inside repo), plus `READ_ONLY_GIT` and a ceiling at repo's parent. Configuration the caller passes
    (`GIT_CONFIG_COUNT` with a `safe.directory` entry, say) is kept."""
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in REPOSITORY_SELECTION and not k.upper().startswith(WRITES_FILES)}
    return {**env, **READ_ONLY_GIT, "GIT_CEILING_DIRECTORIES": str(Path(repo).parent)}


def committed_levels(repo, shas):
    """{sha: (blocking levels, finding classes on) of the pin committed at sha in repo, or None when git cannot show
    a readable one}. A
    three-pass chain runs under the pin committed at its plan review's candidate, so that pin, not today's, says which
    of its findings held the stamp. One `git cat-file --batch` reads every candidate's pin; it only reads
    (`READ_ONLY_GIT`), and a pin a partial clone lacks reads as unavailable."""
    shas = sorted(set(shas))
    found, classes_at = dict.fromkeys(shas), {}
    if not shas:
        return found
    try:
        # Git may not look above the scanned folder: an export unpacked inside another checkout has no history of
        # its own, and must not borrow that checkout's pins.
        run = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch"], capture_output=True, timeout=60,
                             input="".join(f"{sha}:{PIN.as_posix()}\n" for sha in shas).encode("ascii"),
                             env=read_only_git_env(repo))
        if not (Path(repo) / ".git").exists():
            return found
    except (OSError, subprocess.SubprocessError):
        return found
    if run.returncode != 0:
        return found
    out, at = run.stdout, 0
    for sha in shas:
        end = out.find(b"\n", at)
        if end < 0:
            break
        header = out[at:end].split()
        at = end + 1
        if len(header) == 3 and header[1] == b"blob":
            size = int(header[2])
            try:
                pin_text = out[at:at + size].decode("utf-8")
                found[sha] = pin_levels(pin_text)
                classes_at[sha] = pin_classes(pin_text)
            except (UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError):
                pass
            at += size + 1
    return {sha: (levels, classes_at.get(sha, False)) if levels else None for sha, levels in found.items()}


def label_token(segment):
    """Whether one segment of a lead can be part of a finding's label: a state word, a single word (a lens or a
    scope: `Adversarial`, `plan-delivery`, `missing-in-scope`), or a reference (`gap 3`, `original gap 1`,
    `Reconciliation 21`)."""
    words = re.findall(r"[\w-]+", segment)
    return len(words) == 1 or bool(LABEL_REFERENCE.fullmatch(segment.strip()))


def read_label(line):
    """(the severity a line opens a finding with, `P1`, `P2` or `P3`, or None when it opens none or reports a gap
    closed; whether the reading is ambiguous; the label the line carries: None, `"severity"`, `"closed"`, or `"open"`
    for a state with no severity (`**open.**`), so a labelled line with no open severity is told from no label).
    A reading is ambiguous when the lead holds, outside its label, a state word that would flip it (`P2: Closed,
    revoked and superseded chains disappear`): the census counts it as its label says and reports it, so a count
    that rests on a reviewer's free wording is never silent."""
    item = ITEM.match(line)
    # A finding opens a list item, heading, table row or bold run, or is a paragraph that opens with a bare severity
    # label (`P2: The fix is incomplete.`).
    if not item or not (item.group("heading") or item.group("marker") or item.group("bold")
                        or BARE_LABEL.match(item.group("rest"))):
        return None, False, None
    rest = item.group("rest")
    if NOT_FINDING.match(rest.strip()):
        return None, False, None
    if item.group("bold"):
        end = rest.find(item.group("bold"))
        lead = rest[:end] if end >= 0 else rest[:LEAD_CHARS]
    else:
        lead = rest[:LEAD_CHARS]
    # A code span around a severity, a scope tag or a state word is a label token (`` `missing-in-scope` `P2` ``,
    # `` `[P3]` ``, `` P2, `closed`: ``); any other is quoted text (`` `closed: false` ``). Where a lone word sits
    # decides whether it is label (`` P2: `closed`: false `` is title, see the run below). Emphasis only decorates a
    # word (`_closed_`).
    unquote = lambda m: m.group(1) if LABEL_CODE.fullmatch(m.group(1).strip()) else " quoted text "  # noqa: E731
    lead = EMPHASIS.sub("", CODE_SPAN.sub(unquote, lead))
    found = SEVERITY.search(lead)
    if not found:  # a label with a state and no severity (`closed.`, `Gap 1, closed.`) still closes its gap
        head = re.split(r"[:.](?:\s|$)", lead, maxsplit=1)[0]
        parts = [p.strip().lower() for p in SEGMENT_SPLIT.split(head) if p.strip()]
        if not (parts and all(label_token(p) for p in parts) and any(p in STATES for p in parts)):
            return None, False, None
        return None, False, "closed" if "closed" in parts else "open"
    # The label: the severity's own segment, the segment before it, and the run of label tokens after it, which is
    # label only when a `:`, a `.` or the lead's end closes it (`P2, closed, original gap 1.`, `P2 gap: closed.`);
    # a run that runs into title text (`P2: Closed, revoked and superseded chains disappear`) is title. The state is
    # the first of: the word just before the severity in its own segment (`Closed P2`, `new P2`), the segment
    # before it when that is a state word (`open, P2`, `closed (original P2)`, `Closed | Reconciliation 21 P2`), a
    # reopening word just after the severity in its own segment (`P2 regression gap`), a state word in the run after.
    # Two marks in a row (`P2 data (closed):`) leave an empty segment between them: the marks merge, the last one
    # deciding, so `(closed):` closes on its colon.
    segments, seps = [], []
    for piece, mark in zip(SEGMENT_SPLIT.split(lead), SEGMENT_SPLIT.findall(lead) + [None]):
        if segments and not piece.strip() and seps and seps[-1] is not None:
            seps[-1] = mark.strip() if mark else None
            continue
        segments.append(piece)
        seps.append(mark.strip() if mark else None)
    seps = [s for s in seps[:-1]] if seps and seps[-1] is None else seps
    at = next(i for i, s in enumerate(segments) if SEVERITY.search(s))  # the first severity's segment
    own = SEVERITY.search(segments[at])
    # The severity opens its own segment or follows only label words (`SEVERITY_LEAD`).
    if not SEVERITY_LEAD.fullmatch(segments[at][:own.start()]):
        return None, False, None
    word_before = re.findall(r"[\w-]+", segments[at][:own.start()])[-1:]
    word_after = re.findall(r"[\w-]+", segments[at][own.end():])[:1]
    before = segments[at - 1].strip().lower() if at > 0 else ""
    # The run after the severity: label tokens joined by label marks, up to the first `:` or `.`, which closes the
    # label. A run that meets title text before closing is title (`P2: Closed, revoked and superseded ...`). After a
    # `:` the label holds one more segment only when it is a lone state word that a `.` or the lead's end closes
    # (`P2 gap: closed.`), never more (`P2: closed: false is treated as true`, `P1. Closed: ...`).
    run, k, closes = [], at, False
    while True:
        mark = seps[k] if k < len(seps) else None  # the separator after segment k
        if mark is None or mark in (":", "."):
            closes = True
            break
        if k + 1 >= len(segments) or not label_token(segments[k + 1]):
            break
        run.append(segments[k + 1].strip().lower())
        k += 1
    if closes and mark == ":" and k + 1 < len(segments):
        lone = segments[k + 1].strip().lower()
        if lone in STATES and (k + 1 >= len(seps) or seps[k + 1] == "."):
            run.append(lone)
            k += 1
    after = [w for w in run if w in STATES] if closes and run else []
    # A state after the severity with title text after its closing mark (`P2, closed: issue resolved`) reads the
    # same as a title that starts with that word (`P2 | Closed: false is treated as true`): no wording can tell them
    # apart, so it is counted as label and reported as ambiguous.
    titled = closes and bool(after) and k + 1 < len(segments) and bool(re.search(r"\w", "".join(segments[k + 1:])))
    candidates = [word_before[0].lower() if word_before else "", before,
                  word_after[0].lower() if word_after and word_after[0].lower() in REOPENING else "",
                  after[0] if after else ""]
    state = next((s for s in candidates if s in STATES), None)
    words = [w.lower() for w in STATE_WORD.findall(lead)]
    if state in words:
        words.remove(state)
    # Ambiguous only when a word outside the label would flip the count: `closed` beside an open reading, or a
    # reopening word beside a closed one.
    ambiguous = any(w in REOPENING for w in words) if state == "closed" else "closed" in words
    if state and not (word_before and state == word_before[0].lower()) and state != before and titled:
        ambiguous = True
    if state == "closed":
        return None, ambiguous, "closed"
    return f"P{found.group(1)}", ambiguous, "severity"

def read_finding(line):
    """(severity or None, ambiguous) for one line: `read_label` without its labelled flag."""
    return read_label(line)[:2]

def finding_severity(line):
    """The severity a line opens a finding with (`P1`, `P2`, `P3`), or None when it opens none (see read_finding)."""
    return read_finding(line)[0]


def ambiguous_findings(review, kind=None, read=None):
    """How many finding lines of one review were read with a state word outside their label."""
    return sum(1 for _, ambiguous in (readings(review, kind) if read is None else read) if ambiguous)

def unfenced_lines(review):
    """The lines of one review outside fenced blocks: a fenced block quotes an example, never reports a finding or a
    heading."""
    lines, fence = [], None
    for line in (review or "").splitlines():  # a fenced block quotes an example, never reports a finding
        opened = FENCE.match(line)
        if fence is None and opened:
            fence = opened.group(1)
        elif fence is not None and line.strip().startswith(fence[0] * len(fence)) and not line.strip().strip(fence[0]):
            fence = None
        elif fence is None:
            lines.append(line)
    return lines


def counted_lines(review, kind=None):
    """The lines of one review its findings are counted from: in a completion review with a closing gap list, only
    that list."""
    lines = unfenced_lines(review)
    if kind == "completion":
        start = max((i for i, line in enumerate(lines) if GAP_LIST.match(line)), default=None)
        if start is not None:
            lines = lines[start + 1:]
    return lines


def gap_list_unknown(review, kind):
    """Whether a completion review has no closing gap list the census can find (`## Gap list`, which the prompt asks
    for, or a heading `GAP_LIST` recognises): its parts 1 and 2 are then counted, and a gap listed in both is counted
    twice, so the pass is reported rather than trusted, whatever it holds."""
    if kind != "completion":
        return False
    return not any(GAP_LIST.match(line) for line in unfenced_lines(review))


def readings(review, kind=None):
    """(severity, ambiguous) of every labelled finding line of one review, read once, in order (severity None for a
    closed gap). Only a line's own label counts: a lead-in sentence that names a severity for a list below it (`Two
    P2 findings remain in --rerun:`) labels nothing, so such a pass has no finding to count and is reported as
    unlabelled (see `unlabelled`)."""
    return [r[:2] for r in map(read_label, counted_lines(review, kind)) if r[0] or r[1] or r[2]]


def unlabelled(review, kind, read=None):
    """Whether a review declares a severity (`P1`, `P2` or `P3`) on its `HIGHEST:` line but labels no finding at all,
    open or closed: its count is unknown, not zero, and the census reports it instead of counting it or calling it a
    disagreement."""
    return dispatch.declared_highest(review) in SEVERITIES and not (readings(review, kind) if read is None else read)

def finding_severities(review, kind=None, read=None):
    """The severity of every finding one review reports open, in order."""
    return [s for s, _ in (readings(review, kind) if read is None else read) if s]


def findings_count(review, levels, kind=None, read=None):
    """How many findings in one review carry a severity in `levels`."""
    return sum(1 for s in finding_severities(review, kind, read) if s in levels)


def agrees(review, kind, read=None):
    """Whether the worst finding counted in a review is the one its own `HIGHEST:` line declares (`none` when it
    counts none). A pass where they differ is one the census misread or the reviewer misgraded, so the census reports
    it rather than trusting either."""
    declared = dispatch.declared_highest(review)
    found = finding_severities(review, kind, read)
    # A reply from before HIGHEST lines declares nothing to agree with, and one that labels no finding at all has
    # nothing readable to disagree with (`unlabelled`). One whose labels are all closed under a severity does disagree.
    if declared is None or unlabelled(review, kind, read):
        return True
    return (min(found) if found else "none") == declared


def returned(kind, entry):
    """Whether a recorded pass is a review the reviewer returned, by the dispatcher's own predicates."""
    if kind == "round":
        return dispatch.returned_review(entry)
    return dispatch.returned_one_pass(entry, kind)


def passes(found, levels):
    """Every recorded pass of one findings file in file order, each with its kind, whether it returned, its
    `HIGHEST:` line, the count of its findings that hold the stamp and whether that count agrees with the line."""
    keyed = {"plan": "plans", "round": "rounds", "completion": "completions", "reconciliation": "reconciliations"}
    rows = []
    for kind in KINDS:
        for entry in found[keyed[kind]]:
            back = returned(kind, entry)
            review = entry.get("review")
            read = readings(review, kind) if back else []  # each line read once for every measure below
            rows.append({"kind": kind, "line": entry["line"], "returned": back, "candidate": entry.get("candidate"),
                         "highest": dispatch.declared_highest(review) if back else None,
                         "blocking": findings_count(review, levels, kind, read),
                         "agrees": agrees(review, kind, read) if back else True,
                         "unlabelled": back and unlabelled(review, kind, read),
                         "ambiguous": ambiguous_findings(review, kind, read),
                         "gap_list_unknown": back and gap_list_unknown(entry.get("review"), kind),
                         "run": entry.get("run")})
    rows.sort(key=lambda row: row["line"])
    return rows


def read_chain(path, receipts_root):
    """One findings file as a census row and its parsed passes (None when it cannot be read, named in the row), or
    (None, None) for a Markdown file in the folder that is no review record. A section's file is always a record. Any
    other file (`2026-11-12-dispatch-dead-lock.md`, `audit-d00-t02-s2.md`) is one when it holds a pass heading the
    dispatcher records, and is a chain of its own named by its file (`standalone`)."""
    match = FINDINGS_NAME.match(path.name)
    if match:
        ref = f"D{match.group(1)} T{match.group(2)} §{int(match.group(3))}"
        if match.group(4):
            chain = f"chain{match.group(4)}"
        else:
            chain = f"{match.group(5).lower()}-{match.group(6)}" if match.group(5) else "live"
    else:
        ref, chain = path.stem, "standalone"
    row = {"ref": ref, "chain": chain, "file": path.relative_to(receipts_root).as_posix()}
    try:
        text = path.read_bytes().decode("utf-8")
        found = dispatch.read_findings(text)
    except (OSError, UnicodeDecodeError, ValueError, RuntimeError) as exc:
        text, found, row["unreadable"] = None, None, str(exc)
    if not match and (text is None or not any(line.startswith(dispatch.RESERVED) for line in text.splitlines())):
        return (row, None) if text is None else (None, None)  # a document beside the records, not a record
    if found is None:
        row.setdefault("unreadable", "not as review-dispatch.py records it")
    elif not any(found.values()):
        # The dispatcher creates a findings file only to record a pass, so an empty one is damaged, not a chain.
        found, row["unreadable"] = None, "holds no recorded pass"
    return row, found


def count_chain(row, found, levels, held, working_classes=False, planned=False):
    """Fill a readable row: its findings counted under the pin committed at its plan review's candidate
    (`blocking_source: plan-candidate`), or under the working pin's `levels` when there is no such review or git
    cannot show that pin (`current`). With neither (the working pin cannot be read) the chain cannot be counted."""
    # A chain planned under a pin git cannot show here (a shallow checkout) has unknown classes, never today's.
    held, classes_on = held if held else (None, "unknown" if planned else working_classes)
    if not held and levels is None:
        raise WorkingPinUnreadable("it needs the working pin, which cannot be read")
    row["blocking"], row["blocking_source"] = (held, "plan-candidate") if held else (levels, "current")
    rows = passes(found, row["blocking"])
    back = [r for r in rows if r["returned"]]
    row.update({"passes": len(back), "attempts": len(rows),
                "reconciliations": sum(1 for r in back if r["kind"] == "reconciliation"),
                "blocking_per_pass": [None if r["unlabelled"] else r["blocking"] for r in back],
                "highest_per_pass": [r["highest"] for r in back],
                "pass_kinds": [r["kind"] for r in back],
                "disagreeing_passes": [n for n, r in enumerate(back, 1) if not r["agrees"]],
                "ambiguous_per_pass": [r["ambiguous"] for r in back],
                "classes": "unknown" if classes_on == "unknown" else
                class_counts(found, row["blocking"]) if classes_on else "unclassified",
                "gap_list_unknown_passes": [n for n, r in enumerate(back, 1) if r["gap_list_unknown"]],
                "unlabelled_passes": [n for n, r in enumerate(back, 1) if r["unlabelled"]],
                "runs_per_pass": [r["run"] for r in back]})


def class_counts(found, levels):
    """A classified chain's classes from its ledger (`dispatch.build_ledger`, derived from the findings file, never
    stored): how many it opened, how many reopened after being closed, how many stand closed."""
    ledger = dispatch.ledger_from_findings(found, levels)["classes"]
    return {"opened": sum(1 for r in ledger.values() if r["open_in"]),
            "reopened": sum(1 for r in ledger.values() if r["reopened"]),
            "closed": sum(1 for r in ledger.values() if r["state"] == "closed")}


class WorkingPinUnreadable(ValueError):
    """A chain with no readable pin at its plan candidate, in a repository whose working pin cannot be read."""


def plan_candidate(found):
    plan = next((e for e in found["plans"] if returned("plan", e) and e.get("candidate")), None)
    return plan["candidate"] if plan else None


def findings_files(folder):
    """(the findings files under folder, the problems that leave the walk incomplete). A file or folder reached
    through a link is never read (`review_layout.linked`: a findings file is never read through one), and a folder
    that cannot be listed is a problem, not a silent skip."""
    files, problems = [], []

    def failed(error):
        problems.append(f"cannot list {Path(error.filename).relative_to(folder).as_posix() or '.'}: {error.strerror}")

    for top, dirs, names in os.walk(folder, onerror=failed, followlinks=False):
        here = Path(top)
        for name in list(dirs):
            if review_layout.is_link(here / name):
                dirs.remove(name)
                problems.append(f"linked folder {(here / name).relative_to(folder).as_posix()} was not read")
        for name in names:
            if not name.lower().endswith(".md"):
                continue
            path = here / name
            if path.is_symlink():
                problems.append(f"linked findings file {path.relative_to(folder).as_posix()} was not read")
            elif path.is_file():
                files.append(path)
    return sorted(files), problems


def census(repo):
    """The census of one repository: its findings folder, its working pin's blocking levels, one row per chain, one
    total per section with kept chains, the summary and the problems that leave it incomplete (`problems`: a linked
    or unlistable path, an unreadable findings file, a working pin that cannot be read). A repository with no
    findings folder has no chains. A working pin that cannot be read refuses only the chains that need it: a chain
    whose plan candidate holds a readable pin is still counted under that pin."""
    repo = Path(repo).resolve()
    receipts = review_layout.receipts_folder(repo)
    try:
        levels, pin_problem = blocking_levels(repo), None
    except ValueError as exc:
        levels, pin_problem = None, str(exc)
    working_pin = repo / PIN
    working_classes = pin_problem is None and working_pin.is_file() \
        and pin_classes(working_pin.read_bytes().decode("utf-8", errors="replace"))
    folder = repo / receipts
    if review_layout.linked(repo, receipts):  # never read through a link, a dangling one too, never silently empty
        files, problems = [], [f"the receipts folder {receipts} is reached through a link and was not read"]
    elif folder.exists() and not folder.is_dir():
        files, problems = [], [f"the receipts folder {receipts} is not a folder"]
    else:
        files, problems = findings_files(folder) if folder.is_dir() else ([], [])
    if pin_problem:
        problems.append(pin_problem)
    read = [pair for pair in (read_chain(p, folder) for p in files) if pair[0] is not None]
    held = committed_levels(repo, [plan_candidate(found) for _, found in read if found and plan_candidate(found)])
    chains = []
    for row, found in read:
        if found is not None:
            try:
                count_chain(row, found, levels, held.get(plan_candidate(found)), working_classes,
                            planned=plan_candidate(found) is not None)
            except WorkingPinUnreadable as exc:
                found, row["unreadable"] = None, str(exc)
            except Exception as exc:  # one file the census cannot count is that file's refusal, never the repository's
                found, row["unreadable"] = None, f"the census could not count it: {type(exc).__name__}: {exc}"
        if found is None:
            problems.append(f"unreadable findings file {row['file']}: {row['unreadable']}")
        chains.append(row)
    sections = {}
    for row in chains:
        sections.setdefault(row["ref"], []).append(row)
    totals = []
    for ref, rows in sorted(sections.items(), key=lambda item: ref_order(item[0])):
        readable = [r for r in rows if "unreadable" not in r]
        if len(rows) > 1:
            totals.append({"ref": ref, "chains": [r["chain"] for r in rows],
                           "passes": sum(r["passes"] for r in readable),
                           "reconciliations": sum(r["reconciliations"] for r in readable)})
    readable = [r for r in chains if "unreadable" not in r]
    summary = {"chains": len(chains), "unreadable": len(chains) - len(readable),
               "passes": sum(r["passes"] for r in readable),
               "reconciliations": sum(r["reconciliations"] for r in readable),
               "chains_with_5_or_more_reconciliations": sum(1 for r in readable if r["reconciliations"] >= 5),
               "passes_disagreeing_with_highest": sum(len(r["disagreeing_passes"]) for r in readable),
               "findings_read_with_a_state_word_outside_the_label": sum(sum(r["ambiguous_per_pass"]) for r in readable),
               "completions_without_a_gap_list": sum(len(r["gap_list_unknown_passes"]) for r in readable),
               "passes_with_no_finding_label": sum(len(r["unlabelled_passes"]) for r in readable)}
    return {"repo": str(repo), "receipts": receipts, "blocking": levels, "summary": summary, "chains": chains,
            "sections": totals, "problems": problems}


def longest(result, top=None):
    """The chains by reconciliations, most first, ties broken by section number (`§2` before `§10`) and chain so the
    cut is stable; the first `top` when it is given."""
    readable = [r for r in result["chains"] if "unreadable" not in r]
    ranked = sorted(readable, key=lambda r: (-r["reconciliations"], ref_order(r["ref"]), r["chain"]))
    return ranked if top is None else ranked[:top]


def ref_order(ref):
    """`D02 T01 §10` as (2, 1, 10), so sections sort by number rather than by text."""
    return tuple(int(n) for n in re.findall(r"\d+", ref))


def pass_mark(row, n):
    """Pass n of a chain as the text report prints it: its blocking count, `?` when unknown (no finding labelled),
    then a mark for each self-check it failed: `!` disagrees with its HIGHEST line, `~` an ambiguous reading, `g` a
    completion with no gap list."""
    count = row["blocking_per_pass"][n - 1]
    marks = ("!" if n in row["disagreeing_passes"] else "") + ("~" if row["ambiguous_per_pass"][n - 1] else "") \
        + ("g" if n in row["gap_list_unknown_passes"] else "")
    return ("?" if count is None else str(count)) + marks


def table(result, top=None):
    """One repository's census as text: the summary, one row per chain (the `top` longest when given) with its pin
    source and each pass's count and marks (`pass_mark`), every unreadable chain, then each section's total."""
    s = result["summary"]
    blocking = ", ".join(result["blocking"]) if result["blocking"] else "unreadable working pin"
    out = [f"{result['repo']} ({result['receipts']}, blocking {blocking})",
           f"  chains {s['chains']}, passes {s['passes']}, reconciliations {s['reconciliations']}, "
           f"chains with 5 or more reconciliations {s['chains_with_5_or_more_reconciliations']}, "
           f"unreadable {s['unreadable']}, passes whose count disagrees with their HIGHEST line "
           f"{s['passes_disagreeing_with_highest']}, findings read with a state word outside their label "
           f"{s['findings_read_with_a_state_word_outside_the_label']}, completions without a gap list "
           f"{s['completions_without_a_gap_list']}, passes with no finding label {s['passes_with_no_finding_label']}"]
    for r in longest(result, top):
        per = " ".join(pass_mark(r, n) for n in range(1, r["passes"] + 1))
        classes = f"classes {r['classes']}" if isinstance(r["classes"], str) else \
            "classes opened {opened} reopened {reopened} closed {closed}".format(**r["classes"])
        out.append(f"  {r['ref']:<13} {r['chain']:<20} passes {r['passes']:>3}  reconciliations "
                   f"{r['reconciliations']:>3}  pin {r['blocking_source']}  {classes}  blocking per pass: {per}")
    for r in result["chains"]:
        if "unreadable" in r:
            out.append(f"  {r['ref']:<13} {r['chain']:<20} unreadable: {r['unreadable']}")
    for t in result["sections"]:
        out.append(f"  {t['ref']:<13} section total ({', '.join(t['chains'])}): passes {t['passes']}, "
                   f"reconciliations {t['reconciliations']}")
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Census every review chain a repository keeps.")
    parser.add_argument("--repo", action="append", help="a repository to read (repeatable; this one by default)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    parser.add_argument("--top", type=int, help="list only the N chains with the most reconciliations")
    args = parser.parse_args(argv)
    results, refused = [], []
    for repo in args.repo or [str(ROOT)]:
        if not Path(repo).is_dir():
            refused.append({"repo": repo, "refused": "not a folder"})
            continue
        if review_layout.is_link(Path(repo)):  # a repository reached through a link is not read, like its records
            refused.append({"repo": repo, "refused": "the repository is reached through a link and was not read"})
            continue
        try:
            result = census(repo)
        except (review_layout.LayoutError, ValueError, OSError, tomllib.TOMLDecodeError) as exc:
            refused.append({"repo": repo, "refused": str(exc)})
            continue
        results.append(result)
        # A path the census could not read leaves it incomplete: every readable row stays, and the run says so.
        refused += [{"repo": repo, "refused": problem} for problem in result["problems"]]
    # The report is UTF-8 whatever the console's code page (`§` in every reference); JSON is ASCII-escaped as well, so
    # a consumer that reads it in any encoding gets the same document.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.json:
        print(json.dumps({"repos": results, "refused": refused}, indent=2))
    else:
        print("\n\n".join(table(r, args.top) for r in results))
    for r in refused:
        print(f"refused: {r['repo']}: {r['refused']}", file=sys.stderr)
    return 2 if refused else 0


if __name__ == "__main__":
    sys.exit(main())