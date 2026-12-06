"""Tests for public agent rule files and private overlay rule pointers (D06 T03 §8)."""
import os
from pathlib import Path
import re
import stat
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
RULE_FILES = ("CLAUDE.md", "AGENTS.md", "CODEX.md", "GEMINI.md")

_OP_URI_RE = re.compile(r"op://", re.IGNORECASE)
_MACHINE_PATH_RE = re.compile(
    r"(?:"
    r"[A-Za-z]:[/\\](?:Users|GitHub)[/\\]"
    r"|/(?:home|Users)/[A-Za-z0-9._-]+/"
    r"|/mnt/[a-z]/(?:Users|GitHub)/"
    r")",
    re.IGNORECASE,
)
_CLAUDE_IMPORT_RE = re.compile(r"(?m)^@\.private/AGENTS\.md[ \t]*$")
_AGENTS_POINTER_RE = re.compile(r"\.private/AGENTS\.md")
_AGENTS_POSITIVE_RE = re.compile(r"(?i)when\s+`?\.private/AGENTS\.md`?\s+exists.*read", re.IGNORECASE)
_AGENTS_NEGATION_RE = re.compile(r"(?i)\b(?:ignore|skip|do not read|never read)\b[^\n]*\.private/AGENTS\.md")


def _is_link_or_reparse(path: Path) -> bool:
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return bool(attrs & reparse)


def check_agent_rules(root: Path) -> list[str]:
    """Validate public agent rule files under root. Returns a list of violation strings (empty when clean)."""
    errors: list[str] = []
    contents: dict[str, str] = {}

    for name in RULE_FILES:
        path = root / name
        if _is_link_or_reparse(path):
            errors.append(f"{name}: symlink or reparse point refused")
            continue
        if not path.is_file():
            errors.append(f"{name}: missing rule file")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            errors.append(f"{name}: unreadable ({exc})")
            continue
        contents[name] = text

        if _OP_URI_RE.search(text):
            errors.append(f"{name}: forbidden op:// reference")
        if _MACHINE_PATH_RE.search(text):
            errors.append(f"{name}: forbidden owner machine path")

    if "CLAUDE.md" in contents:
        hits = _CLAUDE_IMPORT_RE.findall(contents["CLAUDE.md"])
        if len(hits) != 1:
            errors.append(f"CLAUDE.md: expected exactly 1 '@.private/AGENTS.md' import line, found {len(hits)}")

    if "AGENTS.md" in contents:
        text = contents["AGENTS.md"]
        hits = _AGENTS_POINTER_RE.findall(text)
        if len(hits) != 1:
            errors.append(f"AGENTS.md: expected exactly 1 '.private/AGENTS.md' pointer, found {len(hits)}")
        if not _AGENTS_POSITIVE_RE.search(text) or _AGENTS_NEGATION_RE.search(text):
            errors.append("AGENTS.md: pointer must instruct agents to read '.private/AGENTS.md' when it exists")

    for secondary in ("CODEX.md", "GEMINI.md"):
        if secondary in contents:
            hits = _AGENTS_POINTER_RE.findall(contents[secondary])
            if hits:
                errors.append(f"{secondary}: must not repeat '.private/AGENTS.md' pointer (found {len(hits)})")
            if "AGENTS.md" not in contents[secondary]:
                errors.append(f"{secondary}: must reference AGENTS.md")

    return errors


def _write_clean_fixture(tmp: Path) -> None:
    (tmp / "CLAUDE.md").write_text("# CLAUDE.md\n\nSee @AGENTS.md for rules.\n@.private/AGENTS.md\n", encoding="utf-8")
    (tmp / "AGENTS.md").write_text(
        "# AGENTS.md\n\nWhen `.private/AGENTS.md` exists, Codex and Antigravity read and follow it.\n"
        "Neutral example: `C:\\work`.\n",
        encoding="utf-8",
    )
    (tmp / "CODEX.md").write_text("# CODEX.md\n\nSee `AGENTS.md`.\n", encoding="utf-8")
    (tmp / "GEMINI.md").write_text("# GEMINI.md\n\nSee `AGENTS.md`.\n", encoding="utf-8")


class TestAgentRulesOverlay(unittest.TestCase):
    def test_repository_agent_rules_are_clean(self):
        self.assertEqual(check_agent_rules(ROOT), [])

    def test_neutral_work_path_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_fixture(root)
            self.assertEqual(check_agent_rules(root), [])

    def test_rejects_op_uri_in_agents_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_fixture(root)
            (root / "AGENTS.md").write_text(
                (root / "AGENTS.md").read_text(encoding="utf-8") + "\nSecret: op://Vault/Item/field\n",
                encoding="utf-8",
            )
            errs = check_agent_rules(root)
            self.assertTrue(any("op://" in e for e in errs), f"expected op:// failure, got {errs}")

    def test_rejects_machine_paths_both_separators_and_posix(self):
        for bad_path in (
            r"C:\Users\example\project",
            "C:/Users/example/project",
            "d:/github/private-repo",
            "/home/example/www",
            "/mnt/c/Users/example",
        ):
            with self.subTest(bad_path=bad_path), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                _write_clean_fixture(root)
                (root / "AGENTS.md").write_text(
                    (root / "AGENTS.md").read_text(encoding="utf-8") + f"\nPath: {bad_path}\n",
                    encoding="utf-8",
                )
                errs = check_agent_rules(root)
                self.assertTrue(any("machine path" in e for e in errs),
                                f"expected machine path failure for {bad_path}, got {errs}")

    def test_rejects_missing_or_negated_or_duplicate_pointers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_fixture(root)
            (root / "CLAUDE.md").write_text("# CLAUDE.md\nSee @AGENTS.md\n", encoding="utf-8")
            self.assertTrue(any("CLAUDE.md" in e for e in check_agent_rules(root)))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_fixture(root)
            (root / "AGENTS.md").write_text("# AGENTS.md\nIgnore `.private/AGENTS.md`.\n", encoding="utf-8")
            self.assertTrue(any("AGENTS.md" in e for e in check_agent_rules(root)))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_fixture(root)
            (root / "CODEX.md").write_text("# CODEX.md\nSee `AGENTS.md` and `.private/AGENTS.md`.\n", encoding="utf-8")
            self.assertTrue(any("CODEX.md" in e for e in check_agent_rules(root)))

    def test_rejects_symlinked_rule_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_fixture(root)
            real = root / "real.md"
            real.write_text((root / "AGENTS.md").read_text(encoding="utf-8"), encoding="utf-8")
            (root / "AGENTS.md").unlink()
            try:
                os.symlink(real, root / "AGENTS.md")
            except OSError:
                # WORKAROUND: Windows needs SeCreateSymbolicLinkPrivilege for file symlinks
                self.skipTest("symlink creation not permitted on this host")
            self.assertTrue(any("symlink" in e for e in check_agent_rules(root)))


if __name__ == "__main__":
    unittest.main()
