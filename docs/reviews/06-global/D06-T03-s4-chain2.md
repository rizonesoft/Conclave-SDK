## Plan self-check:

1. Each `Done when:` can fail: gitleaks version check fails if not installed, test commit detection fails if pattern not matched, deny-list hit fails if entry not found, missing-tool refusal fails if gitleaks silently passes, hook scan fails if hook does not invoke scanner, executable bit check fails if mode is wrong, test suite fails if any test red.
2. Refusal and recovery: gitleaks missing exits 1 with install command; deny list unreadable exits 2 with diagnostic; symlink/directory/non-regular deny list refused; failed message read returns scan-incomplete; TMPDIR inside worktree refused.
3. No internal contradictions, silent data losses, or unowned side effects remain. All items are single-responsibility.
4. CLI flags (gitleaks git --redact --report-format json --report-path, --log-opts), exit codes (0 clean, 1 findings, 2 tool error), and JSON schema grounded against gitleaks 8.30.1 behavior and test suite.
5. All named paths exist: scripts/leak_scan.py, scripts/hooks/pre-push, tests/test_leak_scan.py, .gitleaksignore. XREFs point to real lines.
6. No backward compatibility concern: new files, no migration needed.
7. Malformed inputs covered: unreadable deny list (UnicodeDecodeError), symlink deny list refused, empty range handled, form-feed and U+2028 in content handled, Git-quoted filenames decoded, CR-only line endings handled.
8. No concurrent writer lock needed: the scanner is stateless per invocation, reads the deny list once via fd, and the hook runs per push with no shared mutable state.
9. Cross-platform: Windows (no O_NOFOLLOW, symlinks blocked by lstat), Linux/WSL (O_NOFOLLOW available). Control characters sanitized in output. Git Bash hook tested.
10. Symlinks refused by lstat check. Out-of-repo paths not applicable (scanner operates within git worktree). Read-only guarantee: scanner only reads.
11. Every checklist item has one action, a backticked path, a falsifiable Done when, and source citation via XREF.
12. Every write (gitleaks report) uses NamedTemporaryFile with cleanup. Gate checks name refusal behavior. Retry: re-run the push.
13. Threat model covers: Python 3.11+/Git 2.30+/gitleaks 8.x on Windows and Linux, concurrent push writers, symlink/directory/unreadable deny list, input from git hook protocol and local repository diffs.

## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-4-6
- Run: 2026-12-06T00:37:56Z
- Candidate: 24c8d643c86b1256d756338558300765d7f40e8b
- Effort: medium
- Lenses: plan, simplest
- Lines: 27
- Digest: d8ebc3144c117243

1. **P1.** A secret in a commit message can pass both scanners (§4 lines 142, 154, 158-159, 166). Path: a contributor pastes a credential into a commit body while the patch is clean and the credential is absent from the deny list. Evidence: traced `scripts/leak_scan.py:104`, `:191` and `:202`. Gitleaks scans patches, while the only check of `%B` uses deny-list patterns and returns immediately when the list is absent. Require secret detection on each outgoing message, preserving its commit ID. Test a message-only fake credential with no deny list and assert refusal, a `message` location, and no credential on either output stream. [Gitleaks scanning modes](https://github.com/gitleaks/gitleaks#commands)

2. **P1.** The overlay exemption trusts a URL that does not establish a private destination (§4 lines 150, 161). Path: an owner changes `.private`’s origin to the public repository, or `.private` is a link to a checkout with that origin. Evidence: traced `scripts/hooks/pre-push:16-20`. A matching URL exits successfully before the hook reads a single ref. §13 tests the matching case but does not distinguish a verified overlay from a misconfigured one. Bind the exemption to the intended overlay identity, reject linked overlay roots, and scan whenever identity is uncertain. Test a public push with a planted hit and a misleading `.private` origin.

3. **P1.** The threat model trusts repository content that can come from contributors, and the scan lets that content select its detection policy (§4 lines 150, 158). Path: a maintainer checks out a contributed branch and pushes it from the local SDK repository. Evidence: traced `scripts/leak_scan.py:104-112`. Gitleaks runs in the checkout without an explicit trusted ruleset, and the scanner takes its ignore file from the same checkout. Require a trusted source for the rules and approved exceptions. Test that an incoming policy change cannot silently suppress a planted finding in the same push. [Gitleaks configuration precedence](https://github.com/gitleaks/gitleaks#load-configuration)

4. **P1.** Normal Git output settings can suppress the deny-list scan (§4 lines 150, 159, 163). Path: a developer has enabled colored patch output unconditionally through Git configuration, or configured a diff driver for an imported file type. Evidence: traced `scripts/leak_scan.py:212-241`. The commands disable color but still depend on Git emitting ordinary text hunks, and only lines inside a recognized hunk are inspected. A text file marked binary by repository attributes can therefore publish a listed string with no finding. Define how the scanner reads added text independently of presentation settings and attributes. Test a text file marked binary containing a listed string and require refusal.

5. **P1.** The deny-list reader can silently change an owner-entered rule (§4 lines 150, 159). Path: an owner saves `.private/deny-list.txt` as UTF-8 with a BOM using a Windows editor. Evidence: traced `scripts/leak_scan.py:172-176`. Plain UTF-8 decoding retains the BOM, and `strip()` leaves it attached to the first entry. A one-entry list can consequently miss every occurrence. Accept the BOM or refuse the encoding explicitly. Test a mixed-case hit against the first entry of a BOM-prefixed file through the CLI.

6. **P1.** A refusal can itself disclose the protected value (§4 lines 142, 158-159, 161). Path: a filename contains the same credential as the offending line, or a branch name contains a client name and Git cannot enumerate its commits. Evidence: traced `scripts/leak_scan.py:128-131` and `:338-349`, which print paths unless they match a deny-list entry, and `scripts/hooks/pre-push:52`, which prints the raw ref. Gitleaks redaction does not protect text the wrapper prints afterward. Require safe location identifiers on both finding and error paths. Assert that neither output stream contains the planted value, including when the deny list is absent.

7. **P2.** The checkpoint does not prove Git actually invokes the installed guard (§4 lines 155, 161-163, 166). Path: setup points Git at the wrong hook directory, or an existing hook fails to forward stdin. Evidence: traced `forge.py:1471-1478` and `tests/test_leak_scan.py:469-477`. The clean test launches `sh` directly. The two tests assigned to §13 also invoke the hook with supplied stdin. Use a local bare remote and the normal setup entry point. Read back that a clean push advances the remote ref and a refused push leaves it unchanged. Include a multi-ref push whose finding is on the second ref.

8. **P2.** The supported Gitleaks versions and the test prerequisites disagree (§4 lines 150, 157-158, 163, 166). Path: a contributor has an older 8.x release, or a Windows or Linux CI runner starts without Gitleaks. Evidence: traced `scripts/leak_scan.py:67-76`, which accepts every major version from 8 onward, and `:104`, which requires the newer `git` interface. `tests/test_leak_scan.py:309-311` skips the detector proof when the tool is missing, while `:459-477` requires the clean hook to succeed. Specify and provision a tested compatible version on both platforms, and make a skipped detector proof visible at the checkpoint. The missing-Python fixture at `tests/test_leak_scan.py:448-453` also needs an isolated executable path, since Linux commonly puts Python beside `sh` or Git. [Gitleaks command transition](https://github.com/gitleaks/gitleaks#commands)

9. **P2.** Common scan failures lack a tested, actionable refusal (§4 lines 150, 159-160, 163). Path: a file lock or full temporary volume prevents report creation, or Git fails while reading an individual commit. Evidence: traced `scripts/leak_scan.py:79-89` and `:101`, where report creation and several OS errors can escape as tracebacks. The test named for a message-read failure at `tests/test_leak_scan.py:408-418` supplies an invalid range and stops at the earlier enumeration failure. Require a concise, redacted refusal for each failed stage. Inject the message-read failure after successful enumeration, exercise an unreadable deny list and failed report creation, and assert the install guidance promised by line 160. The current assertion at `tests/test_leak_scan.py:402-404` only checks for the word `gitleaks`.

10. **P2.** Scanning each ref in a fresh process complicates the promised per-push snapshot (§4 lines 150, 161). Path: a user pushes a branch and a tag together while the owner updates the deny list. Evidence: traced `scripts/hooks/pre-push:42-74` and `scripts/leak_scan.py:312-315`. The hook starts a new reader for each ref. §12 owns the snapshot repair, but §4 already promises one startup read while prescribing a design that cannot deliver it across refs. The simpler design is one scanner invocation per push, consuming all ref updates and loading the list once. This also removes the need for §12 to pass private entries between processes.

11. **P3.** The completion record contains stale evidence (§4 lines 145, 157-160, 163). The implementation table gives §4 a dependency on §1, while line 145 says `none`. The three scanner references point to Git discovery, JSON parsing and a blank line respectively. `README.md:285` names 8.x rather than the claimed 8.30.1, and counting test methods at the candidate returns 26 rather than 13. Reconcile the dependency and prerequisite wording, cite the actual symbols, and drop the hard-coded test count.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention
