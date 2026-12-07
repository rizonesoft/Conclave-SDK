## Round 1: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Writer model: gemini-4-neon-medium
- Run: 2026-12-07T06:44:42Z
- Candidate: 9fd3281e1b6283d0efe6dac9220f259261aa7684
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 28
- Digest: 17877cfea3a3af15

### adversarial: approve

### integration: needs-attention

1. **P2.** The Stop hook can allow a plan run to stop before it checks Helio. **Path:** A section finishes with no locally ready rows and a pending Helio inbox item. **Evidence:** traced at `scripts/campaign_guard.py:872`. The hook runs the ready query and returns `None` at `scripts/campaign_guard.py:874` when the count is zero. It neither reads the inbox nor checks whether the boundary inbox read occurred. Reproduce with a plan-scoped guard, a ready query returning `[]`, and a `helio` on `PATH` that records invocations. Trigger Stop with an open run file. The hook allows the stop without invoking Helio.

### source-defect: needs-attention

2. **P2.** The boundary rule omits sections held at the review cap. **Path:** A project uses the supported `at_cap = "hold"` policy and the current section reaches its cap while a lower-phase row becomes ready. **Evidence:** traced at `kits/todo/templates/.claude/skills/process-phase/SKILL.md:52`. The held section stays unstamped and the writer carries on to the next row. Yet `kits/todo/templates/.claude/skills/process-plan/SKILL.md:17` defines the boundary as “after each stamp is pushed.” Following that trigger skips both checks on the held-section transition. The trigger needs to be before claiming the next row, including after a hold.

### consistency: needs-attention

3. **P2.** The guard compares phase numbers using a different ordering from the scheduler. **Path:** A project configures phases 99 and 100, runs manual phase 99, and a phase 100 row becomes ready. **Evidence:** traced at `scripts/lib/todo_graph.py:99`. The graph orders manual phase 99 last, so `query ready` can correctly return phase 100 first. At `scripts/campaign_guard.py:915`, `100 < 99` is false and the guard omits the re-point instruction. The guard and skill wording should use the graph’s phase order.

### quality: needs-attention

4. **P2.** The skill regression test passes when the boundary instruction is reversed. **Path:** A template edit changes “at every section boundary” to “only at phase closeout” and the agent copies are regenerated. **Evidence:** traced at `tests/test_campaign_guard.py:1268`. The assertions search the whole file for `lower phase`, `query ready --have auto`, and `helio inbox`. All three strings survive that edit, so the test accepts the original scheduling defect. Check the instruction at the section-to-section transition, including its timing and plan scope.

### optimization: approve

LENS adversarial: clean  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: clean  
HIGHEST: P2  
OVERALL: needs-attention
