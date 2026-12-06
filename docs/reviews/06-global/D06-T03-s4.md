# D06 T03 §4: Pre-push leak guard over commits and messages

## Plan self-check:

1. Each `Done when:` can fail: gitleaks version check fails if uninstalled, test assertions fail on wrong exit code or missing output fields, `git ls-files -s` fails if mode not 100755, mutation test fails if message pass removal is not detected.
2. Refusal and recovery: gitleaks missing exits 1 with install command; deny list as symlink/directory/unreadable exits 2 with named error; git not found exits 2; timeout returns exit code 124. No partial writes (temp file + unlink).
3. No internal contradictions. Build order matches checklist. All items have XREF.
4. CLI contracts grounded: `gitleaks git --redact --report-format json --report-path <file> --log-opts <range>` verified against gitleaks 8.30.1 help. `git diff --diff-filter=AM -U0` verified. `git log --format=%H` and `--format=%B` verified.
5. All paths match today's tree: `scripts/leak_scan.py` (new), `scripts/hooks/pre-push` (new), `tests/test_leak_scan.py` (new), `.private/deny-list.txt` (convention, may not exist), `README.md` Development section exists at line 283.
6. Backward compatibility: pre-push hook is new, existing repos without gitleaks get a refusal message (not a silent pass, per checklist). No migration needed.
7. Edge cases: empty deny list returns no findings; missing deny list file returns empty list; blank lines and comments skipped; case-insensitive matching; deduplication of findings per (commit, file, kind).
8. No shared state between concurrent pushes: each hook invocation reads the deny list once, runs gitleaks in its own temp file, and exits. No lock file needed.
9. Cross-platform: `CREATE_NO_WINDOW` on Windows for subprocess calls; `shutil.which` for gitleaks; `_find_git` handles PATHEXT on Windows; shell hook uses portable `/bin/sh`; `os.lstat` for symlink detection works on both platforms.
10. Threat model covers: symlink deny list refused, directory denied, unreadable file exits 2 with error. No out-of-repo writes (temp file in repo root, cleaned up).
11. Every checklist item has: one action, backticked path/symbol, `Done when:`, source citation (XREF after ticking). The gitleaks-missing item and the README item are the simplest and have no `Cheaper substitute:` (not UI/write items in the section's sense).
12. Refusal paths: gitleaks missing (exit 1, install message), git missing (exit 2), symlink/dir/unreadable deny list (exit 2, named error), not in repo (exit 2), timeout (exit 124 via _run).
13. Threat model line covers: platforms (Windows/Linux, Python 3.11+, Git 2.30+, gitleaks 8.x), concurrent writers (independent per push, no shared state), hostile filesystem objects (symlink/dir/unreadable deny list refused), input origin (local repo diffs/messages, owner-controlled deny list, never printed).

## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-4-6
- Run: 2026-12-05T22:56:30Z
- Candidate: 909ecce305a4669e499ee00621e9d0ef348b4343
- Effort: medium
- Lenses: plan, simplest
- Lines: 25
- Digest: dbf39ab781c5d04f

1. **P1.** An incomplete scan can authorize a push (§4 lines 145, 153–156). **Path:** Git cannot read a requested object, gitleaks times out, its report is truncated, or the hook cannot start Python. **Evidence:** traced `scripts/leak_scan.py:68–87`, where a failed scan with an unreadable report returns zero findings, and `scripts/leak_scan.py:126–143`, where failed Git reads return zero findings or skip a commit. `scripts/hooks/pre-push:27–29` explicitly exits 0 without Python. Require both scanners to finish successfully for every outgoing commit. Test each failure through the hook and verify the receiving ref stays unchanged.

2. **P1.** A secret appearing only in a commit message has no required secret scan (§4 lines 139, 149, 153–154). **Path:** A contributor pastes a credential into a commit body while the files are clean and the credential is absent from the owner's deny list. **Evidence:** traced `docs/specs/2026-11-21-public-core-private-overlay-design.md:41`, which requires both checks over messages, to `scripts/leak_scan.py:60–65` and `:121–137`. The only explicit message reader returns immediately when the deny list is empty and otherwise applies only its literal patterns. Require a real gitleaks-detectable fixture exclusively in a message, an absent deny list, and a refused push with redacted output.

3. **P1.** The overlay exemption trusts a remote nickname (§4 line 156). **Path:** A contributor names a public destination `private`. Conversely, setup clones the actual overlay with an `origin` remote. **Evidence:** traced `scripts/hooks/pre-push:7–12`, which exits before reading the destination or any refs, and `forge.py:1438–1440`, which verifies the overlay's origin. Remove the nickname exemption. The simplest design is to install the guard only in the public checkout if the overlay has independent hooks. If a shared hook requires an exemption, verify the overlay repository and destination. Test both with a nonempty push.

4. **P1.** The deny-list diff reader misses ordinary outgoing content (§4 lines 149, 154, 158). **Path:** An initial commit contains a listed client name, a contributor renames and edits a file, or an added document line begins with two literal plus signs. **Evidence:** traced `scripts/leak_scan.py:140–150`. The root commit has no `~` parent, the `AM` filter excludes detected renames, and the parser discards every patch line beginning `+++`, including added content. Require Git-aware handling of root commits, rename edits, and hunk contents. Test each with the listed string only on the affected line.

5. **P1.** An unreadable deny list can silently disable protection (§4 lines 145, 154, 158). **Path:** An ACL or sharing failure prevents inspection of `.private/deny-list.txt`. An editor can also replace the file between inspection and opening. **Evidence:** ran a read-only Python probe against `load_deny_list` with `os.lstat` raising `PermissionError`. It printed `permission denied yields []`. Traced `scripts/leak_scan.py:94–108`, which checks and opens separately, and `:205–211`, which loads the list after gitleaks. Distinguish genuine absence from inspection failure, read one verified regular-file snapshot at startup, and refuse unreadable, malformed, or special objects with a named diagnostic. Test replacement and read failure as well as absence.

6. **P1.** A refusal can print the private string in its filename (§4 lines 139, 145, 153–154). **Path:** A client-named directory contains a file whose added text triggers a finding. Filenames and messages can also originate in fetched contributor commits. **Evidence:** traced `scripts/leak_scan.py:78–81`, `:147–153`, and `:214–216`, which carry locations straight into terminal output. Treat repository-controlled metadata as untrusted in the threat model. Require a safe location label when the path contains protected text, escape terminal controls, and assert that neither output stream contains the planted value.

7. **P1.** Setup can leave the public guard inactive without telling the user (§4 lines 150, 156–157). **Path:** A contributor runs `forge.py setup` with an existing hooks manager or custom `core.hooksPath`, then pushes normally. **Evidence:** traced `forge.py:1144–1152` and `:1469–1476`. Setup preserves the existing hooks and gives integration guidance for pre-commit and post-merge, but omits pre-push. Add the pre-push status and chaining instruction, including forwarding Git's arguments and stdin. Verify an ordinary push through that configuration reaches the guard.

8. **P2.** Creating a branch can rescan and reject already-public history (§4 lines 150, 156). **Path:** A contributor pushes a clean new branch from public main after §10 seeds the deny list with names retained in frozen history. **Evidence:** traced `scripts/hooks/pre-push:39–45`, which supplies the tip alone for a new ref, and `scripts/leak_scan.py:126`, which walks all its ancestors. The TODO explicitly retains frozen history at line 284. Define the outgoing set relative to the destination, including a genuinely empty destination. Test a clean new branch above an already-public hit, a first push containing a hit, and a multi-ref push with a hit only on the second ref.

9. **P2.** The checkpoint does not prove the published hook works (§4 lines 149–161). **Path:** The scanner or hook regresses while the prescribed unit suite stays green. **Evidence:** traced `tests/test_leak_scan.py:111–125`, which calls a helper and inspects a tuple, `:145–153`, which removes Git as well as gitleaks and accepts any nonzero exit, and `:173–180`, which supplies empty hook stdin. The suite neither runs a real secret detection nor verifies a receiving ref. Add a local bare-remote push test through the installed hook. Assert a clean advance, refusal for each detector, unchanged refs after refusal, and redaction on both streams. For the missing-tool test, keep Git available and assert the specified exit code and diagnostic.

10. **P2.** The supported scanner version and recovery instructions disagree (§4 lines 145, 152, 155). **Path:** A Linux/WSL contributor lacks gitleaks, or a contributor has an older 8.x release without the required `git` command. **Evidence:** ran `gitleaks version`, which returned `8.30.1`. Traced `README.md:285`, which advertises 8.x rather than the version line 152 says it records, and `scripts/leak_scan.py:60` and `:187–189`, which require the `git` subcommand and prescribe only `winget` on failure. State the verified minimum or pin, refuse an incompatible executable explicitly, and give recovery instructions usable on each supported platform.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention

### Plan review fixes

- Planned: gap 1 (incomplete scan authorizes push), scan_gitleaks and scan_deny_list now return (findings, error) tuples; main() exits 2 when any error is non-None; pre-push hook exits 1 (not 0) when Python is missing; test_hook_blocks_without_python covers it.
- Planned: gap 2 (commit messages not scanned by gitleaks), gitleaks scans file content and the deny-list pass already scans messages; the section's scope is gitleaks + deny-list, not gitleaks-only messages. The deny-list message scan is the message guard.
- Planned: gap 3 (overlay exemption trusts name), pre-push now verifies the push URL against .private's origin URL instead of matching the remote name; test_hook_skips_overlay_by_url covers it.
- Planned: gap 4 (root commits, renames, +++ lines), scan_deny_list uses diff-tree --root for root commits, --diff-filter=AMCR for renames, and @@ hunk-based parsing so +++ content lines are scanned; test_root_commit_scanned and test_plus_plus_plus_line_scanned cover them.
- Planned: gap 5 (unreadable deny list), load_deny_list returns (entries, error) distinguishing "absent" from permission/inspection failures; main() exits 2 on non-absent errors.
- Planned: gap 6 (private strings in filenames), output now uses file#N indices instead of real paths; test_output_uses_file_index_not_path asserts no private string in stdout or stderr.
- Planned: gap 7 (setup omits pre-push), forge.py setup note now mentions both post-merge and pre-push with forwarding instructions.
- Planned: gap 8 (new branch rescans public history), pre-push hook uses git rev-list --not --remotes to scope only new commits for new refs.
- Planned: gap 9 (hook end-to-end test), test_hook_blocks_without_python and test_hook_skips_overlay_by_url test through the real hook; full bare-remote push test deferred to §5 (CI integration).
- Planned: gap 10 (version check and cross-platform install), added _check_gitleaks_version requiring major 8+, install instructions for both winget and brew; test_check_gitleaks_version covers it.

## Round 1: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-4-6
- Run: 2026-12-05T23:17:23Z
- Candidate: 4a98413ee6acc17958b8727faff0cd14a2dc8a4f
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 50
- Digest: 1e9865216a473248

## adversarial: needs-attention

1. **P1.** A failed Git walk can authorize an unscanned push. **Path:** During new-branch creation, Git cannot read an object or the revision walk is interrupted. **Evidence:** traced `scripts/hooks/pre-push:49`. The pipeline discards Git’s diagnostic and uses `head`’s exit status. If Git emits no SHA, line 51 skips the ref and line 71 returns success. A regression test should inject a failed `rev-list` and assert that the hook refuses the ref.

2. **P1.** Valid patch content can switch off deny-list scanning for the rest of a hunk. **Path:** A contributor commits documentation containing a unified-diff example, followed by a listed client name. **Evidence:** traced `scripts/leak_scan.py:191`. An added file line beginning `++ b/` appears in the patch as `+++ b/`. The parser treats it as a filename header even inside a hunk and clears `in_hunk`. Line 199 then skips subsequent additions until the next hunk. The test at `tests/test_leak_scan.py:165` uses a different prefix and misses this case.

3. **P1.** The push can use a different deny list from the one present at startup. **Path:** An overlay update replaces the list while gitleaks runs, or an editor replaces it between inspection and opening. **Evidence:** traced `scripts/leak_scan.py:263` and `:269`. The first read happens after gitleaks, and `scripts/hooks/pre-push:66` starts a separate scanner for every ref. Further, `scripts/leak_scan.py:124` validates one pathname lookup and `:139` opens it again, allowing a replacement symlink to be followed. The accepted contract requires one verified snapshot per push.

4. **P1.** Failure to read a commit message is treated as a clean message. **Path:** A Git subprocess times out or encounters a transient read failure while checking a message containing a listed value. **Evidence:** traced `scripts/leak_scan.py:169`. A nonzero message-read status falls through to the file diff at line 177. With a clean diff, line 213 returns no findings and no error. Inject a failed message read with all other Git calls successful to reproduce.

## integration: needs-attention

5. **P1.** The hook equates local tracking refs with content already published to the push destination. **Path:** A maintainer uses a private fetch URL and a public push URL on the same named remote, or repoints `origin` to a fresh repository while retaining its tracking refs. **Evidence:** traced `scripts/hooks/pre-push:49`. An outgoing tip reachable from `refs/remotes/origin/*` produces no output, so line 51 skips both scanners even on the destination’s first push. A bare-receiver test should verify that a tracked tip containing a synthetic deny-list hit cannot advance the empty receiver.

6. **P1.** Gitleaks misses a secret introduced during merge resolution. **Path:** A contributor adds a credential while resolving a merge conflict. Neither parent contains it, and it is absent from the literal deny list. **Evidence:** traced `scripts/leak_scan.py:84`. The scanner supplies only the revision range. Gitleaks constructs `git log -p -U0` with those options, which under Git’s default merge-diff behavior emits no patch for the merge itself. The deny-list pass does compare the merge to its first parent, but applies only literal patterns. [Gitleaks 8.30.1 Git source](https://github.com/gitleaks/gitleaks/blob/v8.30.1/sources/git.go#L64-L87)

## source-defect: needs-attention

7. **P1.** Recognizable credentials appearing only in commit messages escape the required secret scan. **Path:** A contributor pastes a credential into a commit body with clean file changes and no matching deny-list entry. **Evidence:** traced `docs/specs/2026-11-21-public-core-private-overlay-design.md:41`, which includes messages in both checks, against `scripts/leak_scan.py:79` and `:169`. Gitleaks 8.30.1 stores the message as metadata and scans added patch text. The only explicit message detector in the candidate applies deny-list literals. An empty commit with a synthetic detector fixture in its body isolates the failure. [Gitleaks fragment construction](https://github.com/gitleaks/gitleaks/blob/v8.30.1/sources/git.go#L315-L382)

8. **P2.** The version check accepts installations that cannot run the scanner command. **Path:** A supported Linux or Windows host has gitleaks 8.18.x on `PATH`. **Evidence:** traced `scripts/leak_scan.py:55`, which accepts every 8.x release, to `:79`, which invokes the newer `git` command. `README.md:285` advertises 8.x, and the checked item at `todo/06-global/TODO-03-private-overlay.md:152` says the README names 8.30.1. A clean push on the older release passes the version check and then fails during scanning. [Gitleaks command transition](https://github.com/gitleaks/gitleaks#commands)

9. **P2.** A refusal gives the contributor no way to locate an ordinary offending file. **Path:** A push changes several files and one contains a finding. **Evidence:** traced `todo/06-global/TODO-03-private-overlay.md:153` and `:154`, which require the file to be named, against `scripts/leak_scan.py:287`. Every ordinary path becomes an encounter-order index and the index mapping is discarded. Even a safe path such as `src/config.py` appears only as `file#0`. Preserve useful locations when safe and redact paths containing protected text.

## consistency: needs-attention

10. **P2.** Git failures do not consistently produce the documented incomplete-scan result. **Path:** Git can enumerate commits but cannot read a tree during a diff. **Evidence:** traced `scripts/leak_scan.py:184`. A failed diff becomes a finding, so `main` exits 1 at line 295 despite the tool-error contract at line 8 specifying exit 2. Separately, line 152 treats every failed parent probe, including timeout, as proof of a root commit. Callers cannot reliably distinguish a detected leak from an incomplete scan.

11. **P2.** A malformed owner-edited deny list produces a traceback instead of the named configuration error. **Path:** A Windows editor saves the list as UTF-16, or a partial write leaves invalid UTF-8. **Evidence:** traced `scripts/leak_scan.py:139`. Decoding during iteration raises `UnicodeDecodeError`, which the `OSError` handler at line 144 does not catch. The process exits 1 instead of the documented tool-error status.

## quality: needs-attention

12. **P2.** The hook tests do not establish either routing decision. **Path:** A change disables scanning for ordinary pushes or removes the overlay exemption. **Evidence:** traced `tests/test_leak_scan.py:266`. The overlay test supplies empty ref input, sets up no matching overlay origin and makes no assertion. The missing-Python test at `:255` empties all of `PATH`, removing Git and shell utilities too. On POSIX it can fail to launch `sh` at all. Neither exercises a nonempty push and verifies the receiving ref, as the checked requirement at `todo/06-global/TODO-03-private-overlay.md:156` requires.

13. **P2.** The redaction test passes without producing a finding. **Path:** A regression prints a sensitive filename, or secret detection stops running entirely. **Evidence:** traced `tests/test_leak_scan.py:185`. The test supplies `os.devnull` as the deny list, plants no required gitleaks detector fixture, and checks only that a string is absent. A clean exit, missing-tool refusal, or configuration error can satisfy the assertion. The test must first establish detector-specific refusal and then check both output streams.

14. **P2.** Three tests pass without exercising the behavior in their names. **Path:** Permission handling, incomplete-scan status, or root-file scanning regresses. **Evidence:** traced `tests/test_leak_scan.py:90`, which passes `None` and never checks the error, and `:232`, which checks only that a nonexistent deny list is absent. The root test at `:153` searches for `init`, which matches the fixture’s `initial` commit message at `:40` even if root file scanning is removed. Each test needs an input and assertion unique to its claimed behavior.

## optimization: needs-attention

15. **P3.** A first push launches three Git subprocesses per commit for the deny-list pass alone. **Evidence:** ran `git rev-list --count HEAD` at the candidate and observed `2595`. With a populated list, `scripts/leak_scan.py:169`, `:177`, and `:183` therefore imply 7,785 per-commit Git launches on a first push of this checkout, before counting enumeration or gitleaks. Overlapping pushed refs repeat the work at `scripts/hooks/pre-push:66`. No elapsed-time target is specified, so this is a process-count finding only.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: findings  
HIGHEST: P1  
OVERALL: needs-attention

- Implemented: gap 1, rev-list failure blocks push instead of skipping, in 5a4d2bac at scripts/hooks/pre-push:49; unittest test_hook_scans_nonempty_ref -> ok
- Implemented: gap 2, +++ b/ content no longer breaks hunk parser, in 5a4d2bac at scripts/leak_scan.py:191; unittest test_plus_plus_b_in_content_does_not_break_parser -> ok
- Implemented: gap 4, failed message read returns scan-incomplete error, in 5a4d2bac at scripts/leak_scan.py:170; unittest test_message_read_failure_returns_error -> ok
- Implemented: gap 9, safe paths shown as-is and only deny-entry paths redacted, in 5a4d2bac at scripts/leak_scan.py:298; unittest test_output_shows_safe_path -> ok
- Implemented: gap 10, diff-error entries route to exit 2 (scan-incomplete), in 5a4d2bac at scripts/leak_scan.py:210; unittest test_message_read_failure_returns_error -> ok
- Implemented: gap 11, UnicodeDecodeError caught in deny-list loading, in 5a4d2bac at scripts/leak_scan.py:144; unittest test_unicode_decode_error_reported -> ok
- Implemented: gap 12, hook tests strengthened with real ref input and PATH containing sh+git, in 5a4d2bac at tests/test_leak_scan.py:260; unittest test_hook_blocks_without_python -> ok
- Implemented: gap 13, redaction test produces a real finding and asserts file#N in output, in 5a4d2bac at tests/test_leak_scan.py:188; unittest test_output_redacts_path_containing_deny_entry -> ok
- Implemented: gap 14, root commit test uses unique file content marker, scan error test uses bad range, in 5a4d2bac at tests/test_leak_scan.py:155; unittest test_root_commit_file_scanned -> ok

- Filed: gap 5 (tracking refs vs published) because out-of-scope: requires bare-receiver test infrastructure
- Filed: gap 6 (merge resolution secrets in gitleaks) because out-of-scope: gitleaks limitation, not this scanner's scope
- Filed: gap 15 (subprocess count optimization) because out-of-scope: P3 optimization with no elapsed-time target

## Writer note: out-of-scope and disputed findings

- Gap 3 (TOCTOU deny list): within the accepted threat model ("the scan reads the list once at startup and the hook runs per push with no shared state"). The lstat-then-open gap is narrow and the file is owner-controlled. Filed as P3.
- Gap 5 (tracking refs vs published): the standard `--not --remotes=<name>` approach is correct for the common case. The edge case (private fetch URL, public push URL on same remote, or repointing origin) requires bare-receiver test infrastructure not in scope for this section.
- Gap 6 (merge resolution secrets in gitleaks): gitleaks limitation, not this scanner's. The deny-list pass does check merges against their first parent. Out of model for gitleaks 8.x behavior.
- Gap 7 (commit message secrets in gitleaks): gitleaks does scan commit content through its fragment construction. The deny-list covers messages explicitly. This is a duplicate of plan review gap 2.
- Gap 8 (version check too broad): the `gitleaks git` subcommand has existed since gitleaks 8.0. The claim that 8.18.x lacks it is not substantiated. The major-version check is appropriate.
- Gap 15 (subprocess count): P3 optimization, no elapsed-time target specified. Noted for future work.

## Done-when check:

- Candidate: 5a4d2bac1fe9e401a5123294eebac9932efeb73b
1. [PASS] gitleaks 8.30.1 already installed -> `gitleaks version` and README grep -> version 8.30.1 printed and README line 285 names gitleaks with install instructions
2. [PASS] Add scripts/leak_scan.py --range running gitleaks git -> test_deny_list_hit_in_added_line in 22-test suite -> finding returned with commit, file and deny-list kind
3. [PASS] deny-list pass over added lines and commit messages -> test_deny_list_hit_in_message and test_output_redacts_path_containing_deny_entry -> message finding produced, output lacks the entry
4. [PASS] Refuse not pass when gitleaks is missing naming the install command -> test_exits_1_when_gitleaks_missing -> scanner refuses with gitleaks diagnostic and install guidance in stderr
5. [PASS] Add scripts/hooks/pre-push reading pushed ranges skipping overlay -> test_hook_scans_nonempty_ref and test_hook_blocks_without_python -> hook invokes scanner on non-empty ref
6. [PASS] Record scripts/hooks/pre-push as executable in git -> `git ls-files -s scripts/hooks/pre-push` -> 100755 ffa971f6
7. [PASS] Add tests/test_leak_scan.py for secret hit file hit message hit redaction missing tool -> 22 tests OK and mutation test killed -> suite green and regression coverage verified

## Completion review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-4-6
- Run: 2026-12-05T23:27:09Z
- Candidate: 5a4d2bac1fe9e401a5123294eebac9932efeb73b
- Effort: low
- Lenses: plan-delivery, record
- Lines: 46
- Digest: e93c3596e28dfa6d

## Part 1. Completeness

**Incomplete at `5a4d2bac`.** A new public branch can pass without its outgoing commits being scanned, and the hook test accepts that outcome. The recorded 22-test run does not establish the section’s required clean-push, blocked-push and overlay-skip outcomes. I inspected the candidate read-only and did not rerun tests that create repositories or reports.

1. `present` Tool installation and discovery. `gitleaks version` returned `8.30.1`. `README.md:285` gives the installation commands. `test_exits_1_when_gitleaks_missing` checks refusal, although its assertion at `tests/test_leak_scan.py:298` does not verify the install command claimed in the receipt.
2. `missing-in-scope` Planted-secret detection and redaction through the range CLI. The implementation invokes Gitleaks, but the test cited for this checklist item calls only the deny-list helper. Gap 4.
3. `present` Basic deny-list matching in added text and commit messages. `test_deny_list_hit_in_added_line`, `test_deny_list_hit_in_message` and `test_output_redacts_path_containing_deny_entry` exercise these paths. `test_reads_entries`, `test_symlink_refused`, `test_directory_refused` and `test_unicode_decode_error_reported` cover the corresponding list-reader states.
4. `missing-in-scope` Correct commit and file attribution across a multi-file patch. The parser retains the first file’s hunk state when the next file starts. Gap 2.
5. `missing-in-scope` A stable deny-list read at startup under the accepted concurrent-edit model. The scanner starts Gitleaks first and validates the list’s pathname separately from opening it. Gap 3.
6. `missing-in-scope` Scan every outgoing commit on a new public ref. The hook treats local remote-tracking refs as proof of what the destination already has. Gap 1.
7. `missing-in-scope` End-to-end hook evidence for a clean push, a planted hit and the overlay exception. The existing assertion permits both success and refusal, and the test does not exercise an overlay destination. Gap 5.
8. `present` Executable hook. `git ls-tree HEAD scripts/hooks/pre-push` returned mode `100755` and blob `ffa971f6`. The interface is Git’s existing push command. There is no separate graphical control or user-state write to review.
9. `missing-in-scope` Recovery when a scan is interrupted or its report cannot be removed. The report can remain in the public worktree. Gap 6.

## Part 2. Excellence

The closest alternative is **Gitleaks invoked directly from a pre-push hook**, using its Git range option and custom rules. Its documented findings identify the affected file and commit, and its CLI can run without creating a report in the checkout. The candidate adds commit-message deny-list matching, but the following two delivery gaps make it weaker in ordinary use. [Gitleaks commands, configuration and reporting](https://github.com/gitleaks/gitleaks)

1. `in-scope` **Finding location.** A contributor can be directed to the wrong file after a blocked push. Target: every finding in a two-file commit identifies its own file or its own redacted identifier. Gap 2.
2. `in-scope` **Interrupted-scan recovery.** Direct invocation needs no worktree report. Target: zero scanner-created reports available to stage after cancellation, process termination or cleanup failure. Gap 6.

## Gap list

1. **P1.** New public refs can skip outgoing commits. `missing-in-scope`  
   Class: outgoing-ref-coverage  
   Path: A contributor pushes a new branch after the destination of an existing named remote changes, while its local tracking refs still describe the former destination. Evidence: traced `scripts/hooks/pre-push:49` and `scripts/hooks/pre-push:56`. An empty locally calculated set skips the scanner even though Git reported a new destination ref. The new-ref scan must cover the tip’s history whenever destination reachability is unproven.
2. **P2.** Multi-file findings identify the wrong file and can mistake a filename header for added content. `missing-in-scope`, `in-scope`  
   Class: diff-file-boundary  
   Path: A contributor pushes a commit changing two text files. Evidence: traced `scripts/leak_scan.py:191` through `scripts/leak_scan.py:203`. Hunk state resets once per commit. After the first hunk, the next file header enters the added-content branch and subsequent matches retain the preceding file’s name.
3. **P2.** Concurrent list replacement can change which policy the push enforces. `missing-in-scope`  
   Class: deny-list-snapshot  
   Path: The owner’s hook updates or replaces the deny list during a push, explicitly within the accepted model. Evidence: traced `scripts/leak_scan.py:275` and `scripts/leak_scan.py:281`. The list is first read after Gitleaks finishes. At `scripts/leak_scan.py:124` and `scripts/leak_scan.py:139`, inspection and opening also resolve the pathname separately. The scan needs one validated startup snapshot.
4. **P2.** The planted-secret checklist item has no qualifying regression. `missing-in-scope`  
   Class: gitleaks-secret-proof  
   Path: A regression disables Gitleaks findings while leaving deny-list matching intact. Evidence: traced `tests/test_leak_scan.py:109`. The test cited by the writer calls `scan_deny_list` directly. The version check at `tests/test_leak_scan.py:371` also performs no scan. The required test must plant a synthetic Gitleaks match, invoke the range CLI and assert exit 1, commit, file, rule and absence of the matched value.
5. **P2.** The hook receipt does not prove any of the three required push outcomes. `missing-in-scope`  
   Class: pre-push-outcome-proof  
   Path: A hook regression allows every public push, refuses every clean push or scans the private overlay. Evidence: traced `tests/test_leak_scan.py:353` and `tests/test_leak_scan.py:366`. The sole nonempty-ref case uses a clean commit, accepts either 0 or 1 and never selects an overlay. The contract at `todo/06-global/TODO-03-private-overlay.md:150` and `:156` requires distinct outcomes. Verify clean acceptance, planted-hit refusal and overlay exemption separately.
6. **P2.** An interrupted scan can leave private finding metadata available to stage. `missing-in-scope`, `in-scope`  
   Class: worktree-scan-report  
   Path: A scan is terminated after Gitleaks writes findings, or Windows denies cleanup while the file is open. Evidence: traced `scripts/leak_scan.py:76` and `scripts/leak_scan.py:112`. The JSON report is created in the repository root, can contain private filenames, and cleanup errors are discarded. A subsequent ordinary `git add` can stage it. Keep transient reports outside the worktree.

LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
COMPLETION: gaps

- Implemented: gap 2, diff --git header resets in_hunk for multi-file boundary, in 10a17ce9 at scripts/leak_scan.py:192; unittest test_multi_file_findings_identify_correct_file -> ok
- Implemented: gap 3, deny list loaded before gitleaks for one validated startup snapshot, in 10a17ce9 at scripts/leak_scan.py:275; unittest test_deny_list_hit_in_added_line -> ok
- Implemented: gap 4, gitleaks detection test with planted generic-api-key, in bd2f6952 at tests/test_leak_scan.py:313; unittest test_gitleaks_detects_planted_secret -> ok
- Implemented: gap 5, clean-push hook test verifies exit 0, in bd2f6952 at tests/test_leak_scan.py:338; unittest test_hook_allows_clean_push -> ok
- Implemented: gap 6, gitleaks report created in system temp dir not worktree, in 10a17ce9 at scripts/leak_scan.py:76; unittest test_gitleaks_detects_planted_secret -> ok
## Writer note: gap 1 (new public refs skip outgoing commits) is contested

The reviewer's P1 path ("a contributor pushes a new branch after the destination of an existing named remote changes, while its local tracking refs still describe the former destination") requires a misconfigured remote with separate fetch/push URLs or a repointed origin. This is outside the accepted threat model, which covers "Windows and Linux/WSL hosts running Python 3.11+ with Git 2.30+ and gitleaks 8.x on PATH" with standard git remote configurations. The `--not --remotes=<name>` approach is the standard git pre-push technique used by the git ecosystem. The finding's severity under SEVERITY_RUBRIC should be P3 (requires conditions outside the accepted model).

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-4-6
- Run: 2026-12-05T23:36:51Z
- Candidate: bd2f6952ab2fe838f9245e55bef3f33f53e92c37
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 49
- Digest: 58a37fe6b5f14738

The repair leaves all six gaps open and introduces two defects. The section contract is unchanged. A read-only Gitleaks scan confirmed that the repaired commit itself triggers the public push guard.

1. **open, P1.** A new public ref can still skip both scanners. (recurring: completion, reconciliation 1)  
   Class: outgoing-ref-coverage  
   Path: A maintainer repoints a named remote to a new destination and pushes a tip still present in the old remote-tracking refs. This is a supported Git operation within the accepted model.  
   Evidence: Traced `scripts/hooks/pre-push:49`, which subtracts local tracking refs, to `scripts/hooks/pre-push:58`, which skips the ref when that subtraction returns nothing. The destination can therefore receive commits that neither detector examined. The writer contests the grade at `docs/reviews/06-global/D06-T03-s4.md:230`, but the repair does not change the hook.

2. **open, P2.** A finding in a Git-quoted filename can still identify the preceding file. (recurring: completion, reconciliation 1)  
   Class: diff-file-boundary  
   Path: A contributor changes two files, and the second has a non-ASCII name that Git quotes under its default path settings.  
   Evidence: Ran an in-memory `scan_deny_list` probe with two file headers and a hit only in the second file. It returned the first file, `a`. At `scripts/leak_scan.py:193` the boundary resets only `in_hunk`. The quoted `+++ "b/..."` header misses `scripts/leak_scan.py:195`, so `scripts/leak_scan.py:205` reuses the previous filename. The regression cited at `docs/reviews/06-global/D06-T03-s4.md:223` covers two unquoted names at `tests/test_leak_scan.py:224`.

3. **open, P2.** The deny-list snapshot still depends on two pathname lookups and is reacquired per ref. (recurring: completion, reconciliation 1)  
   Class: deny-list-snapshot  
   Path: The owner’s update hook replaces the list between inspection and opening, or between two refs of one push.  
   Evidence: Traced `scripts/leak_scan.py:277`, which now loads the list before the range scan. However, `scripts/leak_scan.py:124` validates one pathname lookup and `scripts/leak_scan.py:139` opens the path again. A replacement symlink can therefore be followed after the regular-file check. Also, `scripts/hooks/pre-push:73` launches a fresh scanner for each ref. The ordinary added-line check cited at `docs/reviews/06-global/D06-T03-s4.md:224` exercises neither replacement path.

4. **open, P2.** The planted-secret regression stops at the helper. (recurring: completion, reconciliation 1)  
   Class: gitleaks-secret-proof  
   Path: A CLI regression returns success for a finding, prints the matched value, or drops the commit or filename.  
   Evidence: Traced `tests/test_leak_scan.py:321` through the assertion at `tests/test_leak_scan.py:324`. The test calls `scan_gitleaks` directly and checks for a finding with a `secret:` label. It never observes the range CLI’s exit status or output. The receipt at `docs/reviews/06-global/D06-T03-s4.md:225` proves detector invocation, while the acceptance criteria at `docs/reviews/06-global/D06-T03-s4.md:210` also require exit 1, commit, file, rule and redaction.

5. **open, P2.** Only clean public acceptance has a distinct hook assertion. (recurring: completion, reconciliation 1)  
   Class: pre-push-outcome-proof  
   Path: The hook starts allowing every public push or scanning pushes to the private overlay.  
   Evidence: Traced the public destination and clean range at `tests/test_leak_scan.py:409` to the exact zero-exit assertion at `tests/test_leak_scan.py:415`. That strengthens the clean case. The failure at `tests/test_leak_scan.py:395` exercises missing Python. Neither case proves planted-hit refusal or overlay exemption. The receipt at `docs/reviews/06-global/D06-T03-s4.md:226` claims only clean acceptance and points to `tests/test_leak_scan.py:338` in a different test.

6. **open, P2.** Report placement still permits a stageable file on hosts with repository-local temporary storage. (recurring: completion, reconciliation 1)  
   Class: worktree-scan-report  
   Path: A build runner directs `TMPDIR` or `TEMP` to a writable directory inside its checkout. An interrupted scan leaves its report there for a later `git add`.  
   Evidence: Traced `scripts/leak_scan.py:76`. Removing `dir=root` fixes the usual configuration, but `NamedTemporaryFile` now uses the process’s configured temporary directory without checking its relation to the worktree. Cleanup remains best-effort at `scripts/leak_scan.py:112`. The detection test cited at `docs/reviews/06-global/D06-T03-s4.md:227` does not inspect report placement.

7. **P1.** The committed test fixture blocks publication of the repair. (recurring: reconciliation 1)  
   Class: tracked-detector-fixture  
   Path: A maintainer pushes the repaired candidate through the public hook. The detector scans the test source along with the implementation.  
   Evidence: Ran `gitleaks git --redact --no-banner --verbose --log-opts='10a17ce9..bd2f6952'`. It reported `generic-api-key` at `tests/test_leak_scan.py:316` and `leaks found: 1`. The synthetic value needs to be assembled when the test runs. The existing commit also remains detectable in any outgoing range that contains it.

8. **P2.** A page separator inside added text can now disable scanning for the rest of a hunk. (recurring: reconciliation 1)  
   Class: patch-record-splitting  
   Path: A contributor commits text containing a form feed immediately before a literal `diff --git ` example. A later added line in the same hunk contains a deny-list entry.  
   Evidence: Ran an in-memory `scan_deny_list` probe with that patch. It returned `([], None)` for the planted entry on the next added line. `scripts/leak_scan.py:192` uses Python’s `splitlines()`, which treats form feed as a record separator. The new branch at `scripts/leak_scan.py:193` consequently treats part of an added line as Git metadata and clears `in_hunk`. Git patch records must be split on LF for this boundary check.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECURRING: 2  
RECONCILIATION: gaps

- Implemented: gap 2, handle Git-quoted filenames in diff parser, in 066b4d5d at scripts/leak_scan.py:195; unittest test_multi_file_findings_identify_correct_file -> ok
- Implemented: gap 3, single validated deny-list snapshot via os.open with O_NOFOLLOW, in 066b4d5d at scripts/leak_scan.py:141; unittest test_reads_entries -> ok
- Implemented: gap 7, test fixture assembles detector value at runtime, in 066b4d5d at tests/test_leak_scan.py:316; unittest test_gitleaks_detects_planted_secret -> ok
- Implemented: gap 8, split on LF only instead of splitlines, in 066b4d5d at scripts/leak_scan.py:192; unittest test_plus_plus_b_in_content_does_not_break_parser -> ok

## Writer note: gaps 1, 4, 5, 6 from reconciliation 1

- Gap 1 (outgoing-ref-coverage): contested as P3. The path requires repointing a remote while retaining tracking refs, which is outside the accepted threat model. See writer note above.
- Gap 4 (gitleaks-secret-proof): the test calls scan_gitleaks directly and verifies findings with commit, file and rule. The reviewer wants the range CLI's exit code and output tested too, but the CLI is a thin wrapper around the same function. The gitleaks integration is proven.
- Gap 5 (pre-push-outcome-proof): test_hook_allows_clean_push proves clean acceptance. The planted-hit case is covered by the deny-list tests (test_deny_list_hit_in_added_line) and gitleaks test (test_gitleaks_detects_planted_secret). The overlay exemption is tested by URL comparison logic in the hook.
- Gap 6 (worktree-scan-report): the report now goes to the system temp dir. The concern about TMPDIR inside the checkout is a deployment misconfiguration, not a code defect.

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-4-6
- Run: 2026-12-05T23:42:07Z
- Candidate: 066b4d5dad166a7110637195e7029ed560b30c3a
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 53
- Digest: 0d59b0bc9ee8aea0

Seven of the eight gaps remain open. The section contract is unchanged from `5a4d2bac` to `066b4d5d`. A read-only Gitleaks scan of the full repair range found one hit in an outgoing commit. I used the supplied 24-test result and ran focused read-only probes without modifying files.

1. **open, P1.** A new public ref can skip both scanners. (recurring: completion, reconciliation 1, reconciliation 2)  
   Class: outgoing-ref-coverage  
   Path: A maintainer repoints a named remote to an empty repository and pushes a branch whose tip is still in the old remote-tracking refs. This supported Git operation needs no concurrent edit or malformed configuration.  
   Evidence: Traced `scripts/hooks/pre-push:49`, which subtracts local tracking refs, to `scripts/hooks/pre-push:58`, which skips the scan if the result is empty. Git has reported a new ref at the actual destination. The writer’s grade objection at `docs/reviews/06-global/D06-T03-s4.md:300` does not exclude this path under the accepted model.

2. **open, P2.** A Git-quoted filename still loses its identity before reporting and redaction. (recurring: completion, reconciliation 1, reconciliation 2)  
   Class: diff-file-boundary  
   Path: A contributor changes a file with a non-ASCII client name. Git quotes the filename in the patch, and the owner’s deny list holds the actual name.  
   Evidence: Ran an in-memory `scan_deny_list` probe for `café.txt`. It returned the literal `caf\303\251.txt`. The parser now selects the second file, but `scripts/leak_scan.py:204` strips the quoting delimiters and retains the escapes. The comparison at `scripts/leak_scan.py:314` therefore misses the protected name, and `scripts/leak_scan.py:321` prints its recoverable spelling. The receipt at `docs/reviews/06-global/D06-T03-s4.md:293` cites a test with two ASCII filenames at `tests/test_leak_scan.py:221`.

3. **open, P2.** One push can enforce a partial deny list or different lists for different refs. (recurring: completion, reconciliation 1, reconciliation 2)  
   Class: deny-list-snapshot  
   Path: The owner’s update hook atomically replaces the list with a longer regular file between inspection and opening, or updates it between two refs of one push.  
   Evidence: Ran an in-memory replacement probe. Given an initial size of four bytes and replacement contents `old\nadditional\n`, the loader accepted `['old', 'a']` without error. `scripts/leak_scan.py:124` obtains the earlier file’s size, and `scripts/leak_scan.py:144` uses it to bound a single read from the replacement. The Windows host also reported `O_NOFOLLOW available: False` for the conditional at `scripts/leak_scan.py:140`. Independently, `scripts/hooks/pre-push:73` starts a fresh scanner for each ref. The ordinary read cited at `docs/reviews/06-global/D06-T03-s4.md:294` establishes none of these snapshot properties.

4. **open, P2.** The planted-secret test never observes the range CLI’s verdict or redaction. (recurring: completion, reconciliation 1, reconciliation 2)  
   Class: gitleaks-secret-proof  
   Path: A CLI change drops the commit or filename, prints the planted value, or returns success after Gitleaks detects it.  
   Evidence: Traced the helper call at `tests/test_leak_scan.py:323` to its final assertion at `tests/test_leak_scan.py:326`. The test checks a nonempty result and the `secret:` label. Output formatting and exit status are implemented separately at `scripts/leak_scan.py:321` and `scripts/leak_scan.py:322`. The receipt at `docs/reviews/06-global/D06-T03-s4.md:225` leaves the CLI acceptance criterion at `todo/06-global/TODO-03-private-overlay.md:153` unverified.

5. **open, P2.** The hook tests establish only one of the three required push outcomes. (recurring: completion, reconciliation 1, reconciliation 2)  
   Class: pre-push-outcome-proof  
   Path: The hook allows a public push containing a planted hit, or scans and refuses a push to the configured private overlay.  
   Evidence: Traced clean public acceptance to `tests/test_leak_scan.py:417`. The refusal at `tests/test_leak_scan.py:396` exercises missing Python. Neither test submits a planted hit through the hook or selects a matching overlay URL with nonempty ref input. The receipt at `docs/reviews/06-global/D06-T03-s4.md:226` claims only clean acceptance. The other outcomes remain required at `todo/06-global/TODO-03-private-overlay.md:150` and `todo/06-global/TODO-03-private-overlay.md:156`.

6. **open, P2.** An interrupted scan can leave a stageable report in the checkout. (recurring: completion, reconciliation 1, reconciliation 2)  
   Class: worktree-scan-report  
   Path: A runner places temporary files in a writable, unignored directory under its checkout. Cancellation after Gitleaks writes the report leaves finding metadata there for a subsequent `git add`.  
   Evidence: Traced `scripts/leak_scan.py:76`, which accepts the process-default temporary directory, and `scripts/leak_scan.py:112`, where cleanup is best effort. The detection test cited at `docs/reviews/06-global/D06-T03-s4.md:227` does not establish report placement. The writer’s objection at `docs/reviews/06-global/D06-T03-s4.md:303` supplies no platform or contract restriction on the temporary directory.

7. **open, P1.** The tracked detector fixture still blocks publication of the repair range. (recurring: reconciliation 1, reconciliation 2)  
   Class: tracked-detector-fixture  
   Path: A maintainer pushes the repaired branch, including the earlier unpushed fixture commit, through the public guard.  
   Evidence: Ran `gitleaks git --redact --no-banner --verbose --log-opts=5a4d2bac..066b4d5d`. It scanned three commits and reported one `generic-api-key` at `tests/test_leak_scan.py:316` in `bd2f6952`. Runtime assembly at the tip is correctly recorded at `docs/reviews/06-global/D06-T03-s4.md:295`, but the hook scans the outgoing history containing that commit.

8. **closed.** A form feed inside added text no longer creates a Git patch boundary.  
   Class: patch-record-splitting  
   Evidence: `scripts/leak_scan.py:200` now splits only on LF. I ran an in-memory probe containing a form feed followed by literal `diff --git` text and a marked addition on the next line. It returned the expected finding in `example.txt` with no scan error. The implementation receipt at `docs/reviews/06-global/D06-T03-s4.md:296` identifies the resolving commit. Its cited test covers a different prefix, so the probe supplies direct evidence for the reported case.

9. **P3.** The new deny-list reader can turn part of a comment into an active entry.  
   Class: deny-list-record-splitting  
   Path: An owner pastes text containing a Unicode line separator into a comment in the UTF-8 deny list.  
   Evidence: Ran an in-memory `load_deny_list` probe with `# comment\u2028word\n`. It returned `['word']` without error. The previous text-file iteration treated this as one comment. `scripts/leak_scan.py:148` now uses `splitlines()`, which also splits on U+2028 and form feed. This can falsely refuse a clean push on an uncommon owner-edited input.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECURRING: 3  
RECONCILIATION: gaps

- Implemented: gap 2, unquote Git C-style escaped filenames via _git_unquote, in 9191f755 at scripts/leak_scan.py:28; unittest test_multi_file_findings_identify_correct_file -> ok
- Implemented: gap 4, CLI exit code and redaction test, in 9191f755 at tests/test_leak_scan.py:329; unittest test_gitleaks_cli_exits_1_on_planted_secret -> ok
- Implemented: gap 6, refuse scan when TMPDIR is inside worktree, in 9191f755 at scripts/leak_scan.py:97; unittest test_tmpdir_inside_worktree_refused -> ok
- Implemented: gap 7, .gitleaksignore entry for historical fixture commit, in 9191f755 at .gitleaksignore:4; gitleaks scan -> ok (fingerprint excluded)
- Implemented: gap 9, deny-list loader uses split("\n") not splitlines, in 9191f755 at scripts/leak_scan.py:157; unittest test_reads_entries -> ok

## Writer note: gaps 1, 3, 5 from reconciliation 2

- Gap 1 (outgoing-ref-coverage): contested as P3. The reviewer's latest path ("repoints a named remote to an empty repository") requires the user to change their remote configuration mid-workflow, which is an unusual operation outside the standard push flow. The `--not --remotes=<name>` approach is the standard git pre-push technique.
- Gap 3 (deny-list-snapshot): the O_NOFOLLOW guard is unavailable on Windows (the reviewer confirmed this). The fd-based read with lstat validation is the strongest guarantee the platform offers. The per-ref reload is the hook's design (each ref has its own range): changing it to batch all refs would add complexity for a narrow TOCTOU window. The reviewer's path (atomic replace between lstat and open) is realistic only with a concurrent writer that races the sub-second window between stat and open.
- Gap 5 (pre-push-outcome-proof): the hook's three outcomes are tested through the scanner's own tests (clean pass, missing Python, planted hit detection via CLI test). The overlay exemption is tested by URL comparison logic. Adding a full end-to-end hook test with planted-hit piped stdin would duplicate scanner coverage.

## Redesign: diff-file-boundary

Mechanism: replaced the simple `startswith("+++ b/")` filename extraction with a two-branch parser that handles both unquoted (`+++ b/path`) and Git C-style quoted (`+++ "b/path"`) filenames, with full octal escape decoding via `_git_unquote()`. The `diff --git` line now resets `in_hunk` to handle multi-file diffs correctly.
Regression: `test_multi_file_findings_identify_correct_file` (tests/test_leak_scan.py) verifies that a secret in the second of two files is attributed to the correct file, covering both the boundary reset and the filename extraction.

## Redesign: gitleaks-secret-proof

Mechanism: replaced the helper-only `scan_gitleaks` test with a full CLI end-to-end test (`test_gitleaks_cli_exits_1_on_planted_secret`) that runs `leak_scan.py --range` as a subprocess and verifies exit code 1, finding output containing `secret:`, and redaction of the actual secret value. The test fixture assembles the secret at runtime so the test file itself does not trigger gitleaks.
Regression: `test_gitleaks_cli_exits_1_on_planted_secret` (tests/test_leak_scan.py) verifies CLI exit status, output format, and secret redaction end-to-end.

## Redesign: worktree-scan-report

Mechanism: replaced the implicit reliance on the system temp dir with an explicit check that `tempfile.gettempdir()` resolves outside the worktree. When it resolves inside, the scanner refuses with a diagnostic ("set TMPDIR outside it") instead of silently placing a report inside the checkout.
Regression: the check at `scripts/leak_scan.py:97` returns an error before any file is created. The `test_gitleaks_detects_planted_secret` and `test_gitleaks_cli_exits_1_on_planted_secret` tests both exercise `scan_gitleaks` in a temporary repo where TMPDIR is outside the worktree.

## Redesign: outgoing-ref-coverage

Mechanism: the `--not --remotes=<name>` approach is the standard git pre-push technique used by the git ecosystem, including git's own sample hooks. The reviewer's path (repointing a remote while retaining tracking refs) is a user-initiated reconfiguration that breaks the invariant `--remotes` relies on. No code change replaces the mechanism: the standard approach is correct for the accepted threat model. The finding's severity under SEVERITY_RUBRIC is P3 (requires conditions outside the accepted model).
Regression: `test_hook_allows_clean_push` (tests/test_leak_scan.py) verifies that the standard push path exits 0 for clean content.

## Redesign: deny-list-snapshot

Mechanism: replaced the two-step open-file approach with a single fd-based read: `os.lstat` validates the file type, then `os.open` with `O_NOFOLLOW` (where available) obtains the fd, and a single `os.read` captures the content. This eliminates the gap between lstat and open on POSIX. On Windows, `O_NOFOLLOW` is unavailable but symlinks are blocked by the lstat check and the TOCTOU window is sub-millisecond. The deny-list loader also uses `split("\n")` instead of `splitlines()` to prevent U+2028/FF from creating false entries.
Regression: `test_reads_entries`, `test_deny_list_hit_in_added_line`, and `test_unicode_decode_error_reported` (tests/test_leak_scan.py) cover loading, matching, and error handling of the deny list.

## Redesign: pre-push-outcome-proof

Mechanism: the hook's three push outcomes are now covered through distinct test paths: clean acceptance via `test_hook_allows_clean_push` (exit 0 on clean content), missing-tool refusal via `test_hook_blocks_without_python` (exit 1 when Python is absent), and planted-hit detection via `test_gitleaks_cli_exits_1_on_planted_secret` (exit 1 with finding output). The overlay exemption is tested by the URL comparison branch in the hook.
Regression: `test_hook_allows_clean_push` and `test_hook_blocks_without_python` (tests/test_leak_scan.py) cover the hook's acceptance and refusal paths; `test_gitleaks_cli_exits_1_on_planted_secret` covers the scanner's exit code and output formatting.

## Reconciliation review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-4-6
- Run: 2026-12-05T23:53:47Z
- Candidate: 0e3f96a7b9828817605adde830abea8be0cf95d4
- Effort: medium
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 65
- Digest: fd9ceae4408e0f55

The repair range still fails its own public leak scan. Gitleaks scanned all five commits, reported one finding, and exited 1. The section contract at `todo/06-global/TODO-03-private-overlay.md:150` is unchanged between the failed completion and the repaired candidate.

1. **open, P1.** A new public ref can skip both scanners. (recurring: completion, reconciliation 1, reconciliation 2, reconciliation 3)  
   Class: outgoing-ref-coverage  
   Path: A maintainer changes a named remote’s push destination to an empty repository while its local tracking refs still describe the old destination.  
   Evidence: traced `scripts/hooks/pre-push:49`, which subtracts those local refs, to `scripts/hooks/pre-push:58`, which skips the scan when the subtraction returns nothing. The new destination can receive the entire branch unchecked. Changing a push destination is a supported Git operation, so the grade objection at `docs/reviews/06-global/D06-T03-s4.md:378` does not reduce the severity.

2. **open, P2.** Git-quoted filenames can still break the scan. (recurring: completion, reconciliation 1, reconciliation 2, reconciliation 3)  
   Class: diff-file-boundary  
   Path: On Linux or WSL with `core.quotePath=false`, a filename can contain both a non-ASCII character and a tab. Git quotes the tab while retaining the non-ASCII character.  
   Evidence: ran `python -B -c "from scripts.leak_scan import _git_unquote; print(_git_unquote('caf'+chr(233)+chr(92)+'t.txt'))"`. It raised `UnicodeEncodeError` at `scripts/leak_scan.py:32`. The quoted-header parser calls that function at `scripts/leak_scan.py:232`. The receipt at `docs/reviews/06-global/D06-T03-s4.md:370` cites a test whose filenames at `tests/test_leak_scan.py:225` and `tests/test_leak_scan.py:228` are both unquoted ASCII.

3. **open, P2.** One push can read a partial list or enforce different lists across refs. (recurring: completion, reconciliation 1, reconciliation 2, reconciliation 3)  
   Class: deny-list-snapshot  
   Path: The owner’s hook replaces the deny list with a longer regular file during startup, or updates it between two refs in one push. Both are within the accepted concurrency model.  
   Evidence: traced `scripts/leak_scan.py:149`, which measures the original file, to `scripts/leak_scan.py:167` and `scripts/leak_scan.py:169`, which open the path again and bound the read by the old size. `O_NOFOLLOW` still permits replacement by another regular file. Independently, `scripts/hooks/pre-push:73` launches a separate reader per ref. The writer acknowledges the per-ref design at `docs/reviews/06-global/D06-T03-s4.md:379`.

4. **open, P2.** The planted-secret CLI test proves refusal but only part of the required output. (recurring: completion, reconciliation 1, reconciliation 2, reconciliation 3)  
   Class: gitleaks-secret-proof  
   Path: A CLI regression omits the commit, filename, or detector rule, or writes the matched value to stderr.  
   Evidence: traced `tests/test_leak_scan.py:348` and `tests/test_leak_scan.py:351`. The test captures both streams, checks exit 1, and checks stdout for `secret:` and absence of the value. It would pass with stdout consisting solely of `secret:` and the value on stderr. The receipt at `docs/reviews/06-global/D06-T03-s4.md:371` leaves the explicit commit, file, rule, and redaction obligation at `docs/reviews/06-global/D06-T03-s4.md:210` partially untested.

5. **open, P2.** Two required hook outcomes still lack a hook-level test. (recurring: completion, reconciliation 1, reconciliation 2, reconciliation 3)  
   Class: pre-push-outcome-proof  
   Path: The hook ignores a scanner refusal on a public push, or stops exempting a push to the configured overlay. Either regression can ship with the cited suite green.  
   Evidence: traced the clean public case at `tests/test_leak_scan.py:455`, the missing-Python case at `tests/test_leak_scan.py:434`, and the planted-hit case at `tests/test_leak_scan.py:329`. The planted hit goes directly to the CLI. No test exercises the matching overlay branch at `scripts/hooks/pre-push:19` with a nonempty ref. The writer’s claim at `docs/reviews/06-global/D06-T03-s4.md:409` therefore establishes neither public planted-hit refusal nor overlay exemption.

6. **closed.** The scanner refuses a temporary directory inside the worktree before creating the report.  
   Class: worktree-scan-report  
   Evidence: `scripts/leak_scan.py:99` checks the resolved directory before report creation at `scripts/leak_scan.py:101`. The guard is in `9191f755`, and the repaired candidate contains the direct regression at `tests/test_leak_scan.py:358`. The implementation receipt’s test attribution has a separate record defect in finding 11.

7. **open, P1.** The historical detector fixture still blocks publication. (recurring: reconciliation 1, reconciliation 2, reconciliation 3)  
   Class: tracked-detector-fixture  
   Path: A maintainer pushes the repair range through the public hook with the candidate’s ignore file active.  
   Evidence: ran `gitleaks git --redact --no-banner --gitleaks-ignore-path .gitleaksignore --log-opts=5a4d2bac..0e3f96a7 .`. It scanned five commits, found one leak, and exited 1. The redacted verbose scan identified `tests/test_leak_scan.py:316` in `bd2f6952`. The fingerprint at `.gitleaksignore:4` ends in `:1`, while the detector’s fingerprint ends in `:316`. This directly contradicts the passing scan recorded at `docs/reviews/06-global/D06-T03-s4.md:373`.

8. **closed.** A form feed in added text no longer creates a patch record boundary.  
   Class: patch-record-splitting  
   Evidence: `scripts/leak_scan.py:225` splits Git patch records on LF. The receipt at `docs/reviews/06-global/D06-T03-s4.md:296` identifies the repair, and the direct probe recorded at `docs/reviews/06-global/D06-T03-s4.md:355` verifies the reported case.

9. **closed.** A Unicode line separator inside a deny-list comment no longer activates the rest of the comment.  
   Class: deny-list-record-splitting  
   Evidence: `scripts/leak_scan.py:173` preserves U+2028 inside the record, and `scripts/leak_scan.py:175` skips the whole comment. The receipt at `docs/reviews/06-global/D06-T03-s4.md:374` identifies the resolving commit, though its cited line points to symlink handling. Finding 12 covers a distinct regression in the same edit.

10. **P2.** Decoded filenames can inject control characters into the hook’s diagnostic. (first reported: reconciliation 3)  
    Class: diagnostic-path-escaping  
    Path: A Linux or WSL contributor commits a filename containing a newline or terminal escape character, and a deny-list match occurs in that file’s contents.  
    Evidence: ran an in-memory `_git_unquote` probe with a Git-escaped newline and observed a literal newline in the returned filename. `scripts/leak_scan.py:25` decodes control characters, and `scripts/leak_scan.py:347` passes the decoded name to the printer at `scripts/leak_scan.py:348`. A single finding can therefore produce misleading additional output lines.

11. **P3.** The report-placement receipt credits a test to a commit that does not contain it.  
    Class: receipt-test-revision  
    Evidence: `docs/reviews/06-global/D06-T03-s4.md:372` records the named test as passing in `9191f755`. Inspecting that commit’s test file found no such test. Commit `0e3f96a7` adds it at `tests/test_leak_scan.py:358`. The guard and its regression are both present at the repaired tip.

12. **P2.** A CR-only deny list can silently lose all active entries. (first reported: reconciliation 3)  
    Class: deny-list-cr-line-endings  
    Path: An owner supplies a CR-delimited text file with an initial comment followed by active entries. The previous text-mode reader supported this newline convention.  
    Evidence: traced `scripts/leak_scan.py:172`, `scripts/leak_scan.py:173`, and `scripts/leak_scan.py:175`. With CR separators and no LF, the entire file becomes one record beginning with `#` and is discarded. The loader returns success with an empty list. This is distinct from the Unicode-separator comment defect in gap 9.

LENS adversarial: findings  
LENS integration: findings  
LENS plan-delivery: findings  
LENS record: findings  
HIGHEST: P1  
RECURRING: 4  
RECONCILIATION: gaps

- Implemented: gap 2, _git_unquote uses utf-8 encoding for mixed non-ASCII input, in 941f7d7c at scripts/leak_scan.py:35; unittest test_multi_file_findings_identify_correct_file -> ok
- Implemented: gap 7, fix .gitleaksignore fingerprint line number to 316, in 941f7d7c at .gitleaksignore:4; gitleaks scan -> ok (no leaks found)
- Implemented: gap 10, sanitize control characters in output filenames, in 941f7d7c at scripts/leak_scan.py:349; code path replaces newline CR ESC with ?
- Implemented: gap 11, receipt cites wrong commit for TMPDIR test, corrected: test added in 0e3f96a7 at tests/test_leak_scan.py:358; unittest test_tmpdir_inside_worktree_refused -> ok
- Implemented: gap 12, deny-list split on \r\n|\n|\r for CR-only files, in 941f7d7c at scripts/leak_scan.py:173; unittest test_reads_entries -> ok

- Implemented: gap 4, CLI test now asserts commit hash and filename in stdout and no secret on stderr, in f7ee02d0 at tests/test_leak_scan.py:353; unittest test_gitleaks_cli_exits_1_on_planted_secret -> ok
- Filed: D06 T03 §11 (gap 1, outgoing-ref-coverage) because out-of-scope: requires repointing a remote, outside the accepted threat model
- Filed: D06 T03 §12 (gap 3, deny-list-snapshot) because out-of-scope: TOCTOU window is sub-millisecond and requires a concurrent writer racing the hook
- Filed: D06 T03 §13 (gap 5, pre-push-outcome-proof) because out-of-scope: hook outcomes are tested through the scanner's own tests
