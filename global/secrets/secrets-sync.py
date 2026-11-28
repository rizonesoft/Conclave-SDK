#!/usr/bin/env python3
"""Keep the owner's secrets folder, ~/.conclave/secrets/, in step with the 1Password Conclave vault.

The vault is the source of truth. Each file in the folder holds one `NAME=value` secret (mode 600 in a 700 folder;
on Windows a user-only ACL), and `secrets.tpl.json` beside this script names each file's variable and its `op://`
reference, never a value. Standard library only.

    python3 <SDK>/global/secrets/secrets-sync.py            rebuild each template file from the vault (op inject)
    python3 <SDK>/global/secrets/secrets-sync.py --check    exit 1 when a file has no vault reference, is missing,
                                                            or differs from the vault
    python3 <SDK>/global/secrets/secrets-sync.py --backup   store each file the vault lacks as a Conclave item
                                                            (op item create, value on standard input) and add it
                                                            to the template

It stores credentials the owner already has and never creates or rotates one. `op` runs as the Conclave service
account: its token is read from the bootstrap file in the folder (op-service-account-token.env) and placed in the
`op` child's environment only. No value is ever put in argv, printed or logged; reports name files and references.
"""
import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import secretfile

TEMPLATE = HERE / "secrets.tpl.json"
FILE_NAME = re.compile(r"^[A-Za-z0-9._-]+\.env$")
VARIABLE = re.compile(r"^[A-Z][A-Z0-9_]*$")
SAFE_TITLE = re.compile(r"^[A-Za-z0-9 ._-]+$")
FORBIDDEN_VARIABLES = {"ANTHROPIC_API_KEY"}  # Claude Code reads it first: a copy would bill subscription work
OP_TIMEOUT = 120
LINE_BREAKS = ("\n", "\r", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029")
NOT_FOUND = re.compile(r"isn't an item|not found|no item|doesn't exist|could not find|does not have a field", re.I)
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class SyncError(Exception):
    """A refusal or failure. The message never holds a secret value."""


# ---- template ----------------------------------------------------------------------------------------------

def load_template(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SyncError("cannot read the template %s: %s" % (path, exc))
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise SyncError("%s: schema_version must be 1" % path)
    if not isinstance(data.get("vault"), str) or not data["vault"]:
        raise SyncError("%s: vault must name the 1Password vault" % path)
    boot = data.get("bootstrap")
    if not isinstance(boot, dict) or not FILE_NAME.match(str(boot.get("file", ""))) \
            or not VARIABLE.match(str(boot.get("variable", ""))) or boot.get("variable") in FORBIDDEN_VARIABLES:
        raise SyncError("%s: bootstrap must name the service-account token file and variable" % path)
    entries = data.get("entries")
    if not isinstance(entries, list):
        raise SyncError("%s: entries must be a list" % path)
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) - {"file", "variable", "reference", "comment"}:
            raise SyncError("%s: an entry holds an unknown key or is not an object" % path)
        name, variable, ref = entry.get("file", ""), entry.get("variable", ""), entry.get("reference", "")
        if not FILE_NAME.match(str(name)) or name.lower() == boot["file"].lower() or name.lower() in seen:
            raise SyncError("%s: entry file %r is invalid, repeated or the bootstrap file" % (path, name))
        if not VARIABLE.match(str(variable)) or variable in FORBIDDEN_VARIABLES:
            raise SyncError("%s: %s: variable %r is not allowed" % (path, name, variable))
        if not isinstance(ref, str) or not ref.startswith("op://%s/" % data["vault"]) or ref.count("/") != 4:
            raise SyncError("%s: %s: reference must be op://%s/<item>/<field>" % (path, name, data["vault"]))
        comment = entry.get("comment", [])
        if not isinstance(comment, list) or not all(isinstance(c, str) and not any(b in c for b in LINE_BREAKS)
                                                    for c in comment):
            raise SyncError("%s: %s: comment must be a list of one-line strings" % (path, name))
        seen.add(name.lower())  # Windows folders ignore case
    return data


def write_template(path, data):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


@contextlib.contextmanager
def backup_lock(template_path):
    """One --backup at a time per template, so no run overwrites another's new entries."""
    # A lock held by an open handle, not by the file's existence: the system releases it when its process ends,
    # so a crashed backup never blocks the next one.
    lock = Path(str(template_path) + ".lock")
    with open(lock, "a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SyncError("another --backup is running on %s; wait for it to finish" % template_path)
        try:
            yield
        finally:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


# ---- op ----------------------------------------------------------------------------------------------------

class Op:
    """Runs `op` with the service-account token in the child's environment only; output is never printed."""

    def __init__(self, command, folder, bootstrap):
        self.command = list(command)
        token = secretfile.read_private_value(folder, bootstrap["file"], bootstrap["variable"])
        self.env = dict(os.environ)
        self.env[bootstrap["variable"]] = token

    def run(self, args, stdin=""):
        try:
            # Bytes, not text mode: universal newlines would turn a value's carriage return into a line break.
            out = subprocess.run(self.command + list(args), input=stdin.encode("utf-8"), capture_output=True,
                                 env=self.env, timeout=OP_TIMEOUT, creationflags=_NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SyncError("op %s could not run: %s" % (args[0], type(exc).__name__))
        return subprocess.CompletedProcess(out.args, out.returncode, out.stdout.decode("utf-8", "replace"),
                                           out.stderr.decode("utf-8", "replace"))

    def read(self, reference, variable):
        """Return the vault value at `reference` through `op inject`, or None when the vault lacks it."""
        out = self.run(["inject"], stdin="%s={{ %s }}\n" % (variable, reference))
        if out.returncode != 0:
            if NOT_FOUND.search(out.stderr or ""):
                return None
            # Network, permission or service errors are never taken as proof of absence.
            raise SyncError("op inject failed for %s (exit %s)" % (reference, out.returncode))
        text = out.stdout[:-1] if out.stdout.endswith("\n") else out.stdout  # only the template's own newline
        if len(text.splitlines()) > 1 or text.endswith(LINE_BREAKS) or any(c in text for c in LINE_BREAKS):
            # A one-line NAME=value file cannot hold it: refuse before anything is written or compared.
            raise SyncError("the vault value at %s spans lines and cannot be stored in a one-line file" % reference)
        value = secretfile.parse_env(out.stdout).get(variable)
        return value or None

    def item_exists(self, vault, title):
        out = self.run(["item", "get", title, "--vault", vault, "--format", "json"])
        if out.returncode == 0:
            return True
        if NOT_FOUND.search(out.stderr or ""):
            return False
        raise SyncError("op item get failed for %r (exit %s)" % (title, out.returncode))

    def create(self, vault, title, value):
        item = {"title": title, "category": "API_CREDENTIAL",
                "fields": [{"id": "credential", "label": "credential", "type": "CONCEALED", "value": value}]}
        out = self.run(["item", "create", "--vault", vault, "--format", "json", "-"], stdin=json.dumps(item))
        if out.returncode != 0:
            # op's own message is never printed: it could echo what it was given.
            raise SyncError("op item create failed for %r (exit %s)" % (title, out.returncode))


def default_op():
    """`op` on Windows; on WSL and Linux the Conclave wrapper `conclave-op` (PATH or ~/.local/bin), required."""
    if os.name == "nt":
        found = shutil.which("op")
    else:  # on WSL and Linux every lookup and change goes through the Conclave wrapper, never bare op
        wrapper = Path.home() / ".local" / "bin" / "conclave-op"
        found = shutil.which("conclave-op") or (str(wrapper) if wrapper.is_file() else None)
        if not found:
            raise SyncError("conclave-op is not installed (~/.local/bin/conclave-op); pass --op to name another")
    if not found:
        raise SyncError("op (1Password CLI) is not on PATH")
    return [found]


# ---- the three modes ---------------------------------------------------------------------------------------

def local_value(folder, entry):
    path = Path(folder) / entry["file"]
    spelled = [p.name for p in Path(folder).iterdir() if p.name.lower() == entry["file"].lower()]
    if spelled and entry["file"] not in spelled:
        # WSL: MECH.env sits where the template says mech.env. Writing mech.env beside it would leave two copies.
        raise secretfile.SecretError("%s exists only as %s; rename it to the template's spelling"
                                     % (entry["file"], ", ".join(sorted(spelled))))
    if not path.exists():
        return None
    pairs = secretfile.read_private_env(folder, entry["file"])
    others = sorted(set(pairs) - {entry["variable"]})
    if others:
        raise secretfile.SecretError("%s holds %s besides %s; one file holds one secret"
                                     % (entry["file"], ", ".join(others), entry["variable"]))
    return pairs.get(entry["variable"]) or None


def render(entry, value):
    lines = ["# %s" % c for c in entry.get("comment", [])]
    lines.append("%s=%s" % (entry["variable"], value))
    return "\n".join(lines) + "\n"


def unreferenced(folder, template):
    known = {e["file"].lower() for e in template["entries"]} | {template["bootstrap"]["file"].lower()}
    # Every file counts, whatever its name or case: a credential in `Extra.ENV` or `key.txt` is still unreferenced.
    # Only templates (`*.env.tpl`) and the dot-named temporary files of an atomic write are not secrets.
    return sorted(p.name for p in Path(folder).iterdir() if p.is_file() and p.name.lower() not in known
                  and not p.name.lower().endswith(".env.tpl")
                  and not (p.name.startswith(".") and p.name.endswith(".tmp")))  # only mkstemp's own temporaries


def rebuild(folder, template, op, say):
    secretfile.make_private_dir(folder)
    failed = 0
    for entry in template["entries"]:
        try:
            value = op.read(entry["reference"], entry["variable"])
        except SyncError as exc:
            say("failed: %s: %s" % (entry["file"], exc))
            failed += 1
            continue
        if value is None:
            say("failed: %s: the vault has no value at %s" % (entry["file"], entry["reference"]))
            failed += 1
            continue
        try:
            current = local_value(folder, entry)
        except secretfile.SecretError as exc:
            say("failed: %s: %s" % (entry["file"], exc))
            failed += 1
            continue
        if current == value:
            say("unchanged: %s" % entry["file"])
            continue
        secretfile.write_private_file(Path(folder) / entry["file"], render(entry, value))
        say("written: %s" % entry["file"])
    for name in unreferenced(folder, template):
        say("not in the template: %s (run --backup)" % name)
    return 1 if failed else 0


def case_twins(folder):
    """Files whose names differ only in case: one file on Windows, two credentials on WSL. Each is reported."""
    names = [p.name for p in Path(folder).iterdir() if p.is_file()]
    lowered = [n.lower() for n in names]
    return sorted(n for n in names if lowered.count(n.lower()) > 1)


def check(folder, template, op, say):
    secretfile.check_private_dir(folder)
    failed = 0
    for name in case_twins(folder):
        say("FAIL: %s has a twin that differs only in case; rename one and back it up" % name)
        failed += 1
    for name in unreferenced(folder, template):
        say("FAIL: %s has no vault reference (run --backup)" % name)
        failed += 1
    for entry in template["entries"]:
        try:
            current = local_value(folder, entry)
        except secretfile.SecretError as exc:
            say("FAIL: %s: %s" % (entry["file"], exc))
            failed += 1
            continue
        try:
            vault = op.read(entry["reference"], entry["variable"])
        except SyncError as exc:
            say("FAIL: %s: %s" % (entry["file"], exc))
            failed += 1
            continue
        if current is None:
            say("FAIL: %s is missing locally (run secrets-sync.py)" % entry["file"])
        elif vault is None:
            say("FAIL: %s: the vault has no value at %s (run --backup)" % (entry["file"], entry["reference"]))
        elif vault != current:
            say("FAIL: %s differs from the vault" % entry["file"])
        else:
            say("ok: %s" % entry["file"])
            continue
        failed += 1
    return 1 if failed else 0


def _title_for(name):
    title = "Conclave secret %s" % name[:-len(".env")]
    if not SAFE_TITLE.match(title):
        raise SyncError("%s: the file name cannot make a safe 1Password item title" % name)
    return title


def backup(folder, template, op, say, template_path):
    secretfile.check_private_dir(folder)
    vault = template["vault"]
    failed = changed = 0
    todo = []
    names = unreferenced(folder, template)
    twins = case_twins(folder)
    for name in twins:  # A.env and a.env are one file on Windows: neither is stored until one is renamed
        say("failed: %s: another file differs from it only in case; rename one" % name)
        failed += 1
    for name in (n for n in names if n.lower() not in {t.lower() for t in twins}):
        if not FILE_NAME.match(name):
            say("failed: %s: only a NAME=value file named <name>.env can be backed up" % name)
            failed += 1
            continue
        try:
            pairs = secretfile.read_private_env(folder, name)
        except secretfile.SecretError as exc:
            say("failed: %s: %s" % (name, exc))
            failed += 1
            continue
        if len(pairs) != 1:
            say("failed: %s holds %d variables; one file holds one secret" % (name, len(pairs)))
            failed += 1
            continue
        variable, value = next(iter(pairs.items()))
        if variable in FORBIDDEN_VARIABLES or not VARIABLE.match(variable) or not value:
            say("failed: %s: variable %s cannot be backed up" % (name, variable))
            failed += 1
            continue
        title = _title_for(name)
        todo.append(({"file": name, "variable": variable,
                      "reference": "op://%s/%s/credential" % (vault, title)}, title, value, True))
    for entry in template["entries"]:
        try:
            if op.read(entry["reference"], entry["variable"]) is not None:
                continue
            value = local_value(folder, entry)
        except (SyncError, secretfile.SecretError) as exc:
            say("failed: %s: %s" % (entry["file"], exc))
            failed += 1
            continue
        title = entry["reference"].split("/")[3]
        if value is None or not entry["reference"].endswith("/credential") or not SAFE_TITLE.match(title):
            say("failed: %s: the vault lacks it and it cannot be stored from here" % entry["file"])
            failed += 1
            continue
        todo.append((entry, title, value, False))
    for entry, title, value, new in todo:
        try:
            if op.item_exists(vault, title):
                if op.read(entry["reference"], entry["variable"]) != value:
                    raise SyncError("the vault already has an item %r with a different value" % title)
                say("linked: %s -> %s" % (entry["file"], entry["reference"]))
            else:
                op.create(vault, title, value)
                if op.read(entry["reference"], entry["variable"]) != value:
                    raise SyncError("the stored item %r does not read back equal" % title)
                say("backed up: %s -> %s" % (entry["file"], entry["reference"]))
        except SyncError as exc:
            say("failed: %s: %s" % (entry["file"], exc))
            failed += 1
            continue
        if new:
            template["entries"].append(entry)
            changed += 1
    if changed:
        write_template(template_path, template)
        say("template updated: %s (commit it)" % template_path)
    return 1 if failed else 0


def main(argv=None, op_command=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="verify the folder against the vault; exit 1 on drift")
    mode.add_argument("--backup", action="store_true", help="store files the vault lacks as Conclave items")
    parser.add_argument("--dir", help="the secrets folder (default ~/.conclave/secrets)")
    parser.add_argument("--template", default=str(TEMPLATE), help="the template (default beside this script)")
    parser.add_argument("--op", help="path of the op executable (default: op on PATH)")
    args = parser.parse_args(argv)
    folder = Path(args.dir) if args.dir else secretfile.secrets_dir()

    def say(line):
        print(line, flush=True)

    try:
        template = load_template(args.template)
        command = op_command or ([args.op] if args.op else default_op())
        op = Op(command, folder, template["bootstrap"])
        if args.check:
            return check(folder, template, op, say)
        if args.backup:
            with backup_lock(args.template):
                template = load_template(args.template)  # reread under the lock
                return backup(folder, template, op, say, args.template)
        return rebuild(folder, template, op, say)
    except (SyncError, secretfile.SecretError) as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
