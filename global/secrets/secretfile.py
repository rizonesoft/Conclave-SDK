"""Read and write the owner's secrets folder, `~/.conclave/secrets/`, one `NAME=value` file per secret.

Shared by `secrets-sync.py` and `../mechanics/judge.py`. Standard library only.

The folder is owner-only: mode 700 with 600 files on POSIX, and on Windows (`%USERPROFILE%\\.conclave\\secrets\\`)
an ACL that grants access to the current user alone. A looser folder or file is refused before anything is read.
Values are never printed: callers get them back as strings and pass them on (an API client argument, a child
process's environment, a file), never to argv or a log.
"""
import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ENV_LINE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")
IS_WINDOWS = os.name == "nt"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class SecretError(Exception):
    """A secrets folder or file that may not be used. The message never holds a value."""


def secrets_dir(home=None):
    """Return the secrets folder under `home` (default: the running user's home)."""
    return Path(home if home is not None else Path.home()) / ".conclave" / "secrets"


# ---- Windows ACLs ------------------------------------------------------------------------------------------

def _windows_user():
    out = subprocess.run(["whoami"], capture_output=True, text=True, timeout=30, creationflags=_NO_WINDOW)
    name = out.stdout.strip()
    if out.returncode != 0 or not name:
        raise SecretError("cannot tell the current Windows user (whoami failed)")
    return name


def acl_grantees(icacls_output, path):
    """Return the principals that an `icacls <path>` listing grants anything to (DENY entries are skipped)."""
    grantees = []
    text = str(path)
    for index, line in enumerate(icacls_output.splitlines()):
        entry = line
        if index == 0:
            if not entry.lower().startswith(text.lower()):
                continue
            entry = entry[len(text):]
        match = re.match(r"^\s*(.+?):(\(.*)$", entry)
        if not match:
            continue
        if "(DENY)" in match.group(2).upper():
            continue
        grantees.append(match.group(1).strip())
    return grantees


def _windows_check_private(path):
    out = subprocess.run(["icacls", str(path)], capture_output=True, text=True, timeout=30,
                         creationflags=_NO_WINDOW)
    if out.returncode != 0:
        raise SecretError("cannot read the ACL of %s" % path)
    grantees = acl_grantees(out.stdout, path)
    if not grantees:
        raise SecretError("cannot read the ACL of %s" % path)
    user = _windows_user().lower()
    others = sorted({g for g in grantees if g.lower() != user})
    if others:
        raise SecretError("%s is readable by more than the current user (%s); it must grant only %s"
                          % (path, ", ".join(others), user))


def _windows_make_private(path):
    user = _windows_user()
    out = subprocess.run(["icacls", str(path), "/inheritance:r", "/grant:r", "%s:(OI)(CI)F" % user],
                         capture_output=True, text=True, timeout=30, creationflags=_NO_WINDOW)
    if out.returncode != 0:
        raise SecretError("cannot set a user-only ACL on %s" % path)


# ---- checks ------------------------------------------------------------------------------------------------

def check_private_dir(path):
    """Refuse a secrets folder that is missing, a link, or open to anyone but its owner."""
    path = Path(path)
    if path.is_symlink() or not path.is_dir():
        raise SecretError("%s is not a folder" % path)
    if IS_WINDOWS:
        _windows_check_private(path)
        return
    info = path.stat()
    if info.st_uid != os.getuid():
        raise SecretError("%s is not owned by the current user" % path)
    if stat.S_IMODE(info.st_mode) & 0o077:
        raise SecretError("%s has mode %03o; it must be 700" % (path, stat.S_IMODE(info.st_mode)))


def check_private_file(path):
    """Refuse a secret file that is missing, a link, or open to anyone but its owner."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise SecretError("%s is not a file" % path)
    if IS_WINDOWS:
        _windows_check_private(path)
        return
    info = path.stat()
    if info.st_uid != os.getuid():
        raise SecretError("%s is not owned by the current user" % path)
    if stat.S_IMODE(info.st_mode) & 0o077:
        raise SecretError("%s has mode %03o; it must be 600" % (path, stat.S_IMODE(info.st_mode)))


def make_private_dir(path):
    """Create the secrets folder owner-only if it is missing, then check it."""
    path = Path(path)
    if not path.exists():
        if IS_WINDOWS:
            # Plain mkdir: Python's mode=0o700 on Windows adds explicit SYSTEM and Administrators entries.
            path.mkdir(parents=True)
            _windows_make_private(path)
        else:
            path.mkdir(parents=True, mode=0o700)
            os.chmod(path, 0o700)
    check_private_dir(path)
    return path


# ---- reading and writing -----------------------------------------------------------------------------------

def parse_env(text):
    """Return {NAME: value} for the `NAME=value` lines of a secret file; comments and blank lines are skipped.

    The value is kept byte for byte (no stripping: whitespace can be part of a credential), and a name assigned
    twice is refused, so an old value can never hide under a new one.
    """
    values = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = ENV_LINE.match(line)
        if not match:  # a continuation or stray line would silently shorten a value: refuse the file
            raise SecretError("line %d is neither NAME=value nor a comment" % number)
        if match:
            if match.group(1) in values:
                raise SecretError("%s is assigned more than once; one file holds one secret" % match.group(1))
            values[match.group(1)] = match.group(2)
    return values


def read_private_env(folder, name):
    """Check the folder and the file `name` in it, then return its {NAME: value} pairs."""
    check_private_dir(folder)
    path = Path(folder) / name
    check_private_file(path)
    return parse_env(path.read_text(encoding="utf-8"))


def read_private_value(folder, name, variable):
    """Return one variable's value from a private secret file, or raise SecretError naming what is missing."""
    pairs = read_private_env(folder, name)
    others = sorted(set(pairs) - {variable})
    if others:
        raise SecretError("%s holds %s besides %s; one file holds one secret"
                          % (Path(folder) / name, ", ".join(others), variable))
    value = pairs.get(variable)
    if not value:
        raise SecretError("%s has no value for %s" % (Path(folder) / name, variable))
    return value


def write_private_file(path, text):
    """Write `text` to `path` atomically (a temporary file in the same folder, then os.replace), owner-only."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=".%s." % path.name, suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        if not IS_WINDOWS:
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


if __name__ == "__main__":
    sys.exit("secretfile.py is a module; run secrets-sync.py")
