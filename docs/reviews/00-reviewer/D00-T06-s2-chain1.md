## Plan review: none

- Writer: agy
- Run: 2026-12-01T22:57:24Z
- Candidate: 0d5440a74dcedc3af7a2c4e48a700a658aa72ae3
- Effort: medium
- Lenses: plan, simplest
- Skipped: astra (incomplete: no final plan verdict line)
- Lines: 28
- Digest: cb8e38de9f178590

The threat model needs revision before implementation. Two ordinary paths defeat the stated outcome. This section’s own plan review predates the field it will require to stamp, and a supported launcher profile can supply `opus`, which passes the regex without identifying an exact model.

### Plan

1. **P1.** The section cannot stamp its own review chain. **Path:** This plan review runs through the current dispatcher. After implementation, its returned plan pass will lack `writer_model`. The proposed freeze covers existing receipts, and this section has no receipt yet. **Evidence:** Traced `kits/reviewer/templates/scripts/review-dispatch.py:2115`, `kits/todo/templates/scripts/lib/todo_graph.py:773`, and `todo/00-reviewer/TODO-06-writer-standard.md:119`. Specify a cutover for in-flight sections, including this one. Preserve the old findings and identify how to start a qualifying chain with genuine model evidence. Test the transition from a real pre-change plan record. Silently filling its missing model from a later pass would falsify the record.

2. **P1.** A valid model string can still identify the wrong model. **Path:** A Claude profile can name `opus`. The launcher passes that selector to Claude, and the proposed export copies it verbatim. An unattended dispatch can also supply a different syntactically valid `--writer-model` from the launch environment. Either path can produce an internally consistent receipt with inaccurate attribution. **Evidence:** Traced `kits/unattended/templates/scripts/tests/test_shortcut.py:342`, `kits/unattended/templates/scripts/unattended-run.py:208` and `:214`, and `todo/00-reviewer/TODO-06-writer-standard.md:110`. Define the authoritative source of an exact ID for attended and unattended work. Require an exact configured ID where the launcher cannot resolve an alias. Specify conflicting flag/environment behavior and test explicit-empty, invalid-explicit-with-valid-environment, matching, and conflicting values. Apply `fullmatch` to the original value so trailing whitespace or a final newline cannot pass.

3. **P1.** The receipt schema has no place for every pass it promises to record. **Path:** A three-pass chain can return multiple reconciliations. A rotation chain can have several rounds in one report, including an outage that spends round budget without returning a review. One `completion.writer_model` cannot represent the individual reconciliation records. Checking only the terminal entries can miss an earlier returned pass with a different model. **Evidence:** Traced `kits/todo/templates/scripts/lib/todo_graph.py:714`, `:1149`, `:1224`, `:2441`, and `:3400`. Define a stable correspondence between each returned pass and its persisted model. Use `returned_review` and `returned_one_pass` for attribution, independently of budget accounting. Test both policies, a failed attempt followed by success, and a mismatched intermediate pass followed by a matching final pass.

4. **P1.** The SDK-only freeze breaks validation in existing kit installations. **Path:** A project with its own stamped sections adopts the updated kit. Its receipt digests are absent from the SDK manifest, so its previously valid graph fails validation. **Evidence:** Traced `kits/todo/templates/scripts/lib/todo_graph.py:353`, `:528`, `:545`, and `:1446`, and `todo/00-reviewer/TODO-06-writer-standard.md:119`. Specify an adoption step that snapshots verified pre-upgrade receipts in the project’s configured receipts directory. Register the new map with `_frozen`, use the existing canonical `receipt_digest`, and exercise an old receipt, a changed receipt, a malformed map, and a new receipt missing its model. A green SDK graph proves only the SDK inventory.

5. **P2.** Construction, validation, and interrupted-stamp retry need distinct acceptance cases. **Path:** Every stamp first validates an incomplete receipt with `building=True`. A retry after a partial write compares the rebuilt request against persisted content. A completed graph validation reads the persisted receipt through a third entry point. **Evidence:** Traced `kits/todo/templates/scripts/lib/todo_graph.py:353`, `:3314`, `:3375`, `:3404`, and `:3428`. Require the completed read-back to compare top-level and per-pass values with the corresponding findings. Include top-level attribution in retry equality. Test an identical retry, a differing retry that preserves existing bytes, and standalone `validate` rejecting a receipt whose model fields agree with one another but disagree with its findings.

6. **P2.** Resume can change the model while preserving campaign identity. **Path:** An operator edits a runner profile between stopping and resuming the same agent. Startup reloads the profile and resumes the old session with the new model while keeping its original baseline. If the change falls between sections, both receipts can satisfy section-local equality. **Evidence:** Traced `kits/unattended/templates/scripts/unattended-run.py:595`, `:635`, `:655`, and `:669`, against the one-model-per-campaign requirement at `todo/00-reviewer/TODO-06-writer-standard.md:17`. Define where campaign pinning is owned. Preserve or check the pinned model on resume, specify the transition for older markers, and test fresh start, successful resume, and fallback to fresh start. The proposed tmux argv assertion alone passes on a model-changing resume.

7. **P2.** The scorecard can assign the new model to historical passes with unknown attribution. **Path:** A section retains a pre-change chain and later ships under a known model from the same writer family. The old entry lacks a model, so the scorecard falls back to the live receipt and counts the old pass toward that model. **Evidence:** Traced `kits/reviewer/templates/scripts/writer-scorecard.py:387`, `:396`, and `:606`, and the kept-chain requirement at `todo/00-reviewer/TODO-06-writer-standard.md:73`. Limit receipt fallback to passes the receipt actually covers. Test one archived unknown-model pass and one current known-model pass from the same family, including the resulting known-model share.

8. **P2.** The skill acceptance check can pass with broken dispatch commands. **Path:** An attended writer copies the plan or independent-review command. The proposed check searches only the three generated variants of `review-todo-section` and can pass on a prose mention even when a command omits the required flag. **Evidence:** Traced `kits/todo/templates/.claude/skills/process-todo-section/SKILL.md:94`, `kits/reviewer/templates/.claude/skills/independent-review/SKILL.md:37`, `kits/todo/templates/.claude/skills/review-todo-section/SKILL.md:66`, `:74`, `:82`, `:109`, and `:122`, and `todo/00-reviewer/TODO-06-writer-standard.md:121`. Check the dispatch examples in all three source skills. Keep read-only commands usable without a model, including `--check-pin`, `--list-rounds`, and `--ledger`, which already bypass dispatch argument requirements at `kits/reviewer/templates/scripts/review-dispatch.py:4467`.

### Simplest

9. **P3.** Cut the generated-copy keyword test. Check the actual commands in the three authored skills once, then use the already-planned `skill-copies --check` and self-sync checks to prove propagation. For receipts, use one extraction rule over the parser’s returned entries for both construction and read-back. This avoids separate definitions of a counted pass in the dispatcher, stamp writer, and validator.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
OVERALL: needs-attention

## Plan review: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Run: 2026-12-01T23:03:14Z
- Candidate: 8520cbde3f7c1d62961a7f0419a466a70ca97b91
- Effort: medium
- Lenses: plan, simplest
- Lines: 25
- Digest: fdeb91844a19285c

The plan needs revision before implementation. The flag and environment precedence is sound, as is counting only returned passes. The largest gap is the legacy freeze. A digest proves that a receipt still matches a snapshot. It does not prove the receipt existed before adoption.

### Plan

1. **P1.** The freeze has no enforceable historical cutoff. **Path:** A downstream project runs `freeze-legacy` after a staggered kit upgrade, then reruns it after an old checkout writes another model-less receipt. A scan of the current receipts directory can grandfather both. **Evidence:** Traced `TODO-06-writer-standard.md:119` to `todo_graph.py:533`. The proposed command selects a configured directory, while `_frozen` reads a reference-to-digest map. Specify an immutable pre-adoption revision as the source of eligible receipt bytes. Preserve existing freeze entries, write atomically, and test that rerunning after a receipt is added or changed cannot widen the exemption.

2. **P1.** The cutover can strand an active section. **Path:** A project adopts the kit with a model-less live plan and its allowed replans already spent. Its next stamp must refuse the old plan, and its prescribed recovery command also refuses. **Evidence:** Traced `TODO-06-writer-standard.md:122` to the cap check in `todo_graph.py:3212` and the SDK’s `replan_cap = 2` at `.conclave/reviewers.toml:70`. Specify an adoption order that lets these sections finish under their original tools before freezing and switching. Test a section already at its cap. The archive name must also be the next available `chainN`, since `chain1` can already exist.

3. **P2.** The exact-model rule accepts qualified moving aliases. **Path:** An attended writer supplies `--writer-model gpt-latest`. It passes the literal rule and every receipt comparison can agree on it, even though it identifies no fixed model. **Evidence:** Traced the raw grammar and bare-alias exclusion at `TODO-06-writer-standard.md:110` to the dispatch acceptance test at line 114. Reject qualified moving selectors where the provider uses them, and test one alongside a supported digitless model such as `gemini-pro-orchestrator`. The unattended kit explicitly supports that identifier at `kits/unattended/templates/scripts/lib/unattended.py:47`. Requiring a digit everywhere would break it.

4. **P2.** The reconciliation array lacks a one-to-one read-back rule. **Path:** A three-pass section returns two reconciliations under the same model. A stamp that serializes only the last one can still pass a presence and single-model check. **Evidence:** Traced `todo_graph.py:670`, which collects every returned reconciliation but selects the last as `final`, and `todo_graph.py:3322`, where retry equality currently compares `reviews`, `plan`, and `completion`. Define `reconciliations` as the ordered projection of all returned reconciliations, including its empty form. Check its cardinality and contents during validation and retry. Test two same-model returns with a failed attempt between them, then remove one persisted entry and require refusal.

5. **P2.** Resume refusal needs a defined point before cleanup and a defined outcome for legacy markers. **Path:** An operator resumes a crashed run after changing its profile model, or after upgrading with an old marker that recorded no model. **Evidence:** Traced `unattended-run.py:168`, which accepts specific legacy marker shapes, through `unattended-run.py:629`, which ends surviving processes, to the resume and fallback launches at lines 655 and 660. `TODO-06-writer-standard.md:120` calls for “handling” a legacy marker without saying what establishes its old model. Check a known mismatch before cleanup and outside the fallback handler. For an unknown old model, specify a fresh-session transition without attributing the old session to the current profile. Test the marker, cleanup calls, and launch calls after refusal.

6. **P2.** Shipped attended commands will fail after the flag becomes mandatory. **Path:** A writer follows the plan, completion, or reconciliation prompt template directly in a shell without `CONCLAVE_WRITER_MODEL`. **Evidence:** Traced the commands at `kits/reviewer/templates/docs/plan-review-prompt.md:3`, `completion-review-prompt.md:3`, `reconciliation-review-prompt.md:3`, and `kits/reviewer/README.md:164`. They supply `--writer` alone. The acceptance check at `TODO-06-writer-standard.md:121` covers only three skill files. Update the shipped command examples in the same change and include them in the command check.

### Simplest

7. **P3.** Keep findings extraction out of `same_request`. At `todo_graph.py:3404`, stamp already validates the constructed receipt before the retry comparison at line 3428. The simpler design is to extract and validate the returned-pass projection during construction and read-back, then compare the two serialized receipts’ relevant fields in `same_request`. Adding `writer_model` and `reconciliations` to its existing field comparison covers retry identity without a third findings read.

LENS plan: findings  
LENS simplest: findings  
HIGHEST: P1  
PLAN: gaps  
OVERALL: needs-attention
