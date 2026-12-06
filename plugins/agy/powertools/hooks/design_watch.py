#!/usr/bin/env python3
"""Design detection for Antigravity sessions: catch a design and send it to the repository's pinned reviewer.

Antigravity can write a design and go straight to code. This hook catches the design instead of relying on the
writer. Standard library only; Windows and WSL.

- Script part (powertools_hook.py calls observe() on PostToolUse, PreInvocation and Stop): the design is the plan
  Antigravity submits with `exit_plan_mode` (its `plan` argument) or the session's plan artifact,
  `<brain>/<conversation>/implementation_plan.md` (written with `write_to_file`). Each one's content hash is
  remembered per conversation; a hash the session has already seen does nothing, so an edit that leaves the plan
  unchanged never dispatches. A new hash in a repository with `.conclave/reviewers.toml` and a dispatch route
  starts a detached worker; anywhere else it is only remembered.
- Judge part (the worker): the Conclave judge (global/mechanics/judge.py, use `design-detect`) is asked whether the
  plan is a design for a roadmap section or change in this repository, and which listed section. It only detects;
  it never reviews. A failed, refused or unusable answer means no dispatch, never a block.
- Action: a design goes to the repository's own pinned reviewer as a `plan` pass through the repository's route:
    scripts/codex-dispatch.sh '[review-kind: plan] <todo> section <N> ...'          (Impossible OS)
    scripts/review-prompt.py + scripts/review-dispatch.py --kind plan --writer agy  (Conclave-installed repos)
  The plan's sha256 goes with the dispatch (CONCLAVE_DESIGN_SHA256 in the dispatcher's environment and a
  `Design sha256:` line in the prompt) and into ~/.conclave/design-dispatches.jsonl. The findings reach the
  Antigravity session through its hook inbox, delivered by powertools_hook.py at the next PreInvocation.

    python3 design_watch.py --job <job.json>                        the worker (started by observe)
    python3 design_watch.py --replay <transcript.jsonl> --repo DIR  replay a conversation's plans; dispatches
                            [--since ISO] [--until ISO] [--judge PATH] nothing, prints what would be dispatched
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN_FILE = "implementation_plan.md"
PLAN_TOOL = "exit_plan_mode"
USE = "design-detect"
SEEN_LIMIT = 200
MAX_PLAN_CHARS = 8000
MAX_CANDIDATES = 20
JUDGE_TIMEOUT = 900
DISPATCH_TIMEOUT = 3600
GIT_TIMEOUT = 10
FINDINGS_CHARS = 6000
IS_WINDOWS = os.name == "nt"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
HEADING = re.compile(r"^## (\d+)\. (.+?)\s*$", re.M)
WORD = re.compile(r"[a-z0-9_]{4,}")

QUESTION = (
    "Is the plan below a design: a proposal, written before the code exists, for how to build one roadmap section "
    "or change in this repository, or a revised approach that replaces an earlier design? A plan whose steps only "
    "fix review findings in code already written, a progress note, or a verification or commit checklist is not a "
    "design. If it is a design, which listed candidate section does it build? Give the todo path and section number "
    "exactly as a candidate line lists them, or null for both when no candidate fits."
)
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["is_design", "todo", "section", "reason"],
    "properties": {
        "is_design": {"type": "boolean"},
        "todo": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "section": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "reason": {"type": "string", "maxLength": 300},
    },
}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@contextlib.contextmanager
def _locked(path: Path, wait: float = 60.0):
    """An exclusive lock on `path` (created if missing); raises TimeoutError after `wait` seconds."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as handle:
        deadline = time.monotonic() + wait
        while True:
            try:
                if IS_WINDOWS:
                    import msvcrt
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise TimeoutError(str(path))
                time.sleep(0.1)
        try:
            yield
        finally:
            if IS_WINDOWS:
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _append_line(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with _locked(path.with_name(path.name + ".lock")):
        with open(path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
    os.replace(tmp, path)


# ---- the script part: what the hook sees -------------------------------------------------------------------

def brain_dir(data: dict) -> Path:
    artifacts = str(data.get("artifactDirectoryPath") or "")
    if artifacts:
        return Path(artifacts)
    return Path.home() / ".gemini" / "antigravity-cli" / "brain" / str(data.get("conversationId") or "default")


def plan_sources(data: dict, last_stamp=None) -> tuple[list[tuple[str, str]], list | None]:
    """Return ([(source, text)], stamp) for the designs the payload carries: a submitted plan and the artifact.

    The artifact is read only when its stamp (size, modification time) differs from `last_stamp`, and never
    through a link: a link could point the judge at any file. The caller saves the stamp once it is done with it.
    """
    found = []
    call = data.get("toolCall") or {}
    if data.get("hookEventName") == "PostToolUse" and call.get("name") == PLAN_TOOL and not data.get("error"):
        plan = (call.get("args") or {}).get("plan")
        if isinstance(plan, str) and plan.strip():
            found.append((PLAN_TOOL, plan))
    path = brain_dir(data) / PLAN_FILE
    try:
        info = path.lstat()
    except OSError:
        return found, None
    if not stat.S_ISREG(info.st_mode):
        return found, None  # a link or anything but a plain file is not the session's plan
    stamp = [str(path), info.st_size, info.st_mtime_ns]
    if stamp == last_stamp:
        return found, stamp
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return found, None
    if text.strip():
        found.append((str(path), text))
    return found, stamp


def repo_root(cwd: str) -> Path | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, cwd=cwd or None,
                             timeout=GIT_TIMEOUT, creationflags=_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return None
    top = out.stdout.strip()
    return Path(top) if out.returncode == 0 and top else None


def trusted_roots() -> list[Path]:
    """Folders whose checkouts the hook may run dispatchers in: `roots` in ~/.conclave/design-watch.json.

    A reviewer pin says who reviews, not that a checkout's scripts are safe to run unasked, so a clone outside
    these folders is left alone. No file means no folder is trusted.
    """
    try:
        data = json.loads((Path.home() / ".conclave" / "design-watch.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []  # no file or an unreadable one: nothing is trusted
    roots = data.get("roots") if isinstance(data, dict) else None
    if not isinstance(roots, list) or not all(isinstance(r, str) and r.strip() for r in roots):
        return []  # anything but a list of folder names trusts nothing, never a filesystem root
    paths = [Path(os.path.expanduser(r)) for r in roots]
    if not all(p.is_absolute() for p in paths):
        return []  # a relative folder trusts nothing
    resolved = [p.resolve() for p in paths]  # `..` and links resolved first, then judged
    if any(p.parent == p for p in resolved):
        return []  # a folder that resolves to a drive or filesystem root trusts nothing
    return resolved


def is_trusted(repo: Path, roots: list[Path]) -> bool:
    # Both sides resolved: a root given as a short (8.3) or `..` path must still match its checkouts.
    resolved = repo.resolve()
    return any(resolved == root or root in resolved.parents for root in (Path(r).resolve() for r in roots))


def route_of(repo: Path) -> str | None:
    """The repository's own plan-pass route, or None: no reviewer pin, or no dispatcher, means nothing is sent."""
    if not (repo / ".conclave" / "reviewers.toml").is_file():
        return None
    if (repo / "scripts" / "codex-dispatch.sh").is_file():
        return "codex-dispatch"
    if (repo / "scripts" / "review-dispatch.py").is_file() and (repo / "scripts" / "review-prompt.py").is_file():
        return "review-dispatch"
    return None


def observe(data: dict, state: dict, cwd: str, base: Path, judge: str, launch=None, roots=None) -> list[dict]:
    """Start a worker for each new design in a trusted, pinned repository; return the jobs started.

    The claim file per conversation and design is the one record of what was started. A design goes into the
    session's `design_seen` cache only once its worker has launched (or another process's has), and the artifact
    stamp only once every design of the event is settled, so a failure or a race always leaves the design to the
    next event.
    """
    seen = state.setdefault("design_seen", [])
    found, stamp = plan_sources(data, state.get("plan_stat"))
    fresh = []
    for source, text in found:
        digest = sha256(text)
        if digest not in seen and digest not in {d for _, _, d in fresh}:  # the same plan twice in one event
            fresh.append((source, text, digest))
    settled = True
    jobs = []
    if fresh:
        repo = repo_root(cwd)
        trusted = repo is not None and is_trusted(repo, trusted_roots() if roots is None else roots)
        route = route_of(repo) if trusted else None
        conversation = re.sub(r"[^\w.-]", "_", str(data.get("conversationId") or "default"))
        for source, text, digest in fresh:
            if route is None:
                seen.append(digest)  # nothing to send here, now or later
                continue
            claim = base / "design-claims" / ("%s-%s" % (conversation, digest))
            claim.parent.mkdir(parents=True, exist_ok=True)
            outcome = _claim(claim)
            if outcome == "launched":
                seen.append(digest)
                continue
            if outcome == "busy":
                settled = False  # another event is launching it; if that one died, a later event takes over
                continue
            job = {"conversation": str(data.get("conversationId") or "default"), "repo": str(repo),
                   "route": route, "source": source, "sha256": digest, "plan": text, "judge": judge,
                   "base": str(base), "at": _now()}
            path = base / "design-jobs" / ("%s-%s.json" % (conversation, digest[:16]))
            try:
                _write_json(path, job)
                (launch or spawn_worker)(path)
            except Exception as exc:  # this design waits for the next event; the event's other designs go on
                # The saved job stays, so the next event retries it even when the plan came only in this event.
                claim.unlink()
                settled = False
                sys.stderr.write("design watch: launch failed (%s)" % type(exc).__name__ + chr(10))
                continue
            claim.write_text("launched %s" % _now(), encoding="utf-8")
            seen.append(digest)
            jobs.append(job)
        del seen[:-SEEN_LIMIT]
    jobs.extend(_retry_saved(data, base, roots, launch, skip={d for _, _, d in fresh}))
    if settled and stamp is not None:
        state["plan_stat"] = stamp
    return jobs


def _retry_saved(data: dict, base: Path, roots, launch, skip=frozenset()) -> list[dict]:
    """Launch again any saved job of this conversation whose launch failed (its claim was given back)."""
    conversation = re.sub(r"[^\w.-]", "_", str(data.get("conversationId") or "default"))
    folder = base / "design-jobs"
    retried = []
    for path in sorted(folder.glob("%s-*.json" % conversation)) if folder.is_dir() else []:
        try:
            job = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if job.get("sha256") in skip:
            continue  # tried in this very event: the next event retries it
        claim = base / "design-claims" / ("%s-%s" % (conversation, job.get("sha256", "")))
        if claim.exists():
            continue  # launched, or another event is launching it
        repo = Path(job.get("repo", ""))
        if not is_trusted(repo, trusted_roots() if roots is None else roots) or route_of(repo) != job.get("route"):
            path.unlink()  # trust or the pin was withdrawn: the job is dropped, never retried
            continue
        if _claim(claim) != "claimed":
            continue
        try:
            (launch or spawn_worker)(path)
        except Exception as exc:  # still failing: the next event tries again
            claim.unlink()
            sys.stderr.write("design watch: launch failed (%s)" % type(exc).__name__ + chr(10))
            continue
        claim.write_text("launched %s" % _now(), encoding="utf-8")
        retried.append(job)
    return retried


STALE_CLAIM_SECONDS = 300


def _claim(path: Path) -> str:
    """Claim `path` exclusively: "claimed" (this caller launches), "launched" (a worker already started) or "busy"
    (another caller is launching). A pending claim older than five minutes belonged to a process that died before
    its launch (launching takes under a second), so it is taken over."""
    with _locked(path.with_name(path.name + ".lock"), wait=10.0):  # one taker of a stale claim, never two
        return _claim_locked(path)


def _claim_locked(path: Path) -> str:
    for _ in range(2):
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            try:
                text = path.read_text(encoding="utf-8")
                stale = time.time() - path.stat().st_mtime > STALE_CLAIM_SECONDS
            except OSError:
                return "busy"
            if text.startswith("launched"):
                return "launched"
            if not stale:
                return "busy"
            path.unlink()
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write("pending %s" % _now())
        return "claimed"
    return "busy"


def spawn_worker(job_path: Path) -> None:
    """Start the worker detached, so the hook returns at once; its output goes to a log beside the job."""
    log = open(str(job_path) + ".log", "ab")
    try:
        kwargs = {"stdin": subprocess.DEVNULL, "stdout": log, "stderr": log, "close_fds": True}
        if IS_WINDOWS:
            kwargs["creationflags"] = (_NO_WINDOW | getattr(subprocess, "DETACHED_PROCESS", 0)
                                       | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        else:
            kwargs["start_new_session"] = True
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--job", str(job_path)], **kwargs)
    finally:
        log.close()


def inbox_path(base: Path, conversation: str) -> Path:
    return base / "inbox" / ("%s.jsonl" % re.sub(r"[^\w.-]", "_", conversation or "default"))


def drain_inbox(base: Path, conversation: str) -> list[str]:
    """Take every message waiting for this conversation (rename first, so a worker never loses a line)."""
    path = inbox_path(base, conversation)
    if not path.exists():
        return []
    try:
        with _locked(path.with_name(path.name + ".lock"), wait=5.0):  # the workers append under the same lock
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            path.unlink()
    except (OSError, TimeoutError):
        return []  # left in place: the next PreInvocation delivers it
    messages = []
    for line in lines:
        try:
            messages.append(str(json.loads(line)["message"]))
        except (ValueError, KeyError, TypeError):
            continue
    return messages


# ---- the judge part ----------------------------------------------------------------------------------------

def todo_sections(repo: Path) -> list[tuple[str, int, str]]:
    sections = []
    for path in sorted((repo / "todo").rglob("*.md")) if (repo / "todo").is_dir() else []:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = path.relative_to(repo).as_posix()
        if rel.startswith("todo/templates/"):
            continue  # template placeholders are not review targets
        sections.extend((rel, int(m.group(1)), m.group(2)) for m in HEADING.finditer(text)
                        if "CHANGEME" not in m.group(2))
    return sections


def candidates(repo: Path, plan: str) -> list[tuple[str, int, str]]:
    """The sections most like the plan, by shared words. A section the plan names exactly (`D07 T02 §1`, or a
    TODO path followed by `section N`) comes first, then any section whose number the plan names."""
    words = set(WORD.findall(plan.lower()))
    exact = {(int(d), int(t), int(n)) for d, t, n in re.findall(r"\bD(\d+)\s+T(\d+)\s*§\s*(\d+)", plan)}
    by_path = {(p, int(n)) for p, n in re.findall(r"(todo/\S+?\.md)\s+(?:section|§)\s*(\d+)", plan, re.I)}
    named = {int(n) for n in re.findall(r"(?:section|§)\s*(\d+)", plan, re.I)}
    scored = []
    for rel, number, title in todo_sections(repo):
        ids = re.match(r"^todo/(\d+)-[^/]+/TODO-(\d+)", rel)
        rank = 0 if ((ids and (int(ids.group(1)), int(ids.group(2)), number) in exact)
                     or (rel, number) in by_path) else 1 if number in named else 2
        score = len(words & set(WORD.findall(("%s %s" % (rel, title)).lower())))
        scored.append((rank, -score, rel, number, title))
    scored.sort()
    return [(rel, number, title) for _, _, rel, number, title in scored[:MAX_CANDIDATES]]


def judge_request(repo: Path, plan: str, cands: list[tuple[str, int, str]]) -> dict:
    excerpt = plan if len(plan) <= MAX_PLAN_CHARS else plan[:MAX_PLAN_CHARS - 40] + "\n[... plan continues ...]"
    listing = "\n".join("%s section %d: %s" % c for c in cands) or "(no roadmap sections found)"
    return {"use": USE, "repository": repo.name, "question": QUESTION, "schema": SCHEMA,
            "evidence": [{"source": "the plan Antigravity submitted", "text": excerpt},
                         {"source": "candidate roadmap sections", "text": listing}]}


def _kill_tree(proc) -> None:
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, creationflags=_NO_WINDOW)
        proc.communicate()
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)  # the judge's handler then ends its own fallback child's group
        proc.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        pass  # it ignored SIGTERM: the group is killed below
    except ProcessLookupError:
        return  # the group already ended
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass  # the group already ended
    proc.communicate()


def run_bounded(argv, cwd, env, stdin_text, timeout):
    """Run a child in its own group and kill the whole group on timeout. Return (rc, stdout, stderr)."""
    proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, start_new_session=not IS_WINDOWS, creationflags=_NO_WINDOW)
    try:
        out, err = proc.communicate((stdin_text or "").encode("utf-8"), timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        return 124, "", "timed out after %d seconds" % timeout
    return proc.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


def ask_judge(job: dict, cands, run=run_bounded) -> tuple[dict | None, str]:
    """Return (answer, why) where answer is {todo, section} for a design, or None for no dispatch."""
    repo = Path(job["repo"])
    request = judge_request(repo, job["plan"], cands)
    rc, out, err = run([sys.executable, job["judge"], USE], str(repo), dict(os.environ), json.dumps(request),
                       JUDGE_TIMEOUT)
    if rc == 3:
        # The judge's first answer on the subscription fallback: the caller tells its operator, here the session.
        notify(job, "Conclave judge notice: the mechanics judge switched to the subscription fallback (claude -p). "
                    "Tell the operator; `judge.py --status` shows why.")
    if rc not in (0, 3):
        return None, "judge failed (exit %s)" % rc
    try:
        answer = json.loads(out)
    except ValueError:
        return None, "judge answer is not JSON"
    if type(answer) is not dict or type(answer.get("is_design")) is not bool:
        return None, "malformed judge answer"
    if not answer["is_design"]:
        return None, "not a design"
    listed = {(rel, number) for rel, number, _ in cands}
    if answer.get("todo") is None and answer.get("section") is None:
        return None, "unsectioned design"
    section = answer.get("section")
    if type(section) is float and section.is_integer():
        section = answer["section"] = int(section)  # JSON's 1.0 is the judge's integer 1
    if type(answer.get("todo")) is not str or type(section) is not int:
        return None, "malformed judge answer"
    if (answer.get("todo"), answer.get("section")) not in listed:
        return None, "the judge named no listed section"
    return {"todo": answer["todo"], "section": answer["section"], "reason": answer.get("reason", "")}, "design"


# ---- the action --------------------------------------------------------------------------------------------

def conclave_ref(todo: str, section: int) -> str | None:
    match = re.match(r"^todo/(\d+)-[^/]+/TODO-(\d+)[^/]*\.md$", todo)
    return "D%s T%s §%d" % (match.group(1), match.group(2), section) if match else None


def receipts_dir(repo: Path) -> str:
    try:
        layout = json.loads((repo / "todo" / "plan.json").read_text(encoding="utf-8")).get("layout") or {}
        return str(layout.get("receipts") or "docs/reviews")
    except (OSError, ValueError, AttributeError):
        return "docs/reviews"  # no plan.json, or one without a layout: the kit's default


def design_file(job: dict) -> Path:
    """Write the design to an owner-only file the reviewer reads, so its text never travels in argv."""
    path = Path(job["base"]) / "designs" / ("%s.md" % job["sha256"])
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))  # owner-only
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(job["plan"])  # whole: the reviewer reads exactly what the digest names
    os.replace(tmp, path)
    return path


def prompt_body(job: dict, path: Path) -> str:
    return ("Plan review of the design Antigravity wrote for this section, caught by the Conclave design hook "
            "(the judge detected it; you review it). Read the design, exactly as the writer submitted it, from "
            "%s (outside the repository). Design sha256: %s\n" % (path.as_posix(), job["sha256"]))


def findings_from_transcript(text: str) -> str:
    start = text.find("\n# ")
    end = text.rfind("Turn completed (rc=")
    body = text[start + 1 if start >= 0 else 0:end if end > start else len(text)].strip()
    return body[-FINDINGS_CHARS:]


def dispatch(job: dict, design: dict, run=run_bounded) -> dict:
    """Send the design to the repository's pinned reviewer as a plan pass. Return the dispatch record."""
    repo = Path(job["repo"])
    env = dict(os.environ, CONCLAVE_DESIGN_SHA256=job["sha256"])
    record = {"at": _now(), "conversation": job["conversation"], "repo": str(repo), "route": job["route"],
              "todo": design["todo"], "section": design["section"], "design_sha256": job["sha256"],
              "source": job["source"]}
    path = design_file(job)
    if job["route"] == "codex-dispatch":
        prompt = "[review-kind: plan] %s section %d %s" % (design["todo"], design["section"], prompt_body(job, path))
        rc, out, err = run(["bash", "scripts/codex-dispatch.sh", prompt], str(repo), env, "", DISPATCH_TIMEOUT)
        match = re.search(r"^\[codex-dispatch\] transcript: (.+?)\s*$", err, re.M)  # a path may hold spaces
        transcript = match.group(1) if match else ""
        findings = ""
        if rc == 0 and transcript:  # this run's own transcript, never an older review
            try:
                findings = findings_from_transcript(Path(repo, transcript).read_text(encoding="utf-8",
                                                                                    errors="replace"))
            except OSError:
                findings = ""
        record.update(rc=rc, transcript=transcript, findings=findings)
        return record
    ref = conclave_ref(design["todo"], design["section"])
    head = run(["git", "rev-parse", "HEAD"], str(repo), env, "", GIT_TIMEOUT)[1].strip()
    if not ref or not re.match(r"^[0-9a-f]{40}$", head):
        record.update(rc=2, findings="no section reference or commit for %s section %d" % (design["todo"],
                                                                                          design["section"]))
        return record
    match = re.match(r"^D(\d+) T(\d+) §(\d+)$", ref)
    domain = design["todo"].split("/")[1]
    findings_file = "%s/%s/D%s-T%s-s%s.md" % (receipts_dir(repo), domain, match.group(1), match.group(2),
                                              match.group(3))
    existing = Path(repo, findings_file)
    recorded = existing.read_text(encoding="utf-8", errors="replace") if existing.is_file() else ""
    if re.search(r"^## Plan review: (?!none$)", recorded, re.M):  # a returned review; `none` may be retried
        # The Conclave schedule takes one plan pass per section, so a revised design is not sent again.
        record.update(rc=0, skipped=True, transcript=findings_file,
                      findings="%s already has its plan review in %s; this repository's schedule takes one plan "
                               "pass per section, so the revised design goes to the next pass its schedule allows "
                               "(the round, after the build)." % (ref, findings_file))
        return record
    with tempfile.TemporaryDirectory(prefix="design-plan-") as scratch:
        prompt_file = Path(scratch) / "plan-prompt.md"
        rc, _, err = run([sys.executable, "scripts/review-prompt.py", "--kind", "plan", "--candidate", head, "--ref",
                          ref, "--governing", path.as_posix(), "--out", str(prompt_file)], str(repo), env, "", 120)
        if rc != 0 or not prompt_file.is_file():
            record.update(rc=rc or 2, findings="review-prompt.py could not build the plan prompt (exit %s)" % rc)
            return record
        with open(prompt_file, "a", encoding="utf-8", newline="\n") as handle:
            handle.write("\n\n## The Antigravity design under review\n\n" + prompt_body(job, path))
        record_path = Path(repo, findings_file)
        before = record_path.stat().st_size if record_path.exists() else 0
        rc, out, err = run([sys.executable, "scripts/review-dispatch.py", "--kind", "plan", "--candidate", head,
                            "--writer", "agy", "--prompt", str(prompt_file), "--record", findings_file],
                           str(repo), env, "", DISPATCH_TIMEOUT)
    findings = ""
    try:
        if rc == 0 and record_path.stat().st_size > before:  # only what this pass appended
            with open(record_path, encoding="utf-8", errors="replace") as handle:
                handle.seek(before)
                findings = handle.read().strip()[-FINDINGS_CHARS:]
    except OSError:
        findings = ""
    record.update(rc=rc, transcript=findings_file, findings=findings)
    return record


def _source(job: dict) -> str:
    return "exit_plan_mode plan" if job["source"] == PLAN_TOOL else job["source"]


def deliver(job: dict, record: dict) -> None:
    if record.get("skipped"):
        message = ("Conclave design hook: your revised design (%s, sha256 %s) for %s section %d was not sent: %s"
                   % (_source(job), job["sha256"][:12], record["todo"], record["section"], record["findings"]))
    elif record["rc"] == 0:
        message = ("Conclave design hook: your design (%s, sha256 %s) went to this repository's pinned reviewer as "
                   "a plan pass for %s section %d (transcript %s). Act on these findings before building:\n\n%s"
                   % (_source(job), job["sha256"][:12], record["todo"], record["section"],
                      record.get("transcript") or "none", record.get("findings") or "(no findings text)"))
    else:
        message = ("Conclave design hook: your design (%s, sha256 %s) is a design for %s section %d, but its plan "
                   "pass did not complete (exit %s; transcript %s). Dispatch the plan pass yourself before "
                   "building.%s" % (_source(job), job["sha256"][:12], record["todo"], record["section"], record["rc"],
                                    record.get("transcript") or "none",
                                    (" " + record["findings"]) if record.get("findings", "").startswith("review-")
                                    else ""))
    notify(job, message)


def notify(job: dict, message: str) -> None:
    _append_line(inbox_path(Path(job["base"]), job["conversation"]), {"at": _now(), "message": message})


def ledger_path() -> Path:
    return Path.home() / ".conclave" / "design-dispatches.jsonl"


def repo_identity(repo: Path) -> str | None:
    """The repository's git common directory (absolute): the same for every linked worktree of one clone and still
    valid after the worktree that wrote a ledger row is removed, so a reader matches rows by it, not by path."""
    try:
        out = subprocess.run(["git", "-C", str(repo), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0 or not out.stdout.strip():
        return None
    # Git prints `C:/...` on Windows: resolve it to the platform's own spelling, so one clone has one identity.
    return str(Path(out.stdout.strip()).resolve())


def _still_allowed(job: dict, roots) -> bool:
    repo = Path(job["repo"])
    return is_trusted(repo, trusted_roots() if roots is None else roots) and route_of(repo) == job["route"]


def run_job(job: dict, run=run_bounded, ledger: Path | None = None, roots=None) -> dict | None:
    if not _still_allowed(job, roots):  # before anything is read or sent to the judge
        print("%s design %s: no longer trusted or pinned, not judged" % (_now(), job["sha256"][:12]), flush=True)
        return None
    cands = candidates(Path(job["repo"]), job["plan"])
    design, why = ask_judge(job, cands, run)
    print("%s design %s: %s" % (_now(), job["sha256"][:12], why.split(":")[0]), flush=True)  # no judge text
    if design is None:
        if why.startswith("unsectioned design"):
            notify(job, "Conclave design hook: your design (%s, sha256 %s) names no roadmap section in this "
                        "repository, so no plan pass ran. File it as a section, or name the section in the plan, "
                        "and submit the plan again." % (_source(job), job["sha256"][:12]))
        return None
    lock = Path(job["base"]) / "design-locks" / (sha256("%s|%s|%s" % (job["repo"], design["todo"],
                                                                     design["section"]))[:24] + ".lock")
    with _locked(lock, wait=DISPATCH_TIMEOUT + 60):  # one pass per section at a time, so findings never mix
        repo = Path(job["repo"])
        # Trust and the pin are checked again at the moment of dispatch: the operator may have withdrawn either
        # while this worker waited for the judge or for another pass.
        if not is_trusted(repo, trusted_roots() if roots is None else roots) or route_of(repo) != job["route"]:
            print("%s design %s: no longer trusted or pinned, not dispatched" % (_now(), job["sha256"][:12]),
                  flush=True)
            return None
        record = dispatch(job, design, run)
    row = {k: v for k, v in record.items() if k != "findings"}
    row["repo_common_dir"] = repo_identity(Path(job["repo"]))
    _append_line(ledger or ledger_path(), row)
    deliver(job, record)
    print("%s dispatched %s section %s: exit %s" % (_now(), record["todo"], record["section"], record["rc"]),
          flush=True)
    return record


# ---- replay ------------------------------------------------------------------------------------------------

def replay(transcript: Path, repo: Path, judge: str, since: str = "", until: str = "", run=run_bounded) -> list:
    """Feed a conversation's tool calls through observe() in order and judge each new design; dispatch nothing.

    Every tool call is an event, so edits to other files show that an unchanged plan starts no job.
    """
    state: dict = {}
    events = judged = 0
    would = []
    with tempfile.TemporaryDirectory(prefix="design-replay-") as base:
        jobs: list[Path] = []
        for line in transcript.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            at = str(entry.get("created_at") or "")
            if (since and at < since) or (until and at > until):
                continue
            for call in entry.get("tool_calls") or []:
                events += 1
                data = {"hookEventName": "PostToolUse", "conversationId": "replay",
                        "artifactDirectoryPath": base, "toolCall": {"name": call.get("name"), "args": call.get("args")}}
                args = call.get("args") or {}
                target = str(args.get("TargetFile") or "")
                if call.get("name") == "write_to_file" and target.endswith("/" + PLAN_FILE):
                    Path(base, PLAN_FILE).write_text(str(args.get("CodeContent") or ""), encoding="utf-8")
                for job in observe(data, state, str(repo), Path(base), judge, launch=jobs.append, roots=[repo]):
                    judged += 1
                    design, why = ask_judge(job, candidates(repo, job["plan"]), run)
                    print("%s step %s: %s" % (at[:19], entry.get("step_index"), why.split(":")[0]), flush=True)
                    if design:
                        would.append({"at": at, "step": entry.get("step_index"), "sha256": job["sha256"],
                                      "todo": design["todo"], "section": design["section"]})
    print("events %d, new designs judged %d, would dispatch %d" % (events, judged, len(would)), flush=True)
    for item in would:
        print("  would dispatch: step %(step)s %(at)s %(todo)s section %(section)s sha256 %(sha256)s" % item)
    return would


def default_judge() -> str:
    sdk = HERE.parents[3]
    priv = sdk / ".private" / "global" / "mechanics" / "judge.py"
    if priv.is_file():
        return str(priv)
    return str(sdk / "global" / "mechanics" / "judge.py")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--job")
    parser.add_argument("--replay")
    parser.add_argument("--repo")
    parser.add_argument("--since", default="")
    parser.add_argument("--until", default="")
    parser.add_argument("--judge", default=default_judge())
    args = parser.parse_args(argv)
    if args.job:
        path = Path(args.job)
        job = json.loads(path.read_text(encoding="utf-8"))
        try:
            run_job(job)
        finally:
            path.unlink(missing_ok=True)
        return 0
    if args.replay and args.repo:
        replay(Path(args.replay), Path(args.repo), args.judge, args.since, args.until)
        return 0
    parser.error("pass --job, or --replay with --repo")
    return 2


if __name__ == "__main__":
    sys.exit(main())
