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
    r"[A-Za-z]:[/\\](?:Users|GitHub)(?:[/\\]|\b)"
    r"|/(?:home|Users)/[A-Za-z0-9._-]+(?:/|\b)"
    r"|/mnt/[a-z]/(?:Users|GitHub)(?:/|\b)"
    r")",
    re.IGNORECASE,
)
_CLAUDE_IMPORT_RE = re.compile(r"(?m)^@\.private/AGENTS\.md[ \t]*$")
_AGENTS_POINTER_RE = re.compile(r"\.private/AGENTS\.md")
_AGENTS_DIRECTIVE_RE = re.compile(
    r"^When `\.private/AGENTS\.md` exists, "
    r"(?:Codex and Antigravity|Antigravity and Codex) "
    r"read (?:and follow )?it(?: alongside these rules)?"
    r"(?:\s*\((?P<note>[^)]*)\))?\.?$"
)
_NOTE_FORBIDDEN_RE = re.compile(
    r"(?i)\b(?:omit|optional|exempt|except|ignore|skip|never|not|avoid|refuse|forbid)\b"
)
_AGENT_NAME_RE = re.compile(r"(?i)\b(?:codex|antigravity)\b")
_UNLIKE_PREFIX_RE = re.compile(r"(?i)^\s*unlike\b")


def _note_exempts_agent(note: str) -> bool:
    """True if any clause in an optional parenthetical note exempts Codex or Antigravity."""
    if not note:
        return False
    for clause in re.split(r"[,;]", note):
        if _UNLIKE_PREFIX_RE.search(clause):
            continue
        if _AGENT_NAME_RE.search(clause) and _NOTE_FORBIDDEN_RE.search(clause):
            return True
    return False
_SECONDARY_REF_RE = re.compile(r"(?i)(?:see|live\s+in|shared\s+working\s+rules)[^\n]*`?AGENTS\.md`?")


def _strip_fenced_blocks(text: str) -> str:
    """Remove Markdown fenced code blocks (``` or ~~~) so examples cannot satisfy active directives."""
    out: list[str] = []
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        stripped = line.lstrip()
        if not fence_char:
            m = re.match(r"^(`{3,}|~{3,})", stripped)
            if m:
                fence_char = m.group(1)[0]
                fence_len = len(m.group(1))
                continue
            out.append(line)
        else:
            if re.match(rf"^{re.escape(fence_char)}{{{fence_len},}}[ \t]*$", stripped):
                fence_char = ""
                fence_len = 0
    return "\n".join(out)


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
        active_claude = _strip_fenced_blocks(contents["CLAUDE.md"])
        hits = _CLAUDE_IMPORT_RE.findall(active_claude)
        if len(hits) != 1:
            errors.append(f"CLAUDE.md: expected exactly 1 active '@.private/AGENTS.md' import line, found {len(hits)}")

    if "AGENTS.md" in contents:
        active_agents = _strip_fenced_blocks(contents["AGENTS.md"])
        hits = _AGENTS_POINTER_RE.findall(active_agents)
        if len(hits) != 1:
            errors.append(f"AGENTS.md: expected exactly 1 active '.private/AGENTS.md' pointer, found {len(hits)}")
        pointer_lines = [ln.strip() for ln in active_agents.splitlines() if _AGENTS_POINTER_RE.search(ln)]
        has_valid_directive = False
        for ln in pointer_lines:
            m = _AGENTS_DIRECTIVE_RE.fullmatch(ln)
            if m and not _note_exempts_agent(m.group("note") or ""):
                has_valid_directive = True
                break
        if not has_valid_directive:
            errors.append(
                "AGENTS.md: pointer must positively instruct both Codex and Antigravity to read '.private/AGENTS.md' when it exists"
            )

    for secondary in ("CODEX.md", "GEMINI.md"):
        if secondary in contents:
            active_sec = _strip_fenced_blocks(contents[secondary])
            hits = _AGENTS_POINTER_RE.findall(active_sec)
            if hits:
                errors.append(f"{secondary}: must not repeat '.private/AGENTS.md' pointer (found {len(hits)})")
            non_heading_lines = [ln for ln in active_sec.splitlines() if not ln.lstrip().startswith("#")]
            if not any(_SECONDARY_REF_RE.search(ln) for ln in non_heading_lines):
                errors.append(f"{secondary}: must actively direct readers to AGENTS.md")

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
            "/home/example",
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
            (root / "CLAUDE.md").write_text("# CLAUDE.md\n~~~text\n@.private/AGENTS.md\n~~~\n", encoding="utf-8")
            self.assertTrue(any("CLAUDE.md" in e for e in check_agent_rules(root)))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_fixture(root)
            (root / "AGENTS.md").write_text(
                "# AGENTS.md\nWhen `.private/AGENTS.md` exists, agents must never read it.\n",
                encoding="utf-8",
            )
            self.assertTrue(any("AGENTS.md" in e for e in check_agent_rules(root)))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_fixture(root)
            (root / "CODEX.md").write_text("# AGENTS.md\n", encoding="utf-8")
            self.assertTrue(any("CODEX.md" in e for e in check_agent_rules(root)))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_fixture(root)
            (root / "CODEX.md").write_text("# CODEX.md\nSee `AGENTS.md` and `.private/AGENTS.md`.\n", encoding="utf-8")
            self.assertTrue(any("CODEX.md" in e for e in check_agent_rules(root)))

        # Duplicate pointer in owning files (CLAUDE.md and AGENTS.md) must be rejected
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_fixture(root)
            (root / "CLAUDE.md").write_text(
                "# CLAUDE.md\n@.private/AGENTS.md\n@.private/AGENTS.md\n", encoding="utf-8",
            )
            self.assertTrue(any("CLAUDE.md" in e and "found 2" in e for e in check_agent_rules(root)))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_fixture(root)
            (root / "AGENTS.md").write_text(
                "# AGENTS.md\nWhen `.private/AGENTS.md` exists, Codex and Antigravity read it.\n"
                "Also read `.private/AGENTS.md` again.\n",
                encoding="utf-8",
            )
            self.assertTrue(any("AGENTS.md" in e and "found 2" in e for e in check_agent_rules(root)))

        # Dropping, misdirecting, or exempting either Codex or Antigravity from the shared AGENTS.md pointer must be rejected
        for bad_directive in (
            "When `.private/AGENTS.md` exists, Codex must read it.",
            "When `.private/AGENTS.md` exists, Antigravity must read it.",
            "When `.private/AGENTS.md` exists, only Codex must read it (Antigravity is exempt).",
            "When `.private/AGENTS.md` exists, Codex and Antigravity read it except Antigravity.",
            "When `.private/AGENTS.md` exists, Codex and Antigravity read the public rules instead.",
            "When `.private/AGENTS.md` exists, Codex and Antigravity read it (Antigravity is exempt).",
            "When `.private/AGENTS.md` exists, Codex and Antigravity read it (Antigravity may omit this step).",
        ):
            with self.subTest(line=bad_directive), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                _write_clean_fixture(root)
                (root / "AGENTS.md").write_text(f"# AGENTS.md\n{bad_directive}\n", encoding="utf-8")
                self.assertTrue(any("both Codex and Antigravity" in e for e in check_agent_rules(root)))

        # Valid parentheticals clarifying Claude behavior must be accepted
        for good_note_line in (
            "When `.private/AGENTS.md` exists, Codex and Antigravity read it (only Claude imports it automatically).",
            "When `.private/AGENTS.md` exists, Codex and Antigravity read it (unlike Codex and Antigravity, Claude does not need an explicit read).",
        ):
            with self.subTest(line=good_note_line), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                _write_clean_fixture(root)
                (root / "AGENTS.md").write_text(f"# AGENTS.md\n{good_note_line}\n", encoding="utf-8")
                self.assertEqual(check_agent_rules(root), [])

    def test_rejects_symlinked_rule_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_fixture(root)
            real = root / "real.md"
            real.write_text((root / "AGENTS.md").read_text(encoding="utf-8"), encoding="utf-8")
            (root / "AGENTS.md").unlink()
            try:
                os.symlink(real, root / "AGENTS.md")
            except OSError as exc:
                if os.name == "nt" and getattr(exc, "winerror", None) == 1314:
                    # WORKAROUND: Windows needs SeCreateSymbolicLinkPrivilege (ERROR_PRIVILEGE_NOT_HELD) for file symlinks
                    self.skipTest("symlink creation not permitted on this host")
                raise
            self.assertTrue(any("symlink" in e for e in check_agent_rules(root)))


if __name__ == "__main__":
    unittest.main()
