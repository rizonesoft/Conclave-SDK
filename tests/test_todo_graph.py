"""Tests for scripts/lib/todo_graph.py and scripts/todo-graph.py: the graph refuses malformed work and stamps only real evidence."""
import dataclasses
import importlib.util
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import unittest.mock
from unittest import mock

REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "kits/todo/templates/scripts"
sys.path.insert(0, str(SCRIPTS / "lib"))
import todo_graph as tg  # noqa: E402

# The kits keep the dispatcher in the reviewer kit; an installed project has both side by side.
tg.DISPATCHER = REPO / "kits/reviewer/templates/scripts/review-dispatch.py"

ADJACENCY = ("**Adjacency:** list=not-applicable (fixture); document=not-applicable (fixture); "
             "settings=not-applicable (fixture); reporting=not-applicable (fixture); "
             "notifications=not-applicable (fixture); permissions=not-applicable (fixture); "
             "audit=not-applicable (fixture); exchange=not-applicable (fixture); "
             "reverse=not-applicable (fixture)")


def section(n, title, phase, needs, extra=""):
    return (f"## {n}. {title}\n\n**Phase:** {phase}\n**Needs:** {needs}\n**Surface:** no\n\n**Build order:**\n\n"
            f"1. Do it. Done when: it shows.\n\n- [ ] Work.\n- [ ] Commit: `x: {title.lower()}`\n\n"
            f"**Test checkpoint:** `true` exits 0.{extra}\n")


def envelope(n, reviewer="astra (`m` via `codex`)", overall="approve", writer_model="claude-opus-4-6"):
    """One round as scripts/review-dispatch.py records it (without the optional Lines and Digest fields), at the
    uniform schedule the Stamp fixture pins."""
    wm = f"- Writer model: {writer_model}\n" if writer_model else ""
    return (f"## Round {n}: {reviewer}\n\n- Writer: claude\n{wm}- Run: 2026-10-21T00:00:00Z\n- Effort: low\n"
            f"- Lenses: adversarial\n\nReview text.\n\nOVERALL: {overall}\n\n")


# A reviewer pin whose schedule runs every round at the same effort and lens, so tests that are not about the schedule
# need not follow one; SCHEDULE_PIN is the live shape the schedule tests use.
UNIFORM_PIN = """schema_version = 1

[reviewers.astra]
cli = "codex"
model = "m"
effort = "medium"

[routes]
claude = ["astra"]

[schedule]
severity_stop_after = 3
plan = { effort = "medium", lenses = ["plan"] }
completion = { effort = "medium" }
rounds = [{ effort = "low", lenses = ["adversarial"] }]
rotation = { effort = "low", lenses = ["adversarial"] }
escalation = { effort = "low", lenses = ["adversarial"] }
"""
SCHEDULE_PIN = UNIFORM_PIN.split("[schedule]")[0] + """[schedule]
severity_stop_after = 3
plan = { effort = "medium", lenses = ["plan"] }
completion = { effort = "medium" }
rounds = [{ effort = "high", lenses = ["adversarial", "integration", "source-defect", "plan-delivery"] },
          { effort = "medium", lenses = ["adversarial"] }, { effort = "low", lenses = ["adversarial"] }]
rotation = { effort = "low", lenses = ["consistency", "quality", "design", "optimization", "record"] }
escalation = { effort = "medium", lenses = ["adversarial"] }
"""
STARTED = "> **Started:** 2026-10-23T00:00Z\n\n"


def todo_file(rows, *, ident="alpha", domain="00-workspace", status="active", depends_on=None,
              table_override=None, inputs="- i"):
    """rows: (number, title, phase, needs, depends) tuples."""
    front = ["schema_version: 1", f"id: {ident}", f"domain: {domain}", f"status: {status}",
             'title: "TODO-01 -- A"']
    if depends_on is not None:
        front.append("depends_on: " + json.dumps(depends_on))
    table = table_override or "\n".join(
        f"| {i} | §{n} | {t} | {dep} | [ ] |" for i, (n, t, _, _, dep) in enumerate(rows, 1))
    bodies = "\n".join(section(n, t, ph, nd) for n, t, ph, nd, _ in rows)
    return ("---\n" + "\n".join(front) + "\n---\n\n# TODO-01 -- A\n\n> **Goal:** g.\n\n"
            "> **Current state:** c.\n\n## Inputs\n\n" + inputs + "\n\n## Outcome\n\n- o\n\n"
            + ADJACENCY + "\n\n"
            "## Implementation Order\n\n| Order | Section | Deliverable | Depends On | Status |\n"
            "| ----- | ------- | ----------- | ---------- | ------ |\n"
            + table + "\n\n" + bodies + "\n## Verification\n\n- v\n")


class Tree(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        (self.root / "todo/00-workspace").mkdir(parents=True)

    def tearDown(self):
        fb = tg._fallback_lock_backend()
        for rel in ("todo", "todo/00-workspace/TODO-01-a.md", "todo/00-workspace/TODO-02-b.md",
                    "todo/00-workspace/TODO-03-c.md"):
            lp = fb.section_lock_path(self.root / rel)
            lp.with_name(lp.name + ".oslock").unlink(missing_ok=True)
        self.tmp.cleanup()

    def write(self, text, name="TODO-01-a.md", domain="00-workspace", index=True):
        d = self.root / "todo" / domain
        d.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text, encoding="utf-8")
        if index:
            self.index(name, domain)

    def index(self, name, domain="00-workspace"):
        domain_index = self.root / "todo" / domain / "INDEX.md"
        existing = domain_index.read_text(encoding="utf-8") if domain_index.exists() else "# Index\n"
        if name not in existing:
            domain_index.write_text(existing + f"- {name}\n", encoding="utf-8")
        root_index = self.root / "todo/TODO-00-INDEX.md"
        root_existing = root_index.read_text(encoding="utf-8") if root_index.exists() else "# Index\n"
        entry = f"{domain}/{name}"
        if entry not in root_existing:
            root_index.write_text(root_existing + f"- {entry}\n", encoding="utf-8")

    def refuses(self, fragment):
        with self.assertRaises(tg.Refused) as ctx:
            tg.graph(self.root)
        self.assertIn(fragment, str(ctx.exception))


class Graph(Tree):
    def test_valid_tree_orders_by_phase_and_dependency(self):
        self.write(todo_file([(1, "Late", 1, "none", "--"), (2, "Early", 0, "none", "--"),
                              (3, "After early", 0, "windows-host", "§2")]))
        rows = tg.graph(self.root)
        self.assertEqual([r.ref for r in tg.ordered(rows)],
                         ["D00 T01 §2", "D00 T01 §3", "D00 T01 §1"])
        self.assertEqual(tg.disposition(rows["D00 T01 §2"], rows), 0)
        self.assertEqual(tg.disposition(rows["D00 T01 §3"], rows), 4)

    def test_table_order_decides_among_ready_sections(self):
        table = "| 1 | §2 | B | -- | [ ] |\n| 2 | §1 | A | -- | [ ] |"
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")],
                             table_override=table))
        self.assertEqual([r.ref for r in tg.ordered(tg.graph(self.root))],
                         ["D00 T01 §2", "D00 T01 §1"])

    def test_empty_tree_refuses(self):
        self.refuses("missing or empty")

    def test_malformed_row_is_not_empty_work(self):
        self.write(todo_file([(1, "A", 0, "none", "--")], table_override="| 1 | §1 | A | -- | [?] |"))
        self.refuses("malformed implementation row")

    def test_row_without_body_refuses(self):
        text = todo_file([(1, "A", 0, "none", "--")]).replace(
            "| 1 | §1 | A | -- | [ ] |", "| 1 | §1 | A | -- | [ ] |\n| 2 | §2 | B | -- | [ ] |")
        self.write(text)
        self.refuses("row/body mismatch")

    def test_cycle_refuses(self):
        self.write(todo_file([(1, "A", 0, "none", "§2"), (2, "B", 0, "none", "§1")]))
        self.refuses("dependency cycle")

    def test_prerequisite_in_a_later_phase_refuses(self):
        self.write(todo_file([(1, "A", 0, "none", "§2"), (2, "B", 1, "none", "--")]))
        self.refuses("prerequisite in later phase")

    def test_unknown_need_refuses(self):
        self.write(todo_file([(1, "A", 0, "custom-tool", "--")]))
        self.refuses("unknown/duplicate Needs")

    def test_commit_must_be_the_last_item(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]).replace(
            "- [ ] Commit: `x: a`", "- [ ] Commit: `x: a`\n- [ ] After."))
        self.refuses("Commit last")

    def test_table_line_without_its_leading_pipe_refuses(self):
        text = todo_file([(1, "A", 0, "none", "--")]).replace(
            "| 1 | §1 | A | -- | [ ] |", "| 1 | §1 | A | -- | [ ] |\n | 2 | §999 | Orphan | -- | [ ] |")
        self.write(text)
        self.refuses("without a leading pipe")

    def test_unknown_level_two_heading_refuses(self):
        for bad in ("## Remaining work", "## Inputs ", "##\tNotes", "## Inputs", "## Verification", "## Outcome"):
            self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")]).replace(
                "## 2. B\n", bad + "\n\n- [ ] Unfinished required work.\n\n## 2. B\n"))
            self.refuses("level-two headings must be")

    def test_deferral_marker_outside_a_blockquote_refuses(self):
        for bad in ("**Deferred:** Unimplemented required work.", ">**Resolved:** done -> XREF: §1",
                    "Note **Deferred:** later -> XREF: §2"):
            self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")]).replace(
                "- [ ] Work.", "- [ ] Work.\n\n" + bad + "\n", 1))
            self.refuses("must open a blockquote line and say something")

    def test_checklist_item_in_another_spelling_refuses(self):
        for bad in ("1. [ ] Unfinished work.", "2) [x] Done elsewhere.", "> - [ ] Quoted work.", ">- [ ] Quoted.",
                    "  - [ ] Indented work.", "> 1. [ ] Quoted and numbered."):
            self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")]).replace(
                "- [ ] Work.", "- [ ] Work.\n" + bad, 1))
            self.refuses("malformed checklist item")

    def test_two_deferral_markers_on_one_line_refuse(self):
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")]).replace(
            "**Test checkpoint:** `true` exits 0.\n\n## 2. B",
            "**Test checkpoint:** `true` exits 0.\n> **Resolved:** old -> XREF: §2 **Deferred:** new unowned work.\n\n## 2. B"))
        self.refuses("one Deferred or Resolved marker per line")

    def test_reference_run_into_more_text_does_not_resolve(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        rows = tg.graph(self.root)
        for text in ("D00 T01 §1oops", "D00 T01 §1.5", "todo/00-workspace/TODO-01-a.md §1x"):
            self.assertEqual(tg.extract_ref(text, rows), (None, 2))
        for text in ("D00 T01 §1", "process D00 T01 §1.", "D00 T01 §1 (run file x)", "| 1 | D00 T01 §1 | A |"):
            self.assertEqual(tg.extract_ref(text, rows), ("D00 T01 §1", 0))

    def test_empty_deferral_marker_refuses(self):
        for bad in ("> **Deferred:**", "> **Resolved:**   "):
            self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")]).replace(
                "**Test checkpoint:** `true` exits 0.\n\n## 2. B", "**Test checkpoint:** `true` exits 0.\n" + bad + "\n\n## 2. B"))
            self.refuses("must open a blockquote line and say something")

    def test_malformed_xref_does_not_resolve_to_another_section(self):
        for bad in ("-> XREF: D00 T999 §1", "-> XREF: §1x", "-> XREF: D00 T01 §1.5", "-> XREF:§1", "-> XREF: D00 T01 §1 -> XREF: D00 T99 §999",
                    "-> XREF: none yet"):
            self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")], inputs="- i " + bad))
            with self.assertRaises(tg.Refused):
                tg.graph(self.root)
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")],
                             inputs="- see §2 -> XREF: §2 (the second)"))
        tg.graph(self.root)

    def test_malformed_checklist_item_refuses(self):
        for bad in ("- [?] Work.", "- [] Work.", "- [X] Work.", "- Work without checkbox."):
            self.write(todo_file([(1, "A", 0, "none", "--")]).replace("- [ ] Work.", bad))
            self.refuses("malformed checklist item")

    def test_empty_build_order_refuses(self):
        text = todo_file([(1, "A", 0, "none", "--")]).replace(
            "1. Do it. Done when: it shows.\n\n- [ ] Work.",
            "- [ ] Work. Done when: it shows.")
        self.write(text)
        self.refuses("executable Build order required")
        missing_second = todo_file([(1, "A", 0, "none", "--")]).replace(
            "1. Do it. Done when: it shows.",
            "1. Do it. Done when: it shows.\n2. Second step without acceptance criterion.")
        self.write(missing_second)
        self.refuses("executable Build order required")

    def test_empty_field_does_not_borrow_next_line(self):
        text = todo_file([(1, "A", 0, "none", "--")]).replace(
            "**Test checkpoint:** `true` exits 0.",
            "**Test checkpoint:**\n> **Deferred:** `later` -> XREF: D00 T01 §1")
        self.write(text)
        self.refuses("missing Test checkpoint field")

    def test_missing_todo_heading_refuses(self):
        text = todo_file([(1, "A", 0, "none", "--")]).replace("# TODO-01 -- A\n\n", "")
        self.write(text)
        self.refuses("missing TODO heading")

    def test_section_zero_refuses(self):
        self.write(todo_file([(0, "Zero", 0, "none", "--")]))
        self.refuses("malformed implementation row")

    def test_waiting_needs_are_not_ready(self):
        self.write(todo_file([(1, "A", 0, "owner-decision, windows-host", "--")]))
        rows = tg.graph(self.root)
        self.assertEqual(tg.disposition(rows["D00 T01 §1"], rows), 4)

    def test_operator_needs_are_not_ready(self):
        self.write(todo_file([(1, "A", 99, "operator", "--")]))
        rows = tg.graph(self.root)
        self.assertEqual(tg.disposition(rows["D00 T01 §1"], rows), 4)

    def test_withdrawn_cloud_phase_98_refuses(self):
        # The phase list is closed: an unlisted phase refuses.
        self.write(todo_file([(1, "Cloud", 98, "none", "--")]))
        self.refuses("invalid Phase")

    def test_phase_outside_the_closed_list_refuses(self):
        self.write(todo_file([(1, "A", 50, "none", "--")]))
        self.refuses("invalid Phase")

    def plan(self, **keys):
        (self.root / "todo/plan.json").write_text(json.dumps(keys), encoding="utf-8")

    def test_a_project_lists_its_own_phase_numbers(self):
        # D03 T01 §1: a project's phases come from todo/plan.json's phase_list.
        self.write(todo_file([(1, "A", 12, "none", "--")]))
        self.plan(phase_list=[0, 12, 99])
        self.assertEqual([r.phase for r in tg.graph(self.root).values()], [12])
        self.plan(phase_list=[0, 3, 99])
        self.refuses("invalid Phase")

    def test_without_phase_list_the_default_is_0_to_7_and_99(self):
        self.write(todo_file([(1, "A", 7, "none", "--"), (2, "B", 99, "none", "--")]))
        self.assertEqual(sorted(r.phase for r in tg.graph(self.root).values()), [7, 99])
        self.write(todo_file([(1, "A", 8, "none", "--")]))
        self.refuses("invalid Phase")

    def test_a_phase_list_that_is_not_a_list_of_numbers_is_refused(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        for label, value in (("a string", "0,1"), ("an empty list", []), ("a duplicate", [0, 0]),
                             ("a negative number", [0, -1]), ("a boolean", [0, True]), ("past 999", [0, 1000]),
                             ("a number in a string", ["0"]), ("a fractional number", [0, 1.5])):
            with self.subTest(label):
                self.plan(phase_list=value)
                with self.assertRaises(tg.Refused) as ctx:
                    tg.graph(self.root)
                self.assertIn("todo/plan.json", str(ctx.exception))
                self.assertIn("phase_list", str(ctx.exception))

        self.plan(phase_list=[0, 999])
        self.assertEqual(len(tg.graph(self.root)), 1, "999, the top of the range, was refused")

    def test_phase_names_must_be_listed_phases(self):
        self.write(todo_file([(1, "A", 12, "none", "--")]))
        self.plan(phase_list=[0, 12, 99], phases={"12": "Twelve"})
        self.assertIn("### Phase 12: Twelve", tg.projection(self.root))
        self.plan(phase_list=[0, 12, 99], phases={"5": "Five"})  # 5 is a default phase this project leaves out
        self.refuses("unknown phase '5'")

    def test_the_manual_phase_is_last_for_dependencies_and_order_too(self):
        self.write(todo_file([(1, "Hundred", 100, "none", "--"), (2, "Manual", 99, "none", "§1")]))
        self.plan(phase_list=[0, 99, 100])
        rows = tg.graph(self.root)
        self.assertEqual([r.phase for r in tg.ordered(rows)], [100, 99])
        self.assertEqual(re.findall(r"^### Phase (\d+)", tg.projection(self.root), re.M), ["100", "99"])

    def test_the_plan_orders_phases_numerically_with_the_manual_phase_last(self):
        self.write(todo_file([(1, "A", 12, "none", "--"), (2, "B", 0, "none", "--"), (3, "C", 3, "none", "--"),
                              (4, "D", 150, "none", "--"), (5, "E", 99, "none", "--")]))
        self.plan(phase_list=[0, 12, 3, 99, 150])
        headings = re.findall(r"^### Phase (\d+)", tg.projection(self.root), re.M)
        self.assertEqual(headings, ["0", "3", "12", "150", "99"])
        self.assertEqual([r.phase for r in tg.ordered(tg.graph(self.root))], [0, 3, 12, 150, 99])

    def test_a_prerequisite_in_the_manual_phase_is_later_than_any_other(self):
        self.write(todo_file([(1, "Manual", 99, "none", "--"), (2, "After", 150, "none", "§1")]))
        self.plan(phase_list=[0, 99, 150])
        self.refuses("prerequisite in later phase")

    @staticmethod
    def items(text, count):
        """A todo_file text whose sections each hold count checklist items (count - 1 work items, then Commit)."""
        return text.replace("- [ ] Work.\n", "".join(f"- [ ] Work {i}.\n" for i in range(1, count)))

    def test_caps_that_cannot_be_read_are_refused(self):
        # D03 T01 §3: the size caps come from todo/plan.json, whole numbers within each cap's bounds.
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        for label, caps, said in (("caps not an object", [40], "caps must be an object"),
                                  ("caps as text", "40", "caps must be an object"),
                                  ("an unknown cap", {"widest": 40}, "caps names 'widest'"),
                                  ("a review cap", {"pass_cap": 45}, "caps names 'pass_cap'"),
                                  ("a boolean", {"items_per_section": True}, "caps items_per_section must be"),
                                  ("a fraction", {"items_per_section": 40.5}, "caps items_per_section must be"),
                                  ("a string", {"deliverable_len": "100"}, "caps deliverable_len must be"),
                                  *((f"{name} at {value}", {name: value}, f"caps {name} must be a whole number "
                                     f"from {low} to {high}")
                                    for name, (_, low, high) in tg.CAPS.items() for value in (low - 1, high + 1))):
            with self.subTest(label):
                self.plan(caps=caps)
                with self.assertRaises(tg.Refused) as ctx:
                    tg.graph(self.root)
                self.assertIn("todo/plan.json: " + said, str(ctx.exception))

    def test_each_cap_takes_its_bounds_and_a_cap_left_out_keeps_its_default(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        for end in (1, 2):
            caps = {name: bounds[end] for name, bounds in tg.CAPS.items()}
            self.plan(caps=caps)
            self.assertEqual(tg.plan_config(self.root)["caps"], caps)
            self.assertEqual(len(tg.graph(self.root)), 1)
        self.plan(caps={"items_per_section": 40})
        self.assertEqual(tg.plan_config(self.root)["caps"],
                         {"sections_per_file": 55, "items_per_section": 40, "deliverable_len": 88, "table_row": 120})
        (self.root / "todo/plan.json").unlink()
        self.assertEqual(tg.plan_config(self.root)["caps"], {name: d for name, (d, _, _) in tg.CAPS.items()})

    def test_items_per_section_is_read_from_the_plan(self):
        self.write(self.items(todo_file([(1, "A", 0, "none", "--")]), 40))
        self.refuses("2-30 items")
        self.plan(caps={"items_per_section": 39})
        self.refuses("2-39 items")
        self.plan(caps={"items_per_section": 40})
        self.assertEqual(len(tg.graph(self.root)), 1)
        self.write(self.items(todo_file([(1, "A", 0, "none", "--")]), 4))
        self.plan(caps={"items_per_section": 3})  # a lowered cap
        self.refuses("2-3 items")
        self.write(todo_file([(1, "A", 0, "none", "--")]))  # Work and Commit: the fewest a section holds
        self.plan(caps={"items_per_section": 2})
        self.assertEqual(len(tg.graph(self.root)), 1)

    def test_deliverable_len_is_read_from_the_plan_for_the_cell_and_the_heading(self):
        long = "D" * 100
        for label, text in (
                ("both", todo_file([(1, long, 0, "none", "--")])),
                ("the cell", todo_file([(1, "A", 0, "none", "--")], table_override=f"| 1 | §1 | {long} | -- | [ ] |")),
                ("the heading", todo_file([(1, long, 0, "none", "--")], table_override="| 1 | §1 | A | -- | [ ] |"))):
            with self.subTest(label):
                self.write(text)
                (self.root / "todo/plan.json").unlink(missing_ok=True)
                self.refuses("deliverable/title over 88 chars")
                self.plan(caps={"deliverable_len": 99})
                self.refuses("deliverable/title over 99 chars")
                self.plan(caps={"deliverable_len": 100})
                self.assertEqual(len(tg.graph(self.root)), 1)

    def test_sections_per_file_is_read_from_the_plan(self):
        self.write(todo_file([(n, f"S{n}", 0, "none", "--") for n in range(1, 61)]))
        self.refuses("over 55 sections")
        self.plan(caps={"sections_per_file": 59})
        self.refuses("over 59 sections")
        self.plan(caps={"sections_per_file": 60})
        self.assertEqual(len(tg.graph(self.root)), 60)

    def test_table_row_is_read_from_the_plan_and_a_longer_deliverable_needs_it(self):
        self.write(todo_file([(1, "D" * 100, 0, "none", "--")]))
        self.plan(caps={"deliverable_len": 100})
        with self.assertRaises(tg.Refused) as ctx:
            tg.projection(self.root)
        self.assertIn("> 120 chars", str(ctx.exception))
        self.plan(caps={"deliverable_len": 100, "table_row": 160})
        self.assertIn("D" * 100, tg.projection(self.root))

    def test_the_kit_guidance_names_the_configured_cap_wherever_it_states_a_default(self):
        # D03 T01 §3: the round and the completion review each found a guidance line still stating 88 or 30 as fixed.
        # Each default cap a line states has the todo/plan.json key that overrides it within 80 characters (a key
        # elsewhere on the line missed the completion's case); index Scope cells, which no cap governs, are exempt.
        kit = REPO / "kits/todo/templates"
        guidance = [kit / "todo/README.md", kit / "docs/todo-workflow.md"] + [
            kit / agent / "skills" / skill / "SKILL.md" for agent in (".claude", ".agents", ".codex")
            for skill in ("add-todo", "create-todo", "groom-plan")]
        rules = ((re.compile(r"(?:<= |most |under |over )`?88\b"), "deliverable_len"),
                 (re.compile(r"\b(?:max|to|most) 30\b"), "items_per_section"),
                 (re.compile(r"\b55 sections\b"), "sections_per_file"))
        stale = [f"{path.relative_to(kit)}:{n}: {m[0]!r} without {key}" for path in guidance
                 for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                 for pattern, key in rules for m in pattern.finditer(line)
                 if key not in line[max(0, m.start() - 80):m.end() + 80]
                 and "Scope" not in line[max(0, m.start() - 40):m.start()]]
        self.assertEqual(stale, [], "guidance states a default cap without naming its todo/plan.json key")

    # D03 T01 §4: the receipts folder comes from todo/plan.json (`layout.receipts`). Each value, and whether both kits'
    # readers take it: the graph's plan_config and the reviewer kit's scripts/review_layout.py.
    LAYOUTS = ((None, "docs/reviews"), ({}, "docs/reviews"), ({"receipts": "reviews"}, "reviews"),
               ({"receipts": "docs/kept/reviews"}, "docs/kept/reviews"), ({"receipts": "a_b.c-d"}, "a_b.c-d"),
               ({"receipts": ".claude/overnight/reviews"}, ".claude/overnight/reviews"),  # Impossible OS's own
               ({"receipts": "docs/./reviews"}, "layout receipts must be"), ({"receipts": ".."}, "layout receipts must be"),
               ([], "layout must be an object"), ("reviews", "layout must be an object"),
               ({"plan": "docs/plan.md"}, "docs/reviews"), ({"receipts": "reviews", "plan": "docs/plan.md"}, "reviews"),
               ({"other": 1}, "layout names 'other'"), ({"receipts": 3}, "layout receipts must be"),
               ({"receipts": ""}, "layout receipts must be"), ({"receipts": "/reviews"}, "layout receipts must be"),
               ({"receipts": "C:/reviews"}, "layout receipts must be"),
               ({"receipts": "docs\\reviews"}, "layout receipts must be"),
               ({"receipts": "docs/../reviews"}, "layout receipts must be"),
               ({"receipts": "./reviews"}, "layout receipts must be"), ({"receipts": "reviews/"}, "layout receipts must be"),
               ({"receipts": "my reviews"}, "layout receipts must be"),
               ({"root_index": "domains"}, "docs/reviews"), ({"receipts": "reviews", "root_index": "files"}, "reviews"))

    @staticmethod
    def review_layout():
        spec = importlib.util.spec_from_file_location("review_layout_under_test",
                                                      REPO / "kits/reviewer/templates/scripts/review_layout.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_the_receipts_folder_is_read_alike_by_the_graph_and_the_reviewer_kit(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        layout = self.review_layout()
        for value, expected in self.LAYOUTS:
            with self.subTest(layout=value):
                if value is None:
                    (self.root / "todo/plan.json").unlink(missing_ok=True)
                else:
                    self.plan(layout=value)
                if "/" in expected or "_" in expected or expected == "reviews":
                    self.assertEqual((tg.receipts_folder(self.root), layout.receipts_folder(self.root)),
                                     (expected, expected))
                    continue
                with self.assertRaises(tg.Refused) as graph:
                    tg.graph(self.root)
                with self.assertRaises(layout.LayoutError) as reviewer:
                    layout.receipts_folder(self.root)
                for ctx in (graph, reviewer):
                    self.assertIn("todo/plan.json: " + expected, str(ctx.exception))
                self.assertEqual(str(graph.exception), str(reviewer.exception), "the two kits say it alike")

    def test_a_dangling_plan_json_is_refused_alike_by_the_graph_and_the_reviewer_kit(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        (self.root / "todo/plan.json").unlink(missing_ok=True)
        try:
            os.symlink(self.root / "gone.json", self.root / "todo/plan.json")
        except OSError as exc:
            self.skipTest(f"no symlink here: {exc}")
        layout = self.review_layout()
        with self.assertRaises(tg.Refused) as graph:
            tg.graph(self.root)
        with self.assertRaises(layout.LayoutError) as reviewer:
            layout.receipts_folder(self.root)
        self.assertEqual(str(graph.exception), str(reviewer.exception))
        self.assertIn("todo/plan.json is not a readable file", str(graph.exception))

    # D03 T01 §11: `layout.root_index` "domains" lets the root index list each domain's INDEX.md instead of every file.
    def domains_tree(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]), index=False)
        self.write(todo_file([(1, "B", 0, "none", "--")], ident="beta", domain="01-engine"), domain="01-engine",
                   index=False)
        for domain, name in (("00-workspace", "TODO-01-a.md"), ("01-engine", "TODO-01-a.md")):
            (self.root / "todo" / domain / "INDEX.md").write_text(f"# Index\n- {name}\n", encoding="utf-8")
        (self.root / "todo/TODO-00-INDEX.md").write_text("# Index\n- 00-workspace/INDEX.md\n- 01-engine/INDEX.md\n",
                                                          encoding="utf-8")

    def test_a_root_index_of_domains_validates_under_domains(self):
        self.domains_tree()
        self.plan(layout={"root_index": "domains"})
        tg.graph(self.root)
        (self.root / "todo/TODO-00-INDEX.md").write_text("# Index\n- 00-workspace/INDEX.md\n", encoding="utf-8")
        self.refuses("missing from root index: 01-engine/INDEX.md")
        self.domains_tree()
        (self.root / "todo/01-engine/INDEX.md").write_text("# Index\n", encoding="utf-8")
        self.refuses("missing from domain index: 01-engine/TODO-01-a.md")

    def test_an_index_entry_counts_only_as_a_whole_path(self):
        self.domains_tree()
        self.plan(layout={"root_index": "domains"})
        root = self.root / "todo/TODO-00-INDEX.md"
        for listed, ok in (("[Workspace](./00-workspace/INDEX.md)", True), ("`00-workspace/INDEX.md`", True),
                           ("[Workspace](archive/00-workspace/INDEX.md)", False), ("x00-workspace/INDEX.md", False),
                           ("00-workspace/INDEX.mdx", False)):
            with self.subTest(listed):
                root.write_text(f"# Index\n- {listed}\n- 01-engine/INDEX.md\n", encoding="utf-8")
                if ok:
                    tg.graph(self.root)
                else:
                    self.refuses("missing from root index: 00-workspace/INDEX.md")
        self.plan(layout={"root_index": "files"})  # the same rule for a file entry
        root.write_text("# Index\n- archive/00-workspace/TODO-01-a.md\n- 01-engine/TODO-01-a.md\n", encoding="utf-8")
        self.refuses("missing from root index: 00-workspace/TODO-01-a.md")

    def test_the_key_and_not_its_presence_picks_the_rule(self):
        self.domains_tree()
        self.plan(layout={"root_index": "domains"})
        tg.graph(self.root)
        self.plan(layout={"root_index": "files"})
        self.refuses("missing from root index: 00-workspace/TODO-01-a.md")
        root = self.root / "todo/TODO-00-INDEX.md"
        root.write_text(root.read_text(encoding="utf-8") + "- 00-workspace/TODO-01-a.md\n- 01-engine/TODO-01-a.md\n",
                        encoding="utf-8")
        tg.graph(self.root)

    def test_root_index_takes_files_or_domains_only(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        for value in ("both", 1, None, ["domains"]):
            with self.subTest(value=value):
                self.plan(layout={"root_index": value})
                self.refuses("todo/plan.json: layout root_index must be files")

    def test_the_creating_and_closing_skills_follow_root_index(self):
        for agent in (".claude", ".agents", ".codex"):
            for skill, anchor in (("create-todo", "under Active TODOs in `todo/TODO-00-INDEX.md`"),
                                  ("process-todo-file", "Move its line in `todo/TODO-00-INDEX.md`")):
                text = (REPO / "kits/todo/templates" / agent / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
                at = text.index(anchor)
                self.assertIn("layout.root_index", text[at:at + 200], f"{agent} {skill}")

    def test_a_receipts_folder_linked_out_of_the_repository_is_refused_by_both_readers(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        link = self.root / "reviews"
        if os.name == "nt":
            import _winapi  # a junction needs no privilege on Windows
            _winapi.CreateJunction(outside.name, str(link))
        else:
            os.symlink(outside.name, link)
        # The tree's own cleanup unlinks the link without following it; this one covers a run that stops before.
        self.addCleanup(lambda: os.path.lexists(link) and (os.rmdir(link) if os.name == "nt" else link.unlink()))
        self.plan(layout={"receipts": "reviews"})
        self.refuses("todo/plan.json: layout receipts must be a folder inside the repository")
        layout = self.review_layout()
        with self.assertRaises(layout.LayoutError):
            layout.receipts_folder(self.root)

    def test_a_receipts_folder_linked_inside_the_repository_is_refused_too(self):
        # D03 T01 §4 round 1: a findings file is never read through a link (report_ok), so its folder is never reached
        # through one, even a link to the repository's own docs/reviews.
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        (self.root / "docs/reviews").mkdir(parents=True)
        link = self.root / "reviews"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(self.root / "docs/reviews"), str(link))
        else:
            os.symlink(self.root / "docs/reviews", link)
        self.addCleanup(lambda: os.path.lexists(link) and (os.rmdir(link) if os.name == "nt" else link.unlink()))
        for receipts in ("reviews", "reviews/sub"):
            with self.subTest(receipts=receipts):
                self.plan(layout={"receipts": receipts})
                self.refuses("layout receipts must be a folder inside the repository reached through no link")
                layout = self.review_layout()
                with self.assertRaises(layout.LayoutError) as ctx:
                    layout.receipts_folder(self.root)
                self.assertIn("reached through no link", str(ctx.exception))

    def test_a_section_s_receipt_and_findings_file_live_in_the_configured_folder(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        self.plan(layout={"receipts": "reviews"})
        self.assertEqual(tg.section_findings(self.root, "D00 T01 §1"), "reviews/00-workspace/D00-T01-s1.md")
        with self.assertRaises(tg.Refused) as ctx:
            tg.receipt_ok(self.root, "docs/reviews/d00-t01-s1.json", "D00 T01 §1", "0" * 40)
        self.assertIn("invalid receipt path", str(ctx.exception))
        with self.assertRaises(tg.Refused) as ctx:
            tg.report_ok(self.root, "docs/reviews/00-workspace/D00-T01-s1.md", "D00 T01 §1")
        self.assertIn("invalid review report path", str(ctx.exception))

    def test_the_kit_guidance_names_the_configured_plan_wherever_it_names_the_default(self):
        # D03 T01 §7: a mention of todo/implementation-plan.md names layout.plan within 80 characters. A skill's
        # frontmatter description is the trigger text agents match on, kept short; its body says the rest.
        kit = REPO / "kits/todo/templates"
        files = [p for p in kit.rglob("*.md") if "skills" in p.parts or p.name in ("todo-workflow.md", "README.md")]
        stale = [f"{path.relative_to(kit)}:{n}" for path in files
                 for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                 if not line.startswith("description:")
                 for m in re.finditer(r"implementation-plan\.md", line)
                 if "layout.plan" not in line[max(0, m.start() - 80):m.end() + 80]]
        self.assertEqual(stale, [], "guidance names the default plan path without layout.plan")

    def test_the_section_skills_write_the_configured_folder_in_their_commands(self):
        # D03 T01 §4: a command that writes docs/reviews/ starts a project's review outside its configured folder.
        kit = REPO / "kits/todo/templates"
        skills = [kit / agent / "skills" / skill / "SKILL.md" for agent in (".claude", ".agents", ".codex")
                  for skill in ("process-todo-section", "review-todo-section")]
        literal = [f"{path.relative_to(kit)}:{n}" for path in skills
                   for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                   if re.match(r"\s*python3? ", line) and "docs/reviews" in line]
        self.assertEqual(literal, [], "a command names docs/reviews/ instead of <receipts>/")
        for path in skills:
            self.assertIn("`<receipts>` being `layout.receipts` in `todo/plan.json`, `docs/reviews` by default",
                          path.read_text(encoding="utf-8"), f"{path.relative_to(kit)} never says what <receipts> is")

    # D03 T01 §8: given a faults list, graph records every refusal and goes on (validate --all).
    def faults(self):
        found = []
        tg.graph(self.root, faults=found)
        return [message for _, message in found]

    def test_every_fault_in_a_section_is_recorded_and_the_first_still_raises_without_the_list(self):
        self.write(todo_file([(1, "A", 42, "gpu", "--")]))
        self.assertEqual(self.faults(), ["invalid Phase: D00 T01 §1", "unknown/duplicate Needs (gpu): D00 T01 §1"])
        self.refuses("invalid Phase: D00 T01 §1")

    def test_a_section_under_an_unreadable_row_still_has_its_body_checked(self):
        # D03 T01 §5 (completion): Impossible OS's tables hid every section-level fault behind the row fault.
        text = todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "§1")]).replace(
            "| 1 | §1 | A | -- | [ ] |", "| ⭐ | 1 | A | -- | [ ] |").replace("**Phase:** 0\n", "", 1)
        self.write(text.replace("**Needs:** none", "**Needs:** gpu", 1) + "\n- -> XREF: D00 T01 §1\n")
        found = self.faults()
        self.assertIn("malformed implementation row: todo/00-workspace/TODO-01-a.md", found)
        self.assertIn("missing Phase field", found)
        self.assertIn("unknown/duplicate Needs (gpu): D00 T01 §1", found)
        # It is no node of the graph, and nothing that names it is a second fault.
        self.assertFalse([m for m in found if "unresolved" in m and "§1" in m], found)
        self.refuses("malformed implementation row")

    def test_a_rowless_sections_valid_stamp_is_paired_with_its_receipt(self):
        # D03 T01 §13 (plan review): a valid stamp under an unreadable row still needs and checks its receipt.
        self.git("commit", "-q", "--allow-empty", "-m", "base")
        sha = self.git("rev-parse", "HEAD")
        stamp = f"> **Verified:** 2026-11-13 | §1 | {sha}\n"
        receipt_line = "> **Review:** `docs/reviews/d00-t01-s1.json`\n"
        receipt = self.root / "docs/reviews/d00-t01-s1.json"
        receipt.parent.mkdir(parents=True, exist_ok=True)
        base = todo_file([(1, "A", 0, "none", "--")]).replace("| 1 | §1 | A | -- | [ ] |", "| x | 1 | A | -- | [x] |")
        base = base.replace("- [ ] ", "- [x] ")
        cases = {"no Review line": (stamp, None), "missing receipt": (stamp + receipt_line, None),
                 "unreadable receipt": (stamp + receipt_line, b"\xff\xfe"), "invalid receipt": (stamp + receipt_line, b"{}")}
        for name, (lines, data) in cases.items():
            with self.subTest(name):
                receipt.unlink(missing_ok=True)
                if data is not None:
                    receipt.write_bytes(data)
                self.write(base.replace("\n## Verification", "\n" + lines + "\n## Verification"))
                found = [m for m in self.faults() if "§1" in m and not m.startswith("malformed implementation row")]
                if name == "no Review line":
                    self.assertIn("stamp/receipt mismatch: D00 T01 §1", found)
                else:
                    self.assertTrue(found and not any(m.startswith(("invalid stamp", "stamp/receipt")) for m in found),
                                    found)  # the receipt itself was checked and refused

    def test_a_rowless_section_with_a_valid_body_is_no_node_of_the_graph(self):
        text = todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")]).replace(
            "| 1 | §1 | A | -- | [ ] |", "| ⭐ | 1 | A | -- | [ ] |")
        self.write(text)
        found, sections = [], None
        sections = tg.graph(self.root, faults=found)
        self.assertIn("malformed implementation row: todo/00-workspace/TODO-01-a.md", [m for _, m in found])
        self.assertNotIn("D00 T01 §1", sections)
        self.assertIn("D00 T01 §2", sections)

    def test_a_section_under_an_unreadable_row_has_its_own_stamp_checked(self):
        text = todo_file([(1, "A", 0, "none", "--")]).replace("| 1 | §1 | A | -- | [ ] |", "| x | 1 | A | -- | [x] |")
        self.write(text.replace("\n## Verification", "\n> **Verified:** 2026-11-13 | §1 | abc\n\n## Verification"))
        self.assertIn("invalid stamp: D00 T01 §1", self.faults())

    def test_a_section_under_bad_frontmatter_still_has_its_body_checked(self):
        # D03 T01 §5 (reconciliation): two Impossible OS files with a bad frontmatter line hid 42 sections.
        text = todo_file([(1, "A", 0, "none", "--")]).replace("status: active", "status: active\nnot a field line")
        self.write(text.replace("**Phase:** 0\n", "", 1).replace(
            "**Test checkpoint:** `true` exits 0.", "**Freeze check:** x\n\n**Test checkpoint:** `true` exits 0."))
        found = self.faults()
        self.assertIn("invalid or duplicate frontmatter: todo/00-workspace/TODO-01-a.md", found)
        self.assertIn("missing Phase field", found)
        # What the bad frontmatter would have said is not judged: no field, frozen or status fault follows from it.
        self.assertFalse([m for m in found if m.startswith(("frontmatter fields", "Freeze check", "file status"))], found)
        self.refuses("invalid or duplicate frontmatter")

    def test_a_section_in_a_file_with_no_table_still_has_its_body_checked(self):
        text = todo_file([(1, "A", 0, "none", "--")])
        table = text[text.index("## Implementation Order"):text.index("## 1.")]
        self.write(text.replace(table, "").replace("**Phase:** 0\n", "", 1))
        found = self.faults()
        self.assertIn("missing Implementation Order: todo/00-workspace/TODO-01-a.md", found)
        self.assertIn("missing Phase field", found)
        self.assertFalse([m for m in found if m.startswith(("invalid implementation order", "row/body"))], found)
        self.refuses("missing Implementation Order")

    # D03 T01 §12: one graph call reads each git answer and todo/plan.json once, and forgets them when it ends.
    def stamped_repo(self, sha, phase=0):
        """Two sections stamped on `sha` with receipts that fail their checks, committed: graph asks git about the
        stamp commit for each, and the faults are not empty."""
        rows = [(1, "A", phase, "none", "--"), (2, "B", 0, "none", "--")]
        text = todo_file(rows).replace("| [ ] |", "| [x] |").replace("- [ ] ", "- [x] ")
        for n in (1, 2):
            stamp = f"> **Verified:** 2026-11-13 | §{n} | {sha}\n> **Review:** `docs/reviews/d00-t01-s{n}.json`\n\n"
            text = text.replace(f"\n## {n + 1}." if n == 1 else "\n## Verification",
                                "\n" + stamp + (f"## {n + 1}." if n == 1 else "## Verification"), 1)
            receipt = self.root / f"docs/reviews/d00-t01-s{n}.json"
            receipt.parent.mkdir(parents=True, exist_ok=True)
            receipt.write_text("{}\n", encoding="utf-8")
        self.write(text.replace("status: active", "status: done"))
        self.git("add", "-A")
        self.git("commit", "-qm", "tree")

    def git(self, *args):
        if not (self.root / ".git").exists():
            for cmd in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "T"]):
                subprocess.run(["git", "-C", str(self.root), *cmd], check=True)
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True,
                              text=True).stdout.strip()

    def git_calls(self, fn):
        real, calls = subprocess.run, []

        def spy(argv, *a, **k):
            if argv[:1] == ["git"]:
                calls.append(tuple(argv[3:]))
            return real(argv, *a, **k)

        with mock.patch.object(tg.subprocess, "run", spy):
            result = fn()
        return result, calls

    def test_a_graph_call_asks_git_each_question_once_and_finds_the_same_faults(self):
        self.git("commit", "-q", "--allow-empty", "-m", "base")
        self.stamped_repo("0" * 40)  # a stamp commit that is in no history: each section's lookup fails
        cached, calls = self.git_calls(self.faults)
        with mock.patch.object(tg, "CACHE_RUNS", False):
            uncached, raw_calls = self.git_calls(self.faults)
        self.assertTrue(cached)
        self.assertEqual(cached, uncached)
        self.assertEqual(len(calls), len(set(calls)), calls)  # each distinct command once
        self.assertGreater(len(raw_calls), len(set(raw_calls)), raw_calls)  # the fixture does repeat them uncached
        with mock.patch.object(tg, "CACHE_RUNS", False):
            with self.assertRaises(tg.Refused) as plain:
                tg.graph(self.root)
        with self.assertRaises(tg.Refused) as fast:
            tg.graph(self.root)
        self.assertEqual(str(fast.exception), str(plain.exception))

    def test_plan_json_is_read_once_per_graph_call(self):
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")]))
        with mock.patch.object(tg, "_plan_config", wraps=tg._plan_config) as reads:
            tg.graph(self.root)
            tg.graph(self.root)
        self.assertEqual(reads.call_count, 2)

    def test_the_cache_ends_with_its_graph_call_whether_it_returns_or_raises(self):
        self.git("commit", "-q", "--allow-empty", "-m", "base")
        base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-qb", "side")
        self.git("commit", "-q", "--allow-empty", "-m", "later")
        later = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "-")
        self.git("reset", "-q", "--hard", base)
        self.stamped_repo(later, phase=12)
        before = self.faults()  # returned: the stamp commit is off the branch and phase 12 is unknown
        self.assertIn("invalid Phase: D00 T01 §1", before)
        self.assertTrue(any("not on this branch" in m for m in before), before)
        self.assertIsNone(tg._RUN_CACHE)
        self.git("merge", "-q", "--no-edit", "side")  # a new HEAD that holds the stamp commit
        (self.root / "todo/plan.json").write_text('{"phase_list": [0, 12]}\n', encoding="utf-8")
        after = self.faults()
        self.assertNotIn("invalid Phase: D00 T01 §1", after)
        self.assertFalse(any("not on this branch" in m for m in after), after)
        # After a call that raised, the next one reads a new commit and a new configuration fresh too.
        self.git("reset", "-q", "--hard", "HEAD~1")  # back to the tree commit: the stamp commit off the branch
        (self.root / "todo/plan.json").write_text('{"phase_list": [0, 12]}\n', encoding="utf-8")
        with self.assertRaises(tg.Refused) as first:
            tg.graph(self.root)
        self.assertIn("not on this branch", str(first.exception))
        self.assertIsNone(tg._RUN_CACHE)
        self.git("merge", "-q", "--no-edit", "side")
        (self.root / "todo/plan.json").write_text('{"phase_list": [0]}\n', encoding="utf-8")
        with self.assertRaises(tg.Refused) as second:
            tg.graph(self.root)
        self.assertEqual(str(second.exception), "invalid Phase: D00 T01 §1")  # the new plan.json, read fresh
        (self.root / "todo/plan.json").write_text('{"phase_list": [0, 12]}\n', encoding="utf-8")
        with self.assertRaises(tg.Refused) as third:
            tg.graph(self.root)
        self.assertNotIn("not on this branch", str(third.exception))  # the new HEAD, read fresh
        self.assertNotIn("invalid Phase", str(third.exception))

    def test_a_file_read_at_a_commit_answers_as_git_show_does(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        head = self.git("rev-parse", "HEAD")
        rel = "todo/00-workspace/TODO-01-a.md"
        tg._RUN_CACHE = cache = {"git": {}, "config": {}, "batch": {}, "history": {}}
        try:
            for spec in (f"{head}:{rel}", f"{head}:todo/missing.md", f"{head}:todo", "nope:x"):
                fast = tg._git(self.root, "show", spec)
                plain = subprocess.run(["git", "-C", str(self.root), "show", spec], capture_output=True)
                self.assertEqual((fast.returncode == 0, fast.stdout if fast.returncode == 0 else b""),
                                 (plain.returncode == 0, plain.stdout if plain.returncode == 0 else b""), spec)
            for older, newer, expected in ((head, head, 0), (head, "HEAD", 0), ("f" * 40, head, None)):
                answer = tg._git(self.root, "merge-base", "--is-ancestor", older, newer)
                real = subprocess.run(["git", "-C", str(self.root), "merge-base", "--is-ancestor", older, newer],
                                      capture_output=True)
                self.assertEqual(answer.returncode, real.returncode, (older, newer))
        finally:
            tg._RUN_CACHE = None
            tg._end_run(cache)
        self.assertTrue(all(e["proc"].poll() is not None for e in cache["batch"].values()), "a batch outlived its run")

    def fake_batch(self, stdout):
        """A stand-in for `git cat-file --batch` whose output is `stdout` (a file-like object)."""
        proc = mock.Mock()
        proc.stdin, proc.stdout = io.BytesIO(), stdout
        proc.wait.return_value = 0
        proc.kill.side_effect = getattr(stdout, "killed", None)  # killing a process ends its output
        return proc

    def batch_read(self, stdout, timeout=30.0):
        """_git's `show` through a fake batch process inside a run, and how long it took; then the real answer."""
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        spec = self.git("rev-parse", "HEAD") + ":todo/00-workspace/TODO-01-a.md"
        tg._RUN_CACHE = cache = {"git": {}, "config": {}, "batch": {}, "history": {}}
        real_popen = subprocess.Popen
        try:
            fakes = [self.fake_batch(stdout)]  # the batch process; git show itself (the fallback) runs for real
            started = time.monotonic()
            with mock.patch.object(tg.subprocess, "Popen", lambda *a, **k: fakes.pop() if fakes else real_popen(*a, **k)):
                answer = tg._git(self.root, "show", spec, timeout=timeout)
                took = time.monotonic() - started  # the read alone, not the fixture or the comparison
        finally:
            tg._RUN_CACHE = None
            tg._end_run(cache)
        plain = real_popen(["git", "-C", str(self.root), "show", spec], stdout=subprocess.PIPE).communicate()[0]
        return answer, plain, took, cache

    def test_a_batch_reply_shorter_than_announced_is_answered_by_git_itself(self):
        answer, plain, _, cache = self.batch_read(io.BytesIO(b"abc blob 100\nabc"))
        self.assertEqual((answer.returncode, answer.stdout), (0, plain))  # the real file, not a truncated one
        self.assertTrue(all(e["broken"] for e in cache["batch"].values()))

    def test_a_batch_reply_that_never_comes_is_bounded_by_the_timeout(self):
        gate = threading.Event()
        stalled = mock.Mock()
        stalled.readline.side_effect = lambda: (gate.wait(5), b"")[1]  # stalls past the timeout until killed
        stalled.killed = gate.set
        answer, plain, took, cache = self.batch_read(stalled, timeout=0.5)
        gate.set()
        self.assertEqual((answer.returncode, answer.stdout), (0, plain))
        self.assertLess(took, 4)
        self.assertTrue(all(e["broken"] for e in cache["batch"].values()))

    def test_a_repeated_stamp_or_freeze_field_is_recorded_not_raised(self):
        # D03 T01 §5 (completion): one duplicate Verified line in Impossible OS ended validate --all for the whole tree.
        text = todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")])
        twice = "> **Verified:** 2026-11-13 | §1 | x\n> **Verified:** 2026-11-14 | §1 | y\n\n## 2."
        self.write(text.replace("\n## 2.", "\n" + twice, 1).replace(
            "**Test checkpoint:** `true` exits 0.\n\n## Verification",
            "**Freeze check:** a\n**Freeze check:** b\n\n**Test checkpoint:** `true` exits 0.\n\n## Verification"))
        self.write(todo_file([(1, "C", 0, "gpu", "--")], ident="beta"), name="TODO-02-b.md")
        found = self.faults()
        self.assertIn("duplicate Verified field", found)
        self.assertIn("duplicate Freeze check field", found)
        self.assertIn("unknown/duplicate Needs (gpu): D00 T02 §1", found)
        self.refuses("duplicate Verified field")

    def test_faults_in_two_sections_of_one_file_and_in_another_file_are_all_recorded(self):
        self.write(todo_file([(1, "A", 42, "none", "--"), (2, "B", 0, "gpu", "--")]))
        self.write(todo_file([(1, "C", 0, "none", "--")], ident="beta").replace("**Surface:** no", "**Surface:** maybe"),
                   name="TODO-02-b.md")
        self.assertEqual(self.faults(), ["invalid Phase: D00 T01 §1", "unknown/duplicate Needs (gpu): D00 T01 §2",
                                         "Surface must be yes/no: D00 T02 §1"])

    def test_the_cross_file_checks_collect_too(self):
        self.write(todo_file([(1, "A", 0, "none", "§2"), (2, "B", 0, "none", "§1")],
                             inputs="- i -> XREF: D00 T09 §1"))  # a cycle, and an XREF to nothing
        self.write(todo_file([(1, "C", 0, "gpu", "--")], ident="beta"), name="TODO-02-b.md", index=False)
        found = self.faults()
        for expected in ("unresolved XREF target D00 T09 §1: todo/00-workspace/TODO-01-a.md",
                         "unknown/duplicate Needs (gpu): D00 T02 §1", "missing from domain index: 00-workspace/TODO-02-b.md",
                         "dependency cycle: D00 T01 §1"):
            self.assertIn(expected, found)

    def test_a_read_failure_and_bad_depends_on_are_recorded_with_their_path(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]).replace("status: active", 'status: active\ndepends_on: ["x"'))
        self.write(todo_file([(1, "B", 0, "none", "--")], ident="beta"), name="TODO-02-b.md")
        self.write(todo_file([(1, "C", 0, "gpu", "--")], ident="gamma"), name="TODO-03-c.md")
        real = tg.read_text
        unreadable = self.root / "todo/00-workspace/TODO-02-b.md"

        def read_text(path):
            if pathlib.Path(path) == unreadable:
                raise OSError(5, "Input/output error")
            return real(path)

        found = []
        with unittest.mock.patch.object(tg, "read_text", read_text):
            tg.graph(self.root, faults=found)
        where = [w for w, _ in found]
        self.assertIn("todo/00-workspace/TODO-01-a.md", where, "the malformed depends_on, by its path")
        self.assertIn("todo/00-workspace/TODO-02-b.md", where, "the unreadable file, by its path")
        self.assertIn(("D00 T03 §1", "unknown/duplicate Needs (gpu): D00 T03 §1"), found)

    def test_a_fault_that_only_follows_from_another_is_not_recorded(self):
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 42, "none", "--"), (3, "C", 0, "none", "§2")],
                             inputs="- i -> XREF: D00 T02 §1"))
        self.write(todo_file([(1, "D", 42, "none", "--")], ident="beta", inputs="- i -> XREF: D00 T01 §2"),
                   name="TODO-02-b.md")  # an active file whose only section cannot be read
        self.assertEqual(sorted(self.faults()), ["invalid Phase: D00 T01 §2", "invalid Phase: D00 T02 §1"])
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 42, "none", "--"), (3, "C", 0, "none", "§9")]))
        self.assertIn("unresolved dependency: D00 T01 §9", self.faults(), "a reference to nothing is still recorded")

    def test_an_unreadable_index_is_recorded_and_the_walk_still_runs(self):
        # D03 T01 §8 round 1: an index read outside attempt() ended the run.
        self.write(todo_file([(1, "A", 0, "gpu", "§9")]))
        real = tg.read_text
        index = self.root / "todo/00-workspace/INDEX.md"

        def read_text(path):
            if pathlib.Path(path) == index:
                raise OSError(5, "Input/output error")
            return real(path)

        found = []
        with unittest.mock.patch.object(tg, "read_text", read_text):
            tg.graph(self.root, faults=found)
        messages = [m for _, m in found]
        self.assertIn("todo/00-workspace/INDEX.md", [w for w, _ in found])
        self.assertIn("unknown/duplicate Needs (gpu): D00 T01 §1", messages)
        self.assertIn("unresolved dependency: D00 T01 §9", messages, "the dependency walk ran after the index")

    def test_a_failed_section_in_a_third_file_does_not_hide_a_one_sided_xref(self):
        # D03 T01 §8 round 1: only a backlink into the originating file may stand in for the missing one.
        self.write(todo_file([(1, "A", 0, "none", "--")], inputs="- i -> XREF: D00 T02 §1"))
        self.write(todo_file([(1, "B", 0, "none", "--")], ident="beta", inputs="- i -> XREF: D00 T03 §1"),
                   name="TODO-02-b.md")
        self.write(todo_file([(1, "C", 42, "none", "--")], ident="gamma", inputs="- i -> XREF: D00 T02 §1"),
                   name="TODO-03-c.md")
        self.assertIn("one-sided XREF D00 T02 §1 has no pointer back: todo/00-workspace/TODO-01-a.md", self.faults())

    def test_a_section_left_out_of_the_graph_still_has_its_deferrals_checked(self):
        # D03 T01 §8 round 1: a deferral needs no Phase.
        self.write(todo_file([(1, "A", 42, "none", "--")]).replace(
            "**Test checkpoint:**", "> **Deferred:** abandoned\n\n**Test checkpoint:**", 1))
        self.assertEqual(self.faults(), ["invalid Phase: D00 T01 §1", "Deferred without a resolving owner: D00 T01 §1"])

    def test_a_missing_frontmatter_field_hides_only_the_checks_that_read_it(self):
        # D03 T01 §8 completion: Needs need no title.
        self.write(todo_file([(1, "A", 0, "gpu", "--")]).replace('title: "TODO-01 -- A"\n', "", 1))
        self.assertEqual(self.faults(), ["frontmatter fields: todo/00-workspace/TODO-01-a.md",
                                         "unknown/duplicate Needs (gpu): D00 T01 §1"])

    def test_a_missing_index_hides_only_its_own_checks(self):
        # D03 T01 §8 completion: each index is read whatever became of the other.
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        (self.root / "todo/TODO-00-INDEX.md").unlink()
        (self.root / "todo/00-workspace/INDEX.md").write_text("# Index\n", encoding="utf-8")
        self.assertEqual(self.faults(), ["missing from domain index: 00-workspace/TODO-01-a.md",
                                         "missing todo/TODO-00-INDEX.md"])
        self.write(todo_file([(1, "A", 0, "none", "--")]))  # both indexes listed again
        (self.root / "todo/00-workspace/INDEX.md").unlink()
        root_index = self.root / "todo/TODO-00-INDEX.md"
        root_index.write_text("# Index\n", encoding="utf-8")
        self.assertEqual(self.faults(), ["missing domain index: todo/00-workspace/INDEX.md",
                                         "missing from root index: 00-workspace/TODO-01-a.md"])

    def test_faults_come_back_in_file_order_whichever_pass_found_them(self):
        # D03 T01 §8 completion: the dependency walk runs after every file is read, but its fault is the first file's.
        self.write(todo_file([(1, "A", 0, "none", "§9")]))
        self.write(todo_file([(1, "B", 0, "gpu", "--")], ident="beta"), name="TODO-02-b.md")
        self.assertEqual(self.faults(), ["unresolved dependency: D00 T01 §9", "unknown/duplicate Needs (gpu): D00 T02 §1"])

    def test_validate_all_prints_every_fault_and_exits_2(self):
        self.write(todo_file([(1, "A", 42, "gpu", "--")]))
        shutil.copytree(SCRIPTS, self.root / "scripts")
        run = subprocess.run([sys.executable, "-B", str(self.root / "scripts/todo-graph.py"), "validate", "--all"],
                             capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(run.returncode, 2, run.stdout + run.stderr)
        self.assertEqual(run.stdout.splitlines(), ["D00 T01 §1: invalid Phase: D00 T01 §1",
                                                   "D00 T01 §1: unknown/duplicate Needs (gpu): D00 T01 §1"])
        sdk = subprocess.run([sys.executable, "-B", str(REPO / "scripts/todo-graph.py"), "validate", "--all"],
                             capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.assertEqual(sdk.returncode, 0, sdk.stdout + sdk.stderr)
        self.assertRegex(sdk.stdout, r"^valid: \d+ sections")

    # D03 T01 §7: the plan path comes from todo/plan.json (`layout.plan`) and never lands on a file the plan does
    # not own.
    def test_a_plan_path_the_plan_does_not_own_is_refused_before_anything_is_written(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        (self.root / "docs").mkdir()
        notes = self.root / "docs/notes.md"
        notes.write_bytes(b"# Implementation plan\n\nHand notes under the plan's own heading.\n")
        for plan, said in (("todo/plan.json", "layout plan must be a .md file"), ("plan.txt", "layout plan must be"),
                           ("/plan.md", "layout plan must be"), ("C:/plan.md", "layout plan must be"),
                           ("docs/../plan.md", "layout plan must be"), ("todo/README.md", "does not own"),
                           ("TODO/readme.md", "does not own"), ("todo/00-workspace/plan.md", "does not own"),
                           ("docs/reviews/plan.md", "does not own"), ("docs/notes.md", "is not a generated plan")):
            with self.subTest(plan=plan):
                self.plan(layout={"plan": plan})
                before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
                with self.assertRaises(tg.Refused) as ctx:
                    tg.projections(self.root, sync=True)
                self.assertIn("todo/plan.json: layout plan", str(ctx.exception))
                self.assertIn(said, str(ctx.exception))
                self.assertEqual({p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}, before,
                                 "a refused plan path wrote something")

    def test_a_plan_path_on_or_above_the_receipts_folder_is_refused(self):
        # D03 T01 §7 round 1: a plan written where the receipts folder must be leaves no folder for the stamp.
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        for receipts, plan in (("docs/reviews.md", "docs/reviews.md"), ("docs/reviews.md/receipts", "docs/reviews.md")):
            with self.subTest(receipts=receipts, plan=plan):
                self.plan(layout={"receipts": receipts, "plan": plan})
                with self.assertRaises(tg.Refused) as ctx:
                    tg.projections(self.root, sync=True)
                self.assertIn("or the receipts folder, a file in it or a folder above it", str(ctx.exception))
                self.assertFalse((self.root / plan).exists(), "nothing was written")

    def test_a_title_of_more_than_one_line_is_refused(self):
        # D03 T01 §7 round 1: a title is the plan's heading, and a second line would push the generated notice down
        # past where a configured plan is recognised as the plan's own.
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        for title in ("One\nTwo", "One\r\nTwo"):
            with self.subTest(title=title):
                self.plan(title=title, layout={"plan": "docs/plan.md"})
                self.refuses("todo/plan.json: title must be one line of text")
        self.plan(title="One line", layout={"plan": "docs/plan.md"})
        tg.projections(self.root, sync=True)
        tg.projections(self.root, sync=True)  # its own output is recognised again

    def test_the_plan_is_written_and_checked_at_the_configured_path(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        self.plan(layout={"plan": "docs/plan.md"})
        tg.projections(self.root, sync=True)
        self.assertTrue((self.root / "docs/plan.md").is_file())
        self.assertFalse((self.root / tg.PLAN).exists(), "nothing at the default path")
        tg.projections(self.root)  # --check reads the configured path
        with open(self.root / "docs/plan.md", "a", encoding="utf-8") as handle:
            handle.write("a line plan --sync did not write\n")
        with self.assertRaises(tg.Refused) as ctx:
            tg.projections(self.root)
        self.assertIn("stale projection: docs/plan.md", str(ctx.exception))

    def test_an_owned_plan_regenerates_after_its_title_changes(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        self.plan(layout={"plan": "docs/plan.md"})
        tg.projections(self.root, sync=True)
        self.plan(layout={"plan": "docs/plan.md"}, title="Another title")
        tg.projections(self.root, sync=True)  # the notice, not the title, says the file is the plan's
        self.assertTrue((self.root / "docs/plan.md").read_text(encoding="utf-8").startswith("# Another title\n"))

    def test_without_a_plan_key_the_default_path_is_kept_as_before(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        (self.root / tg.PLAN).write_text("hand written\n", encoding="utf-8")  # the kit's own path, as before
        self.plan(layout={"receipts": "reviews"})
        self.assertEqual(tg.plan_file(self.root), tg.PLAN)
        tg.projections(self.root, sync=True)
        self.assertIn(tg.PLAN_NOTICE, (self.root / tg.PLAN).read_text(encoding="utf-8"))

    def test_a_project_names_its_own_needs_and_which_wait(self):
        # D03 T01 §2: Needs values and waiting Needs come from todo/plan.json.
        self.write(todo_file([(1, "A", 0, "gpu", "--"), (2, "B", 0, "owner-decision", "--")]))
        self.refuses("unknown/duplicate Needs (gpu)")
        self.plan(needs=["gpu", "owner-decision"], waiting=["gpu"])
        rows = tg.graph(self.root)
        self.assertEqual({ref: tg.disposition(r, rows) for ref, r in rows.items()},
                         {"D00 T01 §1": 4, "D00 T01 §2": 0}, "gpu waits and owner-decision does not, by this plan")
        self.plan(needs=["owner-decision"])
        self.refuses("unknown/duplicate Needs (gpu)")

    def test_needs_and_waiting_that_cannot_be_read_are_refused(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        for label, keys, said in (("needs not a list", {"needs": "gpu"}, "needs must be a list"),
                                  ("a malformed name", {"needs": ["GPU"]}, "needs must be a list"),
                                  ("a duplicate", {"needs": ["gpu", "gpu"]}, "needs must be a list"),
                                  ("the reserved none", {"needs": ["none"]}, "needs may not name none"),
                                  ("none waiting", {"needs": ["gpu"], "waiting": ["none"]}, "waiting may not name none"),
                                  ("waiting outside needs", {"needs": ["gpu"], "waiting": ["operator"]},
                                   "waiting names operator, which needs does not")):
            with self.subTest(label):
                self.plan(**keys)
                with self.assertRaises(tg.Refused) as ctx:
                    tg.graph(self.root)
                self.assertIn("todo/plan.json", str(ctx.exception))
                self.assertIn(said, str(ctx.exception))

    def test_needs_without_waiting_keeps_the_kits_waiting_needs_it_lists(self):
        self.write(todo_file([(1, "A", 0, "gpu", "--"), (2, "B", 0, "operator", "--")]))
        self.plan(needs=["gpu", "operator"])
        rows = tg.graph(self.root)
        self.assertEqual({ref: tg.disposition(r, rows) for ref, r in rows.items()},
                         {"D00 T01 §1": 0, "D00 T01 §2": 4})

    def test_without_needs_keys_the_defaults_hold(self):
        self.write(todo_file([(1, "A", 0, "owner-decision", "--"), (2, "B", 0, "attended", "--")]))
        rows = tg.graph(self.root)
        self.assertEqual({ref: tg.disposition(r, rows) for ref, r in rows.items()},
                         {"D00 T01 §1": 4, "D00 T01 §2": 0})

    def test_draft_file_is_not_ready(self):
        self.write(todo_file([(1, "A", 0, "none", "--")], status="draft"))
        rows = tg.graph(self.root)
        self.assertEqual(tg.disposition(rows["D00 T01 §1"], rows), 4)

    def test_file_dependency_reaches_every_section(self):
        self.write(todo_file([(1, "A", 0, "none", "--")], ident="first"))
        self.write(todo_file([(1, "B", 1, "none", "--"), (2, "C", 1, "none", "--")],
                             ident="second", depends_on=["first"]), name="TODO-02-b.md")
        rows = tg.graph(self.root)
        self.assertEqual(rows["D00 T02 §2"].depends, ["D00 T01 §1"])

    def test_checked_row_without_stamp_refuses(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]).replace("| [ ] |", "| [x] |"))
        self.refuses("checkbox/stamp/receipt mismatch")

    def test_missing_from_index_refuses(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]), index=False)
        (self.root / "todo/TODO-00-INDEX.md").write_text("# Index\n", encoding="utf-8")
        (self.root / "todo/00-workspace/INDEX.md").write_text("# Index\n", encoding="utf-8")
        self.refuses("missing from domain index")

    def test_root_index_requires_domain_qualified_entry(self):
        self.write(todo_file([(1, "A", 0, "none", "--")], ident="first"))
        self.write(todo_file([(1, "B", 1, "none", "--")], ident="second", domain="01-engine"),
                   name="TODO-01-a.md", domain="01-engine", index=False)
        (self.root / "todo/01-engine/INDEX.md").write_text("# Index\n- TODO-01-a.md\n", encoding="utf-8")
        self.refuses("missing from root index: 01-engine/TODO-01-a.md")

    def test_adjacency_missing_key_refuses(self):
        text = todo_file([(1, "A", 0, "none", "--")]).replace(
            "reverse=not-applicable (fixture)", "reverse=not-applicable")
        self.write(text)
        self.refuses("adjacency entry malformed")

    def test_adjacency_blanket_form_is_valid(self):
        text = todo_file([(1, "A", 0, "none", "--")]).replace(
            ADJACENCY, "**Adjacency:** all=not-applicable (fixture with no record of its own)")
        self.write(text)
        self.assertEqual(len(tg.graph(self.root)), 1)

    def test_adjacency_blanket_reason_may_contain_semicolons(self):
        text = todo_file([(1, "A", 0, "none", "--")]).replace(
            ADJACENCY, "**Adjacency:** all=not-applicable (tooling over files; its records are the "
                       "files themselves, owned by their own sections)")
        self.write(text)
        self.assertEqual(len(tg.graph(self.root)), 1)

    def test_one_sided_xref_refuses(self):
        self.write(todo_file([(1, "A", 0, "none", "--")], ident="first"))
        self.write(todo_file([(1, "B", 0, "none", "--")], ident="second",
                             inputs="- -> XREF: D00 T01 §1 -- consumes it"), name="TODO-02-b.md")
        self.refuses("one-sided XREF")

    def test_reciprocal_xref_is_valid(self):
        self.write(todo_file([(1, "A", 0, "none", "--")], ident="first",
                             inputs="- -> XREF: D00 T02 §1 -- feeds it"))
        self.write(todo_file([(1, "B", 0, "none", "--")], ident="second",
                             inputs="- -> XREF: D00 T01 §1 -- consumes it"), name="TODO-02-b.md")
        self.assertEqual(len(tg.graph(self.root)), 2)

    def test_surface_yes_without_fidelity_refuses(self):
        text = todo_file([(1, "A", 0, "none", "--")]).replace("**Surface:** no", "**Surface:** yes")
        self.write(text)
        self.refuses("missing Fidelity field")

    def test_freeze_check_without_frozen_refuses(self):
        text = todo_file([(1, "A", 0, "none", "--")]).replace(
            "**Test checkpoint:**", "**Freeze check:** fixtures hold.\n\n**Test checkpoint:**")
        self.write(text)
        self.refuses("Freeze check must match frozen")

    def test_deferral_without_owner_refuses(self):
        text = todo_file([(1, "A", 0, "none", "--")]).replace(
            "**Test checkpoint:**", "> **Deferred:** later, somehow\n\n**Test checkpoint:**")
        self.write(text)
        self.refuses("without a resolving owner")

    def test_max_sections_per_file_refuses(self):
        rows = [(n, f"S{n}", 0, "none", "--") for n in range(1, 57)]
        self.write(todo_file(rows))
        self.refuses("over 55 sections")

    def test_max_items_per_section_refuses(self):
        many = "\n".join(f"- [ ] Item {i}." for i in range(1, 31))
        text = todo_file([(1, "A", 0, "none", "--")]).replace("- [ ] Work.", many)
        self.write(text)
        self.refuses("2-30 items")

    def test_deliverable_or_title_over_max_len_refuses(self):
        self.write(todo_file([(1, "X" * 89, 0, "none", "--")]))
        self.refuses("deliverable/title over 88 chars (wraps raw md table): D00 T01 §1")
        # The limit is the title's, which the table shows; the "## N. " prefix appears in no table.
        self.write(todo_file([(1, "X" * 88, 0, "none", "--")]))
        tg.graph(self.root)

    def test_superseded_without_successor_refuses(self):
        self.write(todo_file([(1, "A", 0, "none", "--")], status="superseded"))
        self.refuses("superseded TODO must name its successor")

    def test_projection_check_detects_drift(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        tg.projections(self.root, sync=True)
        tg.projections(self.root)
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        path.write_text(path.read_text(encoding="utf-8").replace("**Phase:** 0", "**Phase:** 2"),
                        encoding="utf-8")
        with self.assertRaises(tg.Refused):
            tg.projections(self.root)

    def test_resolve_accepts_windows_and_posix_paths_and_plan_rows(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        rows = tg.graph(self.root)
        for query in (
            "D00 T01 §1",
            "| [ ] | D00 T01 §1 | A | none | 2 |",
            "todo/00-workspace/TODO-01-a.md §1",
            r"C:\work\Project\todo\00-workspace\TODO-01-a.md §1",
        ):
            self.assertEqual(tg.extract_ref(query, rows), ("D00 T01 §1", 0))
        self.assertEqual(tg.extract_ref(r"C:\work\Project\todo\00-workspace\TODO-01-a.md §9", rows),
                         ("D00 T01 §9", 1))
        self.assertEqual(tg.extract_ref("no reference here", rows), (None, 2))

    def test_deep_dependency_chain_validates_without_recursion_error(self):
        for file_num in range(1, 21):
            rows = []
            for sec_num in range(1, 56):
                if file_num == 20 and sec_num == 55:
                    dep = "--"
                elif sec_num < 55:
                    dep = f"D00 T{file_num:02d} §{sec_num + 1}"
                else:
                    dep = f"D00 T{file_num + 1:02d} §1"
                rows.append((sec_num, f"S{sec_num}", 0, "none", dep))
            self.write(todo_file(rows, ident=f"file-{file_num:02d}"),
                       name=f"TODO-{file_num:02d}-chain.md")
        parsed = tg.graph(self.root)
        self.assertEqual(len(parsed), 1100)
        ordered_refs = [r.ref for r in tg.ordered(parsed)]
        self.assertEqual(len(ordered_refs), 1100)
        self.assertEqual(ordered_refs[0], "D00 T20 §55")
        self.assertEqual(ordered_refs[-1], "D00 T01 §1")


# The stamp tests build a git repository per test and make real commits: minutes, not seconds. They run in the full
# suite (CONCLAVE_FULL_TESTS=1), which is for a change to the stamp, the dispatcher or the pin loader and for a
# release. The quick suite still stamps a section end to end in tests/test_three_pass_install.py.
slow = unittest.skipUnless(os.environ.get("CONCLAVE_FULL_TESTS"), "slow: set CONCLAVE_FULL_TESTS=1 for the full suite")


@slow
class Stamp(Tree):
    def setUp(self):
        super().setUp()
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "owner-decision", "--")]).replace(
            "**Test checkpoint:**", STARTED + "**Test checkpoint:**", 1))
        report_path = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("# Review findings\n\n" + envelope(1), encoding="utf-8")
        (self.root / ".conclave").mkdir()
        (self.root / tg.PIN).write_text(self.PIN_TEXT, encoding="utf-8")
        for args in (["init", "-q"], ["config", "user.email", "t@example.com"],
                     ["config", "user.name", "T"], ["add", "-A"], ["commit", "-qm", "x"]):
            subprocess.run(["git", "-C", str(self.root), *args], check=True)
        self.sha = self.head()
        self.start = self.sha  # the commit that records §1's Started line: the build began here
        self.reviews = [{"round": 1, "report": "docs/reviews/00-workspace/D00-T01-s1.md",
                         "verdict": "clean"}]
        self.write_completion()
        self.write_plan()

    COMPLETION = "docs/reviews/00-workspace/D00-T01-s1-completion.md"
    PLAN = "docs/reviews/00-workspace/D00-T01-s1.md"  # the section's own findings file, beside its rounds
    PIN_TEXT = UNIFORM_PIN  # the pin the first commit holds; ThreePassStamp commits a three-pass one there

    @staticmethod
    def only(text, plans):
        """The findings file text with only its plan reviews (plans) or with every record but them, header kept."""
        head, *records = re.split(r"(?m)^(?=## (?:Round |Plan review))", text)
        return head + "".join(r for r in records if r.startswith("## Plan review") == plans)

    def head(self):
        return subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"],
                              capture_output=True, text=True).stdout.strip()

    def commit(self, message="more"):
        for args in (["add", "-A"], ["commit", "-q", "--allow-empty", "-m", message]):
            subprocess.run(["git", "-C", str(self.root), *args], check=True)
        return self.head()

    def write_plan(self, review="1. Controls: all present.\n\nHIGHEST: none\n\nPLAN: complete\n\nOVERALL: approve",
                   reviewer="astra", cli="codex", writer="claude", effort="medium", lenses=("plan",), candidate=None,
                   path=None, keep=False, writer_model="claude-opus-4-6"):
        """A plan review as scripts/review-dispatch.py --kind plan records it (keep: after the attempts already there;
        otherwise the earlier plan reviews are dropped and the file's rounds stay)."""
        target = self.root / (path or self.PLAN)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not keep and target.exists():
            target.write_bytes(self.only(target.read_bytes().decode("utf-8"), plans=False).encode("utf-8"))
        result = {"writer": writer, "writer_model": writer_model, "reviewer": reviewer, "model": "m", "cli": cli,
                  "effort": effort, "lenses": list(lenses),
                  "failover": [] if reviewer else [{"reviewer": "astra", "reason": "exited 3"}],
                  "review": review if reviewer else None}
        tg.review_dispatch().record_completion(target, result, "2026-10-22T00:00:00Z", candidate or self.start,
                                               kind="plan")

    def write_completion(self, review="1. Open file: present.\n\nCOMPLETION: complete", notes="", reviewer="sol",
                         candidate=None, path=None, effort="medium", keep=False, writer_model="claude-opus-4-6"):
        """A completion review as scripts/review-dispatch.py --kind completion records it, then the writer's notes."""
        target = self.root / (path or self.COMPLETION)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not keep:
            target.unlink(missing_ok=True)
        result = {"writer": "claude", "writer_model": writer_model, "reviewer": reviewer, "model": "gpt-6.1-sol",
                  "cli": "codex", "effort": effort,
                  "failover": [] if reviewer else [{"reviewer": "sol", "reason": "exited 3"}],
                  "review": review if reviewer else None}
        tg.review_dispatch().record_completion(target, result, "2026-10-23T00:00:00Z", candidate or self.sha)
        if notes:
            with open(target, "a", encoding="utf-8", newline="") as handle:
                handle.write("\n" + notes + "\n")

    def ensure_plan(self, ref="D00 T01 §1"):
        """The returned plan review back in the section's own findings file when a test rewrote that file for its
        rounds (or never wrote it), as the real file carries it beside them. A file holding any plan attempt, or one
        the dispatcher cannot read, is left as the test wrote it. Returns the file."""
        report = tg.section_findings(self.root, ref)
        target = self.root / report
        plans = tg.review_dispatch().read_plans(target.read_bytes().decode("utf-8")) if target.exists() else []
        if plans == []:
            self.write_plan(path=report, keep=True)
        return report

    def stamp(self, *args, completion=None, plan=None, **kwargs):
        """tg.stamp on this tree, with a clean completion review and the section's own plan review unless the test
        names others (see ensure_plan)."""
        if plan is None:
            plan = self.ensure_plan(args[0])
        return tg.stamp(self.root, *args, completion=completion or {"report": self.COMPLETION, "verdict": "complete"},
                        plan=plan, **kwargs)

    def test_the_receipt_check_runs_under_the_governing_pins_same_family(self):
        opted = self.PIN_TEXT.replace("schema_version = 1\n", 'schema_version = 1\nsame_family = ["codex"]\n', 1) \
            .replace('claude = ["astra"]\n', 'claude = ["astra"]\ncodex = ["astra"]\n', 1)
        self.assertNotEqual(opted, self.PIN_TEXT)
        self.assertEqual(tg.governing_same_family(self.root, {}, self.sha), ())
        (self.root / tg.PIN).write_text(opted, encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "commit", "-qam", "opt in"], check=True)
        opted_sha = self.head()
        self.assertEqual(tg.governing_same_family(self.root, {}, opted_sha), ("codex",))
        # The receipt's schedule_sha names the governing commit, whatever the stamped commit or working tree holds.
        self.assertEqual(tg.governing_same_family(self.root, {"schedule_sha": self.sha}, opted_sha), ())
        self.assertEqual(tg.governing_same_family(self.root, {"schedule_sha": opted_sha}, self.sha), ("codex",))
        for bad in ("HEAD", "--output=x", None, "0" * 40):
            self.assertEqual(tg.governing_same_family(self.root, {"schedule_sha": bad} if bad else {}, bad), ())
        entry = {"reviewer": "astra", "writer": "codex", "cli": "codex", "review": "ok\nOVERALL: approve"}
        seen = []
        real = tg._receipt_data_ok
        tg._receipt_data_ok = lambda *a: seen.append(tg.review_dispatch().returned_review(entry))
        try:
            tg.receipt_data_ok({"schedule_sha": opted_sha}, "ref", self.sha, root=self.root)
            tg.receipt_data_ok({"schedule_sha": self.sha}, "ref", opted_sha, root=self.root)
        finally:
            tg._receipt_data_ok = real
        self.assertEqual(seen, [True, False])

    def test_a_kept_chain_is_refused_as_plan_or_completion_under_a_rotation_pin(self):
        # D00 T01 §9: a section's earlier chain, kept as -chain<k>.md by replan, is closed.
        self.tick_work()
        plan = self.ensure_plan("D00 T01 §1")
        chain_plan = plan.replace(".md", "-chain1.md")
        shutil.copyfile(self.root / plan, self.root / chain_plan)
        chain_completion = self.COMPLETION.replace("-completion.md", "-chain1.md")
        shutil.copyfile(self.root / self.COMPLETION, self.root / chain_completion)
        chain_review = self.reviews[0]["report"].replace(".md", "-chain1.md")
        shutil.copyfile(self.root / self.reviews[0]["report"], self.root / chain_review)
        chain_reviews = [{**self.reviews[0], "report": chain_review}, *self.reviews[1:]]
        for label, reviews, kwargs in (
                ("plan", self.reviews, {"plan": chain_plan}),
                ("completion", self.reviews, {"completion": {"report": chain_completion, "verdict": "complete"}}),
                ("review", chain_reviews, {})):
            with self.subTest(label):
                with self.assertRaises(tg.Refused) as ctx:
                    self.stamp("D00 T01 §1", self.sha, reviews, ["true -> ok"], "2026-10-23", **kwargs)
                self.assertIn("is a kept earlier review chain", str(ctx.exception))
        self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-23")  # the own files stamp

    def completion_refuses(self, completion, fragment):
        before = self.snapshot()
        with self.assertRaises(tg.Refused) as ctx:
            self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-23", completion=completion)
        self.assertIn(fragment, str(ctx.exception))
        self.assertEqual(self.snapshot(), before, "a refused stamp wrote something")

    def test_a_stamp_without_a_completion_review_refuses(self):
        self.tick_work()
        before = self.snapshot()
        with self.assertRaises(tg.Refused) as ctx:
            tg.stamp(self.root, "D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-23")
        self.assertIn("--completion '<findings file>:<complete|completed|filed|reconciled|capped>' is required",
                      str(ctx.exception))
        self.assertEqual(self.snapshot(), before)

    def test_an_unknown_completion_verdict_refuses(self):
        self.tick_work()
        for verdict in ("done", "gaps", "Complete", ""):
            with self.subTest(verdict=verdict):
                self.completion_refuses({"report": self.COMPLETION, "verdict": verdict},
                                        "--completion verdict must be one of complete, completed, filed")

    def test_a_findings_file_without_a_completion_review_refuses(self):
        self.tick_work()
        self.completion_refuses({"report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "complete"},
                                "holds no ## Completion review")
        self.completion_refuses({"report": "docs/reviews/00-workspace/none.md", "verdict": "complete"},
                                "missing or empty review report")
        self.completion_refuses({"report": "../outside.md", "verdict": "complete"}, "invalid review report path")

    def test_a_completion_pass_that_returned_no_review_refuses(self):
        self.tick_work()
        self.write_completion(reviewer=None)
        self.completion_refuses({"report": self.COMPLETION, "verdict": "complete"},
                                "must hold exactly one completion review returned by another model family")
        self.write_completion(review="1. Open file: present.\n\nCOMPLETION: unsure")
        self.completion_refuses({"report": self.COMPLETION, "verdict": "complete"},
                                "must hold exactly one completion review returned by another model family")

    def test_the_completion_verdict_must_match_the_review(self):
        self.tick_work()
        self.write_completion(review="1. Ctrl+O: missing-in-scope.\n\nCOMPLETION: gaps")
        self.completion_refuses({"report": self.COMPLETION, "verdict": "complete"},
                                "completion verdict complete needs a review ending COMPLETION: complete")
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-23",
                             completion={"report": self.COMPLETION, "verdict": "completed"})
        data = json.loads((self.root / receipt).read_text(encoding="utf-8"))
        self.assertEqual(data["completion"], {"report": self.COMPLETION, "verdict": "completed", "candidate": self.sha,
                                              "reviewer": "sol", "model": "gpt-6.1-sol", "filed": [],
                                              "writer_model": "claude-opus-4-6"})
        self.assertEqual(tg.review_rounds(self.root)["sections"][0]["completion"], "completed")

    def test_query_sequence_prints_the_chain_and_the_filing_coupling(self):
        # D03 T01 §15: the CLI on a valid tree whose stamped section filed another, and a missing receipt refusing.
        self.tick_work()
        self.write_completion(review="1. Recent files: missing-out-of-scope.\n\nCOMPLETION: gaps",
                              notes="- Filed: D00 T01 §2 (gap 1, recent files) because out of scope for this section")
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-23",
                             completion={"report": self.COMPLETION, "verdict": "filed"})
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(tg.DISPATCHER.parent, self.root / "scripts", dirs_exist_ok=True,  # the reviewer kit beside it
                        ignore=shutil.ignore_patterns("__pycache__", "tests"))
        cli = [sys.executable, str(self.root / "scripts/todo-graph.py"), "query", "sequence"]
        result = subprocess.run(cli, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout.decode("utf-8")),
                         {"chain": ["D00 T01 §2"],
                          "couplings": [{"filer": "D00 T01 §1", "filed": "D00 T01 §2", "state": "blocked"}]})
        (self.root / receipt).unlink()
        result = subprocess.run(cli, capture_output=True)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn(b"receipt", result.stderr)

    def test_a_reopened_adopted_section_stamps_through_the_kit(self):
        # D03 T01 §9: adopted, reopened by unstamp, then stamped the kit's way with a fresh receipt.
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        text = path.read_text(encoding="utf-8").replace("| 1 | §1 | A | -- | [ ] |", "| 1 | §1 | A | -- | [x] |")
        text = text.replace("- [ ] Work.", "- [x] Work.", 1).replace("- [ ] Commit: `x: a`", "- [x] Commit: `x: a`")
        path.write_text(text.replace("\n## 2.", f"\n> **Verified:** 2026-09-28 | commit `{self.sha[:10]}` | ok\n\n## 2.", 1),
                        encoding="utf-8")
        self.commit("stamped under the project's own tooling")
        self.assertEqual([r for r, _ in tg.adopt_stamps(self.root)], ["D00 T01 §1"])
        self.assertTrue(tg.graph(self.root)["D00 T01 §1"].done)
        tg.unstamp(self.root, "D00 T01 §1", "reopened to take the kit's stamp", "2026-11-14")
        self.assertFalse(tg.graph(self.root)["D00 T01 §1"].done)
        sha = self.commit("reopened")
        self.write_completion(candidate=sha)
        receipt = self.stamp("D00 T01 §1", sha, self.reviews, ["true -> ok"], "2026-11-15")
        self.assertTrue((self.root / receipt).is_file())
        self.assertTrue(tg.graph(self.root)["D00 T01 §1"].done)

    def test_a_stamped_section_resolves_as_verified_under_have(self):
        # D03 T01 §10 (completion): --have changes nothing for a stamped row, whatever the session lacks.
        self.tick_work()
        self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-23")
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(tg.DISPATCHER.parent, self.root / "scripts", dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "tests"))
        for have in ("", "auto", "windows-host"):
            with self.subTest(have=have):
                result = subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), "resolve",
                                         "D00 T01 §1", "--have", have], capture_output=True)
                self.assertEqual(result.returncode, 3, result.stderr)

    def test_filed_gaps_must_be_listed_and_must_resolve(self):
        self.tick_work()
        gaps = "1. Recent files: missing-out-of-scope.\n\nCOMPLETION: gaps"
        filed = {"report": self.COMPLETION, "verdict": "filed"}
        self.write_completion(review=gaps)
        self.completion_refuses(filed, "completion verdict filed needs each filed section listed")
        self.write_completion(review=gaps, notes="- Filed: D00 T09 §1 (gap 1, recent files) because out of scope for this section")
        self.completion_refuses(filed, "completion gap filed as D00 T09 §1, which does not resolve")
        self.write_completion(review=gaps, notes="- Filed: D00 T01 §1 (gap 1, itself) because out of scope for this section")
        self.completion_refuses(filed, "cannot file a completion gap to itself")
        self.write_completion(review=gaps, notes="- Filed: D00 T01 §2 (gap 1, recent files) because out of scope for this section")
        self.completion_refuses({"report": self.COMPLETION, "verdict": "completed"},
                                "and only filed lists any")
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-23", completion=filed)
        data = json.loads((self.root / receipt).read_text(encoding="utf-8"))
        self.assertEqual((data["completion"]["verdict"], data["completion"]["filed"]), ("filed", ["D00 T01 §2"]))
        tg.graph(self.root)

    def test_a_filed_section_that_stops_resolving_refuses(self):
        other = self.root / "todo/00-workspace/TODO-02-b.md"
        other.write_text(todo_file([(1, "Recent files", 0, "none", "--")], ident="bravo"), encoding="utf-8")
        self.index("TODO-02-b.md")
        self.tick_work()
        self.write_completion(review="1. Recent files: missing-out-of-scope.\n\nCOMPLETION: gaps",
                              notes="- Filed: D00 T02 §1 (gap 1, recent files) because out of scope for this section")
        self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-23",
                   completion={"report": self.COMPLETION, "verdict": "filed"})
        other.unlink()
        self.refuses("completion gap filed as D00 T02 §1, which does not resolve: D00 T01 §1")

    def test_the_completion_candidate_is_the_stamped_commit_or_before_it(self):
        self.tick_work()
        subprocess.run(["git", "-C", str(self.root), "commit", "-q", "--allow-empty", "-m", "later"], check=True)
        later = subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"], capture_output=True,
                               text=True).stdout.strip()
        self.write_completion(candidate=later)
        self.completion_refuses({"report": self.COMPLETION, "verdict": "complete"},
                                "is not the stamped commit or an ancestor of it")
        self.write_completion(candidate="f" * 40)
        self.completion_refuses({"report": self.COMPLETION, "verdict": "complete"}, "not a commit")

    def test_a_receipt_records_the_completion_review_and_edits_refuse(self):
        self.tick_work()
        receipt = self.root / self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-23")
        data = json.loads(receipt.read_text(encoding="utf-8"))
        self.assertEqual(data["completion"]["verdict"], "complete")
        for key, value in (("verdict", "completed"), ("filed", ["D00 T01 §2"]), ("reviewer", "astra")):
            with self.subTest(key=key):
                edited = json.loads(json.dumps(data))
                edited["completion"][key] = value
                receipt.write_text(json.dumps(edited), encoding="utf-8")
                with self.assertRaises(tg.Refused):
                    tg.graph(self.root)
        receipt.write_text(json.dumps(data), encoding="utf-8")
        tg.graph(self.root)
        # An edit inside the recorded completion review breaks its digest, so the receipt no longer validates.
        path = self.root / self.COMPLETION
        path.write_text(path.read_text(encoding="utf-8").replace("present", "absent"), encoding="utf-8")
        self.refuses("is not a findings file the dispatcher can read")

    def test_a_receipt_from_before_the_completion_review_still_validates(self):
        # Receipts stamped before 2026-10-23 carry no completion field (nor the later plan and schedule); once frozen,
        # their presence-free shape stays valid.
        self.tick_work()
        receipt = self.root / self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-23")
        data = json.loads(receipt.read_text(encoding="utf-8"))
        del data["completion"], data["plan"], data["schedule"]
        receipt.write_text(json.dumps(data), encoding="utf-8")
        (self.root / self.COMPLETION).unlink()
        self.refuses(tg.LEGACY_RECEIPTS)
        (self.root / tg.RECEIPTS / tg.LEGACY_RECEIPTS).write_text(json.dumps(
            {"schema_version": 1, "receipts": {}, "before_plan": {"D00 T01 §1": tg.receipt_digest(data)}}),
            encoding="utf-8")
        tg.graph(self.root)
        self.assertIsNone(tg.review_rounds(self.root)["sections"][0]["completion"])

    def tick_work(self):
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        path.write_text(path.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work.", 1),
                        encoding="utf-8")

    def test_stamp_writes_receipt_and_validates(self):
        self.tick_work()
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        rows = tg.graph(self.root)
        self.assertTrue(rows["D00 T01 §1"].done)
        self.assertEqual(json.loads((self.root / receipt).read_text(encoding="utf-8"))
                         ["implementation_sha"], self.sha)

    def test_a_configured_waiting_need_holds_the_stamp_and_a_later_one_refuses_the_stamped_section(self):
        # D03 T01 §2: the stamp and the stamped-section check read the project's waiting Needs, both ways.
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        path.write_text(path.read_text(encoding="utf-8").replace("**Needs:** none", "**Needs:** gpu", 1),
                        encoding="utf-8")
        plan = self.root / "todo/plan.json"
        needs = ["gpu", "owner-decision"]
        plan.write_text(json.dumps({"needs": needs, "waiting": ["gpu"]}), encoding="utf-8")
        self.sha = self.commit("set gpu need")
        self.write_completion(candidate=self.sha)
        self.tick_work()
        with self.assertRaises(tg.Refused) as ctx:
            self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        self.assertIn("still waiting on gpu: D00 T01 §1", str(ctx.exception))
        plan.write_text(json.dumps({"needs": needs, "waiting": ["owner-decision"]}), encoding="utf-8")
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        self.assertTrue(tg.graph(self.root)["D00 T01 §1"].done)
        self.assertEqual(json.loads((self.root / receipt).read_text(encoding="utf-8"))["implementation_sha"], self.sha)
        plan.write_text(json.dumps({"needs": needs, "waiting": ["gpu", "owner-decision"]}), encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx:
            tg.graph(self.root)
        self.assertIn("stamped section has a waiting Need: D00 T01 §1", str(ctx.exception))

    def test_receipt_records_rounds_spent_against_the_cap(self):
        self.tick_work()
        report = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        report.write_text("# Review findings\n\n" + envelope(1, "none") + envelope(2, overall="needs-attention")
                          + envelope(3), encoding="utf-8")
        reviews = [{"round": 2, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "fixed"},
                   {"round": 3, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "clean"}]
        receipt = self.stamp("D00 T01 §1", self.sha, reviews, ["true -> ok"], "2026-10-13")
        data = json.loads((self.root / receipt).read_text(encoding="utf-8"))
        self.assertEqual((data["rounds_spent"], data["round_cap"]), (3, tg.REVIEW_ROUND_CAP))
        self.assertNotIn("cap_outcome", data)
        summary = tg.review_rounds(self.root)
        self.assertEqual(summary["sections"][0]["rounds_spent"], 3)
        self.assertEqual(summary["summary"]["stopped_at_cap"], 0)

    def record_rounds(self, last, report="docs/reviews/00-workspace/D00-T01-s1.md"):
        (self.root / report).write_text("".join(envelope(n, overall="needs-attention") for n in range(1, last + 1)),
                                        encoding="utf-8")
        self.ensure_plan()

    def test_the_cap_is_33_and_earlier_caps_stay_valid(self):
        # Owner decision 2026-10-23: the review-round cap moved from 22 to 33.
        self.assertEqual(tg.REVIEW_ROUND_CAP, 33)
        self.assertIn("stopped-at-33", tg.VERDICTS)
        for earlier in (22, 13, 8, 3):
            self.assertIn(f"stopped-at-{earlier}", tg.VERDICTS)
        self.assertEqual(tg.EARLIER_CAPS, {8, 13, 22})

    def test_a_receipt_written_under_the_22_round_cap_still_validates(self):
        self.tick_work()
        self.record_rounds(22)
        stopped = [{"round": 22, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "stopped-at-22"}]
        with self.assertRaises(tg.Refused):  # a new stamp stops only at the current cap
            self.stamp("D00 T01 §1", self.sha, stopped, ["true -> ok"], "2026-10-13", cap_outcome="filed")
        self.record_rounds(33)
        receipt = self.root / self.stamp("D00 T01 §1", self.sha, [
            {"round": 33, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "stopped-at-33"}],
            ["true -> ok"], "2026-10-13", cap_outcome="filed")
        # The same section as a receipt from the 22-round era: 22 rounds, stopped-at-22, round_cap 22.
        self.record_rounds(22)
        data = json.loads(receipt.read_text(encoding="utf-8"))
        data.update(reviews=stopped, rounds_spent=22, round_cap=22)
        receipt.write_text(json.dumps(data), encoding="utf-8")
        tg.graph(self.root)
        data["round_cap"] = 33  # but a 22-round stop is not a stop at the 33-round cap
        receipt.write_text(json.dumps(data), encoding="utf-8")
        self.refuses("must be stopped-at-33")

    def test_a_stopped_review_must_say_what_was_done(self):
        self.tick_work()
        cap = tg.REVIEW_ROUND_CAP
        self.record_rounds(cap)
        stopped = [{"round": cap, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": f"stopped-at-{cap}"}]
        with self.assertRaises(tg.Refused) as ctx:
            self.stamp("D00 T01 §1", self.sha, stopped, ["true -> ok"], "2026-10-13")
        self.assertIn("--cap-outcome", str(ctx.exception))
        with self.assertRaises(tg.Refused):
            self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13",
                     cap_outcome="nothing stopped")
        receipt = self.stamp("D00 T01 §1", self.sha, stopped, ["true -> ok"], "2026-10-13",
                           cap_outcome="filed two leftovers as D00 T01 §2")
        data = json.loads((self.root / receipt).read_text(encoding="utf-8"))
        self.assertEqual((data["rounds_spent"], data["cap_outcome"]), (cap, "filed two leftovers as D00 T01 §2"))
        self.assertEqual(tg.review_rounds(self.root)["summary"]["stopped_at_cap"], 1)
        # A receipt that drops the outcome no longer validates.
        del data["cap_outcome"]
        (self.root / receipt).write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(tg.Refused):
            tg.graph(self.root)

    def test_a_receipt_without_rounds_spent_holds_only_what_the_old_process_wrote(self):
        self.tick_work()
        receipt = self.root / self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        data = json.loads(receipt.read_text(encoding="utf-8"))
        del data["rounds_spent"], data["round_cap"], data["plan"], data["schedule"]
        receipt.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx:  # the old shape alone does not make a receipt old
            tg.graph(self.root)
        self.assertIn(tg.LEGACY_RECEIPTS, str(ctx.exception))
        legacy = self.root / tg.RECEIPTS / tg.LEGACY_RECEIPTS
        legacy.write_text(json.dumps({"schema_version": 1, "receipts": {"D00 T01 §1": tg.receipt_digest(data)}}),
                          encoding="utf-8")
        tg.graph(self.root)  # a frozen old receipt still validates
        data["date"] = "2026-10-22"
        receipt.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(tg.Refused):  # and any change to it is no longer the frozen receipt
            tg.graph(self.root)
        report = "docs/reviews/00-workspace/D00-T01-s1.md"
        for rounds in ([{"round": 9, "report": report, "verdict": "stopped-low-severity"}],
                       [{"round": 1, "report": report, "verdict": "stopped-at-33"}]):
            data["reviews"] = rounds
            receipt.write_text(json.dumps(data), encoding="utf-8")
            with self.subTest(rounds=rounds), self.assertRaises(tg.Refused) as ctx:
                tg.graph(self.root)
            self.assertIn("without rounds_spent", str(ctx.exception))

    def test_a_loop_past_the_cap_refuses_even_when_it_ends_clean(self):
        self.tick_work()
        report = "docs/reviews/00-workspace/D00-T01-s1.md"
        last = tg.REVIEW_ROUND_CAP + 1
        (self.root / report).write_text("".join(envelope(n, overall="needs-attention") for n in range(1, last))
                                        + envelope(last), encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx:
            self.stamp("D00 T01 §1", self.sha, [{"round": last, "report": report, "verdict": "clean"}],
                     ["true -> ok"], "2026-10-13")
        self.assertIn(f"over the {tg.REVIEW_ROUND_CAP}-round cap", str(ctx.exception))

    def test_a_repeated_round_number_refuses(self):
        self.tick_work()
        report = "docs/reviews/00-workspace/D00-T01-s1.md"
        (self.root / report).write_text("".join(envelope(1, overall="needs-attention") for _ in range(3))
                                        + envelope(1), encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx:
            self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        self.assertIn("must number its rounds 1 to 4 in order", str(ctx.exception))

    def test_a_loop_whose_last_round_returned_no_review_refuses(self):
        self.tick_work()
        report = "docs/reviews/00-workspace/D00-T01-s1.md"
        (self.root / report).write_text(envelope(1) + envelope(2, "none", overall="blocked"), encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx:  # round 2 ran after the approval and returned nothing
            self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        self.assertIn("ends with round 2, which returned no review", str(ctx.exception))

    def test_rounds_spent_must_be_what_the_findings_files_record(self):
        self.tick_work()
        receipt = self.root / self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        data = json.loads(receipt.read_text(encoding="utf-8"))
        data["rounds_spent"] = 999
        receipt.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx:
            tg.graph(self.root)
        self.assertIn("receipt rounds_spent 999 is not the 1 rounds", str(ctx.exception))

    def test_a_receipt_names_a_cap_the_process_has_used(self):
        self.tick_work()
        receipt = self.root / self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        data = json.loads(receipt.read_text(encoding="utf-8"))
        data["round_cap"] = 50
        receipt.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx:
            tg.graph(self.root)
        self.assertIn("round_cap is invalid", str(ctx.exception))

    def test_a_review_with_carriage_returns_is_read_as_the_dispatcher_wrote_it(self):
        self.tick_work()
        dispatch = tg.review_dispatch()
        review = ["Captured progress: 10%\rCaptured progress: 100%", "Example heading:", "## Round 999: none",
                  "OVERALL: approve"]
        text = ("## Round 1: astra (`m` via `codex`)\n\n- Writer: claude\n- Writer model: claude-opus-4-6\n"
                "- Run: 2026-10-21T00:00:00Z\n- Effort: low\n- Lenses: adversarial\n"
                f"- Lines: 4\n- Digest: {dispatch.digest(review)}\n\n" + "\n".join(review) + "\n")
        (self.root / "docs/reviews/00-workspace/D00-T01-s1.md").write_bytes(text.encode("utf-8"))
        self.assertIsNotNone(dispatch.read_rounds(text))
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        self.assertEqual(json.loads((self.root / receipt).read_text(encoding="utf-8"))["rounds_spent"], 1)
        tg.graph(self.root)

    def test_a_round_verdict_must_match_its_review(self):
        self.tick_work()
        report = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        before = self.snapshot()
        report.write_text(envelope(1, overall="needs-attention"), encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx:  # a rejecting review claimed as clean
            self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        self.assertIn("verdict matching clean", str(ctx.exception))
        fixed_only = [{"round": 1, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "fixed"}]
        with self.assertRaises(tg.Refused) as ctx:  # fixed, but no later round saw the fixes
            self.stamp("D00 T01 §1", self.sha, fixed_only, ["true -> ok"], "2026-10-13")
        self.assertIn("must end at its last reviewed round", str(ctx.exception))
        report.write_text(envelope(1), encoding="utf-8")
        with self.assertRaises(tg.Refused):  # an approving review claimed as fixed
            self.stamp("D00 T01 §1", self.sha,
                     fixed_only + [{"round": 1, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "clean"}],
                     ["true -> ok"], "2026-10-13")
        report.unlink()
        self.assertEqual({k: v for k, v in self.snapshot().items() if not k.endswith("D00-T01-s1.md")},
                         {k: v for k, v in before.items() if not k.endswith("D00-T01-s1.md")})

    def test_a_loop_ends_at_its_last_reviewed_round(self):
        self.tick_work()
        report = "docs/reviews/00-workspace/D00-T01-s1.md"
        (self.root / report).write_text(envelope(1) + envelope(2, overall="needs-attention"), encoding="utf-8")
        before = self.snapshot()
        for claimed in ([{"round": 1, "report": report, "verdict": "clean"}, {"round": 2, "report": report, "verdict": "fixed"}],
                        [{"round": 1, "report": report, "verdict": "clean"}]):
            with self.assertRaises(tg.Refused) as ctx:  # a later failing review cannot be left behind an approval
                self.stamp("D00 T01 §1", self.sha, claimed, ["true -> ok"], "2026-10-13")
            self.assertIn("must end at its last reviewed round (2)", str(ctx.exception))
        self.assertEqual(self.snapshot(), before)

    def test_a_severity_stop_with_a_p1_or_p2_finding_refuses(self):
        self.tick_work()
        report = "docs/reviews/00-workspace/D00-T01-s1.md"
        last = tg.SEVERITY_CUTOFF_ROUND + 1
        for finding in ("1. **P1: unresolved unsafe stamp.**\n\nHIGHEST: P1", "1. **P2: narrow.**\n\nHIGHEST: P2",
                        "- `x.py:1`: an untagged, unnumbered finding.", "1. **P3: fine.**\n\nHIGHEST: none",
                        "1. **P3: fine.**\nHIGHEST: P3\n2. a later line."):
            (self.root / report).write_text(
                "".join(envelope(n, overall="needs-attention") for n in range(1, last)) + envelope(last).replace(
                    "Review text.\n\nOVERALL: approve", f"{finding}\n\nOVERALL: needs-attention"),
                encoding="utf-8")
            with self.assertRaises(tg.Refused) as ctx:
                self.stamp("D00 T01 §1", self.sha,
                         [{"round": last, "report": report, "verdict": "stopped-low-severity"}], ["true -> ok"],
                         "2026-10-13", cap_outcome="filed")
            self.assertIn("does not declare HIGHEST: P3", str(ctx.exception))

    def test_a_round_heading_quoted_inside_a_review_is_not_counted(self):
        self.tick_work()
        (self.root / "docs/reviews/00-workspace/D00-T01-s1.md").write_text(
            "## Round 1: astra (`m` via `codex`)\n\n- Writer: claude\n- Writer model: claude-opus-4-6\n"
            "- Run: 2026-10-21T00:00:00Z\n- Effort: low\n"
            "- Lenses: adversarial\n- Lines: 2\n\n"
            "## Round 999: none\nOVERALL: approve\n", encoding="utf-8")
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        self.assertEqual(json.loads((self.root / receipt).read_text(encoding="utf-8"))["rounds_spent"], 1)

    def test_rounds_spent_add_up_across_review_loops(self):
        self.tick_work()
        first = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        cap = tg.REVIEW_ROUND_CAP
        first.write_text("".join(envelope(n, overall="needs-attention") for n in range(1, cap + 1)), encoding="utf-8")
        second = self.root / "docs/reviews/00-workspace/D00-T01-s1-loop2.md"
        second.write_text(envelope(1) + envelope(2), encoding="utf-8")
        reviews = [{"round": cap, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": f"stopped-at-{cap}"},
                   {"round": 2, "report": "docs/reviews/00-workspace/D00-T01-s1-loop2.md", "verdict": "clean"}]
        receipt = self.stamp("D00 T01 §1", self.sha, reviews, ["true -> ok"], "2026-10-13",
                           cap_outcome="loop 1 hit the cap; the repair was filed and a second loop ran clean")
        self.assertEqual(json.loads((self.root / receipt).read_text(encoding="utf-8"))["rounds_spent"], cap + 2)

    def test_a_severity_stop_records_its_outcome(self):
        self.tick_work()
        self.record_rounds(tg.SEVERITY_CUTOFF_ROUND + 1)
        report = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        report.write_text(report.read_text(encoding="utf-8").rsplit("OVERALL: needs-attention", 1)[0]
                          + "HIGHEST: P3\n\nOVERALL: needs-attention\n\n", encoding="utf-8")
        low =[{"round": tg.SEVERITY_CUTOFF_ROUND + 1, "report": "docs/reviews/00-workspace/D00-T01-s1.md",
                "verdict": "stopped-low-severity"}]
        with self.assertRaises(tg.Refused):
            self.stamp("D00 T01 §1", self.sha, low, ["true -> ok"], "2026-10-13")
        receipt = self.stamp("D00 T01 §1", self.sha, low, ["true -> ok"], "2026-10-13",
                           cap_outcome="round 9 had two P3 findings, filed as D00 T01 §2")
        data = json.loads((self.root / receipt).read_text(encoding="utf-8"))
        self.assertEqual(data["cap_outcome"], "round 9 had two P3 findings, filed as D00 T01 §2")
        summary = tg.review_rounds(self.root)["summary"]
        self.assertEqual((summary["stopped_low_severity"], summary["stopped_at_cap"]), (1, 0))

    def test_a_cap_stop_must_be_the_current_cap_reached(self):
        self.tick_work()
        self.record_rounds(tg.REVIEW_ROUND_CAP)
        before = self.snapshot()
        for n, verdict in ((1, f"stopped-at-{tg.REVIEW_ROUND_CAP}"), (3, "stopped-at-3"), (13, "stopped-at-13")):
            early = [{"round": n, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": verdict}]
            with self.assertRaises(tg.Refused) as ctx:
                self.stamp("D00 T01 §1", self.sha, early, ["true -> ok"], "2026-10-13", cap_outcome="filed")
            self.assertRegex(str(ctx.exception), f"must be stopped-at-{tg.REVIEW_ROUND_CAP}|"
                                                 f"a cap stop is the round that returns review {tg.REVIEW_ROUND_CAP}")
        self.assertEqual(self.snapshot(), before)

    def test_a_severity_stop_with_only_p3_findings_stamps(self):
        self.tick_work()
        report = "docs/reviews/00-workspace/D00-T01-s1.md"
        last = tg.SEVERITY_CUTOFF_ROUND + 1
        (self.root / report).write_text(
            "".join(envelope(n, overall="needs-attention") for n in range(1, last)) + envelope(last).replace(
                "Review text.\n\nOVERALL: approve", "1. **P3: wording.**\n2. **P3: the comment describing P1 findings.**\n\nHIGHEST: P3\n\nOVERALL: needs-attention"),
            encoding="utf-8")
        self.stamp("D00 T01 §1", self.sha, [{"round": last, "report": report, "verdict": "stopped-low-severity"}],
                 ["true -> ok"], "2026-10-13", cap_outcome="two P3 findings filed")

    def test_outage_rounds_do_not_earn_a_stop(self):
        self.tick_work()
        report = "docs/reviews/00-workspace/D00-T01-s1.md"
        # At the live cutoff of 0 any returned review may stop; outages count toward no cutoff, which shows at 3.
        with mock.patch.object(tg, "SEVERITY_CUTOFF_ROUND", 3):
            last = 4
            (self.root / report).write_text(
                "".join(envelope(n, "none") for n in range(1, last)) + envelope(last).replace(
                    "Review text.\n\nOVERALL: approve", "1. **P3: wording.**\n\nHIGHEST: P3\n\nOVERALL: needs-attention"), encoding="utf-8")
            with self.assertRaises(tg.Refused) as ctx:
                self.stamp("D00 T01 §1", self.sha, [{"round": last, "report": report, "verdict": "stopped-low-severity"}],
                         ["true -> ok"], "2026-10-13", cap_outcome="filed")
            self.assertIn("follows only 1 returned reviews", str(ctx.exception))
        cap = tg.REVIEW_ROUND_CAP
        (self.root / report).write_text(envelope(1, "none") + "".join(
            envelope(n, overall="needs-attention") for n in range(2, cap + 1)), encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx:
            self.stamp("D00 T01 §1", self.sha, [{"round": cap, "report": report, "verdict": f"stopped-at-{cap}"}],
                     ["true -> ok"], "2026-10-13", cap_outcome="filed")
        self.assertIn("a cap stop is the round that returns review", str(ctx.exception))
        # Blocked or empty replies are not returned reviews either (at the cutoff of 3, as above).
        cutoff = mock.patch.object(tg, "SEVERITY_CUTOFF_ROUND", 3)
        cutoff.start()
        self.addCleanup(cutoff.stop)
        for filler in (envelope(1).replace("OVERALL: approve", "OVERALL: blocked"), envelope(1).replace("OVERALL: approve", ""),
                       envelope(1, "claude (`claude-opus-5` via `claude`)", overall="needs-attention")):
            (self.root / report).write_text("".join(filler.replace("## Round 1:", f"## Round {n}:") for n in range(1, last))
                                            + envelope(last).replace("Review text.\n\nOVERALL: approve",
                                                                     "1. **P3: wording.**\n\nHIGHEST: P3\n\nOVERALL: needs-attention"),
                                            encoding="utf-8")
            with self.assertRaises(tg.Refused) as ctx:
                self.stamp("D00 T01 §1", self.sha,
                         [{"round": last, "report": report, "verdict": "stopped-low-severity"}],
                         ["true -> ok"], "2026-10-13", cap_outcome="filed")
            self.assertIn("follows only 1 returned reviews", str(ctx.exception))
        # An outage before the cap moves the cap stop to the round that returns the cap's last review.
        (self.root / report).write_text(envelope(1, "none") + "".join(
            envelope(n, overall="needs-attention") for n in range(2, cap + 2)), encoding="utf-8")
        self.stamp("D00 T01 §1", self.sha, [{"round": cap + 1, "report": report, "verdict": f"stopped-at-{cap}"}],
                 ["true -> ok"], "2026-10-13", cap_outcome="filed")

    def test_a_severity_stop_before_the_cutoff_refuses(self):
        # The live cutoff is 0, so no round comes before it; the refusal is checked at the
        # earlier cutoff of 3, which a later decision could restore.
        with mock.patch.object(tg, "SEVERITY_CUTOFF_ROUND", 3):
            self.tick_work()
            self.record_rounds(3)
            before = self.snapshot()
            for n in (1, 3):
                early = [{"round": n, "report": "docs/reviews/00-workspace/D00-T01-s1.md",
                          "verdict": "stopped-low-severity"}]
                with self.assertRaises(tg.Refused) as ctx:
                    self.stamp("D00 T01 §1", self.sha, early, ["true -> ok"], "2026-10-13", cap_outcome="filed")
                self.assertIn("only after round 3", str(ctx.exception))
            self.assertEqual(self.snapshot(), before)

    def test_the_live_cutoff_stops_on_the_first_p3_round(self):
        self.assertEqual(tg.SEVERITY_CUTOFF_ROUND, 0)

    def test_a_claimed_round_must_be_a_reviewed_round_in_its_report(self):
        self.tick_work()
        report = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        before = self.snapshot()
        for text in ("# No independent review has run\n", envelope(1, "none"), envelope(2),
                     envelope(1, "claude (`claude-opus-5` via `claude`)"),
                     envelope(1).replace("- Writer: claude", "- Writer: codex"),
                     envelope(1).replace("- Writer: claude", "- Writer: someone"),
                     envelope(1).replace("OVERALL: approve", "OVERALL: blocked"),
                     envelope(1).replace("OVERALL: approve", ""),
                     "## Round 1: astra (`m` via `codex`)\n\n- Writer: claude\n- Run: 2026-10-21T00:00:00Z\n- Lines: 0\n",
                     "## Round 1: fake\n\nNo reviewer returned a review.\n",
                     "## Round 1: astra (`m` via `codex`)\n\nNo metadata block.\n"):
            report.write_text(text, encoding="utf-8")
            with self.assertRaises(tg.Refused) as ctx:
                self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
            self.assertRegex(str(ctx.exception), "is not a review returned by another model family|"
                                                 "is not a findings file the dispatcher can read|holds no returned review|"
                                                 "must number its rounds")
        for bad in (0, -1, True):
            with self.assertRaises(tg.Refused):
                self.stamp("D00 T01 §1", self.sha,
                         [{"round": bad, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "clean"}],
                         ["true -> ok"], "2026-10-13")
        report.write_text("# Review findings\n\n" + envelope(1), encoding="utf-8")
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        # A receipt edited to claim a round its report never recorded no longer validates.
        data = json.loads((self.root / receipt).read_text(encoding="utf-8"))
        data["reviews"][0]["round"] = 999
        data["rounds_spent"] = 999
        (self.root / receipt).write_text(json.dumps(data), encoding="utf-8")
        self.refuses("round 999 is not a review returned by another model family")

    def test_a_stamped_section_with_a_waiting_need_refuses(self):
        self.tick_work()
        self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        path.write_text(path.read_text(encoding="utf-8").replace("**Needs:** none", "**Needs:** owner-decision", 1),
                        encoding="utf-8")
        self.refuses("stamped section has a waiting Need")

    def test_stale_deferral_refuses_when_owner_stamps(self):
        self.tick_work()
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        text = path.read_text(encoding="utf-8")
        target = "## 2. B\n"
        path.write_text(text.replace(target, target + "\n> **Deferred:** wait on 1 -> XREF: §1\n"),
                        encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx:
            self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        self.assertIn("stale deferral", str(ctx.exception))

    def test_unticked_items_refuse(self):
        with self.assertRaises(tg.Refused) as ctx:
            self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        self.assertIn("unticked", str(ctx.exception))

    def test_two_sections_stamped_on_one_commit_and_pin_ask_git_each_question_once(self):
        # D03 T01 §12 (completion): the success path, both stamps valid and sharing their commit and pin.
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        text = path.read_text(encoding="utf-8").replace("**Needs:** owner-decision", "**Needs:** none")
        text = text.replace("- [ ] Work.", "- [x] Work.").replace(
            "**Test checkpoint:** `true` exits 0.\n\n## Verification", STARTED + "**Test checkpoint:** `true` exits 0."
            "\n\n## Verification")
        path.write_text(text, encoding="utf-8")
        starts = {1: self.start}  # §1 started in the first commit, §2 in this one
        self.sha = starts[2] = self.commit("§2 started")
        for n in (1, 2):
            self.start = starts[n]  # the candidate the section's plan review is recorded on
            report = f"docs/reviews/00-workspace/D00-T01-s{n}.md"
            (self.root / report).write_text("# Review findings\n\n" + envelope(1), encoding="utf-8")
            completion = f"docs/reviews/00-workspace/D00-T01-s{n}-completion.md"
            self.write_completion(path=completion, candidate=self.sha)
            self.stamp(f"D00 T01 §{n}", self.sha, [{"round": 1, "report": report, "verdict": "clean"}],
                       ["true -> ok"], "2026-10-23", completion={"report": completion, "verdict": "complete"})
        real, calls = subprocess.run, []

        def spy(argv, *a, **k):
            if argv[:1] == ["git"]:
                calls.append(tuple(argv[3:]))
            return real(argv, *a, **k)

        with mock.patch.object(tg.subprocess, "run", spy):
            cached = tg.graph(self.root)
        fast = list(calls)
        calls.clear()
        with mock.patch.object(tg.subprocess, "run", spy), mock.patch.object(tg, "CACHE_RUNS", False):
            uncached = tg.graph(self.root)
        self.assertEqual(cached, uncached)
        self.assertTrue(cached["D00 T01 §1"].done and cached["D00 T01 §2"].done)
        self.assertEqual(len(fast), len(set(fast)), fast)  # each distinct question once
        self.assertGreater(len(calls), len(set(calls)), "the shared commit and pin are asked about twice uncached")
        self.assertLess(len(fast), len(calls))

    def test_waiting_section_cannot_be_stamped(self):
        with self.assertRaises(tg.Refused):
            self.stamp("D00 T01 §2", self.sha, self.reviews, ["true -> ok"], "2026-10-13")

    def test_unknown_commit_refuses(self):
        self.tick_work()
        with self.assertRaises(tg.Refused):
            self.stamp("D00 T01 §1", "0" * 40, self.reviews, ["true -> ok"], "2026-10-13")

    def test_no_review_round_refuses(self):
        self.tick_work()
        with self.assertRaises(tg.Refused):
            self.stamp("D00 T01 §1", self.sha, [], ["true -> ok"], "2026-10-13")

    def test_missing_review_report_refuses(self):
        self.tick_work()
        for bad_path in (r"\Users\outside.md", "../outside.md", "docs/reviews/../outside.md", "outside.md"):
            bad_round = [{"round": 1, "report": bad_path, "verdict": "clean"}]
            with self.assertRaises(tg.Refused) as ctx:
                self.stamp("D00 T01 §1", self.sha, bad_round, ["true -> ok"], "2026-10-13")
            self.assertIn("invalid review report path", str(ctx.exception))
        missing = [{"round": 1, "report": "docs/reviews/00-workspace/missing.md", "verdict": "clean"}]
        with self.assertRaises(tg.Refused) as ctx:
            self.stamp("D00 T01 §1", self.sha, missing, ["true -> ok"], "2026-10-13")
        self.assertIn("missing or empty review report", str(ctx.exception))
        self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        (self.root / "docs/reviews/00-workspace/D00-T01-s1.md").unlink()
        self.refuses("missing or empty review report")

    def test_receipt_for_another_commit_refuses(self):
        self.tick_work()
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        data = json.loads((self.root / receipt).read_text(encoding="utf-8"))
        data["implementation_sha"] = "f" * 40
        (self.root / receipt).write_text(json.dumps(data), encoding="utf-8")
        self.refuses("receipt does not match its stamp")

    def test_matching_fabricated_sha_in_stamp_and_receipt_refuses(self):
        self.tick_work()
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        fake_sha = "0" * 40
        todo_path = self.root / "todo/00-workspace/TODO-01-a.md"
        todo_path.write_text(todo_path.read_text(encoding="utf-8").replace(self.sha, fake_sha),
                             encoding="utf-8")
        receipt_path = self.root / receipt
        receipt_path.write_text(receipt_path.read_text(encoding="utf-8").replace(self.sha, fake_sha),
                                encoding="utf-8")
        self.refuses("not a commit")

    def snapshot(self):
        self.ensure_plan()  # the fixture's plan review is put back before, not during, a refused stamp
        return {str(f.relative_to(self.root)): f.read_bytes()
                for f in self.root.rglob("*") if f.is_file() and ".git" not in f.parts}

    def test_bad_verdict_writes_nothing(self):
        self.tick_work()
        before = self.snapshot()
        bad = [{"round": 1, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "cleen"}]
        with self.assertRaises(tg.Refused):
            self.stamp("D00 T01 §1", self.sha, bad, ["true -> ok"], "2026-10-13")
        self.assertEqual(self.snapshot(), before)
        tg.graph(self.root)

    def test_bad_date_writes_nothing(self):
        self.tick_work()
        before = self.snapshot()
        with self.assertRaises(tg.Refused):
            self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "13 Oct")
        self.assertEqual(self.snapshot(), before)

    def test_failed_stamp_write_rolls_back_receipt_and_allows_retry(self):
        self.tick_work()
        tg.projections(self.root, sync=True)
        before = self.snapshot()
        real_atomic = tg.atomic
        for fail_at in (2, 3):
            calls = []

            def fail_on_nth_write(path, data, target=fail_at):
                calls.append(path)
                if len(calls) == target:
                    raise OSError("simulated disk write failure")
                return real_atomic(path, data)

            tg.atomic = fail_on_nth_write
            try:
                with self.assertRaises(OSError):
                    self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"],
                             "2026-10-13", sync_plan=True)
            finally:
                tg.atomic = real_atomic
            self.assertEqual(len(calls), 4 if fail_at == 3 else 2)
            self.assertFalse((self.root / "docs/reviews/d00-t01-s1.json").exists())
            self.assertEqual(self.snapshot(), before)
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"],
                           "2026-10-13", sync_plan=True)
        self.assertTrue((self.root / receipt).is_file())
        tg.projections(self.root)

    def test_a_failed_write_of_a_configured_plan_rolls_the_stamp_back(self):
        # D03 T01 §7: the stamp writes and rolls back the plan at todo/plan.json's layout.plan.
        (self.root / "todo/plan.json").write_text('{"layout": {"plan": "docs/plan.md"}}\n', encoding="utf-8")
        self.tick_work()
        tg.projections(self.root, sync=True)
        plan = self.root / "docs/plan.md"
        before = self.snapshot()
        real_atomic = tg.atomic

        def fail_on_the_plan(path, data):
            if pathlib.Path(path) == plan:
                raise OSError("simulated disk write failure")
            return real_atomic(path, data)

        tg.atomic = fail_on_the_plan
        try:
            with self.assertRaises(OSError):
                self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13", sync_plan=True)
        finally:
            tg.atomic = real_atomic
        self.assertEqual(self.snapshot(), before, "the TODO file, the receipts and the plan are as they were")
        self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13", sync_plan=True)
        self.assertRegex(plan.read_text(encoding="utf-8"), r"\| \[x\] +\| D00 T01 §1 ")
        self.assertFalse((self.root / tg.PLAN).exists(), "nothing at the default path")

    def test_an_interrupted_stamp_rolls_back_and_allows_retry(self):
        self.tick_work()
        tg.projections(self.root, sync=True)
        before = self.snapshot()
        real_atomic = tg.atomic
        calls = []

        def interrupt_on_second_write(path, data):
            calls.append(path)
            if len(calls) == 2:
                raise KeyboardInterrupt
            return real_atomic(path, data)

        tg.atomic = interrupt_on_second_write
        try:
            with self.assertRaises(KeyboardInterrupt):
                self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13", sync_plan=True)
        finally:
            tg.atomic = real_atomic
        self.assertEqual(self.snapshot(), before)
        self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13", sync_plan=True)

    TODO_A = "todo/00-workspace/TODO-01-a.md"

    def two_rounds(self):
        """The findings file holds a needs-attention round 2 and a clean round 3; returns the two-round claim."""
        report = "docs/reviews/00-workspace/D00-T01-s1.md"
        (self.root / report).write_text("# Review findings\n\n" + envelope(1, "none") + envelope(2, overall="needs-attention")
                                        + envelope(3), encoding="utf-8")
        return [{"round": 2, "report": report, "verdict": "fixed"}, {"round": 3, "report": report, "verdict": "clean"}]

    def cut_short(self, keep_todo, reviews=None):
        """A real stamp, then the files put back as a process killed between its writes leaves them: the receipt kept
        and the plan (and, unless keep_todo, the TODO file) as they were before. Returns the receipt path, its bytes
        and the plan and TODO bytes before and after the stamp."""
        self.tick_work()
        self.ensure_plan()
        tg.projections(self.root, sync=True)
        todo, plan = self.root / self.TODO_A, self.root / tg.PLAN
        todo_before, plan_before = todo.read_bytes(), plan.read_bytes()
        receipt = self.stamp("D00 T01 §1", self.sha, reviews or self.reviews, ["true -> ok"], "2026-10-13", sync_plan=True)
        held = (self.root / receipt).read_bytes()
        todo_after = todo.read_bytes()
        plan.write_bytes(plan_before)
        if not keep_todo:
            todo.write_bytes(todo_before)
        return receipt, held, todo_before, todo_after, plan_before

    def retry(self, **kwargs):
        args = dict(sha=self.sha, reviews=self.reviews)
        args.update(kwargs)
        return self.stamp("D00 T01 §1", args["sha"], args["reviews"], ["true -> ok"], "2026-10-14", sync_plan=True)

    def test_a_stamp_killed_after_its_receipt_is_completed_by_the_same_retry(self):
        receipt, held, todo_before, todo_after, _ = self.cut_short(keep_todo=False)
        self.assertEqual(self.retry(), receipt)
        self.assertTrue(tg.graph(self.root)["D00 T01 §1"].done)
        self.assertIn("> **Verified:** 2026-10-14 | §1 | " + self.sha,
                      (self.root / self.TODO_A).read_text(encoding="utf-8"))
        tg.projections(self.root)

    def test_a_leftover_receipt_of_another_request_refuses_and_stays_as_it_was(self):
        receipt, held, todo_before, _, plan_before = self.cut_short(keep_todo=False)
        other = self.commit("later work")
        before = self.snapshot()
        with self.assertRaises(tg.Refused) as ctx:
            self.retry(sha=other)
        self.assertIn(receipt, str(ctx.exception))
        self.assertIn("commit", str(ctx.exception))
        self.assertEqual((self.root / receipt).read_bytes(), held)
        self.assertEqual(self.snapshot(), before, "a refused retry wrote something")

    def test_a_retry_whose_write_fails_puts_the_leftover_receipt_back(self):
        receipt, held, *_ = self.cut_short(keep_todo=False)
        before = self.snapshot()
        real_atomic = tg.atomic
        calls = []

        def fail_on_todo_write(path, data):
            calls.append(path)
            if len(calls) == 2:
                raise OSError("simulated disk write failure")
            return real_atomic(path, data)

        tg.atomic = fail_on_todo_write
        try:
            with self.assertRaises(OSError):
                self.retry()
        finally:
            tg.atomic = real_atomic
        self.assertEqual((self.root / receipt).read_bytes(), held)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.retry(), receipt)

    def test_a_stamp_killed_before_its_plan_write_is_completed_by_the_same_retry(self):
        receipt, held, _, todo_after, _ = self.cut_short(keep_todo=True)
        with self.assertRaises(tg.Refused):
            tg.projections(self.root)  # the state a kill leaves: plan --check fails
        self.assertEqual(self.retry(), receipt)
        tg.projections(self.root)
        self.assertEqual((self.root / receipt).read_bytes(), held)
        self.assertEqual((self.root / self.TODO_A).read_bytes(), todo_after)

    def test_a_stamped_section_refuses_a_request_that_differs_from_its_receipt(self):
        rounds = self.two_rounds()
        receipt, held, _, todo_after, plan_before = self.cut_short(keep_todo=True, reviews=rounds)
        other = self.commit("later work")
        verdict = [dict(rounds[1], verdict="fixed")]  # round 3 is a clean round: "fixed" does not match it
        for label, kwargs in (("commit", {"sha": other, "reviews": rounds}), ("reviews", {"reviews": rounds[1:]}),
                              ("verdict", {"reviews": verdict})):
            with self.subTest(label):
                before = self.snapshot()
                with self.assertRaises(tg.Refused) as ctx:
                    self.retry(**kwargs)
                if label != "verdict":  # a verdict the findings do not bear out is refused by its own check first
                    self.assertIn("already verified", str(ctx.exception))
                self.assertEqual(self.snapshot(), before, "a refused retry wrote something")
        self.assertEqual((self.root / receipt).read_bytes(), held)
        self.assertEqual((self.root / self.TODO_A).read_bytes(), todo_after)
        self.assertEqual((self.root / tg.PLAN).read_bytes(), plan_before)

    def test_a_failing_plan_write_on_the_retry_keeps_the_stamp_and_a_further_retry_succeeds(self):
        receipt, held, _, todo_after, plan_before = self.cut_short(keep_todo=True)
        real_atomic = tg.atomic

        def fail(path, data):
            raise OSError("simulated disk write failure")

        tg.atomic = fail
        try:
            with self.assertRaises(OSError):
                self.retry()
        finally:
            tg.atomic = real_atomic
        self.assertEqual((self.root / receipt).read_bytes(), held)
        self.assertEqual((self.root / self.TODO_A).read_bytes(), todo_after)
        self.assertEqual((self.root / tg.PLAN).read_bytes(), plan_before)
        self.assertEqual(self.retry(), receipt)
        tg.projections(self.root)

    def test_unstamp_reopens_a_regressed_section_and_allows_a_restamp(self):
        self.tick_work()
        tg.projections(self.root, sync=True)
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13", sync_plan=True)
        before = self.snapshot()
        for bad in (("D00 T01 §2", "x"), ("D00 T01 §1", ""), ("D00 T01 §1", "two\nlines")):
            with self.assertRaises(tg.Refused):
                tg.unstamp(self.root, bad[0], bad[1], "2026-10-21")
        self.assertEqual(self.snapshot(), before)
        revoked = tg.unstamp(self.root, "D00 T01 §1", "checkpoint fails at abc1234; repair -> XREF: §2", "2026-10-21")
        rows = tg.graph(self.root)
        self.assertFalse(rows["D00 T01 §1"].done)
        self.assertEqual(tg.disposition(rows["D00 T01 §1"], rows), 0)
        self.assertFalse((self.root / receipt).exists())
        self.assertEqual((self.root / revoked).read_bytes(), before[str(pathlib.Path(receipt))])
        text = (self.root / "todo/00-workspace/TODO-01-a.md").read_text(encoding="utf-8")
        self.assertIn("> **Unstamped:** 2026-10-21: checkpoint fails", text)
        self.assertIn("- [ ] Commit:", text)
        tg.projections(self.root)  # the plan was synced
        self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-22", sync_plan=True)
        self.assertTrue(tg.graph(self.root)["D00 T01 §1"].done)

    def test_unstamping_a_prerequisite_leaves_its_consumers_stamped_and_suspect(self):
        path = self.root / "todo/00-workspace/TODO-02-b.md"
        path.write_text(todo_file([(1, "Base", 0, "none", "--"), (2, "Mid", 0, "none", "§1"), (3, "Top", 0, "none", "§2")],
                                  ident="bravo").replace("- [ ] Work.", "- [x] Work.")
                        .replace("**Test checkpoint:**", STARTED + "**Test checkpoint:**"), encoding="utf-8")
        self.index("TODO-02-b.md")
        bravo = self.commit("start bravo")
        self.write_completion(candidate=bravo)
        for n in (1, 2, 3):
            self.write_plan(candidate=bravo, path=f"docs/reviews/00-workspace/D00-T02-s{n}.md")
            self.stamp(f"D00 T02 §{n}", bravo, self.reviews, ["true -> ok"], "2026-10-13")
        tg.unstamp(self.root, "D00 T02 §1", "checkpoint fails", "2026-10-21")
        rows = tg.graph(self.root)
        self.assertEqual([rows[f"D00 T02 §{n}"].done for n in (1, 2, 3)], [False, True, True])
        self.assertEqual(tg.suspects(self.root, "D00 T02 §1"), ["D00 T02 §2", "D00 T02 §3"])
        # New work on a suspect stamp waits, and cannot stamp, until the reopened ancestor re-stamps.
        extra = self.root / "todo/00-workspace/TODO-03-c.md"
        extra.write_text(todo_file([(1, "On top", 0, "none", "D00 T02 §3")], ident="charlie")
                         .replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")
        self.index("TODO-03-c.md")
        rows = tg.graph(self.root)
        self.assertEqual(tg.disposition(rows["D00 T03 §1"], rows), 4)
        with self.assertRaises(tg.Refused) as ctx:
            self.stamp("D00 T03 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-21")
        self.assertIn("resting on a reopened section", str(ctx.exception))
        extra.unlink()
        # Without the Unstamped note, a stamped consumer of an open section still refuses.
        path.write_text(path.read_text(encoding="utf-8").replace("> **Unstamped:** ", "> **Note:** "), encoding="utf-8")
        self.refuses("stamped section has open dependency")

    def test_an_interrupted_unstamp_rolls_back(self):
        self.tick_work()
        tg.projections(self.root, sync=True)
        self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13", sync_plan=True)
        before = self.snapshot()
        real_atomic = tg.atomic
        calls = []

        def interrupt_on_second_write(path, data):
            calls.append(path)
            if len(calls) == 2:
                raise KeyboardInterrupt
            return real_atomic(path, data)

        tg.atomic = interrupt_on_second_write
        try:
            with self.assertRaises(KeyboardInterrupt):
                tg.unstamp(self.root, "D00 T01 §1", "regressed", "2026-10-21")
        finally:
            tg.atomic = real_atomic
        self.assertEqual(self.snapshot(), before)
        tg.graph(self.root)

    def test_failed_unstamp_preserves_receipt_inode_and_permissions(self):
        # D00 T01 §13 Rec 11 finding 28: when plan sync refuses after unstamp revokes the receipt, rollback restores
        # the original receipt inode (owner, mode, ACL and bytes) via rename instead of recreating it from bytes.
        import errno
        import stat
        self.tick_work()
        tg.projections(self.root, sync=True)
        receipt_rel = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13", sync_plan=True)
        receipt_path = self.root / receipt_rel
        plan_path = self.root / "todo/implementation-plan.md"
        todo_path = self.root / "todo/00-workspace/TODO-01-a.md"
        if os.name != "nt":
            os.chmod(receipt_path, 0o644)
        before_stat = receipt_path.stat()
        before_receipt = receipt_path.read_bytes()
        before_todo = todo_path.read_bytes()
        before_plan = plan_path.read_bytes()
        if os.name != "nt":
            real_lstat = os.lstat
            plan_key = (plan_path.lstat().st_dev, plan_path.lstat().st_ino)
            other_uid = os.getuid() + 1

            def fake_lstat(p, *args, **kwargs):
                st = real_lstat(p, *args, **kwargs)
                if (st.st_dev, st.st_ino) == plan_key:
                    return os.stat_result((
                        st.st_mode, st.st_ino, st.st_dev, st.st_nlink,
                        other_uid, st.st_gid, st.st_size, st.st_atime, st.st_mtime, st.st_ctime,
                    ))
                return st

            old_umask = os.umask(0o077)
            try:
                with unittest.mock.patch.object(os, "lstat", side_effect=fake_lstat), \
                        unittest.mock.patch.object(os, "fchown", side_effect=PermissionError(errno.EPERM, "denied")):
                    with self.assertRaises(tg.Refused) as ctx:
                        tg.unstamp(self.root, "D00 T01 §1", "regressed", "2026-10-21")
            finally:
                os.umask(old_umask)
            self.assertIn("cannot preserve ownership", str(ctx.exception))
        else:
            with unittest.mock.patch.object(tg, "projections", side_effect=tg.Refused("plan sync refused")):
                with self.assertRaises(tg.Refused):
                    tg.unstamp(self.root, "D00 T01 §1", "regressed", "2026-10-21")
        self.assertTrue(receipt_path.is_file())
        self.assertEqual(receipt_path.read_bytes(), before_receipt)
        self.assertEqual(list(receipt_path.parent.glob("*.revoked-*.json")), [])
        self.assertEqual(todo_path.read_bytes(), before_todo)
        self.assertEqual(plan_path.read_bytes(), before_plan)
        after_stat = receipt_path.stat()
        self.assertEqual(after_stat.st_ino, before_stat.st_ino)
        self.assertEqual(stat.S_IMODE(after_stat.st_mode), stat.S_IMODE(before_stat.st_mode))
        self.assertEqual((after_stat.st_uid, after_stat.st_gid), (before_stat.st_uid, before_stat.st_gid))
        tg.graph(self.root)

    def test_stamping_the_last_section_marks_the_file_done(self):
        path = self.root / "todo/00-workspace/TODO-02-b.md"
        path.write_text(todo_file([(1, "Only", 0, "none", "--")], ident="bravo")
                        .replace("- [ ] Work.", "- [x] Work.")
                        .replace("**Test checkpoint:**", STARTED + "**Test checkpoint:**"), encoding="utf-8")
        self.index("TODO-02-b.md")
        bravo = self.commit("start bravo")
        self.write_completion(candidate=bravo)
        self.write_plan(candidate=bravo, path="docs/reviews/00-workspace/D00-T02-s1.md")
        self.stamp("D00 T02 §1", bravo, self.reviews, ["true -> ok"], "2026-10-13")
        self.assertIn("status: done", path.read_text(encoding="utf-8"))
        self.assertTrue(tg.graph(self.root)["D00 T02 §1"].done)

    def test_malformed_receipt_refuses_instead_of_crashing(self):
        self.tick_work()
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        unhashable = json.dumps({"ref": "D00 T01 §1", "implementation_sha": self.sha,
                                 "reviews": [{"round": 1, "report": "r", "verdict": []}],
                                 "checks": ["x"], "date": "2026-10-13"})
        for bad in ("[]", json.dumps({"ref": "D00 T01 §1", "implementation_sha": self.sha,
                                      "reviews": [None], "checks": ["x"], "date": "2026-10-13"}),
                    "not json", unhashable):
            (self.root / receipt).write_text(bad, encoding="utf-8")
            self.refuses("receipt")

    def test_missing_receipt_refuses(self):
        self.tick_work()
        receipt = self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-13")
        (self.root / receipt).unlink()
        self.refuses("missing receipt")

    # The plan review and the review schedule (2026-10-24): stamp refuses a section whose reviews did not follow them.

    LOOP = "docs/reviews/00-workspace/D00-T01-s1.md"
    ROUND_1 = ["adversarial", "integration", "source-defect", "plan-delivery"]

    def live(self, surface=False):
        """Pin the live schedule shape (and, with surface, make §1 a surface section), committed as the stamped commit."""
        (self.root / tg.PIN).write_text(SCHEDULE_PIN, encoding="utf-8")
        if surface:
            path = self.root / "todo/00-workspace/TODO-01-a.md"
            path.write_text(path.read_text(encoding="utf-8").replace(
                "**Surface:** no", "**Surface:** yes\n**Fidelity:** f.\n**Job:** j.\n**Treatment:** t.\n**Chrome:** c.",
                1), encoding="utf-8")
        self.sha = self.commit("live schedule")

    def loop(self, steps, surface=False):
        """Record a review loop as the dispatcher would, each round at the pass `scheduled` gives it. A step is a
        severity (a returned needs-attention review declaring it), "clean", "outage", "self" (a self-review) or
        "malformed" (a reply without the final OVERALL line)."""
        dispatch = tg.review_dispatch()
        schedule = tg.pin_schedule(self.root, self.sha, "test")
        path = self.root / self.LOOP
        if path.exists():  # a fresh loop: the rounds go, the section's plan review stays
            path.write_bytes(self.only(path.read_bytes().decode("utf-8"), plans=True).encode("utf-8"))
        for step in steps:
            existing = path.read_bytes().decode("utf-8") if path.exists() else ""
            plan = dispatch.scheduled(schedule, "round", dispatch.read_rounds(existing), surface)
            result = {"writer": "claude", "writer_model": "claude-opus-4-6", "effort": plan["effort"],
                      "lenses": plan["lenses"], "failover": [],
                      "reviewer": "astra", "model": "m", "cli": "codex",
                      "review": "1. ok.\n\nHIGHEST: none\n\nOVERALL: approve"}
            if step == "outage":
                result.update(reviewer=None, review=None, skipped=[{"reviewer": "astra", "reason": "exited 3"}])
            elif step == "self":
                result.update(reviewer="opus", cli="claude")
            elif step == "malformed":
                result["review"] = "1. The reply stopped before its verdict."
            elif step != "clean":
                result["review"] = f"1. [{step}] gap.\n\nHIGHEST: {step}\n\nOVERALL: needs-attention"
            dispatch.record(path, result, "2026-10-23T00:00:00Z")
        self.reviews = [{"round": len(steps), "report": self.LOOP, "verdict": "clean"}]

    def edit_round(self, n, effort, lenses):
        """Rewrite round n's Effort and Lenses lines, which sit outside its digest, as a hand edit would."""
        path = self.root / self.LOOP
        text = path.read_bytes().decode("utf-8")
        start = text.index(f"## Round {n}: ")
        end = text.find("\n## Round ", start)
        end = len(text) if end < 0 else end
        block = re.sub(r"^- Effort: .*$", f"- Effort: {effort}", text[start:end], count=1, flags=re.M)
        block = re.sub(r"^- Lenses: .*$", f"- Lenses: {', '.join(lenses)}", block, count=1, flags=re.M)
        path.write_bytes((text[:start] + block + text[end:]).encode("utf-8"))

    def stamp_refuses(self, fragment):
        self.tick_work()
        before = self.snapshot()
        with self.assertRaises(tg.Refused) as ctx:
            self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-24")
        self.assertIn(fragment, str(ctx.exception))
        self.assertEqual(self.snapshot(), before, "a refused stamp wrote something")
        return str(ctx.exception)

    def test_a_stamp_without_a_plan_review_refuses(self):
        self.tick_work()
        before = self.snapshot()
        with self.assertRaises(tg.Refused) as ctx:
            tg.stamp(self.root, "D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-24",
                     completion={"report": self.COMPLETION, "verdict": "complete"})
        self.assertIn("--plan '<findings file>' is required", str(ctx.exception))
        self.assertEqual(self.snapshot(), before)

    def test_a_plan_review_must_be_one_returned_by_another_model_family(self):
        family = "must hold exactly one plan review returned by another model family"
        for kwargs in ({"reviewer": "opus", "cli": "claude"}, {"reviewer": None},
                       {"review": "1. ok.\n\nHIGHEST: none\n\nOVERALL: approve"},
                       {"review": "1. ok.\n\nOVERALL: approve\n\nPLAN: complete"}):
            with self.subTest(kwargs=kwargs):
                self.write_plan(**kwargs)
                self.stamp_refuses(family)
        self.write_plan()
        path = self.root / self.PLAN
        text = path.read_bytes().decode("utf-8")
        path.write_bytes(self.only(text, plans=False).encode("utf-8"))
        self.tick_work()
        with self.assertRaises(tg.Refused) as ctx:
            tg.stamp(self.root, "D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-24", plan=self.PLAN,
                     completion={"report": self.COMPLETION, "verdict": "complete"})
        self.assertIn("holds no ## Plan review", str(ctx.exception))
        path.write_bytes(text.encode("utf-8"))
        for plan in ("docs/reviews/00-workspace/D00-T01-s2.md", self.COMPLETION,
                     "docs\\reviews\\00-workspace\\D00-T01-s1.md", "../plan.md"):
            with self.subTest(plan=plan):
                self.tick_work()
                with self.assertRaises(tg.Refused) as ctx:
                    self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-24", plan=plan)
                self.assertIn(f"--plan must be the section's own findings file {self.PLAN}", str(ctx.exception))
        path.unlink()
        self.tick_work()
        with self.assertRaises(tg.Refused) as ctx:
            tg.stamp(self.root, "D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-24", plan=self.PLAN,
                     completion={"report": self.COMPLETION, "verdict": "complete"})
        self.assertIn("missing or empty review report", str(ctx.exception))

    def test_another_sections_plan_review_does_not_stand_in(self):
        # §2's own findings file holds a returned plan review on the build-start commit; §1 cannot stamp on it.
        other = "docs/reviews/00-workspace/D00-T01-s2.md"
        self.write_plan(path=other)
        self.tick_work()
        with self.assertRaises(tg.Refused) as ctx:
            self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-24", plan=other)
        self.assertIn(f"--plan must be the section's own findings file {self.PLAN}, not {other}", str(ctx.exception))
        # Nor through a receipt edited after the stamp to name it.
        receipt = self.root / self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-24")
        data = json.loads(receipt.read_text(encoding="utf-8"))
        data["plan"]["report"] = other
        receipt.write_text(json.dumps(data), encoding="utf-8")
        self.refuses(f"--plan must be the section's own findings file {self.PLAN}, not {other}")

    def test_a_plan_review_after_the_build_began_refuses(self):
        # A plan-only refinement commit touching only todo/ before any code file is accepted.
        todo_path = self.root / "todo/00-workspace/TODO-01-a.md"
        todo_path.write_text(todo_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "todo/00-workspace/TODO-01-a.md"], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-m", "refine plan only"], check=True, capture_output=True)
        refined = subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        self.write_plan(candidate=refined)
        tg.plan_record(self.root, self.PLAN, "D00 T01 §1", start=self.start)
        # Once a code file changes, a plan review on that commit refuses.
        (self.root / "work.txt").write_text("code\n", encoding="utf-8")
        later = self.commit("the build")
        self.write_plan(candidate=later)
        self.stamp_refuses("is not the commit the build began at")
        self.write_plan(candidate="f" * 40)
        self.stamp_refuses("not a commit")
        # Without a Started line or a commit naming the section, there is no build start to check the plan against.
        self.write_plan()
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        path.write_text(path.read_text(encoding="utf-8").replace(STARTED, ""), encoding="utf-8")
        self.stamp_refuses("cannot find the commit the build began at")

    def test_the_plan_and_completion_passes_run_at_their_scheduled_effort(self):
        self.live()
        self.loop(["clean"])
        self.write_plan(effort="high")
        self.stamp_refuses("the plan review in docs/reviews/00-workspace/D00-T01-s1.md ran at high")
        self.write_plan(lenses=("adversarial",))
        self.stamp_refuses("lenses ['adversarial']; the schedule expects medium with ['plan']")
        self.write_plan()
        self.write_completion(effort="xhigh")
        self.stamp_refuses("the completion review in docs/reviews/00-workspace/D00-T01-s1-completion.md ran at xhigh")

    def test_every_plan_and_completion_attempt_runs_at_its_scheduled_effort(self):
        self.live()
        self.loop(["clean"])
        self.write_plan(reviewer=None, effort="low", lenses=("adversarial",))
        self.write_plan(keep=True)
        self.stamp_refuses("the plan review in docs/reviews/00-workspace/D00-T01-s1.md ran at low with lenses "
                           "['adversarial']")
        self.write_plan()
        self.write_completion(reviewer=None, effort="low")
        self.write_completion(keep=True)
        self.stamp_refuses("the completion review in docs/reviews/00-workspace/D00-T01-s1-completion.md ran at low")

    def test_the_schedule_check_needs_no_temporary_directory(self):
        # A reviewer's read-only sandbox runs validate with no writable temporary directory.
        self.live()
        real = tempfile.tempdir
        tempfile.tempdir = str(self.root / "no-such-directory")
        try:
            schedule = tg.pin_schedule(self.root, self.sha, "D00 T01 §1")
        finally:
            tempfile.tempdir = real
        self.assertEqual(schedule["plan"], {"effort": "medium", "lenses": ["plan"]})

    def test_the_build_start_matches_the_whole_reference(self):
        (self.root / "src").mkdir(exist_ok=True)
        (self.root / "src/a.txt").write_text("a", encoding="utf-8")
        self.commit("build\n\nD00 T01 §11")
        (self.root / "src/b.txt").write_text("b", encoding="utf-8")
        mine = self.commit("build\n\nThe section (D00 T01 §1).")
        self.assertEqual(tg.build_start(self.root, "todo/00-workspace/TODO-01-a.md", "", "D00 T01 §1"), mine)

    def test_the_build_start_is_the_sections_own_whole_started_line(self):
        # §1's Started line is in the first commit; §2 records a prefix of it, then the identical line, later.
        path = "todo/00-workspace/TODO-01-a.md"

        def record(line):
            text = (self.root / path).read_text(encoding="utf-8")
            two = tg.section_text(text, 2)
            two_now = re.sub(r"(?m)^> \*\*Started:\*\* .*\n\n", "", two)
            two_now = two_now.replace("**Test checkpoint:**", line + "\n\n**Test checkpoint:**", 1)
            (self.root / path).write_text(text.replace(two, two_now), encoding="utf-8")
            return self.commit("start §2"), tg.section_text((self.root / path).read_text(encoding="utf-8"), 2)

        prefix, body = record("> **Started:** 2026-10-23")
        self.assertEqual(tg.build_start(self.root, path, body, "D00 T01 §2"), prefix)
        whole, body = record(STARTED.strip())
        self.assertEqual(tg.build_start(self.root, path, body, "D00 T01 §2"), whole)
        self.assertEqual(tg.build_start(self.root, path, tg.section_text((self.root / path).read_text(
            encoding="utf-8"), 1), "D00 T01 §1"), self.start)

    def test_round_1_runs_at_high_effort(self):
        self.live()
        self.loop(["clean"])
        self.edit_round(1, "medium", self.ROUND_1)
        message = self.stamp_refuses(f"{self.LOOP} round 1 ran at medium")
        self.assertIn(f"the schedule expects high with {self.ROUND_1} (position 1)", message)

    def test_round_1_runs_all_four_lenses(self):
        self.live()
        self.loop(["clean"])
        self.edit_round(1, "high", self.ROUND_1[:3])
        self.stamp_refuses(f"round 1 ran at high with lenses {self.ROUND_1[:3]}; the schedule expects high with "
                           f"{self.ROUND_1}")

    def test_a_rotation_round_runs_its_one_lens(self):
        self.live()
        self.loop(["P2", "P2", "P2", "clean"])
        self.edit_round(4, "low", ["quality"])
        self.stamp_refuses("round 4 ran at low with lenses ['quality']; the schedule expects low with ['consistency'] "
                           "(position 4)")

    def test_the_design_lens_is_only_for_surface_sections(self):
        self.live()
        self.loop(["P2", "P2", "P2", "P2", "P2", "clean"])
        self.edit_round(6, "low", ["design"])
        self.stamp_refuses("round 6 ran at low with lenses ['design']; the schedule expects low with ['optimization']")

    def test_a_low_round_with_a_p1_escalates_the_next(self):
        self.live()
        self.loop(["P2", "P2", "P1", "clean"])
        self.edit_round(4, "low", ["consistency"])
        self.stamp_refuses("round 4 ran at low with lenses ['consistency']; the schedule expects medium with "
                           "['adversarial'] (position 4, escalated)")

    def test_an_outage_or_a_self_review_does_not_advance_the_schedule(self):
        for skipped in ("outage", "self", "malformed"):
            with self.subTest(skipped=skipped):
                self.live()
                self.loop([skipped, "clean"])
                self.edit_round(2, "medium", ["adversarial"])
                self.stamp_refuses(f"round 2 ran at medium with lenses ['adversarial']; the schedule expects high with "
                                   f"{self.ROUND_1} (position 1)")

    def test_a_receipt_records_the_plan_review_and_schedule_and_edits_refuse(self):
        self.tick_work()
        receipt = self.root / self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-24")
        data = json.loads(receipt.read_text(encoding="utf-8"))
        self.assertEqual(data["plan"], {"report": self.PLAN, "candidate": self.sha, "reviewer": "astra", "model": "m",
                                        "effort": "medium", "lenses": ["plan"], "writer_model": "claude-opus-4-6"})
        self.assertEqual(data["schedule"]["rounds"], [{"effort": "low", "lenses": ["adversarial"]}])
        edits = [("plan", "effort", "high"), ("plan", "lenses", []), ("plan", "candidate", "f" * 40),
                 ("plan", "reviewer", "sol"), ("plan", "model", "other"), ("plan", "report", self.COMPLETION),
                 ("plan", "extra", 1), ("schedule", "severity_stop_after", 2)]
        for where, key, value in edits:
            with self.subTest(where=where, key=key):
                edited = json.loads(json.dumps(data))
                edited[where][key] = value
                receipt.write_text(json.dumps(edited), encoding="utf-8")
                with self.assertRaises(tg.Refused):
                    tg.graph(self.root)
        for dropped, fragment in ((("plan",), "plan and schedule together"),
                                  (("plan", "schedule"), "a receipt without a plan review must be one of the old")):
            with self.subTest(dropped=dropped):
                edited = json.loads(json.dumps(data))
                for key in dropped:
                    del edited[key]
                receipt.write_text(json.dumps(edited), encoding="utf-8")
                self.refuses(fragment)
        receipt.write_text(json.dumps(data), encoding="utf-8")
        tg.graph(self.root)
        # The recorded plan pass is what the findings file still says: its effort line edited after the stamp refuses.
        path = self.root / self.PLAN
        path.write_bytes(path.read_bytes().replace(b"- Effort: medium", b"- Effort: high"))
        self.refuses("receipt plan does not match its findings file")

    def test_a_loop_that_follows_the_whole_schedule_stamps(self):
        self.live(surface=True)
        self.loop(["P2", "outage", "P2", "self", "P1", "P3", "P2", "P2", "P2", "clean"], surface=True)
        self.tick_work()
        receipt = self.root / self.stamp("D00 T01 §1", self.sha, self.reviews, ["true -> ok"], "2026-10-24")
        self.assertTrue(tg.graph(self.root)["D00 T01 §1"].done)
        rounds = tg.review_dispatch().read_rounds((self.root / self.LOOP).read_bytes().decode("utf-8"))
        self.assertEqual([(r["effort"], r["lenses"]) for r in rounds], [
            ("high", self.ROUND_1), ("medium", ["adversarial"]), ("medium", ["adversarial"]),
            ("low", ["adversarial"]), ("low", ["adversarial"]), ("medium", ["adversarial"]), ("low", ["quality"]),
            ("low", ["design"]), ("low", ["optimization"]), ("low", ["record"])])
        self.assertEqual(json.loads(receipt.read_text(encoding="utf-8"))["rounds_spent"], 10)


THREE_PASS_PIN = UNIFORM_PIN.split("[schedule]")[0] + """[schedule]
policy = "three-pass"
pass_cap = 45
plan = { effort = "medium", lenses = ["plan"] }
rounds = [{ effort = "medium", lenses = ["adversarial", "integration"] }]
completion = { effort = "medium", lenses = ["plan-delivery", "record"] }
reconciliation = { effort = "medium", lenses = ["adversarial", "plan-delivery", "record"] }
"""


class ThreePassStamp(Stamp):
    """The three-pass chain (plan, one round, completion, reconciliations) recorded by the dispatcher's own writers,
    stamped, and read back through the graph."""
    PIN_TEXT = THREE_PASS_PIN
    FILE = Stamp.PLAN
    CLI, MODEL = "codex", "m"   # what the fixture pin's one reviewer runs through
    LENSES = {"plan": ["plan"], "round": ["adversarial", "integration"], "completion": ["plan-delivery", "record"],
              "reconciliation": ["adversarial", "plan-delivery", "record"]}

    def setUp(self):
        super().setUp()
        # The rotation fixture's records go: a three-pass section keeps every pass in its own findings file.
        (self.root / self.COMPLETION).unlink()
        (self.root / self.FILE).write_text("# Review findings\n", encoding="utf-8")
        self.clock = 0

    def pin(self, text):
        """Commit another pin as the repository's first one would have been: only the tests of a moved pin use it."""
        (self.root / tg.PIN).write_text(text, encoding="utf-8")
        return self.commit("pin")

    def passed(self, kind, candidate, top="none", gaps=False, lenses=None, reviewer="astra", review=None, notes="",
               effort="medium", writer_model="claude-opus-4-6", writer="claude", skipped=()):
        """One returned pass as the dispatcher records it."""
        dispatch = tg.review_dispatch()
        self.clock += 1
        names = self.LENSES[kind] if lenses is None else lenses
        lines = [f"LENS {n}: {'findings' if gaps else 'clean'}" for n in names] + [f"HIGHEST: {top}"]
        if kind == "plan":
            lines += ["PLAN: gaps" if gaps else "PLAN: complete"]
        lines += [f"OVERALL: {'needs-attention' if gaps else 'approve'}"] if kind in ("plan", "round") else \
            [f"{kind.upper()}: {'gaps' if gaps else 'complete'}"]
        stand_in = reviewer == "fallback"
        result = {"writer": writer, "writer_model": writer_model, "reviewer": reviewer,
                  "model": "gemini-4-neon-high" if stand_in else self.MODEL, "cli": "agy" if stand_in else self.CLI,
                  "effort": effort, "lenses": names,
                  "failover": [{"reviewer": name, "reason": "returned no review"} for name in skipped], "review": review or "\n".join(["1. text.", *lines])}
        when = f"2026-10-23T00:00:{self.clock:02d}Z"
        path = self.root / self.FILE
        if kind == "round":
            dispatch.record(path, result, when, candidate)
        else:
            dispatch.record_completion(path, result, when, candidate, kind=kind)
        if notes:
            with open(path, "a", encoding="utf-8", newline="") as handle:
                handle.write("\n" + notes + "\n")

    def build(self, message="build"):
        (self.root / "work.txt").write_text(message + "\n", encoding="utf-8")
        return self.commit(message)

    def chain(self, completion=("none", False), reconciliations=(), round_gaps=False, notes=""):
        """Plan at the start commit, a build, the round and the completion on it, then one repair commit and
        reconciliation per (top, gaps) pair; `notes` go under the last pass. Returns the last candidate."""
        self.passed("plan", self.start)
        self.tick_work()
        sha = self.build()
        self.passed("round", sha, top="P2" if round_gaps else "none", gaps=round_gaps)
        last = not reconciliations
        self.passed("completion", sha, *completion, notes=notes if last else "")
        for n, (top, gaps) in enumerate(reconciliations, 1):
            sha = self.build(f"repair {n}")
            self.passed("reconciliation", sha, top, gaps, notes=notes if n == len(reconciliations) else "")
        return sha

    def stamp3(self, sha, verdict="complete", round_verdict="clean"):
        receipt = tg.stamp(self.root, "D00 T01 §1", sha, [{"round": 1, "report": self.FILE, "verdict": round_verdict}],
                           ["true -> ok"], "2026-10-24", completion={"report": self.FILE, "verdict": verdict},
                           plan=self.FILE)
        self.assertTrue(tg.graph(self.root)["D00 T01 §1"].done)
        return json.loads((self.root / receipt).read_text(encoding="utf-8"))

    def stamp3_refuses(self, sha, fragment, verdict="complete", round_verdict="clean"):
        with self.assertRaises(tg.Refused) as ctx:
            self.stamp3(sha, verdict, round_verdict)
        self.assertIn(fragment, str(ctx.exception))
        self.assertFalse((self.root / "docs/reviews/d00-t01-s1.json").exists())

    def test_a_clean_chain_stamps_and_reads_back(self):
        data = self.stamp3(self.chain())
        self.assertEqual((data["passes_spent"], data["pass_cap"], data["rounds_spent"]), (3, 45, 1))
        self.assertEqual(data["schedule_sha"], self.start)
        self.assertEqual(data["schedule"]["policy"], "three-pass")

    def test_a_round_that_found_something_may_end_fixed(self):
        self.stamp3(self.chain(round_gaps=True), round_verdict="fixed")

    def test_gaps_need_a_reconciliation_that_ends_complete(self):
        sha = self.chain(completion=("P2", True))
        # `completed` is the rotation verdict for gaps fixed in the section: under three-pass a reconciliation proves it.
        self.stamp3_refuses(sha, "takes completion verdict complete or reconciled", verdict="completed")
        self.stamp3_refuses(sha, "needs a returned ## Reconciliation review", verdict="reconciled")
        repaired = self.build("repair")
        self.passed("reconciliation", repaired)
        data = self.stamp3(repaired, verdict="reconciled")
        self.assertEqual((data["passes_spent"], data["completion"]["candidate"]), (4, repaired))

    def test_a_reconciliation_that_still_has_gaps_does_not_stamp(self):
        sha = self.chain(completion=("P2", True), reconciliations=[("P2", True)])
        self.stamp3_refuses(sha, "a last reconciliation ending RECONCILIATION: complete", verdict="reconciled")

    def test_the_chain_is_one_plan_one_round_one_completion_in_order_on_the_stamped_commit(self):
        with self.subTest("two rounds"):
            sha = self.chain()
            self.passed("round", sha)
            self.stamp3_refuses(sha, "the review loop")
        self.setUp_again()
        with self.subTest("a round without a candidate"):
            self.passed("plan", self.start)
            self.tick_work()
            sha = self.build()
            self.passed("round", None)
            self.passed("completion", sha)
            self.stamp3_refuses(sha, "recorded no --candidate")
        self.setUp_again()
        with self.subTest("the last pass on another commit than the stamped one"):
            sha = self.chain()
            later = self.build("later")
            self.stamp3_refuses(later, "not the stamped commit")
            del sha
        self.setUp_again()
        with self.subTest("a completion on a commit before the round's"):
            self.passed("plan", self.start)
            self.tick_work()
            sha = self.build()
            later = self.build("more")
            self.passed("round", later)
            self.passed("completion", sha)
            self.stamp3_refuses(later, "must run after the round")
        self.setUp_again()
        with self.subTest("another reviewer than the pinned one"):
            self.passed("plan", self.start)
            self.tick_work()
            sha = self.build()
            self.passed("round", sha, reviewer="sol")
            self.passed("completion", sha)
            self.stamp3_refuses(sha, "not the reviewer astra")

    def fallback_round(self, skipped):
        """A chain whose round the pin's [fallback] reviewed; the pin gained it after the section's plan review."""
        self.passed("plan", self.start)
        self.pin(self.PIN_TEXT + '\n[fallback]\ncli = "agy"\nmodel = "gemini-4-neon-high"\n')
        self.tick_work()
        sha = self.build()
        self.passed("round", sha, reviewer="fallback", skipped=skipped)
        self.passed("completion", sha)
        return sha

    def test_a_pass_the_fallback_reviewed_stamps_when_it_names_the_skipped_reviewer(self):
        self.stamp3(self.fallback_round(("astra",)))

    def test_a_fallback_pass_without_the_skipped_line_does_not_stamp(self):
        self.stamp3_refuses(self.fallback_round(()), "not the reviewer astra")

    def test_a_fallback_the_section_s_own_pin_names_is_not_replaced_by_a_later_one(self):
        class Dispatch:
            class review_pin:
                FALLBACK = "fallback"

                @staticmethod
                def fallback_for(pin, writer):
                    return pin["fallback"] if pin["fallback"]["cli"] != writer else None
        entry = {"reviewer": "fallback", "cli": "agy", "model": "neon", "skipped": [{"reviewer": "astra"}]}
        later = {"cli": "agy", "model": "neon"}
        with mock.patch.object(tg, "review_dispatch", return_value=Dispatch), \
                mock.patch.object(tg, "committed_pin", return_value={"fallback": later}):
            asked = lambda pin: tg.stood_in(entry, "astra", "codex", pin, self.root, "sha", "ref")
            self.assertTrue(asked({}))
            self.assertFalse(asked({"fallback": {"cli": "codex", "model": "astra"}}))

    def replan_now(self, now="2026-10-25T00:00Z"):
        return tg.replan(self.root, "D00 T01 §1", "2026-10-25", now)

    def test_replan_refuses_a_section_withdrawn_while_it_waited_for_the_lock(self):
        self.chain(completion=("P2", True))
        own = self.root / self.FILE
        before = own.read_bytes()
        real, calls = tg.graph, []

        def withdrawing(root, *args, **kwargs):
            rows = real(root, *args, **kwargs)
            calls.append(1)
            if len(calls) > 1:  # the graph read again under the lock: withdraw finished meanwhile
                rows["D00 T01 §1"] = dataclasses.replace(rows["D00 T01 §1"], withdrawn=True)
            return rows
        with mock.patch.object(tg, "graph", withdrawing):
            with self.assertRaises(tg.Refused) as ctx:
                self.replan_now()
        self.assertIn("is withdrawn", str(ctx.exception))
        self.assertEqual(own.read_bytes(), before)

    def test_the_replan_route_keeps_the_chain_and_a_new_chain_stamps(self):
        # D00 T01 §9: a chain that cannot settle is re-planned. Followed end to end: the findings file is kept as
        # -chain1.md, Started is replaced (the old one in a dated note), the corrected section is committed, and a new
        # plan review, round and completion stamp it.
        self.chain(completion=("P2", True))
        own = self.root / self.FILE
        before = own.read_bytes()
        done = self.replan_now()
        kept = self.root / self.FILE.replace(".md", "-chain1.md")
        self.assertEqual((done["done"], kept.read_bytes(), own.exists()), ("moved", before, False))
        body = tg.graph(self.root)["D00 T01 §1"].body
        self.assertIn("> **Started:** 2026-10-25T00:00Z", body)
        self.assertNotIn("> **Started:** 2026-10-23T00:00Z", body)
        self.assertIn("**Corrected 2026-10-25:** re-planned with `todo-graph.py replan`; the build first began at "
                      "2026-10-23T00:00Z; its review chain is kept as `docs/reviews/00-workspace/D00-T01-s1-chain1.md`.",
                      body)
        self.start = self.commit("replan")  # the corrected section and its new Started, one commit
        own.write_text("# Review findings\n", encoding="utf-8")
        self.passed("plan", self.start)
        sha = self.build("rebuild")
        self.passed("round", sha)
        self.passed("completion", sha)
        data = self.stamp3(sha)
        self.assertEqual(data["plan"]["candidate"], self.start)
        self.assertEqual(kept.read_bytes(), before, "the stamp touched the kept chain")

    def test_a_second_replan_keeps_the_first_chain_and_a_retry_changes_nothing(self):
        self.chain(completion=("P2", True))
        self.replan_now()
        first = self.root / self.FILE.replace(".md", "-chain1.md")
        first_bytes = first.read_bytes()
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        after = todo.read_bytes()
        self.assertEqual(self.replan_now("2026-10-25T00:05Z")["done"], "already")  # a retry: nothing left to do
        self.assertEqual(todo.read_bytes(), after)
        self.commit("replan")
        (self.root / self.FILE).write_text("# Review findings\n", encoding="utf-8")
        self.passed("plan", self.head())
        self.replan_now("2026-10-26T00:00Z")
        second = self.root / self.FILE.replace(".md", "-chain2.md")
        self.assertTrue(second.exists())
        self.assertEqual(first.read_bytes(), first_bytes, "a second replan wrote over the first chain")
        # A stop after the move and before the TODO was written: the first retry finishes Started and the note while
        # preserving the archive, and a later retry leaves both files byte-identical.
        self.commit("replan 2")
        (self.root / self.FILE).write_text("# Review findings\n", encoding="utf-8")
        third = self.root / self.FILE.replace(".md", "-chain3.md")
        os.replace(self.root / self.FILE, third)
        third_bytes = third.read_bytes()
        self.assertEqual(self.replan_now("2026-10-27T00:00Z")["done"], "noted")
        self.assertIn("> **Started:** 2026-10-27T00:00Z", tg.graph(self.root)["D00 T01 §1"].body)
        self.assertIn("-chain3.md`.", tg.graph(self.root)["D00 T01 §1"].body)
        self.assertEqual(third.read_bytes(), third_bytes)
        todo_after_noted = todo.read_bytes()
        self.assertEqual(self.replan_now("2026-10-27T00:05Z")["done"], "already")
        self.assertEqual((third.read_bytes(), todo.read_bytes()), (third_bytes, todo_after_noted))

    def test_replan_cap_enforced_with_limits_1_2_absent_retry_and_routes(self):
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        own = self.root / self.FILE
        pin_file = self.root / ".conclave/reviewers.toml"

        def reset_with_pin(extra_keys):
            self.tearDown()
            type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", extra_keys)
            self.setUp()
            return self.root / "todo/00-workspace/TODO-01-a.md", self.root / self.FILE, self.root / ".conclave/reviewers.toml"

        try:
            # 1. replan_cap = 1: first replan succeeds, second is refused with unchanged bytes and no -chain2.md.
            todo, own, pin_file = reset_with_pin("pass_cap = 45\nreplan_cap = 1")
            self.passed("plan", self.start)
            self.replan_now("2026-10-25T00:00Z")
            self.start = self.commit("replan 1")
            own.write_text("# Review findings\n", encoding="utf-8")
            self.passed("plan", self.start)
            before_own, before_todo = own.read_bytes(), todo.read_bytes()
            with self.assertRaises(tg.Refused) as ctx:
                self.replan_now("2026-10-26T00:00Z")
            self.assertIn("replan_cap of 1", str(ctx.exception))
            self.assertIn("finish the current chain through completion/reconciliation", str(ctx.exception))
            self.assertEqual((own.read_bytes(), todo.read_bytes()), (before_own, before_todo))
            self.assertFalse(own.with_name(f"{own.stem}-chain2.md").exists())

            # 2. replan_cap = 2: first two succeed, interrupted retry at exact cap finishes TODO + second retry is
            #    "already", then third replan is refused for: (a) early chain, (b) eligible capped chain stamped
            #    through receipt read-back, (c) at_cap = "hold", and (d) committed plan pin overrides looser working pin.
            todo, own, pin_file = reset_with_pin("pass_cap = 4\nreplan_cap = 2")
            self.passed("plan", self.start)
            self.replan_now("2026-10-25T00:00Z")
            self.start = self.commit("replan 1")
            own.write_text("# Review findings\n", encoding="utf-8")
            self.passed("plan", self.start)
            # Simulate interrupted second replan (own already moved to -chain2.md, TODO not yet updated).
            chain2 = own.with_name(f"{own.stem}-chain2.md")
            own.rename(chain2)
            retried = self.replan_now("2026-10-26T00:00Z")
            self.assertEqual(retried["kept"], chain2.relative_to(self.root).as_posix())
            self.assertEqual(retried["done"], "noted")
            todo_after_retry, chain2_bytes = todo.read_bytes(), chain2.read_bytes()
            again = self.replan_now("2026-10-26T00:05Z")
            self.assertEqual(again["done"], "already")
            self.assertEqual((todo.read_bytes(), chain2.read_bytes()), (todo_after_retry, chain2_bytes))
            self.start = self.commit("replan 2")
            own.write_text("# Review findings\n", encoding="utf-8")
            self.passed("plan", self.start)
            # Loosen working-tree pin to replan_cap = 5: committed plan pin (replan_cap = 2) must still govern!
            pin_file.write_text(pin_file.read_text(encoding="utf-8").replace("replan_cap = 2", "replan_cap = 5"),
                                encoding="utf-8")
            before_own, before_todo = own.read_bytes(), todo.read_bytes()
            with self.assertRaises(tg.Refused) as ctx:
                self.replan_now("2026-10-27T00:00Z")
            self.assertIn("replan_cap of 2", str(ctx.exception))
            self.assertIn("finish the current chain through completion/reconciliation", str(ctx.exception))
            self.assertNotIn("stamp the current chain with", str(ctx.exception))
            self.assertEqual((own.read_bytes(), todo.read_bytes()), (before_own, before_todo))
            self.assertFalse(own.with_name(f"{own.stem}-chain3.md").exists())
            # Advance chain 3 to pass_cap = 4 with open gaps -> refusal advertises --completion <findings>:capped
            # and stamping with that exact route succeeds through receipt read-back!
            sha = self.build("build chain 3")
            self.passed("round", sha)
            self.passed("completion", sha, "P2", True)
            with open(own, "a", encoding="utf-8", newline="") as fh:
                fh.write(f"\n- Implemented: gap 1, fixed work, in {sha} at work.txt:1; pytest -> 1 passed\n")
            sha2 = self.build("fix gap 1")
            self.passed("reconciliation", sha2, "P2", True)
            before_own, before_todo = own.read_bytes(), todo.read_bytes()
            with self.assertRaises(tg.Refused) as ctx:
                self.replan_now("2026-10-27T00:10Z")
            self.assertIn(f"stamp the current chain with --completion {self.FILE}:capped", str(ctx.exception))
            self.assertNotIn("finish the current chain", str(ctx.exception))
            self.assertEqual((own.read_bytes(), todo.read_bytes()), (before_own, before_todo))
            self.assertFalse(own.with_name(f"{own.stem}-chain3.md").exists())
            todo.write_text(todo.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")
            sha3 = self.build("final post-cap fix")
            with open(own, "a", encoding="utf-8", newline="") as fh:
                fh.write(f"\n- Implemented: gap 1, fixed work, in {sha3} at work.txt:1; pytest -> 1 passed\n")
            receipt = self.stamp3(sha3, verdict="capped")
            self.assertEqual(receipt["completion"]["verdict"], "capped")

            # 3. at_cap = "hold" with replan_cap = 1: refusal names at_cap = "hold" and does not advise raising
            #    replan_cap when a committed plan pin governs; then operator commits an override at HEAD
            #    (at_cap = "ship", pass_cap = 4) -> refusal honors section_cap and advertises :capped!
            todo, own, pin_file = reset_with_pin('pass_cap = 10\nat_cap = "hold"\nreplan_cap = 1')
            self.passed("plan", self.start)
            self.replan_now("2026-10-25T00:00Z")
            self.start = self.commit("replan 1 hold")
            own.write_text("# Review findings\n", encoding="utf-8")
            self.passed("plan", self.start)
            before_own, before_todo = own.read_bytes(), todo.read_bytes()
            with self.assertRaises(tg.Refused) as ctx:
                self.replan_now("2026-10-26T00:00Z")
            self.assertIn('at_cap = "hold"', str(ctx.exception))
            self.assertIn('commit at_cap = "ship" on HEAD', str(ctx.exception))
            self.assertNotIn("raise replan_cap", str(ctx.exception))
            self.assertEqual((own.read_bytes(), todo.read_bytes()), (before_own, before_todo))
            self.assertFalse(own.with_name(f"{own.stem}-chain2.md").exists())
            sha_h = self.build("build hold chain")
            self.passed("round", sha_h)
            self.passed("completion", sha_h, "P2", True)
            with open(own, "a", encoding="utf-8", newline="") as fh:
                fh.write(f"\n- Implemented: gap 1 in {sha_h}\n")
            sha_h2 = self.build("fix hold gap 1")
            self.passed("reconciliation", sha_h2, "P2", True)
            pin_file.write_text(
                THREE_PASS_PIN.replace("pass_cap = 45", 'pass_cap = 4\nat_cap = "ship"\nreplan_cap = 1'),
                encoding="utf-8",
            )
            self.commit("operator overrides at_cap=ship and pass_cap=4")
            before_own, before_todo = own.read_bytes(), todo.read_bytes()
            with self.assertRaises(tg.Refused) as ctx:
                self.replan_now("2026-10-26T00:10Z")
            self.assertIn(f"stamp the current chain with --completion {self.FILE}:capped", str(ctx.exception))
            self.assertNotIn('at_cap = "hold"', str(ctx.exception))
            self.assertEqual((own.read_bytes(), todo.read_bytes()), (before_own, before_todo))
            self.assertFalse(own.with_name(f"{own.stem}-chain2.md").exists())

            # 3b. Terminal recurrence before pass_cap: recurrence_cap = 3 with finding_classes = true stops on pass 6
            #     (completion + 3 reconciliations after redesign) even when pass_cap = 10, so refusal advertises :capped.
            todo, own, pin_file = reset_with_pin(
                "pass_cap = 10\nrecurrence_cap = 3\nfinding_classes = true\nreplan_cap = 1"
            )
            self.passed("plan", self.start)
            self.replan_now("2026-10-25T00:00Z")
            self.start = self.commit("replan 1 recurrence")
            own.write_text("# Review findings\n", encoding="utf-8")
            self.passed("plan", self.start)
            sha_r = self.build("build rec chain")
            self.passed("round", sha_r)
            self.passed(
                "completion",
                sha_r,
                "P2",
                True,
                review=(
                    "## Gap list\n\n"
                    "1. **P2.** First sighting.\n   Class: alpha-bug\n"
                    "LENS plan-delivery: findings\nLENS record: clean\nHIGHEST: P2\nCOMPLETION: gaps"
                ),
            )
            with open(own, "a", encoding="utf-8", newline="") as fh:
                fh.write(f"\n- Implemented: gap 1 in {sha_r}\n")
            sha_r2 = self.build("fix rec 1")
            self.passed(
                "reconciliation",
                sha_r2,
                "P2",
                True,
                review=(
                    "## Gap list\n\n"
                    "1. **open, P2.** Second sighting.\n   Class: alpha-bug\n"
                    "LENS adversarial: findings\nLENS integration: clean\nLENS plan-delivery: clean\nLENS record: clean\n"
                    "HIGHEST: P2\nRECURRING: 1\nRECONCILIATION: gaps"
                ),
            )
            with open(own, "a", encoding="utf-8", newline="") as fh:
                fh.write(f"\n- Implemented: gap 1 in {sha_r2}\n")
            sha_r3 = self.build("fix rec 2")
            self.passed(
                "reconciliation",
                sha_r3,
                "P2",
                True,
                review=(
                    "## Gap list\n\n"
                    "1. **open, P2.** Third sighting.\n   Class: alpha-bug\n"
                    "LENS adversarial: findings\nLENS integration: clean\nLENS plan-delivery: clean\nLENS record: clean\n"
                    "HIGHEST: P2\nRECURRING: 1\nRECONCILIATION: gaps"
                ),
            )
            with open(own, "a", encoding="utf-8", newline="") as fh:
                fh.write(
                    "\n## Redesign: alpha-bug\n"
                    "- Cause: ad-hoc patch loop.\n"
                    "- Replacement: single owning helper.\n"
                    "- Regression: test_alpha_bug_class.\n"
                    f"- Implemented: gap 1 in {sha_r3}\n"
                )
            sha_r4 = self.build("fix rec 3 after redesign")
            self.passed(
                "reconciliation",
                sha_r4,
                "P2",
                True,
                review=(
                    "## Gap list\n\n"
                    "1. **open, P2.** Fourth sighting after redesign.\n   Class: alpha-bug\n"
                    "LENS adversarial: findings\nLENS integration: clean\nLENS plan-delivery: clean\nLENS record: clean\n"
                    "HIGHEST: P2\nRECURRING: 1\nRECONCILIATION: gaps"
                ),
            )
            before_own, before_todo = own.read_bytes(), todo.read_bytes()
            with self.assertRaises(tg.Refused) as ctx:
                self.replan_now("2026-10-26T00:20Z")
            self.assertIn(f"stamp the current chain with --completion {self.FILE}:capped", str(ctx.exception))
            self.assertNotIn("finish the current chain", str(ctx.exception))
            self.assertEqual((own.read_bytes(), todo.read_bytes()), (before_own, before_todo))
            self.assertFalse(own.with_name(f"{own.stem}-chain2.md").exists())

            # 3c. Below-blocking last pass at pass_cap on a changed section contract still qualifies for :capped
            #     (matching three_pass_ok), so replan advertises :capped and leaves files byte-identical.
            todo, own, pin_file = reset_with_pin('pass_cap = 4\nblocking = ["P1", "P2"]\nreplan_cap = 1')
            self.passed("plan", self.start)
            self.replan_now("2026-10-25T00:00Z")
            self.start = self.commit("replan 1 contract")
            own.write_text("# Review findings\n", encoding="utf-8")
            self.passed("plan", self.start)
            sha_c = self.build("build contract chain")
            self.passed("round", sha_c)
            self.passed("completion", sha_c, "P2", True)
            with open(own, "a", encoding="utf-8", newline="") as fh:
                fh.write(f"\n- Implemented: gap 1 in {sha_c}\n")
            orig_todo_text = todo.read_text(encoding="utf-8")
            todo.write_text(orig_todo_text.replace("- [ ] Work.", "- [ ] Altered work."), encoding="utf-8")
            sha_c2 = self.build("changed contract at recon")
            self.passed("reconciliation", sha_c2, "P3", True)
            todo.write_text(orig_todo_text, encoding="utf-8")
            self.commit("restore contract")
            before_own, before_todo = own.read_bytes(), todo.read_bytes()
            with self.assertRaises(tg.Refused) as ctx:
                self.replan_now("2026-10-26T00:30Z")
            self.assertIn(f"stamp the current chain with --completion {self.FILE}:capped", str(ctx.exception))
            self.assertNotIn("finish the current chain", str(ctx.exception))
            self.assertEqual((own.read_bytes(), todo.read_bytes()), (before_own, before_todo))
            self.assertFalse(own.with_name(f"{own.stem}-chain2.md").exists())
            # A failed section_contract read on that path must surface the read error rather than advising continuation.
            with mock.patch.object(tg, "section_contract", side_effect=tg.Refused("git show failed: missing commit")):
                with self.assertRaises(tg.Refused) as ctx:
                    self.replan_now("2026-10-26T00:35Z")
                self.assertIn("could not read the section contract", str(ctx.exception))
                self.assertIn("missing commit", str(ctx.exception))
                self.assertNotIn("finish the current chain", str(ctx.exception))
            self.assertEqual((own.read_bytes(), todo.read_bytes()), (before_own, before_todo))
            self.assertFalse(own.with_name(f"{own.stem}-chain2.md").exists())

            # 3d. Ready-to-stamp footers distinguish :complete, :reconciled, and :filed.
            for label, kind, top, gaps, expected_verdict in (
                ("clean completion", "completion", "none", False, "complete"),
                ("below-blocking gaps", "completion", "P3", True, "filed"),
                ("clean reconciliation", "reconciliation", "none", False, "reconciled"),
            ):
                todo, own, pin_file = reset_with_pin('pass_cap = 10\nblocking = ["P1", "P2"]\nreplan_cap = 1')
                self.passed("plan", self.start)
                self.replan_now("2026-10-25T00:00Z")
                self.start = self.commit(f"replan 1 {label}")
                own.write_text("# Review findings\n", encoding="utf-8")
                self.passed("plan", self.start)
                sha_s = self.build(f"build {label}")
                self.passed("round", sha_s)
                if kind == "completion":
                    self.passed("completion", sha_s, top, gaps)
                else:
                    self.passed("completion", sha_s, "P2", True)
                    with open(own, "a", encoding="utf-8", newline="") as fh:
                        fh.write(f"\n- Implemented: gap 1 in {sha_s}\n")
                    sha_s2 = self.build(f"fix {label}")
                    self.passed("reconciliation", sha_s2, top, gaps)
                before_own, before_todo = own.read_bytes(), todo.read_bytes()
                with self.assertRaises(tg.Refused) as ctx:
                    self.replan_now("2026-10-26T00:40Z")
                self.assertIn(f"stamp the current chain with --completion {self.FILE}:{expected_verdict}",
                              str(ctx.exception))
                if expected_verdict != "filed":
                    self.assertNotIn(":filed", str(ctx.exception))
                self.assertEqual((own.read_bytes(), todo.read_bytes()), (before_own, before_todo))
                self.assertFalse(own.with_name(f"{own.stem}-chain2.md").exists())

            # 4. Absent replan_cap: 3rd replan succeeds uninterrupted.
            todo, own, pin_file = reset_with_pin("pass_cap = 45")
            for idx, ts in enumerate(("2026-10-25T00:00Z", "2026-10-26T00:00Z", "2026-10-27T00:00Z"), 1):
                self.passed("plan", self.start)
                res = self.replan_now(ts)
                self.assertEqual(res["kept"], f"docs/reviews/00-workspace/D00-T01-s1-chain{idx}.md")
                self.start = self.commit(f"replan {idx}")
                own.write_text("# Review findings\n", encoding="utf-8")

            # 5. Fail-closed pin reads: malformed working pin, PermissionError on Path.read_bytes (even if Path.exists
            #    would return False on EACCES!), and git show failure.
            todo, own, pin_file = reset_with_pin("pass_cap = 45\nreplan_cap = 2")
            own.write_text("# Review findings\n", encoding="utf-8")  # no returned plan yet -> working pin governs
            pin_file.write_text("schema_version = 999\n", encoding="utf-8")
            before_own, before_todo = own.read_bytes(), todo.read_bytes()
            with self.assertRaises(tg.Refused) as ctx:
                self.replan_now("2026-10-25T00:00Z")
            self.assertIn("does not load", str(ctx.exception))
            self.assertEqual((own.read_bytes(), todo.read_bytes()), (before_own, before_todo))
            self.assertFalse(own.with_name(f"{own.stem}-chain1.md").exists())
            pin_file.write_text(THREE_PASS_PIN, encoding="utf-8")
            real_exists = pathlib.Path.exists
            real_read_bytes = pathlib.Path.read_bytes
            def hide_pin_exists(p):
                if p.name == "reviewers.toml":
                    return False
                return real_exists(p)
            def deny_pin_read(p):
                if p.name == "reviewers.toml":
                    raise PermissionError("access denied")
                return real_read_bytes(p)
            with mock.patch.object(pathlib.Path, "exists", hide_pin_exists), \
                 mock.patch.object(pathlib.Path, "read_bytes", deny_pin_read):
                with self.assertRaises(tg.Refused) as ctx:
                    self.replan_now("2026-10-25T00:00Z")
                self.assertIn("access denied", str(ctx.exception))
            self.assertEqual((own.read_bytes(), todo.read_bytes()), (before_own, before_todo))
            self.assertFalse(own.with_name(f"{own.stem}-chain1.md").exists())
            # Git show failure when a returned plan candidate exists must also fail closed.
            self.passed("plan", self.start)
            before_own, before_todo = own.read_bytes(), todo.read_bytes()
            real_git = tg._git
            def fail_show(r, *args):
                if args and args[0] == "show":
                    return types.SimpleNamespace(returncode=128, stdout=b"", stderr=b"fatal: bad object")
                return real_git(r, *args)
            with mock.patch.object(tg, "_git", side_effect=fail_show):
                with self.assertRaises(tg.Refused) as ctx:
                    self.replan_now("2026-10-25T00:00Z")
                self.assertIn("no reviewer pin", str(ctx.exception))
            self.assertEqual((own.read_bytes(), todo.read_bytes()), (before_own, before_todo))
            self.assertFalse(own.with_name(f"{own.stem}-chain1.md").exists())
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def test_query_rounds_lists_each_kept_chain_with_its_returned_passes(self):
        self.chain(completion=("P2", True))  # plan, round, completion: 3 returned
        self.replan_now()
        self.start = self.commit("replan")
        own = self.root / self.FILE
        own.write_text("# Review findings\n", encoding="utf-8")
        self.passed("plan", self.start, reviewer="", review="no review")  # an attempt that returned none
        self.passed("plan", self.start)
        self.replan_now("2026-10-26T00:00Z")  # chain2: one returned plan review
        self.start = self.commit("replan 2")
        own.write_text("# Review findings\n", encoding="utf-8")
        self.passed("plan", self.start)
        sha = self.build("rebuild")
        self.passed("round", sha)
        self.passed("completion", sha)
        self.stamp3(sha)
        (row,) = [r for r in tg.review_rounds(self.root)["sections"] if r["ref"] == "D00 T01 §1"]
        self.assertEqual(row["kept_chains"], [
            {"file": "docs/reviews/00-workspace/D00-T01-s1-chain1.md", "passes_returned": 3},
            {"file": "docs/reviews/00-workspace/D00-T01-s1-chain2.md", "passes_returned": 1}])
        self.assertEqual(row["rounds_spent"], 1)

    def test_replan_refuses_without_started_and_keeps_the_file(self):
        # Round 1 of D00 T01 §9: replan moved the findings file before it found the section had no Started line.
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        todo.write_text(todo.read_text(encoding="utf-8").replace("> **Started:** 2026-10-23T00:00Z\n\n", "", 1),
                        encoding="utf-8")
        own = self.root / self.FILE
        before = own.read_bytes()
        with self.assertRaises(tg.Refused) as ctx:
            self.replan_now()
        self.assertIn("has no '> **Started:**' line", str(ctx.exception))
        self.assertEqual(own.read_bytes(), before)
        self.assertEqual(list(own.parent.glob("*-chain*.md")), [])

    def test_a_retry_on_another_day_finds_the_note_and_changes_nothing(self):
        self.chain(completion=("P2", True))
        self.replan_now()
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        after = todo.read_bytes()
        self.assertEqual(tg.replan(self.root, "D00 T01 §1", "2026-10-26", "2026-10-26T09:00Z")["done"], "already")
        self.assertEqual(todo.read_bytes(), after)
        # Round 1 finding 3: a parenthetical explanation after the archive path still counts as already re-planned.
        with_note = todo.read_text(encoding="utf-8").replace(
            "-chain1.md`.", "-chain1.md` (chain 1 red on CI).", 1)
        todo.write_text(with_note, encoding="utf-8")
        after_note = todo.read_bytes()
        self.assertEqual(tg.replan(self.root, "D00 T01 §1", "2026-10-26", "2026-10-26T09:05Z")["done"], "already")
        self.assertEqual(todo.read_bytes(), after_note)

    def test_replanned_stamp_refuses_plan_review_of_obsolete_parent_commit(self):
        # Round 1 finding 2: after replan, the new plan review must cover the correction commit, not its parent.
        self.chain(completion=("P2", True))
        before_replan = self.head()
        self.replan_now()
        self.start = self.commit("replan")
        (self.root / self.FILE).write_text("# Review findings\n", encoding="utf-8")
        self.passed("plan", before_replan)
        sha = self.build("rebuild")
        self.passed("round", sha)
        self.passed("completion", sha)
        self.stamp3_refuses(sha, f"must review the correction commit ({self.start})")

    def test_replanned_plan_review_may_cover_a_plan_only_commit_after_the_correction(self):
        # The dispatcher refused the correction commit's wording, a one-line todo/ commit mended it, and the plan review
        # of that commit could never be stamped.
        self.chain(completion=("P2", True))
        self.replan_now()
        self.start = self.commit("replan")
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        todo.write_text(todo.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        refined = self.commit("mend the plan's wording")
        (self.root / self.FILE).write_text("# Review findings\n", encoding="utf-8")
        self.passed("plan", refined)
        self.assertEqual(tg.plan_record(self.root, self.FILE, "D00 T01 §1", start=self.start)["candidate"], refined)
        # One commit further, with code in it, is a review after the build began.
        later = self.build("rebuild")
        (self.root / self.FILE).write_text("# Review findings\n", encoding="utf-8")
        self.passed("plan", later)
        with self.assertRaises(tg.Refused) as ctx:
            tg.plan_record(self.root, self.FILE, "D00 T01 §1", start=self.start)
        self.assertIn("is not the commit the build began at", str(ctx.exception))
        # Nor does it help to take that code out again before the review.
        for step in (["checkout", "--", self.FILE], ["revert", "--no-edit", later]):
            subprocess.run(["git", "-C", str(self.root), *step], check=True, capture_output=True)
        (self.root / self.FILE).write_text("# Review findings\n", encoding="utf-8")
        self.passed("plan", self.head())
        with self.assertRaises(tg.Refused) as ctx:
            tg.plan_record(self.root, self.FILE, "D00 T01 §1", start=self.start)
        self.assertIn("is not the commit the build began at", str(ctx.exception))

    def test_a_plan_review_may_cover_a_merge_that_brings_only_plan_changes(self):
        # Another session re-planned its own section on a side branch: merging it built nothing, yet the merge differs
        # from its second parent by all the code the first one had built since they parted (D05 T01 §10 of ImpossibleSDK).
        self.chain(completion=("P2", True))
        self.replan_now()
        self.commit("replan")

        def git(*args):
            subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

        def judged(base, side, change=None, wanted=False):
            """Merge a side branch that wrote `side`, changed by `change` before the merge is committed."""
            git("checkout", "-q", "-B", "side", base)
            for name in side:
                path = self.root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(f"{name}\n", encoding="utf-8")
                git("add", name)
            git("commit", "-q", "-m", "the other section's plan")
            git("checkout", "-q", "-B", "work", self.start)
            git("merge", "-q", "--no-ff", "--no-commit", "side")
            if change:
                change()
                git("add", "-A")
            git("commit", "-q", "-m", "merge the side branch")
            (self.root / self.FILE).write_text("# Review findings\n", encoding="utf-8")
            candidate = self.head()
            self.passed("plan", candidate)
            try:
                if wanted:
                    return tg.plan_record(self.root, self.FILE, "D00 T01 §1", start=self.start)["candidate"] == candidate
                with self.assertRaises(tg.Refused) as ctx:
                    tg.plan_record(self.root, self.FILE, "D00 T01 §1", start=self.start)
                self.assertIn("is not the commit the build began at", str(ctx.exception))
            finally:
                (self.root / self.FILE).unlink()
                git("reset", "-q", "--hard")

        base = self.head()
        code = self.root / "src/built.txt"
        code.parent.mkdir(exist_ok=True)
        code.write_text("built after the side branch left\n", encoding="utf-8")
        self.start = self.commit("code of another section, then the correction")
        self.assertTrue(judged(base, ["todo/00-workspace/note.md"], wanted=True))
        # Code that the merge itself adds, code that it takes away, and a side branch with code are all a build.
        judged(base, ["todo/00-workspace/note.md"], lambda: (self.root / "src/slipped.txt").write_text("x\n", encoding="utf-8"))
        judged(base, ["todo/00-workspace/note.md"], code.unlink)
        judged(base, ["todo/00-workspace/note.md", "src/side.txt"])
        # A folder called " todo" is not the plan (Codex).
        judged(base, ["todo/00-workspace/note.md", " todo/payload.py"])

    def test_a_plan_review_refuses_a_merge_of_more_than_two_branches(self):
        # git cannot say what such a merge changed by itself, so it is never taken for a plan-only one.
        self.chain(completion=("P2", True))
        self.replan_now()
        self.start = self.commit("replan")

        def git(*args):
            return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, text=True).stdout.strip()
        sides = []
        for name in ("one", "two"):
            git("checkout", "-q", "-B", name, self.start)
            (self.root / f"todo/00-workspace/{name}.md").write_text(f"{name}\n", encoding="utf-8")
            sides.append(self.commit(f"plan {name}"))
        (self.root / "slipped.txt").write_text("x\n", encoding="utf-8")
        git("add", "slipped.txt")
        merge = git("commit-tree", git("write-tree"), "-p", self.start, "-p", sides[0], "-p", sides[1], "-m", "three at once")
        git("checkout", "-q", "-B", "work", merge)
        (self.root / self.FILE).write_text("# Review findings\n", encoding="utf-8")
        self.passed("plan", merge)
        with self.assertRaises(tg.Refused) as ctx:
            tg.plan_record(self.root, self.FILE, "D00 T01 §1", start=self.start)
        self.assertIn("is not the commit the build began at", str(ctx.exception))

    def test_replan_serializes_updates_to_shared_todo_file(self):
        # Round 1 finding 1: a held TODO lock blocks concurrent replan from clobbering the shared TODO file.
        self.assertGreaterEqual(tg.TODO_LOCK_WAIT_SECONDS, 30.0)
        self.chain(completion=("P2", True))
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        dispatch = tg.review_dispatch()
        todo_lock = dispatch.section_lock_path(todo)
        owned = f"{os.getpid()} {time.time() + 60:.0f} deadbeef"
        self.assertTrue(dispatch._create_exclusive(todo_lock, owned))
        self.addCleanup(dispatch.release_section, todo_lock, owned)
        before_todo = todo.read_bytes()
        own = self.root / self.FILE
        before_own = own.read_bytes()
        with unittest.mock.patch.object(tg, "TODO_LOCK_WAIT_SECONDS", 0.25):
            with self.assertRaises(tg.Refused) as ctx:
                self.replan_now()
        self.assertIn("another replan is updating", str(ctx.exception))
        self.assertEqual((todo.read_bytes(), own.read_bytes()), (before_todo, before_own))

    def test_replan_refuses_linked_domain_findings_and_retry_archive(self):
        # D00 T01 §13: replan must refuse symlinks/junctions beneath receipts on both move and retry branches.
        self.chain(completion=("P2", True))
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        own = self.root / self.FILE
        domain_dir = own.parent

        def _make_dir_link(link_path, target_path):
            if os.name == "nt":
                subprocess.run(["cmd", "/c", "mklink", "/J", str(link_path), str(target_path)],
                               check=True, capture_output=True, text=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            else:
                os.symlink(target_path, link_path, target_is_directory=True)

        with tempfile.TemporaryDirectory() as ext_tmp:
            ext = pathlib.Path(ext_tmp)
            # 1. Linked domain directory (Windows junction / POSIX symlink) containing the canonical findings filename.
            ext_domain = ext / "outside-domain"
            ext_domain.mkdir()
            ext_file = ext_domain / own.name
            ext_file.write_text("# external findings\n", encoding="utf-8")
            ext_bytes = ext_file.read_bytes()
            saved_own = own.read_bytes()
            shutil.rmtree(domain_dir)
            _make_dir_link(domain_dir, ext_domain)
            try:
                todo_before = todo.read_bytes()
                with self.assertRaises(tg.Refused) as ctx:
                    self.replan_now()
                self.assertIn("symlink or junction", str(ctx.exception))
                self.assertEqual(ext_file.read_bytes(), ext_bytes)
                self.assertEqual(sorted(p.name for p in ext_domain.iterdir()), [own.name])
                self.assertEqual(todo.read_bytes(), todo_before)
            finally:
                if os.name == "nt":
                    os.rmdir(domain_dir)
                else:
                    domain_dir.unlink()
                domain_dir.mkdir(parents=True)
                own.write_bytes(saved_own)

            # 2. Canonical findings file symlink on move branch, and linked kept archive on retry branch.
            ext_findings = ext / "outside-findings.md"
            ext_findings.write_bytes(saved_own)
            try:
                own.unlink()
                os.symlink(ext_findings, own)
                symlink_supported = True
            except OSError:
                own.write_bytes(saved_own)
                symlink_supported = False
            if symlink_supported:
                try:
                    todo_before = todo.read_bytes()
                    with self.assertRaises(tg.Refused) as ctx:
                        self.replan_now()
                    self.assertIn("symlink or junction", str(ctx.exception))
                    self.assertEqual(ext_findings.read_bytes(), saved_own)
                    self.assertEqual(sorted(p.name for p in domain_dir.iterdir()), [own.name])
                    self.assertEqual(todo.read_bytes(), todo_before)
                finally:
                    own.unlink()
                # 3. Retry branch (own absent): linked kept chain archive must be refused untouched.
                chain1 = domain_dir / own.name.replace(".md", "-chain1.md")
                os.symlink(ext_findings, chain1)
                try:
                    todo_before = todo.read_bytes()
                    with self.assertRaises(tg.Refused) as ctx:
                        self.replan_now()
                    self.assertIn("symlink or junction", str(ctx.exception))
                    self.assertEqual(ext_findings.read_bytes(), saved_own)
                    self.assertEqual(sorted(p.name for p in domain_dir.iterdir()), [chain1.name])
                    self.assertEqual(todo.read_bytes(), todo_before)
                finally:
                    chain1.unlink()
                    own.write_bytes(saved_own)
            else:
                # Even if Windows file symlinks are restricted without Developer Mode, verify linked() on each branch
                # separately so the retry assertion only matches the kept archive and never the absent canonical path.
                real_linked = tg.linked
                todo_before = todo.read_bytes()
                with unittest.mock.patch.object(
                    tg, "linked", side_effect=lambda r, rel: rel == self.FILE or real_linked(r, rel)
                ):
                    with self.assertRaises(tg.Refused) as ctx:
                        self.replan_now()
                    self.assertIn("symlink or junction", str(ctx.exception))
                    self.assertEqual(todo.read_bytes(), todo_before)
                # Retry branch (own archived already, ONLY chain1 treated as linked).
                chain1 = domain_dir / own.name.replace(".md", "-chain1.md")
                chain1_rel = chain1.relative_to(self.root).as_posix()
                os.replace(own, chain1)
                try:
                    with unittest.mock.patch.object(
                        tg, "linked", side_effect=lambda r, rel: rel == chain1_rel or real_linked(r, rel)
                    ):
                        with self.assertRaises(tg.Refused) as ctx:
                            self.replan_now()
                        self.assertIn("symlink or junction", str(ctx.exception))
                        self.assertEqual(todo.read_bytes(), todo_before)
                finally:
                    os.replace(chain1, own)

    def test_replace_contained_blocks_directory_swap_toctou(self):
        # D00 T01 §13 Round 1 finding 2: _replace_contained closes the TOCTOU window between containment check and rename.
        self.chain(completion=("P2", True))
        own = self.root / self.FILE
        domain_dir = own.parent
        dst_rel = self.FILE.replace(".md", "-chain1.md")
        dst = self.root / dst_rel
        real_replace = os.replace
        probed = [False]
        if os.name == "nt":
            # Windows pins every ancestor directory without FILE_SHARE_DELETE, blocking directory rename until replace finishes.
            def probe_pinned(src, target, *args, **kwargs):
                if not probed[0] and pathlib.Path(src) == own:
                    probed[0] = True
                    with self.assertRaises(PermissionError):
                        os.rename(domain_dir, domain_dir.with_name("swapped-domain"))
                return real_replace(src, target, *args, **kwargs)

            with unittest.mock.patch.object(os, "replace", side_effect=probe_pinned):
                tg._replace_contained(self.root, self.FILE, dst_rel)
            self.assertTrue(probed[0])
            self.assertFalse(own.exists())
            self.assertTrue(dst.is_file())
        else:
            # POSIX opens directories with O_NOFOLLOW and renames inside the pinned dir_fd even if the path is swapped.
            with tempfile.TemporaryDirectory() as ext_tmp:
                ext_domain = pathlib.Path(ext_tmp) / "outside-domain"
                ext_domain.mkdir()
                moved_dir = domain_dir.with_name("pinned-original")

                def swap_domain_before_replace(src, target, *args, **kwargs):
                    if not probed[0] and kwargs.get("src_dir_fd") is not None:
                        probed[0] = True
                        os.rename(domain_dir, moved_dir)
                        os.symlink(ext_domain, domain_dir, target_is_directory=True)
                    return real_replace(src, target, *args, **kwargs)

                try:
                    with unittest.mock.patch.object(os, "replace", side_effect=swap_domain_before_replace):
                        tg._replace_contained(self.root, self.FILE, dst_rel)
                    self.assertTrue(probed[0])
                    self.assertTrue((moved_dir / dst.name).is_file(), "rename must land inside pinned directory inode")
                    self.assertEqual(list(ext_domain.iterdir()), [], "external symlink target must remain untouched")
                finally:
                    if domain_dir.is_symlink():
                        domain_dir.unlink()
                    if moved_dir.is_dir():
                        os.rename(moved_dir, domain_dir)

    def test_replan_stale_lock_takeover_and_missing_lock_race(self):
        # D00 T01 §13: stale-lock takeover never unlinks a fresh live owner or takes over an expired lock of a live PID.
        self.chain(completion=("P2", True))
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        dispatch = tg.review_dispatch()
        todo_lock = dispatch.section_lock_path(todo)
        takeover = todo_lock.with_name(todo_lock.name + ".takeover")
        stale = "999999 1 stale000"
        fresh_live = f"{os.getpid()} {time.time() + 120:.0f} freshlive1"
        self.addCleanup(lambda: todo_lock.unlink(missing_ok=True))

        # 1. Expired lock whose PID is still alive must NOT be treated as free (Round 1 finding 1).
        expired_self = f"{os.getpid()} 1 expiredself"
        self.assertTrue(dispatch._create_exclusive(todo_lock, expired_self))
        self.assertFalse(tg._lock_owner_free(dispatch, todo_lock, expired_self.encode("ascii")))
        with self.assertRaises(tg.Refused):
            tg._acquire_todo_lock(dispatch, todo, "todo/00-workspace/TODO-01-a.md",
                                  action="replan", wait_seconds=0.15)
        self.assertEqual(todo_lock.read_text(encoding="ascii"), expired_self)
        todo_lock.unlink()
        other_live = "424242 1 expiredother"
        self.assertTrue(dispatch._create_exclusive(todo_lock, other_live))
        with unittest.mock.patch.object(dispatch, "_process_gone", return_value=False):
            self.assertFalse(tg._lock_owner_free(dispatch, todo_lock, other_live.encode("ascii")))
            with self.assertRaises(tg.Refused):
                tg._acquire_todo_lock(dispatch, todo, "todo/00-workspace/TODO-01-a.md",
                                      action="replan", wait_seconds=0.15)
        self.assertEqual(todo_lock.read_text(encoding="ascii"), other_live)
        todo_lock.unlink()

        # 2. Force the exact missing-lock race inside takeover (Round 1 finding 6):
        #    todo_lock vanishes right before takeover's read_bytes() so read_bytes() actually raises FileNotFoundError,
        #    then a fresh live worker creates fresh_live right before the retry _create_exclusive().
        self.assertTrue(dispatch._create_exclusive(todo_lock, stale))
        real_create = dispatch._create_exclusive
        stage = [0]

        def missing_lock_race_create(path, content):
            if path == takeover and stage[0] == 0:
                stage[0] = 1
                return real_create(path, content)
            if path == todo_lock and stage[0] == 1:
                # First _create_exclusive(todo_lock) inside takeover sees stale still present, then stale vanishes
                # BEFORE the immediately following todo_lock.read_bytes() call, exercising except FileNotFoundError.
                stage[0] = 2
                ok = real_create(path, content)
                self.assertFalse(ok)
                todo_lock.unlink()
                return ok
            if path == todo_lock and stage[0] == 2:
                # Inside except FileNotFoundError (takeover still held), fresh worker acquires lock before retry.
                self.assertTrue(takeover.exists(), "retry after FileNotFoundError must run while takeover is held")
                stage[0] = 3
                self.assertTrue(real_create(todo_lock, fresh_live))
                return real_create(path, content)
            return real_create(path, content)

        with unittest.mock.patch.object(dispatch, "_create_exclusive", side_effect=missing_lock_race_create), \
                unittest.mock.patch.object(tg, "REPLAN_LOCK_SECONDS", 60):
            with self.assertRaises(tg.Refused) as ctx:
                tg._acquire_todo_lock(dispatch, todo, "todo/00-workspace/TODO-01-a.md",
                                      action="replan", wait_seconds=0.25)
        self.assertIn("another replan is updating", str(ctx.exception))
        self.assertEqual(stage[0], 3, "test must exercise the FileNotFoundError branch inside takeover")
        self.assertTrue(todo_lock.is_file(), "fresh live owner's lock must never be unlinked")
        self.assertEqual(todo_lock.read_text(encoding="ascii"), fresh_live)
        self.assertFalse(takeover.exists(), "takeover lock must be released")

        # 3. Also cover the case where fresh_live replaces stale before takeover's read_bytes() runs.
        todo_lock.unlink()
        self.assertTrue(real_create(todo_lock, stale))
        injected = [False]

        def replaced_race_create(path, content):
            if path == takeover and not injected[0]:
                injected[0] = True
                ok = real_create(path, content)
                todo_lock.unlink(missing_ok=True)
                self.assertTrue(real_create(todo_lock, fresh_live))
                return ok
            return real_create(path, content)

        with unittest.mock.patch.object(dispatch, "_create_exclusive", side_effect=replaced_race_create), \
                unittest.mock.patch.object(tg, "REPLAN_LOCK_SECONDS", 60):
            with self.assertRaises(tg.Refused):
                tg._acquire_todo_lock(dispatch, todo, "todo/00-workspace/TODO-01-a.md",
                                      action="replan", wait_seconds=0.25)
        self.assertTrue(injected[0])
        self.assertEqual(todo_lock.read_text(encoding="ascii"), fresh_live)

        # 4. Now place an uncontested stale lock and verify takeover succeeds cleanly.
        todo_lock.unlink()
        self.assertTrue(real_create(todo_lock, stale))
        lock_path, owned = tg._acquire_todo_lock(dispatch, todo, "todo/00-workspace/TODO-01-a.md",
                                                 action="replan", wait_seconds=1.0)
        try:
            self.assertEqual(lock_path, todo_lock)
            self.assertEqual(todo_lock.read_text(encoding="ascii"), owned)
        finally:
            tg._release_todo_lock(dispatch, lock_path, owned)
        self.assertFalse(todo_lock.exists())

    def test_two_contenders_suspended_recovery_past_takeover_seconds_and_killed_owner(self):
        # D00 T01 §13 Completion gaps 1-3: OS-managed lock + live-PID takeover guard keep a suspended recovery worker
        # exclusive past TAKEOVER_SECONDS while releasing immediately on process kill.
        import threading
        self.chain(completion=("P2", True))
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        # Give §2 a Started line and canonical findings file so two contenders replan sibling sections in the same TODO.
        text = todo.read_text(encoding="utf-8")
        sec2 = tg.section_text(text, 2)
        sec2_started = sec2.replace("**Phase:**", "> **Started:** 2026-10-23T00:00Z\n\n**Phase:**", 1)
        todo.write_text(text.replace(sec2, sec2_started, 1), encoding="utf-8")
        s2_file = self.root / "docs/reviews/00-workspace/D00-T01-s2.md"
        s2_file.parent.mkdir(parents=True, exist_ok=True)
        s2_file.write_text("# Review findings s2\n", encoding="utf-8")
        self.commit("start §2 for two-contender recovery test")

        dispatch = tg.review_dispatch()
        todo_lock = dispatch.section_lock_path(todo)
        takeover = todo_lock.with_name(todo_lock.name + ".takeover")
        stale = "999999 1 stale000"
        self.addCleanup(lambda: todo_lock.unlink(missing_ok=True))
        self.addCleanup(lambda: takeover.unlink(missing_ok=True))
        self.addCleanup(lambda: todo_lock.with_name(todo_lock.name + ".oslock").unlink(missing_ok=True))

        # 1. Suspended recovery worker past TAKEOVER_SECONDS with a second live contender on the same TODO file.
        self.assertTrue(dispatch._create_exclusive(todo_lock, stale))
        c1_in_recovery = threading.Event()
        c2_observed_busy = threading.Event()
        resume_c1 = threading.Event()
        real_free = tg._lock_owner_free
        real_try_os = tg._try_os_lock
        real_acquire = tg._acquire_todo_lock
        real_release = tg._release_todo_lock
        lock_state = threading.Lock()
        active_holders = [0]
        max_holders = [0]
        holders_entered = [0]
        c1_paused = [False]
        free_calls = [0]
        c1_err, c2_err = [], []

        def pause_c1_before_unlink(disp, lp, raw):
            out = real_free(disp, lp, raw)
            if lp == todo_lock and out and not c1_paused[0]:
                free_calls[0] += 1
                # Second call for todo_lock is inside the takeover block right before todo_lock.unlink().
                if free_calls[0] == 2:
                    c1_paused[0] = True
                    old_ts = time.time() - 120.0
                    if takeover.exists():
                        os.utime(takeover, (old_ts, old_ts))
                    c1_in_recovery.set()
                    resume_c1.wait(timeout=15.0)
            return out

        def track_try_os(handle):
            try:
                return real_try_os(handle)
            except OSError:
                if c1_in_recovery.is_set():
                    c2_observed_busy.set()
                raise

        def counted_acquire(disp, path, rel, *args, **kwargs):
            res = real_acquire(disp, path, rel, *args, **kwargs)
            if pathlib.Path(path) == todo:
                with lock_state:
                    active_holders[0] += 1
                    holders_entered[0] += 1
                    max_holders[0] = max(max_holders[0], active_holders[0])
            return res

        def counted_release(disp, lp, owned):
            if lp == todo_lock:
                with lock_state:
                    active_holders[0] -= 1
            return real_release(disp, lp, owned)

        def run_c1():
            try:
                tg.replan(self.root, "D00 T01 §1", "2026-10-25", "2026-10-25T00:00Z")
            except BaseException as exc:
                c1_err.append(exc)

        def run_c2():
            try:
                tg.replan(self.root, "D00 T01 §2", "2026-10-25", "2026-10-25T00:00Z")
            except BaseException as exc:
                c2_err.append(exc)

        with unittest.mock.patch.object(tg, "CACHE_RUNS", False), \
                unittest.mock.patch.object(dispatch, "TAKEOVER_SECONDS", 0.05), \
                unittest.mock.patch.object(tg, "_lock_owner_free", side_effect=pause_c1_before_unlink), \
                unittest.mock.patch.object(tg, "_try_os_lock", side_effect=track_try_os), \
                unittest.mock.patch.object(tg, "_acquire_todo_lock", side_effect=counted_acquire), \
                unittest.mock.patch.object(tg, "_release_todo_lock", side_effect=counted_release):
            t1 = threading.Thread(target=run_c1)
            t1.start()
            self.assertTrue(c1_in_recovery.wait(timeout=15.0), "contender 1 must enter stale-lock recovery")
            t2 = threading.Thread(target=run_c2)
            t2.start()
            try:
                # Wait until contender 2 is actually observed colliding with the held OS lock, then hold past TAKEOVER_SECONDS.
                self.assertTrue(c2_observed_busy.wait(timeout=15.0),
                                "contender 2 must actively contend on the held OS lock before contender 1 resumes")
                time.sleep(0.15)
                self.assertEqual(holders_entered[0], 0, "neither contender may enter critical section while c1 is paused in recovery")
                self.assertTrue(takeover.is_file(), "suspended contender 1's takeover file must not be removed by age")
            finally:
                resume_c1.set()
            t1.join(timeout=30.0)
            t2.join(timeout=30.0)
        self.assertFalse(t1.is_alive())
        self.assertFalse(t2.is_alive())
        self.assertEqual(c1_err, [], c1_err)
        self.assertEqual(c2_err, [], c2_err)
        self.assertEqual(max_holders[0], 1, "at most one lock holder may own the critical section from acquire to release")
        self.assertEqual(holders_entered[0], 2, "both contenders must acquire and complete their critical sections")
        self.assertEqual(active_holders[0], 0, "both contenders must release ownership cleanly")
        rows = tg.graph(self.root)
        self.assertIn("D00-T01-s1-chain1.md", rows["D00 T01 §1"].body)
        self.assertIn("D00-T01-s2-chain1.md", rows["D00 T01 §2"].body)

        # 1a. Independent TODO files in the same domain must NOT contend on each other's per-file lock (Rec 5 finding 12).
        sibling_todo = self.root / "todo/00-workspace/TODO-02-b.md"
        sibling_todo.write_text("# sibling\n", encoding="utf-8")
        lp_a, ow_a = tg._acquire_todo_lock(dispatch, todo, "todo/00-workspace/TODO-01-a.md",
                                           action="replan", wait_seconds=1.0)
        try:
            lp_b, ow_b = tg._acquire_todo_lock(dispatch, sibling_todo, "todo/00-workspace/TODO-02-b.md",
                                               action="replan", wait_seconds=0.5)
            tg._release_todo_lock(dispatch, lp_b, ow_b)
        finally:
            tg._release_todo_lock(dispatch, lp_a, ow_a)

        # 1b. On POSIX: OS locking flocks target_path's live inode directly (with lock handoff across atomic()
        #     replacement), creating zero lock files in /tmp or .git/, so (a) an unreadable 0o000 /tmp/*.oslock for
        #     the SAME target, a read-only 0o555 .git directory, and umask 077 all succeed cleanly while preserving
        #     the TODO file's mode and locking across atomic() replacement, and (b) a FIFO target refuses in <0.5s
        #     inside a timeout=5.0 bounded child process.
        if os.name != "nt":
            import stat as _stat
            # (a) Plant an unreadable 0o000 /tmp/*.oslock for THIS exact target (`todo`), make .git read-only (0o555),
            #     and set umask 077: acquiring, atomic()-replacing, and contending on `todo` must all succeed without
            #     creating any /tmp/*.oslock or .git/conclave-locks entry or chmodding the legacy /tmp file.
            tmp_oslock = todo_lock.with_name(todo_lock.name + ".oslock")
            self.assertFalse(tmp_oslock.exists(), "POSIX inode flock must not create any /tmp/*.oslock file")
            self.assertFalse((self.root / ".git/conclave-locks").exists(), "POSIX inode flock must not touch .git")
            tmp_oslock.write_bytes(b"")
            os.chmod(tmp_oslock, 0o000)
            os.chmod(todo, 0o644)
            git_dir = self.root / ".git"
            orig_git_mode = _stat.S_IMODE(git_dir.stat().st_mode)
            os.chmod(git_dir, 0o555)
            old_mask = os.umask(0o077)
            try:
                lp_ro, ow_ro = tg._acquire_todo_lock(dispatch, todo, "todo/00-workspace/TODO-01-a.md",
                                                     action="replan", wait_seconds=1.0)
                try:
                    # Replace `todo` via atomic() while holding lock: lock handoff must keep the NEW inode OS-locked
                    # until _release_todo_lock runs, AND preserve 0o644 mode even under umask 077!
                    before_bytes = todo.read_bytes()
                    tg.atomic(todo, before_bytes)
                    self.assertEqual(_stat.S_IMODE(todo.stat().st_mode), 0o644,
                                     "atomic() must preserve TODO readability under umask 077")
                    with self.assertRaises(tg.Refused):
                        leaked = tg._acquire_os_lock(todo, tmp_oslock, todo_lock, "todo/00-workspace/TODO-01-a.md",
                                                     "replan", time.monotonic() + 0.15)
                        tg._release_os_lock(leaked)
                    with self.assertRaises(tg.Refused):
                        tg._acquire_todo_lock(dispatch, todo, "todo/00-workspace/TODO-01-a.md",
                                              action="replan", wait_seconds=0.15)
                finally:
                    tg._release_todo_lock(dispatch, lp_ro, ow_ro)
                self.assertEqual(_stat.S_IMODE(tmp_oslock.stat().st_mode), 0o000,
                                 "POSIX locking must never chmod any /tmp/*.oslock file")
                self.assertFalse((git_dir / "conclave-locks").exists())
            finally:
                os.umask(old_mask)
                os.chmod(git_dir, orig_git_mode)
                os.chmod(tmp_oslock, 0o644)
                tmp_oslock.unlink(missing_ok=True)
            # (a2) atomic() with a mismatched group on a 0o640 file must pass exact (-1, expected_gid) to fchown and
            #      refuse before publication if fchown fails, keeping the original bytes and 0o640 mode intact
            #      (Rec 8 items 18 and 22).
            grp_file = self.root / "todo/00-workspace/TODO-group.md"
            grp_file.write_text("group test\n", encoding="utf-8")
            os.chmod(grp_file, 0o640)
            real_lstat = os.lstat
            expected_gid = real_lstat(grp_file).st_gid + 99999

            def fake_other_group_lstat(p):
                st = real_lstat(p)
                if pathlib.Path(p) == grp_file:
                    return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink,
                                           st.st_uid, expected_gid, st.st_size,
                                           st.st_atime, st.st_mtime, st.st_ctime))
                return st

            with unittest.mock.patch.object(os, "lstat", side_effect=fake_other_group_lstat), \
                    unittest.mock.patch.object(os, "fchown", side_effect=PermissionError("not in project group")):
                with self.assertRaises(tg.Refused) as ctx:
                    tg.atomic(grp_file, b"updated\n")
            self.assertIn("cannot preserve ownership", str(ctx.exception))
            self.assertEqual(grp_file.read_bytes(), b"group test\n",
                             "failed group preservation must refuse before replacing original file")
            self.assertEqual(_stat.S_IMODE(grp_file.stat().st_mode), 0o640)

            # Different owner UID (Rec 10 item 26): must pass exact (expected_uid, -1) and refuse on failure.
            expected_uid = real_lstat(grp_file).st_uid + 99999

            def fake_other_owner_lstat(p):
                st = real_lstat(p)
                if pathlib.Path(p) == grp_file:
                    return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink,
                                           expected_uid, st.st_gid, st.st_size,
                                           st.st_atime, st.st_mtime, st.st_ctime))
                return st

            with unittest.mock.patch.object(os, "lstat", side_effect=fake_other_owner_lstat), \
                    unittest.mock.patch.object(os, "fchown", side_effect=PermissionError("cannot chown to original owner")):
                with self.assertRaises(tg.Refused) as ctx:
                    tg.atomic(grp_file, b"must-not-lock-out-owner\n")
            self.assertIn("cannot preserve ownership", str(ctx.exception))
            self.assertEqual(grp_file.read_bytes(), b"group test\n")

            owner_calls = []
            with unittest.mock.patch.object(os, "lstat", side_effect=fake_other_owner_lstat), \
                    unittest.mock.patch.object(os, "fchown", side_effect=lambda fd, uid, gid: owner_calls.append((uid, gid))):
                tg.atomic(grp_file, b"owner-ok\n")
            self.assertEqual(owner_calls, [(expected_uid, -1)])

            fchown_calls = []
            with unittest.mock.patch.object(os, "lstat", side_effect=fake_other_group_lstat), \
                    unittest.mock.patch.object(os, "fchown", side_effect=lambda fd, uid, gid: fchown_calls.append((uid, gid))):
                tg.atomic(grp_file, b"updated2\n")
            self.assertEqual(fchown_calls, [(-1, expected_gid)],
                             "fchown must receive exact (-1, original_gid), never a no-op -1 group")
            self.assertEqual(grp_file.read_bytes(), b"updated2\n")
            self.assertEqual(_stat.S_IMODE(grp_file.stat().st_mode), 0o640)

            # (a2b) POSIX ACL preservation: exercise the REAL _read_posix_acl (mocking os.getxattr, not _read_posix_acl)
            #       for both pathname and fd calls so disabling ACL detection fails the test (Rec 9 items 24 and 25).
            if hasattr(os, "getxattr") and hasattr(os, "setxattr") and hasattr(os, "removexattr"):
                import errno as _errno
                acl_events = []
                getxattr_calls = []
                real_fchmod = os.fchmod
                enodata = OSError(getattr(_errno, "ENODATA", 61), "No data available")

                def make_getxattr(path_result, fd_result):
                    def fake_getxattr(target, name, **kwargs):
                        getxattr_calls.append((isinstance(target, int), name, kwargs.get("follow_symlinks")))
                        res = fd_result if isinstance(target, int) else path_result
                        if isinstance(res, BaseException):
                            raise res
                        return res
                    return fake_getxattr

                # Case 1: original has a narrower access ACL (plus sticky bit 0o1000) -> preserves special bit without
                # widening group/other/mask, then restores ACL via setxattr without a post-setxattr fchmod.
                os.chmod(grp_file, 0o1640)
                with unittest.mock.patch.object(os, "getxattr", side_effect=make_getxattr(b"orig-narrow-acl", enodata)), \
                        unittest.mock.patch.object(os, "setxattr", side_effect=lambda fd, name, val: acl_events.append(("set", name, val))), \
                        unittest.mock.patch.object(os, "fchmod", side_effect=lambda fd, mode: (acl_events.append(("chmod", mode)), real_fchmod(fd, mode))):
                    tg.atomic(grp_file, b"acl-preserved\n")
                self.assertEqual(getxattr_calls, [(False, "system.posix_acl_access", False)])
                self.assertEqual(acl_events, [("chmod", 0o1600), ("set", "system.posix_acl_access", b"orig-narrow-acl")])
                # Case 2: original had no ACL (ENODATA), temp fd inherited a default ACL -> removexattr clears BEFORE fchmod.
                acl_events.clear()
                getxattr_calls.clear()
                os.chmod(grp_file, 0o640)
                with unittest.mock.patch.object(os, "getxattr", side_effect=make_getxattr(enodata, b"inherited-default-acl")), \
                        unittest.mock.patch.object(os, "removexattr", side_effect=lambda fd, name: acl_events.append(("remove", name))), \
                        unittest.mock.patch.object(os, "fchmod", side_effect=lambda fd, mode: (acl_events.append(("chmod", mode)), real_fchmod(fd, mode))):
                    tg.atomic(grp_file, b"acl-cleared\n")
                self.assertEqual(getxattr_calls, [(False, "system.posix_acl_access", False), (True, "system.posix_acl_access", None)])
                self.assertEqual(acl_events, [("remove", "system.posix_acl_access"), ("chmod", 0o640)])
                # Case 3: setxattr failure refuses before os.replace, leaving file bytes intact.
                with unittest.mock.patch.object(os, "getxattr", side_effect=make_getxattr(b"orig-narrow-acl", enodata)), \
                        unittest.mock.patch.object(os, "setxattr", side_effect=PermissionError("acl denied")):
                    with self.assertRaises(tg.Refused) as ctx:
                        tg.atomic(grp_file, b"must-not-publish\n")
                self.assertIn("cannot preserve POSIX ACL", str(ctx.exception))
                self.assertEqual(grp_file.read_bytes(), b"acl-cleared\n")
                # Case 4: kernel silently clearing S_ISGID on unprivileged fchmod is detected by fstat read-back (Rec 10 item 25).
                os.chmod(grp_file, 0o2640)
                real_fstat = os.fstat

                def stripped_setgid_fstat(fd):
                    st = real_fstat(fd)
                    return os.stat_result((st.st_mode & ~0o2000, st.st_ino, st.st_dev, st.st_nlink,
                                           st.st_uid, st.st_gid, st.st_size,
                                           st.st_atime, st.st_mtime, st.st_ctime))

                with unittest.mock.patch.object(os, "getxattr", side_effect=make_getxattr(b"orig-narrow-acl", enodata)), \
                        unittest.mock.patch.object(os, "setxattr"), \
                        unittest.mock.patch.object(os, "fstat", side_effect=stripped_setgid_fstat):
                    with self.assertRaises(tg.Refused) as ctx:
                        tg.atomic(grp_file, b"must-not-drop-setgid\n")
                self.assertIn("cannot preserve special mode bits", str(ctx.exception))
                self.assertEqual(grp_file.read_bytes(), b"acl-cleared\n")
            grp_file.unlink(missing_ok=True)

            # (a3) Finite live-inode mismatch sequence: respects deadline without hanging if deadline check breaks (Rec 8 item 23).
            mismatch_calls = [0]

            def bounded_stale_lstat(p):
                st = real_lstat(p)
                if pathlib.Path(p) == todo:
                    mismatch_calls[0] += 1
                    # 5 mismatches * 0.05s = 0.25s > 0.15s deadline; call 6 returns real st so a broken deadline check
                    # fails assertRaises(Refused) promptly instead of hanging forever.
                    if mismatch_calls[0] <= 5:
                        return os.stat_result((st.st_mode, st.st_ino + 1, st.st_dev, st.st_nlink,
                                               st.st_uid, st.st_gid, st.st_size,
                                               st.st_atime, st.st_mtime, st.st_ctime))
                return st

            with unittest.mock.patch.object(os, "lstat", side_effect=bounded_stale_lstat):
                with self.assertRaises(tg.Refused):
                    leaked_fd = tg._acquire_os_lock(todo, tmp_oslock, todo_lock, "todo/00-workspace/TODO-01-a.md",
                                                    "replan", time.monotonic() + 0.15)
                    tg._release_os_lock(leaked_fd)
            # (b) Pre-planted FIFO at the lock target refuses in <0.5s inside a timeout=5.0 bounded child.
            fifo_target = self.root / "todo/00-workspace/TODO-fifo.md"
            fifo_target.unlink(missing_ok=True)
            os.mkfifo(fifo_target)
            self.addCleanup(lambda: fifo_target.unlink(missing_ok=True))
            fifo_probe = (
                "import pathlib, sys, time\n"
                f"sys.path.insert(0, {str(pathlib.Path(tg.__file__).resolve().parent)!r})\n"
                "import todo_graph as tg\n"
                "d = tg._todo_lock_backend()\n"
                "t0 = time.monotonic()\n"
                "try:\n"
                "    tg._acquire_todo_lock(d, pathlib.Path(sys.argv[1]), 'todo/00-workspace/TODO-fifo.md', "
                "action='replan', wait_seconds=0.5)\n"
                "    sys.exit(2)\n"
                "except tg.Refused as exc:\n"
                "    print(f'{time.monotonic() - t0:.4f} {exc}')\n"
            )
            probe = subprocess.run([sys.executable, "-c", fifo_probe, str(fifo_target)],
                                   capture_output=True, text=True, timeout=5.0)
            self.assertEqual(probe.returncode, 0, f"FIFO probe failed: {probe.stdout} {probe.stderr}")
            elapsed_str, _, msg = probe.stdout.strip().partition(" ")
            self.assertLess(float(elapsed_str), 0.5, f"FIFO refusal exceeded 0.5s: {probe.stdout}")
            self.assertIn("not a regular file or directory", msg)

        # 2. Defense-in-depth: a live PID's backdated takeover file is never removed by age even if .oslock is free.
        self.assertTrue(dispatch._create_exclusive(todo_lock, stale))
        live_takeover = f"{os.getpid()} 1 livetak0"
        self.assertTrue(dispatch._create_exclusive(takeover, live_takeover))
        old_ts = time.time() - 120.0
        os.utime(takeover, (old_ts, old_ts))
        with unittest.mock.patch.object(dispatch, "TAKEOVER_SECONDS", 0.05):
            with self.assertRaises(tg.Refused):
                tg._acquire_todo_lock(dispatch, todo, "todo/00-workspace/TODO-01-a.md",
                                      action="replan", wait_seconds=0.15)
        self.assertEqual(takeover.read_text(encoding="ascii"), live_takeover)
        takeover.unlink()
        todo_lock.unlink()

        # 3. Real cross-process abrupt kill releases the OS-managed lock immediately and lets recovery succeed.
        holder_code = (
            "import pathlib, sys, time; "
            f"sys.path.insert(0, {str(pathlib.Path(tg.__file__).resolve().parent)!r}); "
            "import todo_graph as tg; "
            "d = tg._todo_lock_backend(); "
            "tg._acquire_todo_lock(d, pathlib.Path(sys.argv[1]), 'todo/00-workspace/TODO-01-a.md', action='replan'); "
            "print('LOCKED', flush=True); "
            "time.sleep(60)"
        )
        kwargs = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
        proc = subprocess.Popen([sys.executable, "-c", holder_code, str(todo)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)
        try:
            ready = proc.stdout.readline().strip()
            if ready != "LOCKED":
                self.fail(f"child failed to lock (got {ready!r}): {proc.stderr.read()}")
            with self.assertRaises(tg.Refused):
                tg._acquire_todo_lock(dispatch, todo, "todo/00-workspace/TODO-01-a.md",
                                      action="replan", wait_seconds=0.15)
            proc.kill()
            proc.wait(timeout=10.0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10.0)
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()
        self.assertTrue(todo_lock.is_file(), "killed process leaves its lockfile behind for stale-lock recovery")
        lock_path, owned = tg._acquire_todo_lock(dispatch, todo, "todo/00-workspace/TODO-01-a.md",
                                                 action="replan", wait_seconds=2.0)
        try:
            self.assertEqual(todo_lock.read_text(encoding="ascii"), owned)
        finally:
            tg._release_todo_lock(dispatch, lock_path, owned)
        self.assertFalse(todo_lock.exists())

    def test_replan_rolls_back_archive_when_todo_write_refuses(self):
        # D00 T01 §13 Rec 11 finding 27: when replan's TODO write refuses (e.g. ownership preservation on another
        # account's TODO), the canonical findings file stays in place with no leftover archive entry.
        import errno
        import stat
        self.live()
        self.passed("plan", self.sha)
        self.commit("findings")
        own = self.root / self.FILE
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        if os.name != "nt":
            os.chmod(own, 0o644)
        before_own = own.read_bytes()
        before_own_stat = own.stat()
        before_todo = todo.read_bytes()
        real_atomic = tg.atomic

        def refuse_todo(p, data):
            if pathlib.Path(p).resolve() == todo.resolve():
                raise tg.Refused("cannot preserve ownership of todo")
            return real_atomic(p, data)

        with unittest.mock.patch.object(tg, "atomic", side_effect=refuse_todo):
            with self.assertRaises(tg.Refused) as ctx:
                tg.replan(self.root, "D00 T01 §1", "2026-10-20", "2026-10-20T12:00Z")
        self.assertIn("cannot preserve ownership", str(ctx.exception))
        self.assertTrue(own.is_file())
        self.assertEqual(own.read_bytes(), before_own)
        self.assertEqual(list(own.parent.glob("*-chain*.md")), [])
        self.assertEqual(todo.read_bytes(), before_todo)
        after_own_stat = own.stat()
        self.assertEqual(after_own_stat.st_ino, before_own_stat.st_ino)
        self.assertEqual(stat.S_IMODE(after_own_stat.st_mode), stat.S_IMODE(before_own_stat.st_mode))
        if os.name != "nt":
            # End-to-end POSIX ownership-preservation refusal through real atomic() without patching atomic.
            real_lstat = os.lstat
            todo_key = (todo.lstat().st_dev, todo.lstat().st_ino)
            other_uid = os.getuid() + 1

            def fake_lstat(p, *args, **kwargs):
                st = real_lstat(p, *args, **kwargs)
                if (st.st_dev, st.st_ino) == todo_key:
                    return os.stat_result((
                        st.st_mode, st.st_ino, st.st_dev, st.st_nlink,
                        other_uid, st.st_gid, st.st_size, st.st_atime, st.st_mtime, st.st_ctime,
                    ))
                return st

            old_umask = os.umask(0o077)
            try:
                with unittest.mock.patch.object(os, "lstat", side_effect=fake_lstat), \
                        unittest.mock.patch.object(os, "fchown", side_effect=PermissionError(errno.EPERM, "denied")):
                    with self.assertRaises(tg.Refused) as ctx2:
                        tg.replan(self.root, "D00 T01 §1", "2026-10-20", "2026-10-20T12:00Z")
            finally:
                os.umask(old_umask)
            self.assertIn("cannot preserve ownership", str(ctx2.exception))
            self.assertTrue(own.is_file())
            self.assertEqual(own.read_bytes(), before_own)
            self.assertEqual(list(own.parent.glob("*-chain*.md")), [])
            self.assertEqual(todo.read_bytes(), before_todo)
            self.assertEqual(own.stat().st_ino, before_own_stat.st_ino)
            self.assertEqual(stat.S_IMODE(own.stat().st_mode), 0o644)

        # D00 T01 §13 Rec 13 finding 31: a Windows sharing violation (or any unreadable-destination failure during
        # os.replace) denies both TODO publication and reopening the TODO during rollback, yet replan still restores
        # the canonical findings file while the destination remains locked.
        real_replace_contained = tg._replace_contained
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateFileW.restype = wintypes.HANDLE
            k32.CreateFileW.argtypes = (
                wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
            )
            k32.CloseHandle.argtypes = (wintypes.HANDLE,)
            invalid = wintypes.HANDLE(-1).value
            held_handle = [invalid]

            def lock_todo_after_archive(root_arg, src_rel, dst_rel):
                res = real_replace_contained(root_arg, src_rel, dst_rel)
                if held_handle[0] == invalid and src_rel == self.FILE:
                    # GENERIC_READ with dwShareMode=0 denies both os.replace and read_bytes() until closed.
                    h = k32.CreateFileW(str(todo), 0x80000000, 0, None, 3, 0x80, None)
                    self.assertNotEqual(h, invalid, f"CreateFileW failed: {ctypes.get_last_error()}")
                    held_handle[0] = h
                return res

            try:
                with unittest.mock.patch.object(tg, "_replace_contained", side_effect=lock_todo_after_archive):
                    with self.assertRaises(PermissionError):
                        tg.replan(self.root, "D00 T01 §1", "2026-10-20", "2026-10-20T12:00Z")
                self.assertNotEqual(held_handle[0], invalid)
                # While the exclusive handle is STILL open, canonical findings are already back and no archive remains.
                self.assertTrue(own.is_file())
                self.assertEqual(own.read_bytes(), before_own)
                self.assertEqual(list(own.parent.glob("*-chain*.md")), [])
                self.assertEqual(own.stat().st_ino, before_own_stat.st_ino)
            finally:
                if held_handle[0] != invalid:
                    k32.CloseHandle(held_handle[0])
            self.assertEqual(todo.read_bytes(), before_todo)
        else:
            real_os_replace = os.replace
            real_read_bytes = pathlib.Path.read_bytes
            todo_locked = [False]
            todo_resolved = todo.resolve()

            def deny_replace(src, dst, *args, **kwargs):
                if not args and not kwargs and pathlib.Path(dst).resolve() == todo_resolved:
                    todo_locked[0] = True
                    raise PermissionError(errno.EACCES, "simulated sharing violation on replace")
                return real_os_replace(src, dst, *args, **kwargs)

            def deny_read(p):
                if todo_locked[0] and p.resolve() == todo_resolved:
                    raise PermissionError(errno.EACCES, "simulated sharing violation on read")
                return real_read_bytes(p)

            with unittest.mock.patch.object(os, "replace", side_effect=deny_replace), \
                    unittest.mock.patch.object(pathlib.Path, "read_bytes", deny_read):
                with self.assertRaises(PermissionError):
                    tg.replan(self.root, "D00 T01 §1", "2026-10-20", "2026-10-20T12:00Z")
            self.assertTrue(todo_locked[0])
            self.assertTrue(own.is_file())
            self.assertEqual(own.read_bytes(), before_own)
            self.assertEqual(list(own.parent.glob("*-chain*.md")), [])
            self.assertEqual(own.stat().st_ino, before_own_stat.st_ino)
            self.assertEqual(todo.read_bytes(), before_todo)

        # D00 T01 §13 Rec 12 finding 29: cancellation arriving after atomic() publishes the updated TODO must keep the
        # archived chain file in place so a retry reports "already" with the referenced archive still present.
        def interrupt_after_publish(p, data):
            res = real_atomic(p, data)
            if pathlib.Path(p).resolve() == todo.resolve():
                raise KeyboardInterrupt("post-publish interrupt")
            return res

        with unittest.mock.patch.object(tg, "atomic", side_effect=interrupt_after_publish):
            with self.assertRaises(KeyboardInterrupt):
                tg.replan(self.root, "D00 T01 §1", "2026-10-20", "2026-10-20T12:00Z")
        kept = own.with_name(f"{own.stem}-chain1.md")
        self.assertFalse(own.exists(), "canonical findings must stay archived once the updated TODO is published")
        self.assertTrue(kept.is_file(), "referenced archive must remain on disk after post-publish cancellation")
        self.assertEqual(kept.read_bytes(), before_own)
        self.assertEqual(kept.stat().st_ino, before_own_stat.st_ino)
        self.assertIn("D00-T01-s1-chain1.md", todo.read_text(encoding="utf-8"))
        retry = tg.replan(self.root, "D00 T01 §1", "2026-10-20", "2026-10-20T12:05Z")
        self.assertEqual(retry["done"], "already")
        self.assertEqual(retry["kept"], kept.relative_to(self.root).as_posix())
        self.assertTrue(kept.is_file())
        self.assertFalse(own.exists())

    def test_replan_async_interrupt_unreadable_destination_keeps_archive_on_both_sides(self):
        # D00 T01 §9 (filed P3 item 29 + chain 3 plan review findings 2 and 3): an async BaseException
        # (KeyboardInterrupt) with an unreadable or status-unavailable destination keeps moved_rel archived on both
        # sides of os.replace so retry recovers cleanly ("already" after publish, "noted" before publish).
        import errno
        real_os_replace = os.replace
        real_read_bytes = pathlib.Path.read_bytes
        real_is_file = pathlib.Path.is_file

        # 1. Post-publish interrupt at the os.replace-to-flag boundary with denied read_bytes() -> retry "already".
        self.chain(completion=("P2", True))
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        own = self.root / self.FILE
        before_own = own.read_bytes()
        todo_resolved = todo.resolve()
        deny_todo = [False]

        def interrupt_after_replace(src, dst, *args, **kwargs):
            res = real_os_replace(src, dst, *args, **kwargs)
            if not args and not kwargs and pathlib.Path(dst).resolve() == todo_resolved:
                deny_todo[0] = True
                raise KeyboardInterrupt("interrupt between os.replace and _ATOMIC_STATE.replaced")
            return res

        def deny_read(p):
            if deny_todo[0] and p.resolve() == todo_resolved:
                raise PermissionError(errno.EACCES, "simulated exclusive handle on read")
            return real_read_bytes(p)

        with unittest.mock.patch.object(os, "replace", side_effect=interrupt_after_replace), \
                unittest.mock.patch.object(pathlib.Path, "read_bytes", deny_read):
            with self.assertRaises(KeyboardInterrupt):
                tg.replan(self.root, "D00 T01 §1", "2026-10-20", "2026-10-20T12:00Z")
        deny_todo[0] = False
        kept1 = own.with_name(f"{own.stem}-chain1.md")
        self.assertFalse(own.exists(), "post-publish interrupt with denied read must keep moved_rel archived")
        self.assertTrue(kept1.is_file())
        self.assertEqual(kept1.read_bytes(), before_own)
        self.assertIn("D00-T01-s1-chain1.md", todo.read_text(encoding="utf-8"))
        retry1 = tg.replan(self.root, "D00 T01 §1", "2026-10-20", "2026-10-20T12:05Z")
        self.assertEqual(retry1["done"], "already")
        self.assertEqual(retry1["kept"], kept1.relative_to(self.root).as_posix())
        self.assertEqual(kept1.read_bytes(), before_own)

        # 2. Post-publish interrupt with status-unavailable (is_file() returns False) and denied read -> retry "already".
        own.write_bytes(before_own)
        deny_todo[0] = False

        def status_unavailable(p):
            if deny_todo[0] and p.resolve() == todo_resolved:
                return False
            return real_is_file(p)

        with unittest.mock.patch.object(os, "replace", side_effect=interrupt_after_replace), \
                unittest.mock.patch.object(pathlib.Path, "is_file", status_unavailable), \
                unittest.mock.patch.object(pathlib.Path, "read_bytes", deny_read):
            with self.assertRaises(KeyboardInterrupt):
                tg.replan(self.root, "D00 T01 §1", "2026-10-20", "2026-10-20T12:10Z")
        deny_todo[0] = False
        kept2 = own.with_name(f"{own.stem}-chain2.md")
        self.assertFalse(own.exists(), "status-unavailable destination must not bypass read_bytes() to roll back")
        self.assertTrue(kept2.is_file())
        self.assertEqual(kept2.read_bytes(), before_own)
        self.assertIn("D00-T01-s1-chain2.md", todo.read_text(encoding="utf-8"))
        retry2 = tg.replan(self.root, "D00 T01 §1", "2026-10-20", "2026-10-20T12:15Z")
        self.assertEqual(retry2["done"], "already")
        self.assertEqual(retry2["kept"], kept2.relative_to(self.root).as_posix())

        # 3. Pre-publish interrupt before os.replace with unreadable destination -> keep archive, retry "noted".
        own.write_bytes(before_own)
        before_todo3 = todo.read_bytes()
        deny_todo[0] = False

        def interrupt_before_replace(src, dst, *args, **kwargs):
            if not args and not kwargs and pathlib.Path(dst).resolve() == todo_resolved:
                deny_todo[0] = True
                raise KeyboardInterrupt("interrupt before os.replace with unreadable destination")
            return real_os_replace(src, dst, *args, **kwargs)

        with unittest.mock.patch.object(os, "replace", side_effect=interrupt_before_replace), \
                unittest.mock.patch.object(pathlib.Path, "read_bytes", deny_read):
            with self.assertRaises(KeyboardInterrupt):
                tg.replan(self.root, "D00 T01 §1", "2026-10-20", "2026-10-20T12:20Z")
        deny_todo[0] = False
        kept3 = own.with_name(f"{own.stem}-chain3.md")
        self.assertFalse(own.exists(), "pre-publish interrupt with unreadable destination keeps archive conservatively")
        self.assertTrue(kept3.is_file())
        self.assertEqual(kept3.read_bytes(), before_own)
        self.assertEqual(todo.read_bytes(), before_todo3)
        retry3 = tg.replan(self.root, "D00 T01 §1", "2026-10-20", "2026-10-20T12:25Z")
        self.assertEqual(retry3["done"], "noted")
        self.assertEqual(retry3["kept"], kept3.relative_to(self.root).as_posix())
        self.assertEqual(kept3.read_bytes(), before_own)
        self.assertIn("D00-T01-s1-chain3.md", todo.read_text(encoding="utf-8"))
        self.assertIn("> **Started:** 2026-10-20T12:25Z", todo.read_text(encoding="utf-8"))

    def test_query_rounds_refuses_symlinked_kept_chain(self):
        # D00 T01 §9 (chain 3 plan review finding 1): kept_chains() / query rounds must refuse any symlinked
        # or junction-reached -chain<k>.md archive instead of reading another section's pass count.
        self.chain(completion=("P2", True))
        own = self.root / self.FILE
        domain_dir = own.parent
        saved_own = own.read_bytes()

        def _make_dir_link(link_path, target_path):
            if os.name == "nt":
                subprocess.run(["cmd", "/c", "mklink", "/J", str(link_path), str(target_path)],
                               check=True, capture_output=True, text=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            else:
                os.symlink(target_path, link_path, target_is_directory=True)

        with tempfile.TemporaryDirectory() as ext_tmp:
            ext = pathlib.Path(ext_tmp)
            # 1. Linked domain directory (Windows junction / POSIX symlink) holding a -chain1.md file.
            ext_domain = ext / "outside-domain"
            ext_domain.mkdir()
            (ext_domain / f"{own.stem}-chain1.md").write_bytes(saved_own)
            shutil.rmtree(domain_dir)
            _make_dir_link(domain_dir, ext_domain)
            try:
                with self.assertRaises(tg.Refused) as ctx:
                    tg.review_rounds(self.root)
                self.assertIn("symlink or junction", str(ctx.exception))
            finally:
                if os.name == "nt":
                    os.rmdir(domain_dir)
                else:
                    domain_dir.unlink()
                domain_dir.mkdir(parents=True)

    def test_query_rounds_refuses_direct_file_symlink_kept_chain(self):
        # D00 T01 §9 (Round 1 finding 3): test the direct -chain1.md file symlink in its own test, skipping only
        # the known missing-privilege condition on Windows and letting unexpected OSErrors fail.
        import errno
        self.chain(completion=("P2", True))
        own = self.root / self.FILE
        saved_own = own.read_bytes()
        with tempfile.TemporaryDirectory() as ext_tmp:
            other_findings = pathlib.Path(ext_tmp) / "other-section.md"
            other_findings.write_bytes(saved_own)
            chain1 = own.with_name(f"{own.stem}-chain1.md")
            try:
                os.symlink(other_findings, chain1)
            except OSError as exc:
                if os.name == "nt" and (getattr(exc, "winerror", None) == 1314 or exc.errno == errno.EPERM):
                    self.skipTest(f"file symlinks require elevated privilege on this Windows host: {exc}")
                raise
            try:
                with self.assertRaises(tg.Refused) as ctx:
                    tg.review_rounds(self.root)
                self.assertIn("symlink or junction", str(ctx.exception))
            finally:
                chain1.unlink()

    def test_query_rounds_surfaces_unreadable_review_directory(self):
        # D00 T01 §9 (Round 1 finding 2): kept_chain_files() must surface directory permission errors instead of
        # silently returning an empty history via Path.glob().
        import errno
        self.chain(completion=("P2", True))
        own = self.root / self.FILE
        review_dir = own.parent.resolve()
        real_scandir = os.scandir

        def deny_scandir(path="."):
            if pathlib.Path(path).resolve() == review_dir:
                raise PermissionError(errno.EACCES, "simulated unreadable review directory", str(path))
            return real_scandir(path)

        with unittest.mock.patch.object(os, "scandir", side_effect=deny_scandir):
            with self.assertRaises(PermissionError):
                tg.review_rounds(self.root)

    def test_query_rounds_handle_read_defeats_post_validation_and_post_scandir_symlink_swap(self):
        # D00 T01 §9 (Completion review Gap 1): prove deterministically that handle-verified reading never attributes
        # another section's passes when a regular archive is swapped for a symlink after validation or after scandir.
        # Against the superseded validate-then-open implementation (71c0cc91), swapping inside _contained_path makes
        # read_bytes() follow the symlink and report the external target's pass count.
        import errno
        self.chain(completion=("P2", True))
        own = self.root / self.FILE
        other_bytes = own.read_bytes()  # 3 returned passes (plan + round + completion)
        # Build a 1-pass archive (plan only) so any leak from other_bytes (3 passes) is unmistakable.
        plan_only = other_bytes.split(b"\n## Round 1:", 1)[0] + b"\n"
        chain1 = own.with_name(f"{own.stem}-chain1.md")
        chain1.write_bytes(plan_only)
        own.unlink()

        with tempfile.TemporaryDirectory() as ext_tmp:
            ext_target = pathlib.Path(ext_tmp) / "other-section.md"
            ext_target.write_bytes(other_bytes)
            # Probe file symlink support cleanly; skip only on Windows missing-privilege error 1314/EPERM.
            probe = pathlib.Path(ext_tmp) / "probe.md"
            try:
                os.symlink(ext_target, probe)
                probe.unlink()
            except OSError as exc:
                if os.name == "nt" and (getattr(exc, "winerror", None) == 1314 or exc.errno == errno.EPERM):
                    self.skipTest(f"file symlinks require elevated privilege on this Windows host: {exc}")
                raise

            # 1. Post-_contained_path swap: fails against 71c0cc91 (which calls _contained_path then read_bytes() and
            #    reports 3 passes from ext_target); passes against _read_contained_bytes (reports original 1 pass).
            real_contained = tg._contained_path
            chain1_rel = chain1.relative_to(self.root).as_posix()

            def swap_after_contained(root_arg, rel_arg, label_arg):
                res = real_contained(root_arg, rel_arg, label_arg)
                if rel_arg.replace("\\", "/") == chain1_rel and not chain1.is_symlink():
                    chain1.unlink()
                    os.symlink(ext_target, chain1)
                return res

            with unittest.mock.patch.object(tg, "_contained_path", side_effect=swap_after_contained):
                rounds = tg.review_rounds(self.root)
            sec = [s for s in rounds["sections"] if s["ref"] == "D00 T01 §1"]
            self.assertEqual(len(sec), 1)
            self.assertEqual(sec[0]["kept_chains"], [{"file": chain1_rel, "passes_returned": 1}])

            # 2. Post-scandir swap: entry is regular when scandir returns, then replaced with a symlink before open;
            #    _read_contained_bytes refuses via O_NOFOLLOW / FILE_FLAG_OPEN_REPARSE_POINT (never reports 3 passes).
            real_scandir = os.scandir
            review_dir = chain1.parent.resolve()
            swapped = [False]

            class _SwappingScandir:
                def __init__(self, inner):
                    self._inner = inner

                def __enter__(self):
                    entries = list(self._inner.__enter__())
                    if not swapped[0]:
                        swapped[0] = True
                        chain1.unlink()
                        os.symlink(ext_target, chain1)
                    return entries

                def __exit__(self, *exc):
                    return self._inner.__exit__(*exc)

            def scandir_then_swap(path="."):
                cm = real_scandir(path)
                if pathlib.Path(path).resolve() == review_dir:
                    return _SwappingScandir(cm)
                return cm

            with unittest.mock.patch.object(os, "scandir", side_effect=scandir_then_swap):
                with self.assertRaises(tg.Refused) as ctx:
                    tg.review_rounds(self.root)
            self.assertIn("symlink or junction", str(ctx.exception))
            self.assertTrue(swapped[0])
            if chain1.is_symlink() or chain1.exists():
                chain1.unlink()

    def test_fallback_lock_backend_matches_review_dispatch(self):
        # D00 T01 §13 Round 1 finding 5: standalone todo-kit fallback must stay aligned with review-dispatch.py.
        dispatch = tg.review_dispatch()
        fb = tg._fallback_lock_backend()
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        self.assertEqual(fb.LOCK_GRACE_SECONDS, dispatch.LOCK_GRACE_SECONDS)
        self.assertEqual(fb.TAKEOVER_SECONDS, dispatch.TAKEOVER_SECONDS)
        self.assertEqual(fb.section_lock_path(todo), dispatch.section_lock_path(todo))

    def test_cross_todo_stamp_rollback_serializes_on_repo_lock(self):
        # D00 T01 §13 Round 1 finding 3: repo_lock serializes shared implementation-plan.md across different TODO files
        # so a failed stamp rollback in TODO-01-a never clobbers a concurrent stamp in TODO-02-b.
        import threading
        todo_b = self.root / "todo/00-workspace/TODO-02-b.md"
        todo_b.write_text(
            todo_file([(1, "Second feature", 0, "none", "--")], ident="bravo")
            .replace("- [ ] Work.", "- [x] Work.")
            .replace("**Test checkpoint:**", STARTED + "**Test checkpoint:**"),
            encoding="utf-8",
        )
        self.index("TODO-02-b.md")
        tg.projections(self.root, sync=True)
        b_start = self.commit("start bravo")
        # Prepare a complete 3-pass review chain for D00 T01 §1 (TODO-01-a) and D00 T02 §1 (TODO-02-b).
        sha_a = self.chain()
        b_rel = "docs/reviews/00-workspace/D00-T02-s1.md"
        b_file = self.root / b_rel
        b_file.parent.mkdir(parents=True, exist_ok=True)
        b_file.write_text("# Review findings\n", encoding="utf-8")
        orig_file = self.FILE
        self.FILE = b_rel
        try:
            self.passed("plan", b_start)
            (self.root / "b.txt").write_text("b\n", encoding="utf-8")
            sha_b = self.commit("build b")
            self.passed("round", sha_b)
            self.passed("completion", sha_b)
        finally:
            self.FILE = orig_file

        def stamp_b():
            return tg.stamp(
                self.root, "D00 T02 §1", sha_b,
                [{"round": 1, "report": b_rel, "verdict": "clean"}],
                ["true -> ok"], "2026-10-24",
                completion={"report": b_rel, "verdict": "complete"},
                plan=b_rel,
            )

        with unittest.mock.patch.object(tg, "CACHE_RUNS", False):
            # Cross-TODO stamp rollback (finding 3): A fails projections() and rolls back while B waits on repo_lock.
            real_proj = tg.projections
            real_repo_lock = tg._acquire_repo_lock
            real_todo_lock = tg._acquire_todo_lock
            a_in_proj = threading.Event()
            b_entered_repo_lock = threading.Event()
            b_passed_repo_lock = threading.Event()
            b_wrote_plan = threading.Event()
            b_err = []
            failed_once = [False]
            repo_calls = [0]

            def track_repo_lock(dispatch, root, action="update", **kwargs):
                repo_calls[0] += 1
                if repo_calls[0] >= 2:
                    b_entered_repo_lock.set()
                return real_repo_lock(dispatch, root, action=action, **kwargs)

            def track_todo_lock(dispatch, path, rel, action="update", **kwargs):
                if str(rel).endswith("TODO-02-b.md"):
                    b_passed_repo_lock.set()
                return real_todo_lock(dispatch, path, rel, action=action, **kwargs)

            def fail_first_proj(root, sync=False):
                if not failed_once[0]:
                    failed_once[0] = True
                    a_in_proj.set()
                    b_entered_repo_lock.wait(timeout=15.0)
                    # With repo_lock held, B never reaches TODO-02-b's lock; without it, B passes and writes plan first.
                    if b_passed_repo_lock.wait(timeout=0.3):
                        b_wrote_plan.wait(timeout=20.0)
                    raise OSError("simulated plan write failure in TODO-01-a")
                out = real_proj(root, sync=sync)
                b_wrote_plan.set()
                return out

            def run_stamp_b():
                a_in_proj.wait(timeout=5.0)
                try:
                    stamp_b()
                except BaseException as exc:
                    b_err.append(exc)

            t_b = threading.Thread(target=run_stamp_b)
            t_b.start()
            try:
                with unittest.mock.patch.object(tg, "projections", side_effect=fail_first_proj), \
                        unittest.mock.patch.object(tg, "_acquire_repo_lock", side_effect=track_repo_lock), \
                        unittest.mock.patch.object(tg, "_acquire_todo_lock", side_effect=track_todo_lock):
                    with self.assertRaises(OSError):
                        self.stamp3(sha_a)
            finally:
                a_in_proj.set()
                t_b.join(timeout=30.0)
            self.assertFalse(t_b.is_alive())
            self.assertEqual(b_err, [], f"TODO-02-b stamp failed: {b_err}")
            rows = tg.graph(self.root)
            self.assertFalse(rows["D00 T01 §1"].done, "failed TODO-01-a stamp must roll back")
            self.assertTrue(rows["D00 T02 §1"].done, "TODO-02-b stamp must survive TODO-01-a rollback")
            plan_text = (self.root / "todo/implementation-plan.md").read_text(encoding="utf-8")
            self.assertRegex(plan_text, r"\[x\]\s*\|\s*D00 T02 §1", "plan must still show D00 T02 §1 done")

    def test_queued_replan_racing_behind_stamp_refuses_without_archiving(self):
        # D00 T01 §13: if stamp closes a section while replan waits on todo_lock, replan rechecks under lock and refuses.
        sha = self.chain()
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        own = self.root / self.FILE
        own_before = own.read_bytes()
        real_acquire = tg._acquire_todo_lock
        stamped_first = [False]

        def stamp_before_replan_locks(dispatch, path, rel, action="update", **kwargs):
            if action == "replan" and not stamped_first[0]:
                stamped_first[0] = True
                # stamp runs to completion on §1 while replan already passed its pre-lock row.done check.
                self.stamp3(sha)
            return real_acquire(dispatch, path, rel, action=action, **kwargs)

        with unittest.mock.patch.object(tg, "_acquire_todo_lock", side_effect=stamp_before_replan_locks):
            with self.assertRaises(tg.Refused) as ctx:
                self.replan_now()
        self.assertIn("is stamped", str(ctx.exception))
        self.assertTrue(stamped_first[0])
        self.assertTrue(own.is_file(), "canonical findings must not be archived after stamp closed the section")
        self.assertEqual(own.read_bytes(), own_before)
        self.assertEqual(list(own.parent.glob("*-chain*.md")), [])
        rows = tg.graph(self.root)
        self.assertTrue(rows["D00 T01 §1"].done)
        self.assertTrue((self.root / rows["D00 T01 §1"].receipt).is_file())

    def test_stamp_and_unstamp_serialize_with_sibling_replan_including_rollback(self):
        # D00 T01 §13: stamp, unstamp, and replan share todo_lock across write and rollback so sibling updates never clobber.
        import threading
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        # Give §2 a Started line and a findings file so it can be replanned while §1 is stamped/unstamped.
        text = todo.read_text(encoding="utf-8")
        sec2 = tg.section_text(text, 2)
        sec2_started = sec2.replace("**Phase:**", "> **Started:** 2026-10-23T00:00Z\n\n**Phase:**", 1)
        todo.write_text(text.replace(sec2, sec2_started, 1), encoding="utf-8")
        s2_file = self.root / "docs/reviews/00-workspace/D00-T01-s2.md"
        s2_file.parent.mkdir(parents=True, exist_ok=True)
        s2_file.write_text("# Review findings\n", encoding="utf-8")
        tg.projections(self.root, sync=True)
        self.commit("start §2 for sibling lock test")
        sha = self.chain()

        # Disable module-global _RUN_CACHE while two in-process threads simulate two concurrent CLI processes.
        with unittest.mock.patch.object(tg, "CACHE_RUNS", False):
            # 1. Stamp rollback under lock: fail projections() after stamp writes TODO while a sibling replan waits on lock.
            in_stamp_write = threading.Event()
            replan_started = threading.Event()
            replan_err = []

            def failing_projections(root, sync=False):
                in_stamp_write.set()
                replan_started.wait(timeout=5.0)
                time.sleep(0.15)  # keep todo_lock held while sibling replan is actively waiting on it
                raise OSError("simulated disk full during plan sync")

            def run_replan_s2():
                in_stamp_write.wait(timeout=5.0)
                replan_started.set()
                try:
                    tg.replan(self.root, "D00 T01 §2", "2026-10-25", "2026-10-25T00:00Z")
                except BaseException as exc:
                    replan_err.append(exc)

            t_rb = threading.Thread(target=run_replan_s2)
            t_rb.start()
            try:
                with unittest.mock.patch.object(tg, "projections", side_effect=failing_projections):
                    with self.assertRaises(OSError):
                        self.stamp3(sha)
            finally:
                in_stamp_write.set()
                t_rb.join(timeout=30.0)
            self.assertFalse(t_rb.is_alive())
            self.assertEqual(replan_err, [], f"sibling replan failed: {replan_err}")
            rows = tg.graph(self.root)
            self.assertFalse(rows["D00 T01 §1"].done, "failed stamp must have rolled back §1")
            self.assertIn("D00-T01-s2-chain1.md", rows["D00 T01 §2"].body, "sibling replan must survive stamp rollback")

            # 2. Retry stamp on §1 concurrently with a second replan on §2: both writes survive.
            s2_file.write_text("# Review findings chain 2\n", encoding="utf-8")
            stamp_err, replan2_err = [], []

            def run_stamp_s1():
                try:
                    self.stamp3(sha)
                except BaseException as exc:
                    stamp_err.append(exc)

            def run_replan_s2_again():
                try:
                    tg.replan(self.root, "D00 T01 §2", "2026-10-25", "2026-10-25T01:00Z")
                except BaseException as exc:
                    replan2_err.append(exc)

            t_stamp = threading.Thread(target=run_stamp_s1)
            t_rep2 = threading.Thread(target=run_replan_s2_again)
            t_stamp.start()
            t_rep2.start()
            t_stamp.join(timeout=30.0)
            t_rep2.join(timeout=30.0)
            self.assertFalse(t_stamp.is_alive())
            self.assertFalse(t_rep2.is_alive())
            self.assertEqual(stamp_err, [], stamp_err)
            self.assertEqual(replan2_err, [], replan2_err)
            rows = tg.graph(self.root)
            self.assertTrue(rows["D00 T01 §1"].done, "§1 stamp must survive concurrent sibling replan")
            self.assertIn("D00-T01-s2-chain2.md", rows["D00 T01 §2"].body, "§2 replan must survive concurrent sibling stamp")

            # 3. Concurrent unstamp on §1 + third replan on §2: revoked receipt and §2's chain3 note both survive.
            s2_file.write_text("# Review findings chain 3\n", encoding="utf-8")
            unstamp_out, replan3_err = [], []

            def run_unstamp_s1():
                try:
                    unstamp_out.append(tg.unstamp(self.root, "D00 T01 §1", "sibling lock test", "2026-10-26"))
                except BaseException as exc:
                    unstamp_out.append(exc)

            def run_replan_s2_third():
                try:
                    tg.replan(self.root, "D00 T01 §2", "2026-10-26", "2026-10-26T02:00Z")
                except BaseException as exc:
                    replan3_err.append(exc)

            t_un = threading.Thread(target=run_unstamp_s1)
            t_rep3 = threading.Thread(target=run_replan_s2_third)
            t_un.start()
            t_rep3.start()
            t_un.join(timeout=30.0)
            t_rep3.join(timeout=30.0)
            self.assertFalse(t_un.is_alive())
            self.assertFalse(t_rep3.is_alive())
            self.assertEqual(replan3_err, [], replan3_err)
            self.assertEqual(len(unstamp_out), 1)
            self.assertIsInstance(unstamp_out[0], str, unstamp_out[0])
            self.assertTrue((self.root / unstamp_out[0]).is_file(), "revoked receipt must exist")
            rows = tg.graph(self.root)
            self.assertFalse(rows["D00 T01 §1"].done)
            self.assertIn("D00-T01-s2-chain3.md", rows["D00 T01 §2"].body, "§2 replan must survive concurrent sibling unstamp")

    def test_same_minute_double_replan_followed_by_checklist_edit_resolves_second_correction(self):
        # D00 T01 §13: two replans with identical UTC minute followed by an ordinary checklist edit resolve to correction 2.
        self.chain(completion=("P2", True))
        same_instant = "2026-10-25T12:00Z"
        self.replan_now(same_instant)
        c1 = self.commit("replan 1 (same minute)")
        own = self.root / self.FILE
        own.write_text("# Review findings chain 2\n", encoding="utf-8")
        self.passed("plan", c1)
        self.replan_now(same_instant)
        c2 = self.commit("replan 2 (same minute)")
        # Subsequent ordinary checklist edit retaining the same Started and chain2 note must NOT become build_start.
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        todo.write_text(todo.read_text(encoding="utf-8").replace("Done when: ", "Done when: refined ", 1),
                        encoding="utf-8")
        c3 = self.commit("ordinary checklist refinement after replan 2")
        row = tg.graph(self.root)["D00 T01 §1"]
        self.assertEqual(tg.build_start(self.root, row.path, row.body, "D00 T01 §1"), c2)
        sha = self.build("rebuild after replan 2")
        # Plan review on c1 (first same-minute correction) is refused.
        own.write_text("# Review findings\n", encoding="utf-8")
        self.passed("plan", c1)
        self.passed("round", sha)
        self.passed("completion", sha)
        self.stamp3_refuses(sha, f"must review the correction commit ({c2})")
        # Plan review on c3 (a checklist commit after c2, before the build) counts: it read the plan that was built.
        own.write_text("# Review findings\n", encoding="utf-8")
        self.passed("plan", c3)
        self.assertEqual(tg.plan_record(self.root, self.FILE, "D00 T01 §1", start=c2)["candidate"], c3)
        # Plan review on c2 (exact second correction commit) succeeds.
        own.write_text("# Review findings\n", encoding="utf-8")
        self.passed("plan", c2)
        self.passed("round", sha)
        self.passed("completion", sha)
        self.stamp3(sha)

    def test_replan_waits_for_a_pass_that_holds_the_sections_lock(self):
        # Round 1: replan moved the file while a reviewer was answering, so the pass landed in a new canonical file.
        self.chain(completion=("P2", True))
        own = self.root / self.FILE
        holder = subprocess.Popen([sys.executable, "-c",
                                   "import importlib.util, sys, time\n"
                                   "spec = importlib.util.spec_from_file_location('d', sys.argv[1])\n"
                                   "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
                                   "m.lock_section(sys.argv[2], 60); print('held', flush=True); time.sleep(60)\n",
                                   str(tg.review_dispatch().__file__), str(own)],
                                  stdout=subprocess.PIPE, text=True,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.addCleanup(holder.wait, 10)
        self.addCleanup(holder.kill)
        self.addCleanup(holder.stdout.close)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        before = own.read_bytes()
        with self.assertRaises(tg.Refused) as ctx:
            self.replan_now()
        self.assertIn("replan waits for it", str(ctx.exception))
        self.assertEqual((own.read_bytes(), list(own.parent.glob("*-chain*.md"))), (before, []))

    def test_query_rounds_lists_an_open_sections_kept_chains_read_as_bytes(self):
        # Round 1: an open section's chains were missing, and a lone carriage return in a review was read as a line
        # break, so the dispatcher's sealed digest failed and the passes read as None.
        self.passed("plan", self.start, review="1. a\rb.\nLENS plan: clean\nHIGHEST: none\nPLAN: complete\nOVERALL: approve")
        self.replan_now()
        (row,) = [r for r in tg.review_rounds(self.root)["sections"] if r["ref"] == "D00 T01 §1"]
        self.assertEqual(row, {"ref": "D00 T01 §1", "open": True, "kept_chains": [
            {"file": "docs/reviews/00-workspace/D00-T01-s1-chain1.md", "passes_returned": 1}]})
        self.assertEqual(tg.review_rounds(self.root)["summary"]["stamped"], 0)

    def test_a_kept_chain_is_refused_as_plan_or_completion_under_a_three_pass_pin(self):
        sha = self.chain()
        chain = self.FILE.replace(".md", "-chain1.md")
        shutil.copyfile(self.root / self.FILE, self.root / chain)
        for label, report_for_review, kwargs in (
                ("plan", self.FILE, {"plan": chain}),
                ("completion", self.FILE, {"completion": {"report": chain, "verdict": "complete"}}),
                ("review", chain, {})):
            with self.subTest(label):
                args = {"completion": {"report": self.FILE, "verdict": "complete"}, "plan": self.FILE, **kwargs}
                with self.assertRaises(tg.Refused) as ctx:
                    tg.stamp(self.root, "D00 T01 §1", sha, [{"round": 1, "report": report_for_review, "verdict": "clean"}],
                             ["true -> ok"], "2026-10-24", **args)
                self.assertIn("is a kept earlier review chain", str(ctx.exception))
        self.stamp3(sha)

    def setUp_again(self):
        self.tearDown()
        self.setUp()

    def test_the_cap_is_the_sections_pins(self):
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", "pass_cap = 4")
        try:
            self.setUp()
            sha = self.chain(completion=("P2", True), reconciliations=[("P2", True), ("none", False)])
            self.stamp3_refuses(sha, "allows 4 review passes (pass_cap), not 5", verdict="reconciled")
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def test_a_reconciliation_must_have_been_eligible(self):
        with self.subTest("after a completion that was complete, with no work changed since"):
            self.chain()
            (self.root / "docs/reviews/note.md").write_text("a note\n", encoding="utf-8")
            sha = self.commit("a note among the records")
            self.passed("reconciliation", sha)
            self.stamp3_refuses(sha, "not one that was complete", verdict="reconciled")
        for label, pin, completion, recs, fragment in (
                ("below the blocking levels", 'pass_cap = 45\nblocking = ["P1", "P2"]', ("P3", True),
                 [("none", False)], "below the pin's blocking levels"),
                ("past a stalled chain", "pass_cap = 45\nno_progress_cap = 1", ("P2", True),
                 [("P2", True), ("none", False)], "no_progress_cap of 1")):
            self.tearDown()
            type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", pin)
            try:
                self.setUp()
                with self.subTest(label):
                    sha = self.chain(completion=completion, reconciliations=recs)
                    self.stamp3_refuses(sha, fragment, verdict="reconciled")
            finally:
                type(self).PIN_TEXT = THREE_PASS_PIN

    def test_a_reconciliation_past_a_recurring_finding_is_refused(self):
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", "pass_cap = 45\nrecurrence_cap = 3")
        try:
            self.setUp()
            names = self.LENSES["reconciliation"]

            def recon(times, mark):
                lines = [f"LENS {n}: findings" for n in names] + ["HIGHEST: P2", f"RECURRING: {times}",
                                                                  "RECONCILIATION: gaps"]
                return "\n".join([f"1. P2 text (recurring: {mark})." if mark else "1. text.", *lines])
            self.passed("plan", self.start)
            self.tick_work()
            sha = self.build()
            self.passed("round", sha)
            self.passed("completion", sha, "P2", True)
            sha = self.build("repair 1")
            self.passed("reconciliation", sha, review=recon(2, "completion"))
            sha = self.build("repair 2")
            self.passed("reconciliation", sha, review=recon(3, "completion, reconciliation 1"))
            sha = self.build("repair 3")
            self.passed("reconciliation", sha, review="\n".join(  # complete, but it should never have run
                ["1. text.", *[f"LENS {n}: clean" for n in names], "HIGHEST: none", "RECURRING: none",
                 "RECONCILIATION: complete"]))
            self.stamp3_refuses(sha, "recurrence_cap of 3", verdict="reconciled")
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def test_a_reconciliation_without_its_recurring_line_does_not_stamp_under_the_cap(self):
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", "pass_cap = 45\nrecurrence_cap = 3")
        try:
            self.setUp()
            sha = self.chain(completion=("P2", True), reconciliations=[("none", False)])
            self.stamp3_refuses(sha, "lacks its single RECURRING line", verdict="reconciled")
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def _class_recon(self, items, *, highest="P2", gaps=True, recurring="none"):
        names = self.LENSES["reconciliation"]
        lines = [*items, "", *[f"LENS {n}: {'findings' if gaps else 'clean'}" for n in names],
                 f"HIGHEST: {highest}"]
        if recurring is not None:
            lines.append(f"RECURRING: {recurring}")
        lines.append(f"RECONCILIATION: {'gaps' if gaps else 'complete'}")
        return "\n".join(lines)

    def _class_comp(self, items, *, highest="P2"):
        names = self.LENSES["completion"]
        return "\n".join(["## Gap list", "", *items, "",
                          *[f"LENS {n}: findings" for n in names], f"HIGHEST: {highest}", "COMPLETION: gaps"])

    def test_stamp_redesign_gate_ordering_before_vs_after_and_partial_notes(self):
        pin = THREE_PASS_PIN.replace("pass_cap = 45", 'pass_cap = 45\nblocking = ["P1", "P2"]\nfinding_classes = true')
        for mode in ("before", "after", "partial"):
            with self.subTest(mode=mode):
                self.tearDown()
                type(self).PIN_TEXT = pin
                try:
                    self.setUp()
                    self.passed("plan", self.start)
                    self.tick_work()
                    sha = self.build()
                    self.passed("round", sha)
                    comp_items = ["1. **P2.** A.\n   Class: class-a"]
                    if mode == "partial":
                        comp_items.append("2. **P2.** B.\n   Class: class-b")
                    self.passed("completion", sha, review=self._class_comp(comp_items))
                    rec_items = ["1. **open, P2.** A.\n   Class: class-a"]
                    if mode == "partial":
                        rec_items.append("2. **open, P2.** B.\n   Class: class-b")
                    for n in (1, 2):
                        sha = self.build(f"repair {n}")
                        self.passed("reconciliation", sha, review=self._class_recon(rec_items, recurring=None))
                    note_a = "\n## Redesign: class-a\nMechanism: replaced state\nRegression: `tests/test_a.py`\n"
                    if mode in ("before", "partial"):
                        with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                            handle.write(note_a)
                    sha = self.build("repair 3")
                    close_items = ["1. **closed.** Fixed A.\n   Class: class-a"]
                    if mode == "partial":
                        close_items.append("2. **closed.** Fixed B.\n   Class: class-b")
                    self.passed("reconciliation", sha, review=self._class_recon(
                        close_items, highest="none", gaps=False, recurring=None
                    ))
                    if mode == "after":
                        # Retroactive redesign note added AFTER the reconciliation must NOT authorize it.
                        with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                            handle.write(note_a)
                    if mode == "before":
                        self.stamp3(sha, verdict="reconciled")
                    elif mode == "after":
                        self.stamp3_refuses(sha, "reopened twice without a ## Redesign: note", verdict="reconciled")
                    else:
                        self.stamp3_refuses(sha, "class-b reopened twice without a ## Redesign: note", verdict="reconciled")
                finally:
                    type(self).PIN_TEXT = THREE_PASS_PIN

    def test_stamp_redesign_refuses_reconciliation_past_ledger_recurrence_cap(self):
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace(
            "pass_cap = 45", 'pass_cap = 45\nblocking = ["P1", "P2"]\nfinding_classes = true\nrecurrence_cap = 3'
        )
        try:
            self.setUp()
            self.passed("plan", self.start)
            self.tick_work()
            sha = self.build()
            self.passed("round", sha)
            self.passed("completion", sha, review=self._class_comp(["1. **P2.** A.\n   Class: class-a"]))
            for n in (1, 2):
                sha = self.build(f"repair {n}")
                self.passed("reconciliation", sha, review=self._class_recon(
                    ["1. **open, P2.** A.\n   Class: class-a"], recurring="none"
                ))
            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                handle.write("\n## Redesign: class-a\nMechanism: replaced\nRegression: `tests/test_a.py`\n")
            sha = self.build("repair 3")
            # 4th open report (3rd reopen) with RECURRING: none -> terminal stop; a 5th pass must be refused by stamp.
            self.passed("reconciliation", sha, review=self._class_recon(
                ["1. **open, P2.** Still open.\n   Class: class-a"], recurring="none"
            ))
            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                handle.write("\n## Redesign: class-a\nMechanism: second try\nRegression: `tests/test_a.py`\n")
            sha = self.build("repair 4")
            self.passed("reconciliation", sha, review=self._class_recon(
                ["1. **closed.** Fixed.\n   Class: class-a"], highest="none", gaps=False, recurring="none"
            ))
            self.stamp3_refuses(sha, "recurrence_cap of 3", verdict="reconciled")
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def test_stamp_redesign_refuses_capped_at_third_open_report_before_redesign(self):
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace(
            "pass_cap = 45",
            'pass_cap = 45\nat_cap = "ship"\nblocking = ["P1", "P2"]\nfinding_classes = true\nrecurrence_cap = 3',
        )
        try:
            self.setUp()
            self.passed("plan", self.start)
            self.tick_work()
            sha = self.build()
            self.passed("round", sha)
            self.passed("completion", sha, review=self._class_comp(["1. **P2.** A.\n   Class: class-a"]))
            for n in (1, 2):
                sha = self.build(f"repair {n}")
                self.passed("reconciliation", sha, review=self._class_recon(
                    ["1. **open, P2.** A.\n   Class: class-a"], recurring="none"
                ))
            # At the 3rd open report (2nd reopen) without a redesign note, capped must be REFUSED (redesign is due first).
            fixed = self.build("ordinary fix")
            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                handle.write(f"\n- Implemented: gap 1, fixed bug, in {fixed[:8]} at work.txt:1; pytest -> 1 passed\n")
            self.stamp3_refuses(fixed, "stall cap reached", verdict="capped")
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def test_stamp_threat_model_out_of_model_filing_blocking_and_mixed_round(self):
        pin = THREE_PASS_PIN.replace(
            "pass_cap = 45",
            'pass_cap = 45\nblocking = ["P1", "P2"]\nthreat_model = true',
        )
        # Case 1: out-of-model P3 with resolving - Filed: destination stamps cleanly; unresolved destination refuses;
        # Case 2: in-model P2 still blocks stamp under verdict="filed";
        # Case 3: mixed round (in-model P2 fixed + out-of-model P3): refuses missing filing, nonexistent destination,
        # same destination reused for two findings, restarted lens numbering with only one filing, and reads back both
        # distinct destinations on success;
        # Case 4: fixed in-model P3 and fenced P3 example do not force a filing;
        # Case 5: intermediate completion out-of-model P3 on a reconciled verdict refuses if unfiled and stamps when filed.
        for mode in ("resolved-p3", "completion-gap-list-once", "missing-dest", "blocking-p2",
                     "mixed-round-missing-filing", "mixed-round-indented-unfiled", "mixed-round-inline-span-unfiled",
                     "mixed-round-bad-dest", "mixed-round-same-dest", "mixed-round-restarted-one-filed",
                     "mixed-round-two-both-filed", "mixed-round-in-model-p3", "mixed-round-fenced-p3",
                     "intermediate-completion-unfiled", "intermediate-completion-filed", "mixed-round"):
            with self.subTest(mode=mode):
                self.tearDown()
                type(self).PIN_TEXT = pin
                try:
                    self.setUp()
                    # Add a third section D00 T01 §3 so two distinct filing destinations can be tested.
                    todo_file = next((self.root / "todo/00-workspace").glob("TODO-01-*.md"))
                    raw_todo = todo_file.read_text(encoding="utf-8")
                    if "| 3 | §3 |" not in raw_todo:
                        lines = raw_todo.splitlines()
                        out_lines = []
                        inserted_row = False
                        for ln in lines:
                            out_lines.append(ln)
                            if not inserted_row and ln.startswith("| 2 | §2 |"):
                                out_lines.append("| 3 | §3 | Third target | -- | [ ] |")
                                inserted_row = True
                        raw_todo = "\n".join(out_lines) + "\n"
                        raw_todo = raw_todo.replace(
                            "## Verification\n",
                            "## 3. Third target\n\n**Phase:** 0\n**Needs:** none\n**Surface:** no\n\n"
                            "**Build order:**\n\n1. Step. Done when: ok.\n\n- [ ] Work.\n- [ ] Commit: `x: third`\n\n"
                            "**Test checkpoint:** `true` exits 0.\n\n## Verification\n",
                            1,
                        )
                        todo_file.write_text(raw_todo, encoding="utf-8")
                        self.build("add section 3")
                    self.passed("plan", self.start)
                    self.tick_work()
                    sha = self.build()
                    if mode.startswith("intermediate-completion-"):
                        self.passed("round", sha)
                        self.passed(
                            "completion", sha,
                            review="1. **P2.** In-model bug.\n2. **P3.** Concurrent writers lose updates. "
                                   "Path: requires two writers, which the accepted model excludes.\n"
                                   "LENS plan-delivery: findings\nLENS record: clean\nHIGHEST: P2\nCOMPLETION: gaps",
                        )
                        repair = self.build("fix in-model bug")
                        if mode == "intermediate-completion-filed":
                            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                                handle.write(f"\n- Implemented: fixed gap 1 in {repair[:8]} at work.txt:1; pytest -> 1 passed\n- Filed: D00 T01 §2 (gap 2, concurrent writers) because out of accepted threat model\n")
                        else:
                            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                                handle.write(f"\n- Implemented: fixed P2 in {repair[:8]} at work.txt:1; pytest -> 1 passed\n")
                        self.passed("reconciliation", repair, "none", False)
                        if mode == "intermediate-completion-unfiled":
                            self.stamp3_refuses(repair, "out-of-model P3 finding(s)", verdict="reconciled")
                        else:
                            data = self.stamp3(repair, verdict="reconciled")
                            self.assertEqual(data["completion"]["verdict"], "reconciled")
                        continue
                    if mode.startswith("mixed-round"):
                        if mode in ("mixed-round-same-dest", "mixed-round-two-both-filed"):
                            review_txt = (
                                "1. **P2.** In-model bug.\n"
                                "2. **P3.** Out-of-model FIFO handling.\n"
                                "3. **P3.** Outside the accepted threat model junction.\n"
                                "LENS adversarial: findings\nLENS integration: clean\nHIGHEST: P2\nOVERALL: needs-attention"
                            )
                        elif mode == "mixed-round-restarted-one-filed":
                            review_txt = (
                                "### adversarial\n1. **P3.** (out-of-model) FIFO handling.\n"
                                "### integration\n1. **P3.** (out-of-model) junction handling.\n"
                                "LENS adversarial: findings\nLENS integration: findings\nHIGHEST: P3\nOVERALL: needs-attention"
                            )
                        elif mode == "mixed-round-in-model-p3":
                            review_txt = (
                                "1. **P2.** In-model bug.\n"
                                "2. **P3.** Minor comment wording typo.\n"
                                "LENS adversarial: findings\nLENS integration: clean\nHIGHEST: P2\nOVERALL: needs-attention"
                            )
                        elif mode == "mixed-round-fenced-p3":
                            review_txt = (
                                "1. **P2.** In-model bug.\n"
                                "~~~markdown\n    ~~~\n2. **P3.** Out-of-model example inside fence.\n~~~\n"
                                "LENS adversarial: findings\nLENS integration: clean\nHIGHEST: P2\nOVERALL: needs-attention"
                            )
                        elif mode == "mixed-round-indented-unfiled":
                            review_txt = (
                                "1. **P2.** In-model bug.\n"
                                " 2. **P3.** (out-of-model) FIFO handling.\n"
                                "LENS adversarial: findings\nLENS integration: clean\nHIGHEST: P2\nOVERALL: needs-attention"
                            )
                        elif mode == "mixed-round-inline-span-unfiled":
                            review_txt = (
                                "1. **P2.** In-model bug.\n"
                                "```sample```\n"
                                "2. **P3.** (out-of-model) FIFO handling.\n"
                                "LENS adversarial: findings\nLENS integration: clean\nHIGHEST: P2\nOVERALL: needs-attention"
                            )
                        else:
                            review_txt = (
                                "1. **P2.** In-model bug.\n"
                                "2. **P3.** Concurrent writers lose updates. Path: requires two writers, which the accepted model excludes.\n"
                                "LENS adversarial: findings\nLENS integration: clean\nHIGHEST: P2\nOVERALL: needs-attention"
                            )
                        self.passed("round", sha, review=review_txt)
                        if mode == "mixed-round-bad-dest":
                            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                                handle.write("\n- Filed: D99 T99 §9 (gap 2, nonexistent destination) because out of accepted threat model\n")
                        elif mode == "mixed-round-same-dest":
                            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                                handle.write("\n- Filed: D00 T01 §2 (gap 2, FIFO) because out of accepted threat model\n- Filed: D00 T01 §2 (gap 3, junction) because out of accepted threat model\n")
                        elif mode == "mixed-round-restarted-one-filed":
                            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                                handle.write("\n- Filed: D00 T01 §2 (gap 1, FIFO) because out of accepted threat model\n")
                        elif mode == "mixed-round-two-both-filed":
                            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                                handle.write("\n- Filed: D00 T01 §2 (gap 2, FIFO) because out of accepted threat model\n- Filed: D00 T01 §3 (gap 3, junction) because out of accepted threat model\n")
                        elif mode == "mixed-round":
                            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                                handle.write("\n- Filed: D00 T01 §2 (gap 2, concurrent writers) because out of accepted threat model\n")
                        sha = self.build("fix in-model bug")
                        self.passed("completion", sha, "none", False)
                        if mode in ("mixed-round-missing-filing", "mixed-round-indented-unfiled",
                                    "mixed-round-inline-span-unfiled", "mixed-round-same-dest",
                                    "mixed-round-restarted-one-filed"):
                            self.stamp3_refuses(sha, "out-of-model P3 finding(s)", verdict="complete",
                                                round_verdict="fixed")
                        elif mode == "mixed-round-bad-dest":
                            self.stamp3_refuses(sha, "D99 T99 §9", verdict="complete", round_verdict="fixed")
                        elif mode in ("mixed-round-in-model-p3", "mixed-round-fenced-p3"):
                            data = self.stamp3(sha, verdict="complete", round_verdict="fixed")
                            self.assertEqual(data["completion"]["verdict"], "complete")
                            self.assertNotIn("filed", data["reviews"][0])
                        elif mode == "mixed-round-two-both-filed":
                            data = self.stamp3(sha, verdict="complete", round_verdict="fixed")
                            self.assertEqual(data["completion"]["verdict"], "complete")
                            self.assertEqual(data["reviews"][0]["filed"], ["D00 T01 §2", "D00 T01 §3"])
                        else:
                            data = self.stamp3(sha, verdict="complete", round_verdict="fixed")
                            self.assertEqual(data["completion"]["verdict"], "complete")
                            self.assertEqual(data["reviews"][0]["filed"], ["D00 T01 §2"])
                        continue
                    self.passed("round", sha)
                    if mode == "blocking-p2":
                        self.passed("completion", sha, "P2", True)
                        with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                            handle.write("\n- Filed: D00 T01 §2 (gap 1, in-model P2) because out of scope for this section\n")
                        self.stamp3_refuses(sha, "blocking", verdict="filed")
                    elif mode == "missing-dest":
                        self.passed("completion", sha, "P3", True)
                        with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                            handle.write("\n- Filed: D99 T99 §9 (gap 1, missing destination) because out of scope for this section\n")
                        self.stamp3_refuses(sha, "D99 T99 §9", verdict="filed")
                    elif mode == "completion-gap-list-once":
                        repeated_comp = (
                            "## Part 1\n1. **P3.** (out-of-model) FIFO handling.\n\n"
                            "## Gap list\n"
                            "1. **P3.** Minor wording.\n"
                            '**Evidence:** The help text displays `(out-of-model)`, <code>(out-of-model)</code>, [log](https://example.org/worker\'s-log "(out-of-model)"), [the classification guide][out-of-model], <a href="https://example.org"\n'
                            '   title="(out-of-model)">anchor</a>, and <a href="/guide"\n'
                            '   title="literal `">guide</a> with [the log](/log "(out-of-model)") and `help`.\n\n'
                            "   [out-of-model]: https://example.org/guide\n"
                            "   ## Evidence\n"
                            "   ## Gap list\n"
                            "   1. Open the receipt.\n"
                            "2. **P3.** FIFO handling.\n"
                            "   Diagnostic ends with a stray `.\n"
                            "   \n"
                            "   Path: (out-of-model) requires `mkfifo`.\n"
                            "        ## Gap list\n"
                            "3. **P3.** Symlink edge.\n"
                            "   Diagnostic ends with a stray `.\n"
                            "   ### Path (out-of-model) requires `ln`\n\n"
                            "## Notes\n1. **P3.** (out-of-model) repeated summary in trailing notes.\n"
                            "wrapped continuation at column zero.\n"
                            "   ## Gap list\n"
                            "LENS plan-delivery: findings\nLENS record: clean\nHIGHEST: P3\nCOMPLETION: gaps"
                        )
                        self.assertEqual(tg._out_of_model_p3_numbers(repeated_comp, "completion"), ["2", "3"])
                        # Keep every prior out-of-model classifier edge case explicitly asserted alongside the stamp case:
                        # escaped literal backtick, fenced sample between stray backtick and Path, and `<code>`</code>`.
                        for edge_label, edge_body in (
                            ("escaped-backtick", "1. **P3.** FIFO.\n**Evidence:** literal \\`.\n**Path:** (out-of-model) `mkfifo`.\n"),
                            ("fenced-sample", "1. **P3.** FIFO.\n   Diagnostic ends in `.\n   ```\n   sample\n   ```\n   Path: (out-of-model) `mkfifo`.\n"),
                            ("html-code-backtick", "1. **P3.** FIFO.\n   Evidence: ends in <code>`</code>.\n   Path: (out-of-model) `mkfifo`.\n"),
                            ("quoted-heading-boundary", "1. **P3.** FIFO.\n   Diagnostic ends in `.\n   > ### Example\n   Path: (out-of-model) `mkfifo`.\n"),
                            ("empty-blockquote-boundary", "1. **P3.** FIFO.\n   Diagnostic ends in `.\n   >\n   Path: (out-of-model) `mkfifo`.\n"),
                            ("apostrophe-urls-around-path", "1. **P3.** FIFO.\n   See [first log](https://example.org/worker's-log).\n   Path: (out-of-model) FIFO. See [second log](https://example.org/worker's-trace).\n"),
                            ("ref-link-before-parenthetical", "1. **P3.** FIFO.\n   See [the FIFO case][fifo](out-of-model).\n\n[fifo]: https://example.org/fifo\n"),
                            ("multiline-html-attr-backtick", '1. **P3.** FIFO. See <a href="/guide"\n   title="literal `">guide</a>. Path: (out-of-model) `mkfifo`.\n'),
                            ("inline-html-comment-backtick", "1. **P3.** See the log. <!-- old diagnostic: ` --> Path: (out-of-model) `mkfifo`.\n"),
                        ):
                            with self.subTest(edge=edge_label):
                                self.assertEqual(
                                    tg._out_of_model_p3_numbers("## Gap list\n" + edge_body, "completion"), ["1"]
                                )
                        self.passed("completion", sha, review=repeated_comp)
                        with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                            handle.write("\n- Filed: D00 T01 §2 (gap 1, out-of-model FIFO) because out of accepted threat model\n")
                        self.stamp3_refuses(
                            sha, "reported 2 out-of-model P3 finding(s) under threat_model = true, but only 1",
                            verdict="filed",
                        )
                        with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                            handle.write("- Filed: D00 T01 §3 (gap 2, out-of-model symlink) because out of accepted threat model\n")
                        data = self.stamp3(sha, verdict="filed")
                        self.assertEqual(data["completion"]["verdict"], "filed")
                        self.assertEqual(data["completion"]["filed"], ["D00 T01 §2", "D00 T01 §3"])
                    else:
                        self.passed("completion", sha, "P3", True)
                        with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                            handle.write("\n- Filed: D00 T01 §2 (gap 1, out-of-model FIFO) because out of accepted threat model\n")
                        data = self.stamp3(sha, verdict="filed")
                        self.assertEqual(data["completion"]["verdict"], "filed")
                        self.assertEqual(data["completion"]["filed"], ["D00 T01 §2"])
                finally:
                    type(self).PIN_TEXT = THREE_PASS_PIN
    def capped_case(self, keys, notes="- Implemented: gap 1, fixed the gap, in {fixed} at work.txt:1; pytest -> 1 passed", tops=("P2", "P2"), later=None,
                    review=None, reconciled=True):
        """A chain of plan, round, completion and one reconciliation, each with gaps, under a pin with `keys`, then a
        commit that holds the last fixes (and `later`'s pin, if given) and `notes` under the last pass. Returns the
        last reviewed commit and the fixing one."""
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", keys)
        try:
            self.setUp()
            reviewed = self.chain(completion=(tops[0], True))
            if reconciled:
                reviewed = self.build("repair 1")
                self.passed("reconciliation", reviewed, tops[1], True, review=review)
            if later is not None:
                (self.root / tg.PIN).write_bytes(THREE_PASS_PIN.replace("pass_cap = 45", later).encode())
            fixed = self.build("last fixes")
            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                handle.write("\n" + notes.format(fixed=fixed, reviewed=reviewed) + "\n")
            return reviewed, fixed
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    SHIP = 'pass_cap = 4\nat_cap = "ship"'

    def test_a_capped_section_ships_its_last_fixes_without_another_pass(self):
        reviewed, fixed = self.capped_case(self.SHIP + '\nblocking = ["P1", "P2"]')
        data = self.stamp3(fixed, verdict="capped")
        self.assertEqual((data["implementation_sha"], data["completion"]["candidate"]), (fixed, reviewed))
        self.assertEqual((data["passes_spent"], data["pass_cap"], data["completion"]["filed"]), (4, 4, []))
        rounds = tg.review_rounds(self.root)
        self.assertEqual(rounds["summary"]["capped"], 1)
        (entry,) = [s for s in rounds["sections"] if s["ref"] == "D00 T01 §1"]
        self.assertEqual((entry["passes_spent"], entry["pass_cap"]), (4, 4))

    def test_a_capped_section_may_file_what_is_left_in_its_own_phase(self):
        _, fixed = self.capped_case(self.SHIP, notes="- Filed: D00 T01 §2 (gap 1, the P2 finding) because out of scope for this section")
        self.assertEqual(self.stamp3(fixed, verdict="capped")["completion"]["filed"], ["D00 T01 §2"])

    def test_a_capped_gap_is_not_filed_to_a_closed_section_or_another_phase(self):
        for field, value in (("done", True), ("withdrawn", True), ("phase", 99)):
            with self.subTest(field):
                _, fixed = self.capped_case(self.SHIP, notes="- Filed: D00 T01 §2 (gap 1, the P2 finding) because out of scope for this section")
                real = tg.graph

                def changed(root, real=real, field=field, value=value):
                    rows = real(root)
                    rows["D00 T01 §2"] = dataclasses.replace(rows["D00 T01 §2"], **{field: value}) \
                        if dataclasses.is_dataclass(rows["D00 T01 §2"]) else rows["D00 T01 §2"]._replace(**{field: value})
                    return rows
                with mock.patch.object(tg, "graph", changed):
                    self.stamp3_refuses(fixed, "is filed as an open section of its own phase", verdict="capped")

    def test_every_open_finding_of_the_last_reconciliation_is_accounted_for(self):
        names = self.LENSES["reconciliation"]
        review = "\n".join(["1. **closed.** done, was P1.", "2. **open, P1.** a", "3. **New, P2. b**", "4. P3 c", "5. **open** (P2) d",
                            "6. **P2, closed: e.**", "7. **open: f.**", "8. **Gap 11, open, P2.** g",
                            *[f"LENS {n}: findings" for n in names], "HIGHEST: P1", "RECONCILIATION: gaps"])
        lines = [f"- Implemented: gap {n}, fixed item, in {{fixed}} at work.txt:1; pytest -> 1 passed" for n in (2, 3, 4, 5, 7, 11)]
        _, fixed = self.capped_case(self.SHIP, notes="\n".join([lines[0]] * 3), review=review)
        self.stamp3_refuses(fixed, "(missing: 3, 4, 5, 7, 11)", verdict="capped")
        # Under a heading of the writer's own, they are the same lines.
        _, fixed = self.capped_case(self.SHIP, notes="\n".join(["## Writer note: fixes", *lines]), review=review)
        self.stamp3(fixed, verdict="capped")

    def test_a_capped_filing_target_that_closes_before_the_lock_is_refused(self):
        _, fixed = self.capped_case(self.SHIP, notes="- Filed: D00 T01 §2 (gap 1, the P2 finding) because out of scope for this section")
        real, calls = tg.graph, []

        def closing(root):
            rows = real(root)
            calls.append(1)
            if len(calls) > 1:  # the graph read again under the lock
                rows["D00 T01 §2"] = dataclasses.replace(rows["D00 T01 §2"], done=True) \
                    if dataclasses.is_dataclass(rows["D00 T01 §2"]) else rows["D00 T01 §2"]._replace(done=True)
            return rows
        with mock.patch.object(tg, "graph", closing):
            self.stamp3_refuses(fixed, "is filed as an open section of its own phase", verdict="capped")

    def test_a_capped_fix_is_a_real_commit_after_the_last_pass(self):
        for note in ("- Implemented: x in deadbeef", "- Implemented: x in {reviewed}"):
            with self.subTest(note):
                _, fixed = self.capped_case(self.SHIP, notes=note)
                self.stamp3_refuses(fixed, "is not a commit after the last reviewed one", verdict="capped")

    def test_a_frozen_older_receipt_keeps_a_fix_line_that_names_two_commits(self):
        """Redfern's 58 sound receipts (2026-12-25): the line once could name the commit it replaced as well."""
        line = "- Implemented: gap 1, fixed item, in {fixed} at work.txt:1; pytest -> 1 passed"
        reviewed, fixed = self.capped_case(self.SHIP, notes=line)
        data = self.stamp3(fixed, verdict="capped")
        path, report = self.root / "docs/reviews/d00-t01-s1.json", self.root / self.FILE
        text, one = report.read_text(encoding="utf-8"), line.replace("{fixed}", fixed)
        self.assertEqual(text.count(one), 1)
        report.write_text(text.replace(one, one.replace("in ", f"replaces the ban in {reviewed}, in ", 1)), encoding="utf-8", newline="")
        with self.assertRaisesRegex(tg.Refused, "is not a commit after the last reviewed one"):
            tg.graph(self.root)
        for record in (data, data["plan"], data["completion"], *data["reviews"]):
            record.pop("writer_model", None)
        data.pop("reconciliations", None)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        tg.freeze_legacy(self.root, self.commit("a receipt from before the rule"))
        self.assertTrue(tg.graph(self.root)["D00 T01 §1"].done)
        report.write_text(report.read_text(encoding="utf-8").replace(fixed, "0" * 40), encoding="utf-8", newline="")
        with self.assertRaisesRegex(tg.Refused, "is not a commit after the last reviewed one"):
            tg.graph(self.root)  # the frozen digest holds the receipt alone: a line changed since is judged as new
        frozen = self.root / "docs/reviews" / tg.LEGACY_RECEIPTS
        frozen.write_text(frozen.read_text(encoding="utf-8").replace(
            json.loads(frozen.read_text(encoding="utf-8"))["before_writer_model_rev"], self.commit("a commit nobody has")), encoding="utf-8")
        with self.assertRaisesRegex(tg.Refused, "is not a commit after the last reviewed one"):
            tg.graph(self.root)  # frozen with a commit that does not exist: no fix is shown

    def test_a_frozen_older_receipt_may_name_the_reviewed_commit_with_its_fix_after_it(self):
        """Updates D00 T04 §7 (2026-12-25): stamped before a completed section had to name its newest fix."""
        reviewed, fixed = self.capped_case("pass_cap = 3\n" + self.BELOW, reconciled=False)
        data = self.stamp3(fixed, verdict="completed")
        path, todo = self.root / "docs/reviews/d00-t01-s1.json", self.root / "todo/00-workspace/TODO-01-a.md"
        data["implementation_sha"] = reviewed
        todo.write_text(todo.read_text(encoding="utf-8").replace(fixed, reviewed), encoding="utf-8", newline="")
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(tg.Refused, "is not a commit after the last reviewed one and at or before the stamped one"):
            tg.graph(self.root)
        for record in (data, data["plan"], data["completion"], *data["reviews"]):
            record.pop("writer_model", None)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        tg.freeze_legacy(self.root, self.commit("a receipt from before the rule"))
        self.assertTrue(tg.graph(self.root)["D00 T01 §1"].done)

    def test_a_capped_section_keeps_its_promise_even_with_no_reconciliation(self):
        _, fixed = self.capped_case('pass_cap = 3\nat_cap = "ship"', reconciled=False)
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        text = todo.read_text(encoding="utf-8")
        todo.write_text(text.replace("- [x] Work.", "- [x] Work, but less of it.", 1), encoding="utf-8")
        narrowed = self.commit("narrow")
        with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
            handle.write(f"- Implemented: gap 1, again, in {narrowed} at work.txt:1; pytest -> 1 passed\n")
        self.stamp3_refuses(narrowed, "the section's contract changed", verdict="capped")

    def test_a_promise_restored_after_the_last_allowed_pass_stamps_capped(self):
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", self.SHIP + '\nblocking = ["P1", "P2"]')
        try:
            self.setUp()
            todo = self.root / "todo/00-workspace/TODO-01-a.md"
            self.chain(completion=("P2", True))
            text = todo.read_text(encoding="utf-8")
            todo.write_text(text.replace("- [x] Work.", "- [x] Work, but less of it.", 1), encoding="utf-8")
            narrowed = self.commit("narrow the section")
            self.passed("reconciliation", narrowed)
            todo.write_text(text, encoding="utf-8")
            restored = self.commit("restore the promise")
            self.stamp3_refuses(restored, "needs each finding of the last returned review", verdict="capped")
            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                handle.write(f"\n- Implemented: restored the promise in {restored} at work.txt:1; pytest -> 1 passed\n")
            self.stamp3_refuses(narrowed, "", verdict="capped")
            self.stamp3(restored, verdict="capped")
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def test_a_section_a_stall_cap_stops_ships_too(self):
        _, fixed = self.capped_case("pass_cap = 45\nno_progress_cap = 1")
        self.assertEqual(self.stamp3(fixed, verdict="capped")["passes_spent"], 4)

    def test_a_p3_gap_on_a_changed_promise_at_the_cap_still_ships_once_restored(self):
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", self.SHIP + '\nblocking = ["P1", "P2"]')
        try:
            self.setUp()
            todo = self.root / "todo/00-workspace/TODO-01-a.md"
            self.chain(completion=("P2", True))
            text = todo.read_text(encoding="utf-8")
            todo.write_text(text.replace("- [x] Work.", "- [x] Work, but less of it.", 1), encoding="utf-8")
            self.passed("reconciliation", self.commit("narrow the section"), "P3", True)
            todo.write_text(text, encoding="utf-8")
            restored = self.commit("restore the promise")
            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                handle.write(f"\n- Implemented: gap 1 and the promise restored in {restored} at work.txt:1; pytest -> 1 passed\n")
            self.stamp3(restored, verdict="capped")
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def test_a_later_pin_that_ships_ends_a_section_already_past_its_lower_cap(self):
        _, fixed = self.capped_case("pass_cap = 45", later='pass_cap = 3\nat_cap = "ship"')
        data = self.stamp3(fixed, verdict="capped")
        self.assertEqual((data["passes_spent"], data["pass_cap"]), (4, 3))

    def test_capped_is_refused_where_the_rule_does_not_hold(self):
        for label, kwargs, fragment in (
                ("a pin that holds", {"keys": 'pass_cap = 4\nat_cap = "hold"'}, "needs a pin that ships at the cap"),
                ("passes left", {"keys": 'pass_cap = 5\nat_cap = "ship"'}, "needs the section's 5 review passes spent"),
                ("nothing fixed or filed", {"keys": self.SHIP, "notes": ""},
                 "needs each finding of the last returned review"),
                ("below the blocking levels", {"keys": self.SHIP + '\nblocking = ["P1"]', "tops": ("P1", "P2")},
                 "the verdict is filed, not capped")):
            with self.subTest(label):
                _, fixed = self.capped_case(**kwargs)
                self.stamp3_refuses(fixed, fragment, verdict="capped")
        with self.subTest("another verdict still needs the stamped commit reviewed"):
            _, fixed = self.capped_case(self.SHIP, notes="")
            self.stamp3_refuses(fixed, "ending RECONCILIATION: complete", verdict="reconciled")

    def filed_case(self, blocking, reconciled):
        """A chain whose last pass ends HIGHEST: P2 and gaps, its finding filed as §2, under `blocking`."""
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", f"pass_cap = 45\nblocking = {blocking}")
        try:
            self.setUp()
            note = "- Filed: D00 T01 §2 (gap 1, the P2 finding) because out of scope for this section"
            if reconciled:
                return self.chain(completion=("P1", True), reconciliations=[("P2", True)], notes=note)
            return self.chain(completion=("P2", True), notes=note)
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def test_filed_is_for_a_last_pass_below_the_blocking_levels(self):
        for reconciled in (False, True):
            with self.subTest(reconciled=reconciled, blocking="P1 and P2"):
                sha = self.filed_case('["P1", "P2"]', reconciled)
                self.stamp3_refuses(sha, "below the pin's blocking levels", verdict="filed")
            with self.subTest(reconciled=reconciled, blocking="P1 only"):
                sha = self.filed_case('["P1"]', reconciled)
                data = self.stamp3(sha, verdict="filed")
                self.assertEqual((data["completion"]["filed"], data["passes_spent"]),
                                 (["D00 T01 §2"], 4 if reconciled else 3))
        with self.subTest("a pin without blocking takes no filed verdict"):
            self.tearDown()
            self.setUp()
            sha = self.chain(completion=("P3", True), notes="- Filed: D00 T01 §2 (gap 1, x) because out of scope for this section")
            self.stamp3_refuses(sha, "takes completion verdict complete or reconciled", verdict="filed")

    BELOW = 'at_cap = "ship"\nblocking = ["P1"]'

    def test_a_below_blocking_pass_whose_gaps_were_all_fixed_stamps_completed(self):
        # The pin ships a below-blocking pass with its "findings fixed or filed as tracked work": every gap fixed after
        # it stamps completed on the newest fix (2026-12-05: a consumer that fixed its P2 and P3 gaps had no verdict).
        for reconciled in (False, True):
            with self.subTest(reconciled=reconciled):
                keys = f"pass_cap = {4 if reconciled else 3}\n" + self.BELOW
                reviewed, fixed = self.capped_case(keys, reconciled=reconciled, tops=("P1", "P2") if reconciled else ("P2", "P2"))
                data = self.stamp3(fixed, verdict="completed")
                self.assertEqual((data["implementation_sha"], data["completion"]["candidate"], data["completion"]["verdict"],
                                  data["completion"]["filed"]), (fixed, reviewed, "completed", []))

    def test_completed_is_refused_where_every_gap_was_not_fixed_after_the_last_pass(self):
        keys = "pass_cap = 3\n" + self.BELOW
        with self.subTest("a blocking last pass"):
            _, fixed = self.capped_case(keys, reconciled=False, tops=("P1", "P1"))
            self.stamp3_refuses(fixed, "or filed or completed when the last pass's worst finding", verdict="completed")
        with self.subTest("a gap filed"):
            _, fixed = self.capped_case(keys, reconciled=False, notes="- Implemented: gap 1, x, in {fixed} at work.txt:1; pytest -> 1 passed\n"
                                        "- Filed: D00 T01 §2 (gap 2, y) because out of scope for this section")
            self.stamp3_refuses(fixed, "and only filed lists any", verdict="completed")
        with self.subTest("nothing fixed"):
            _, fixed = self.capped_case(keys, reconciled=False, notes="")
            self.stamp3_refuses(fixed, "and none filed", verdict="completed")
        with self.subTest("a fix that is the reviewed commit"):
            _, fixed = self.capped_case(keys, reconciled=False, notes="- Implemented: gap 1, x, in {reviewed} at work.txt:1; pytest -> 1 passed")
            self.stamp3_refuses(fixed, "is not a commit after the last reviewed one", verdict="completed")
        with self.subTest("a later commit stamped on the fix"):
            _, fixed = self.capped_case(keys, reconciled=False)
            self.stamp3_refuses(self.build("unrelated later work"), "stamps the newest fix's commit", verdict="completed")
        with self.subTest("the contract changed in the fix"):
            _, fixed = self.capped_case(keys, reconciled=False)
            todo = self.root / "todo/00-workspace/TODO-01-a.md"
            todo.write_text(todo.read_text(encoding="utf-8").replace("- [x] Work.", "- [x] Work, but less of it.", 1), encoding="utf-8")
            narrowed = self.commit("narrow")
            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                handle.write(f"- Implemented: gap 1, again, in {narrowed} at work.txt:1; pytest -> 1 passed\n")
            self.stamp3_refuses(narrowed, "contract changed", verdict="completed")
        with self.subTest("one of two reconciliation findings left unnamed"):
            review = "\n".join(["1. P2 first gap.", "2. P3 second gap.", *[f"LENS {n}: findings" for n in self.LENSES["reconciliation"]],
                                "HIGHEST: P2", "RECONCILIATION: gaps"])
            _, fixed = self.capped_case("pass_cap = 4\n" + self.BELOW, tops=("P1", "P2"), review=review)
            self.stamp3_refuses(fixed, "(missing: 2)", verdict="completed")

    def test_completed_after_a_completion_owes_each_of_its_in_scope_gaps(self):
        # The completion's closing gap list: each in-scope gap needs its own `gap <N>` fix; an out-of-scope one is not
        # the section's (round 1 review of a consumer's D00 T03 §11, 2026-12-05).
        review = "\n".join(["1. `present` A thing.", "2. `missing-in-scope` P2 Another.", "Gap list:",
                             "1. `missing-in-scope` **P2** first.", "2. `in-scope` **P3** second.", "3. `out-of-scope` **P2** third.",
                             *[f"LENS {n}: findings" for n in self.LENSES["completion"]], "HIGHEST: P2", "COMPLETION: gaps"])
        self.assertEqual(tg.in_scope_gaps(review), ["1", "2"])
        keys = "pass_cap = 3\n" + self.BELOW
        one = "- Implemented: gap 1, x, in {fixed} at work.txt:1; pytest -> 1 passed"
        for notes, refused in ((one, "(missing: 2)"), (one + "\n" + one.replace("gap 1", "gap 2"), None)):
            with self.subTest(refused=refused):
                self.tearDown()
                type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", keys)
                try:
                    self.setUp()
                    self.passed("plan", self.start)
                    self.tick_work()
                    built = self.build("build")
                    self.passed("round", built)
                    self.passed("completion", built, "P2", True, review=review)
                    fixed = self.build("fixes")
                    with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                        handle.write("\n" + notes.format(fixed=fixed) + "\n")
                    if refused:
                        self.stamp3_refuses(fixed, refused, verdict="completed")
                    else:
                        self.assertEqual(self.stamp3(fixed, verdict="completed")["completion"]["verdict"], "completed")
                finally:
                    type(self).PIN_TEXT = THREE_PASS_PIN

    def test_the_receipt_is_held_to_the_pin_at_the_plan_reviews_candidate(self):
        self.passed("plan", self.start)
        self.tick_work()
        (self.root / tg.PIN).write_text(THREE_PASS_PIN.replace('"adversarial", "integration"', '"quality"', 1),
                                        encoding="utf-8")
        sha = self.build("build with a moved pin")
        # The dispatcher ran the round under the earlier pin, so the earlier lenses are what the stamp expects.
        self.passed("round", sha)
        self.passed("completion", sha)
        data = self.stamp3(sha)
        self.assertEqual(data["schedule"]["rounds"][0]["lenses"], ["adversarial", "integration"])
        receipt = self.root / "docs/reviews/d00-t01-s1.json"
        for label, change in (("deleted", lambda d: d.pop("schedule_sha")),
                              ("replaced by the stamped commit", lambda d: d.update(schedule_sha=sha)),
                              ("passes_spent edited", lambda d: d.update(passes_spent=2)),
                              ("pass_cap edited", lambda d: d.update(pass_cap=99)),
                              ("pass accounting dropped", lambda d: (d.pop("pass_cap"), d.pop("passes_spent")))):
            with self.subTest(label):
                edited = dict(data)
                change(edited)
                receipt.write_text(json.dumps(edited, indent=2) + "\n", encoding="utf-8")
                with self.assertRaises(tg.Refused):
                    tg.graph(self.root)
        receipt.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        tg.graph(self.root)

    def test_conditional_lenses_are_replayed_from_the_changed_files(self):
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN + (
            '\n[[schedule.conditional]]\nlenses = ["design"]\npasses = ["plan", "round"]\npaths = ["src/ui/"]\n')
        try:
            self.setUp()
            self.passed("plan", self.start, lenses=["plan", "design"])   # named with --paths before the build
            self.tick_work()
            (self.root / "src/ui").mkdir(parents=True)
            (self.root / "src/ui/a.txt").write_text("x\n", encoding="utf-8")
            sha = self.commit("ui build")
            self.passed("round", sha)                                      # recorded without the lens its files call for
            self.passed("completion", sha)
            self.stamp3_refuses(sha, "the schedule expects medium with ['adversarial', 'integration', 'design']")
            self.setUp_again()
            self.passed("plan", self.start)
            self.tick_work()
            sha = self.build()                                              # touches nothing under src/ui/
            self.passed("round", sha, lenses=["adversarial", "integration", "design"])
            self.passed("completion", sha)
            self.stamp3_refuses(sha, "the schedule expects medium with ['adversarial', 'integration']")
            self.setUp_again()
            self.passed("plan", self.start, lenses=["plan", "design"])
            self.tick_work()
            (self.root / "src/ui").mkdir(parents=True)
            (self.root / "src/ui/a.txt").write_text("x\n", encoding="utf-8")
            sha = self.commit("ui build")
            self.passed("round", sha, lenses=["adversarial", "integration", "design"])
            self.passed("completion", sha)
            self.stamp3(sha)
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def ui_build(self, message="ui build"):
        (self.root / "src/ui").mkdir(parents=True, exist_ok=True)
        (self.root / "src/ui/a.txt").write_text(message + "\n", encoding="utf-8")
        return self.commit(message)

    def test_a_surface_no_section_that_changed_a_design_path_needs_the_design_lens_to_stamp(self):
        # The fixture section is `Surface: no`. A pin that keeps `design` in the round for --surface and also names
        # it in a conditional entry holds any section that changed a file under the entry's paths to the lens.
        gated = THREE_PASS_PIN.replace('lenses = ["adversarial", "integration"] }]',
                                       'lenses = ["adversarial", "integration", "design"] }]')
        self.assertNotEqual(gated, THREE_PASS_PIN)
        self.tearDown()
        type(self).PIN_TEXT = gated + ('\n[[schedule.conditional]]\nlenses = ["design"]\n'
                                       'passes = ["round", "reconciliation"]\npaths = ["src/ui/"]\n')
        with_design = ["adversarial", "integration", "design"]
        repaired = ["adversarial", "plan-delivery", "record", "design"]
        try:
            self.setUp()
            with self.subTest("no file under the paths: Surface: no still means no design lens"):
                self.passed("plan", self.start)
                self.tick_work()
                sha = self.build()
                self.passed("round", sha, lenses=with_design)
                self.passed("completion", sha)
                self.stamp3_refuses(sha, "the schedule expects medium with ['adversarial', 'integration']")
            self.setUp_again()
            with self.subTest("a UI file changed and the round has no LENS design"):
                self.passed("plan", self.start)
                self.tick_work()
                sha = self.ui_build()
                self.passed("round", sha)
                self.passed("completion", sha)
                self.stamp3_refuses(sha, f"the schedule expects medium with {with_design}")
            self.setUp_again()
            with self.subTest("the round has it and the reconciliation does not"):
                self.passed("plan", self.start)
                self.tick_work()
                sha = self.ui_build()
                self.passed("round", sha, lenses=with_design)
                self.passed("completion", sha, "P2", True)
                fixed = self.build("repair")
                self.passed("reconciliation", fixed)
                self.stamp3_refuses(fixed, f"the schedule expects medium with {repaired}", verdict="reconciled")
            self.setUp_again()
            with self.subTest("LENS design: clean on the round and the reconciliation stamps"):
                self.passed("plan", self.start)
                self.tick_work()
                sha = self.ui_build()
                self.passed("round", sha, lenses=with_design)
                self.passed("completion", sha, "P2", True)
                fixed = self.build("repair")
                self.passed("reconciliation", fixed, lenses=repaired)
                data = self.stamp3(fixed, verdict="reconciled")
                self.assertEqual(data["schedule"]["conditional"][0]["lenses"], ["design"])
                found = (self.root / self.FILE).read_text(encoding="utf-8")
                self.assertEqual(found.count("LENS design: clean"), 2)
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def test_a_changed_promise_between_the_completion_and_its_reconciliation_refuses(self):
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        self.passed("plan", self.start)
        self.tick_work()
        sha = self.build()
        self.passed("round", sha)
        self.passed("completion", sha, "P2", True)
        text = todo.read_text(encoding="utf-8")
        todo.write_text(text.replace("- [x] Work.", "- [x] Work, but less of it.", 1), encoding="utf-8")
        narrowed = self.commit("narrow the section")
        self.passed("reconciliation", narrowed)
        self.stamp3_refuses(narrowed, "the section's contract changed", verdict="reconciled")

    def test_a_promise_narrowed_in_one_reconciliation_and_restored_in_the_next_stamps(self):
        # D02 T02 §5 (2026-11-12): reconciliation 1 restated a checkpoint, returned gaps for it, and reconciliation 2
        # restored it byte for byte; the stamp still refused, checking every reconciliation's candidate.
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        self.passed("plan", self.start)
        self.tick_work()
        sha = self.build()
        self.passed("round", sha)
        self.passed("completion", sha, "P2", True)
        text = todo.read_text(encoding="utf-8")
        todo.write_text(text.replace("- [x] Work.", "- [x] Work, but less of it.", 1), encoding="utf-8")
        narrowed = self.commit("narrow the section")
        self.passed("reconciliation", narrowed, "P1", True)
        todo.write_text(text, encoding="utf-8")
        restored = self.commit("restore the promise")
        self.passed("reconciliation", restored)
        self.stamp3(restored, verdict="reconciled")
    def restored_after_a_complete_reconciliation(self, restore=True, change=True, ask=None):
        """Plan, round, failed completion, a reconciliation that ends complete (HIGHEST: none) on a candidate that
        changed the promise (or not), then one on a candidate that restores it (or not). D01 T02 §11."""
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        self.passed("plan", self.start)
        self.tick_work()
        sha = self.build()
        self.passed("round", sha)
        self.passed("completion", sha, "P2", True)
        text = todo.read_text(encoding="utf-8")
        if change:
            todo.write_text(text.replace("- [x] Work.", "- [x] Work, but less of it.", 1), encoding="utf-8")
            changed = self.commit("reword the section")
        else:
            changed = self.build("repair")
        if ask:
            with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                handle.write(f"\n- Implemented: repaired gap in {changed[:8]} at work.txt:1; pytest -> 1 passed\n")
            ask("reconciliation", changed)
        self.passed("reconciliation", changed)
        if restore:
            todo.write_text(text, encoding="utf-8")
            restored = self.commit("restore the promise")
        elif change:
            restored = self.build("another repair")
        else:  # nothing to review again: a note among the records
            (self.root / "docs/reviews/note.md").write_text("a note\n", encoding="utf-8")
            restored = self.commit("a note")
        if ask:
            ask("reconciliation", restored)
        self.passed("reconciliation", restored)
        return restored

    def test_a_promise_restored_after_a_complete_reconciliation_stamps(self):
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", 'pass_cap = 45\nblocking = ["P1", "P2"]')
        try:
            self.setUp()
            with self.subTest("restored: stamps, and the receipt validates"):
                restored = self.restored_after_a_complete_reconciliation()
                data = self.stamp3(restored, verdict="reconciled")
                self.assertEqual((data["passes_spent"], data["completion"]["candidate"]), (5, restored))
                self.assertTrue(tg.graph(self.root)["D00 T01 §1"].done)   # the graph reads the receipt back
            self.setUp_again()
            with self.subTest("still changed after the second reconciliation: refused"):
                sha = self.restored_after_a_complete_reconciliation(restore=False)
                self.stamp3_refuses(sha, "the section's contract changed", verdict="reconciled")
            self.setUp_again()
            with self.subTest("a real complete before it (the promise unchanged): no further pass"):
                sha = self.restored_after_a_complete_reconciliation(restore=False, change=False)
                self.stamp3_refuses(sha, "only the last reconciliation", verdict="reconciled")
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def test_the_dispatched_recovery_chain_stamps(self):
        # Completion review of D01 T02 §11: one chain, each reconciliation first asked of the dispatcher's own order
        # check on this repository (with the todo library beside it, as an install has it), then stamped and read back.
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", 'pass_cap = 45\nblocking = ["P1", "P2"]')
        try:
            self.setUp()
            dispatch = tg.review_dispatch()
            (self.root / "scripts/lib").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SCRIPTS / "lib/todo_graph.py", self.root / "scripts/lib/todo_graph.py")
            schedule = tg.committed_pin(self.root, self.start, "D00 T01 §1")["schedule"]
            asked = []

            def ask(kind, candidate):
                dispatch.check_three_pass_order(kind, str(self.root / self.FILE), candidate, schedule)
                asked.append(candidate)
            with unittest.mock.patch.object(dispatch, "ROOT", self.root):
                restored = self.restored_after_a_complete_reconciliation(ask=ask)
                self.assertEqual(asked[-1], restored)
                # The chain is settled now: the dispatcher takes no further pass until the work changes again.
                (self.root / "docs/reviews/note.md").write_text("a note\n", encoding="utf-8")
                with self.assertRaises(dispatch.Refused):
                    ask("reconciliation", self.commit("a note"))
                ask("reconciliation", self.build("repair of a red build"))
            data = self.stamp3(restored, verdict="reconciled")
            self.assertEqual((data["passes_spent"], data["completion"]["candidate"]), (5, restored))
            self.assertTrue(tg.graph(self.root)["D00 T01 §1"].done)
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def test_a_complete_footer_never_overrides_a_blocking_finding(self):
        # Round 1 of D00 T01 §3: HIGHEST: P1 then COMPLETION: complete stamped as complete.
        with self.subTest("completion"):
            sha = self.chain(completion=("P1", False))
            self.stamp3_refuses(sha, "ends complete but declares HIGHEST: P1")
        self.setUp_again()
        with self.subTest("reconciliation"):
            sha = self.chain(completion=("P2", True), reconciliations=[("P2", False)])
            self.stamp3_refuses(sha, "ends complete but declares HIGHEST: P2", verdict="reconciled")
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", 'pass_cap = 45\nblocking = ["P1", "P2"]')
        try:
            self.setUp()
            with self.subTest("a finding below the blocking levels does not hold a complete verdict"):
                self.stamp3(self.chain(completion=("P3", False)))
            self.setUp_again()
            with self.subTest("no HIGHEST line counts as P1 under a pin that names blocking levels"):
                # Round 2 of D00 T01 §3.
                self.passed("plan", self.start)
                self.tick_work()
                sha = self.build()
                self.passed("round", sha)
                self.passed("completion", sha, review="1. [P1] open.\nLENS plan-delivery: findings\n"
                                                      "LENS record: clean\nCOMPLETION: complete")
                self.stamp3_refuses(sha, "declares no HIGHEST line, which counts as P1")
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def test_a_failed_plan_attempt_is_held_to_the_pin_at_its_own_candidate(self):
        # Round 1 of D00 T01 §3: an attempt that returned no review, made under another pin on another candidate,
        # was judged against the pin of the plan review that later returned.
        dispatch = tg.review_dispatch()
        (self.root / tg.PIN).write_text(THREE_PASS_PIN.replace('plan = { effort = "medium"', 'plan = { effort = "high"'),
                                        encoding="utf-8")
        other = self.commit("another pin, on another candidate")
        failed = {"writer": "claude", "reviewer": None, "effort": "high", "lenses": ["plan"], "review": None,
                  "failover": [{"reviewer": "astra", "reason": "timed out"}]}
        dispatch.record_completion(self.root / self.FILE, failed, "2026-10-22T00:00:00Z", other, kind="plan")
        self.stamp3(self.chain())
        # The same failed attempt on the returned plan review's own candidate is held to that pin, and refuses.
        self.setUp_again()
        dispatch.record_completion(self.root / self.FILE, failed, "2026-10-22T00:00:00Z", self.start, kind="plan")
        self.stamp3_refuses(self.chain(), "ran at high")

    def test_a_chain_reviewed_through_antigravity_stamps(self):
        # Completion review of D00 T01 §3: the dispatcher recorded no effort for Antigravity, and the replay refused.
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace('cli = "codex"\nmodel = "m"\neffort = "medium"',
                                                     'cli = "agy"\nmodel = "gemini-4-argon-medium"')
        type(self).CLI, type(self).MODEL = "agy", "gemini-4-argon-medium"
        try:
            self.setUp()
            data = self.stamp3(self.chain())
            self.assertEqual((data["plan"]["effort"], data["plan"]["model"]), ("medium", "gemini-4-argon-medium"))
        finally:
            type(self).PIN_TEXT, type(self).CLI, type(self).MODEL = THREE_PASS_PIN, "codex", "m"

    def test_the_help_and_the_refusal_name_the_three_pass_order_and_verdicts(self):
        cli = subprocess.run([sys.executable, str(SCRIPTS / "todo-graph.py"), "stamp", "--help"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(cli.returncode, 0, cli.stderr)
        text = " ".join(cli.stdout.split()).replace("- ", "-")   # argparse may wrap after a hyphen
        for needle in ("reconciled (three-pass pins)", "after a last pass below the blocking levels, stamped on the newest fix", "below the pin's blocking"):
            self.assertIn(needle, text)
        self.tick_work()
        with self.assertRaises(tg.Refused) as ctx:
            tg.stamp(self.root, "D00 T01 §1", self.sha, [{"round": 1, "report": self.FILE, "verdict": "clean"}],
                     ["true -> ok"], "2026-10-24", plan=self.FILE)
        self.assertIn("under a three-pass pin after the round, under a rotation pin before the rounds",
                      str(ctx.exception))

    def test_a_step_without_an_effort_is_recorded_and_replayed_with_none(self):
        self.tearDown()
        type(self).PIN_TEXT = THREE_PASS_PIN.replace(
            'rounds = [{ effort = "medium", lenses', 'rounds = [{ lenses')
        try:
            self.setUp()
            self.passed("plan", self.start)
            self.tick_work()
            sha = self.build()
            self.passed("round", sha, effort=None)
            self.passed("completion", sha)
            self.stamp3(sha)
            self.setUp_again()
            self.passed("plan", self.start)
            self.tick_work()
            sha = self.build()
            self.passed("round", sha)                       # recorded at medium, which the step does not set
            self.passed("completion", sha)
            self.stamp3_refuses(sha, "ran at medium")
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN

    def test_ticking_boxes_and_recording_evidence_does_not_change_the_promise(self):
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        before = tg.section_contract(self.root, self.start, "D00 T01 §1")
        self.tick_work()
        text = todo.read_text(encoding="utf-8")
        todo.write_text(text.replace("- [x] Work.", "- [x] Work. **Corrected 2026-11-11:** a note.", 1),
                        encoding="utf-8")
        ticked = self.commit("ticked, with a dated note")
        self.assertEqual(tg.section_contract(self.root, ticked, "D00 T01 §1"), before)
        todo.write_text(text.replace("- [x] Work.", "- [x] Other work.", 1), encoding="utf-8")
        changed = self.commit("another promise")
        self.assertNotEqual(tg.section_contract(self.root, changed, "D00 T01 §1"), before)

    def test_a_repair_after_a_complete_pass_is_reconciled_once_more_and_stamps(self):
        # Impossible Fonts D02 T02 §2, 2026-12-19: the build of the reviewed commit was red; its repair could be neither
        # reviewed nor stamped. The same held for a section whose completion review was complete.
        for reconciliations in ((("none", False), ("none", False)), (("none", False),)):
            with self.subTest(passes=len(reconciliations)):
                self.setUp_again()
                failed = ("P2", True) if len(reconciliations) == 2 else ("none", False)
                sha = self.chain(completion=failed, reconciliations=reconciliations)
                self.assertEqual(self.stamp3(sha, "reconciled")["completion"]["candidate"], sha)

    def test_a_pass_after_a_complete_one_needs_changed_work(self):
        reviewed = self.chain(completion=("P2", True), reconciliations=[("none", False)])
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        todo.write_text(todo.read_text(encoding="utf-8").replace("- [x] Work.", "- [x] Work. **Corrected 2026-12-24:** a note.", 1),
                        encoding="utf-8")
        noted = self.commit("a note in todo/ alone")
        self.assertFalse(tg.work_changed(self.root, reviewed, noted))
        self.assertFalse(tg.work_changed(self.root, reviewed, reviewed))
        self.passed("reconciliation", noted)
        self.stamp3_refuses(noted, "may end RECONCILIATION: complete", "reconciled")
        self.assertTrue(tg.work_changed(self.root, reviewed, self.build("repair")))
        self.assertFalse(tg.work_changed(self.root, self.build("later"), reviewed), "an older commit repairs nothing")

    def test_a_nonblocking_gap_after_a_complete_completion_never_stamps_complete(self):
        sha = self.chain(reconciliations=[("P3", True)])
        self.stamp3_refuses(sha, "the verdict is not complete")

    def test_a_repair_after_the_last_pass_the_cap_allows_ships_capped(self):
        for reconciliations, cap in (((("none", False),), 4), ((), 3)):
            with self.subTest(cap=cap):
                self.tearDown()
                type(self).PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", f"pass_cap = {cap}")
                try:
                    self.setUp()
                    self.chain(completion=("P2", True) if reconciliations else ("none", False),
                               reconciliations=reconciliations)
                    sha = self.build("repair of a red build")
                    self.stamp3_refuses(sha, "", "capped")  # the change is named first
                    with open(self.root / self.FILE, "a", encoding="utf-8", newline="") as handle:
                        handle.write(f"\n- Implemented: repaired the build, in {sha[:8]} at work.txt:1; build -> ok\n")
                    self.stamp3(sha, "capped")
                finally:
                    type(self).PIN_TEXT = THREE_PASS_PIN

    def test_work_moved_into_the_records_is_changed_work(self):
        before = self.build()
        (self.root / "work.txt").rename(self.root / "docs/reviews/work.txt")
        self.assertTrue(tg.work_changed(self.root, before, self.commit("moved")))

    def test_a_host_need_filed_as_waiting_later_was_never_answered(self):
        then = self.needs("windows-host")
        (self.root / tg.PLAN_CONFIG).write_text(json.dumps({"waiting": ["operator", "windows-host"]}), encoding="utf-8")
        self.assertFalse(tg.contract_kept(self.root, "D00 T01 §1", then, self.needs("none")))

    def needs(self, value):
        """Set §1's Needs line and commit it. Returns the commit."""
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        text = re.sub(r"\*\*Needs:\*\* .*", f"**Needs:** {value}", todo.read_text(encoding="utf-8"), count=1)
        todo.write_text(text, encoding="utf-8")
        return self.commit(f"Needs: {value}")

    def test_a_waiting_need_answered_after_the_reviews_stamps(self):
        # ImpossibleSDK D01 T01 §20, 2026-12-23: the operator gave the screen after the last pass.
        self.start = self.needs("windows-host, operator")
        sha = self.chain(completion=("P2", True), reconciliations=[("none", False)])
        self.stamp3_refuses(sha, "still waiting on operator", "reconciled")
        self.needs("windows-host")
        self.stamp3(sha, "reconciled")

    def test_any_other_change_of_the_needs_stays_a_changed_promise(self):
        for before, after in (("windows-host, operator", "operator"), ("operator", "windows-host"),
                              ("none", "windows-host"), ("windows-host, display-session", "windows-host")):
            with self.subTest(before=before, after=after):
                then = self.needs(before)
                self.assertFalse(tg.contract_kept(self.root, "D00 T01 §1", then, self.needs(after)))
        self.assertTrue(tg.contract_kept(self.root, "D00 T01 §1", self.needs("operator"), self.needs("none")))

    def test_findings_of_another_section_before_the_plan_review_do_not_refuse_the_stamp(self):
        # ImpossibleSDK D09 T02 §14, 2026-12-23: the one file between its Started line and its plan review's candidate.
        other = self.root / "docs/reviews/00-workspace/D00-T01-s2.md"
        other.write_text("# Review findings\n", encoding="utf-8")
        self.start = self.commit("findings of section 2")
        self.stamp3(self.chain())

    def test_the_build_start_is_found_behind_a_merge_that_kept_the_other_side(self):
        # ImpossibleSDK D07 T01 §12, 2026-12-23: reviewed commits merged with `-s ours` beside their rebased copies.
        def git(*args):
            done = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            return done.stdout.strip()
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        begun = todo.read_text(encoding="utf-8")
        line = "> **Started:** 2026-12-22T00:00Z"
        text = re.sub(r"> \*\*Started:\*\* .*", line, begun, count=1)
        main = git("rev-parse", "--abbrev-ref", "HEAD")
        git("checkout", "-q", "-b", "reviewed")
        todo.write_text(text, encoding="utf-8")
        reviewed = self.commit("start, as reviewed")
        git("checkout", "-q", main)
        self.build("main moved on")
        todo.write_text(text, encoding="utf-8")
        landed = self.commit("start, rebased")
        git("merge", "-q", "-s", "ours", "--no-edit", "reviewed")
        body = tg.section_text(todo.read_text(encoding="utf-8"), 1)
        found = tg.build_start(self.root, "todo/00-workspace/TODO-01-a.md", body, "D00 T01 §1")
        self.assertEqual((found, found == landed), (reviewed, False))

    def test_a_section_that_began_under_rotation_is_held_to_it_after_the_switch(self):
        self.tearDown()
        type(self).PIN_TEXT = UNIFORM_PIN
        try:
            Stamp.setUp(self)              # the rotation fixture: plan, completion and one clean round
        finally:
            type(self).PIN_TEXT = THREE_PASS_PIN
        self.tick_work()
        (self.root / tg.PIN).write_text(THREE_PASS_PIN, encoding="utf-8")
        switched = self.commit("switch to three-pass")
        self.write_completion(candidate=switched)
        receipt = self.stamp("D00 T01 §1", switched, self.reviews, ["true -> ok"], "2026-10-24")
        data = json.loads((self.root / receipt).read_text(encoding="utf-8"))
        self.assertEqual(data["schedule_sha"], self.start)
        self.assertNotIn("policy", data["schedule"])
        self.assertNotIn("passes_spent", data)
        self.assertTrue(tg.graph(self.root)["D00 T01 §1"].done)


# ThreePassStamp borrows Stamp's fixture and helpers, not its tests: those are the rotation contract and run once,
# in Stamp. unittest skips a name that is not callable.
for _name in dir(Stamp):
    if _name.startswith("test_") and _name not in vars(ThreePassStamp):
        setattr(ThreePassStamp, _name, None)


class PlanTable(Tree):
    def test_title_that_wraps_the_generated_plan_table_refuses_naming_the_section(self):
        # Within the 88-character cell limit, but the plan pads every row to it: 80 characters make rows wider than 120.
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B" * 80, 0, "none", "--")]))
        with self.assertRaises(tg.Refused) as ctx:
            tg.projections(self.root, sync=True)
        self.assertIn("plan table for phase 0 wraps raw md", str(ctx.exception))
        self.assertIn("D00 T01 §2", str(ctx.exception))
        self.assertFalse((self.root / tg.PLAN).exists(), "a wrapping plan was written")
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B" * 76, 0, "none", "--")]))
        tg.projections(self.root, sync=True)


class Withdraw(Tree):
    """The operator cancels a section: `> **Withdrawn:**` in its body and `[-]` in its row, closed without a stamp."""

    MARK = "> **Withdrawn:** 2026-12-08 | \"the client already knew\""

    def tree(self, rows, withdrawn=(), mark=None, box="-"):
        """A file of `rows` whose sections in `withdrawn` carry the marker and the `[-]` box (each overridable)."""
        text = todo_file(rows)
        for n in withdrawn:
            text = re.sub(r"^(\|\s*\d+\s*\|\s*§" + str(n) + r"\s*\|[^\n]*\|\s*)\[ \]", r"\1[" + box + "]", text,
                          flags=re.M)
            body = f"## {n}. "
            head, rest = text.split(body, 1)
            title_and_body, tail = (rest.split("\n## ", 1) + [""])[:2]
            marker = self.MARK if mark is None else mark
            text = head + body + title_and_body.rstrip("\n") + (f"\n\n{marker}\n" if marker else "\n") \
                + ("\n## " + tail if tail else "")
        return text

    def cli(self, *args):
        if not (self.root / "scripts").exists():
            shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        return subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), *args],
                              capture_output=True, text=True, encoding="utf-8")

    def test_a_matching_marker_and_row_mark_validate(self):
        self.write(self.tree([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")], withdrawn=[1]))
        rows = tg.graph(self.root)
        self.assertTrue(rows["D00 T01 §1"].withdrawn)
        self.assertFalse(rows["D00 T01 §1"].done)
        self.assertFalse(rows["D00 T01 §2"].withdrawn)

    def test_a_marker_and_a_row_mark_that_disagree_refuse(self):
        self.write(self.tree([(1, "A", 0, "none", "--")], withdrawn=[1], box=" "))
        self.refuses("withdrawn marker and row mark [-] must agree")
        self.write(self.tree([(1, "A", 0, "none", "--")], withdrawn=[1], mark="  "))
        self.refuses("withdrawn marker and row mark [-] must agree")

    def test_an_empty_reason_a_bad_date_and_a_repeat_refuse(self):
        rows = [(1, "A", 0, "none", "--")]
        for bad in ("> **Withdrawn:** 2026-12-08 | ", "> **Withdrawn:** 2026-13-45 | why", "> **Withdrawn:** 2026-12-08",
                    "> **Withdrawn:** 2026-12-08 | why\n> **Withdrawn:** 2026-12-09 | again"):
            self.write(self.tree(rows, withdrawn=[1], mark=bad))
            self.refuses("a Withdrawn marker is one line")

    def test_a_withdrawn_section_with_a_verified_stamp_refuses(self):
        stamped = self.tree([(1, "A", 0, "none", "--")], withdrawn=[1]).replace(
            self.MARK, self.MARK + "\n\n> **Verified:** 2026-12-08 | §1 | " + "a" * 40 + "\n> **Review:** `docs/reviews/x.json`")
        self.write(stamped)
        self.refuses("a withdrawn section carries no Verified stamp")

    def test_withdrawn_counts_as_closed_for_dependents_and_is_never_ready(self):
        # §2 depends on the withdrawn §1 and §3 on §2: neither is blocked, and §1 is not offered.
        self.write(self.tree([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "§1"), (3, "C", 0, "none", "§2"),
                              (4, "D", 0, "none", "--")], withdrawn=[1]))
        rows = tg.graph(self.root)
        self.assertEqual({r: tg.disposition(rows[r], rows) for r in sorted(rows)},
                         {"D00 T01 §1": 3, "D00 T01 §2": 0, "D00 T01 §3": 4, "D00 T01 §4": 0})
        self.assertEqual(tg.plan_status(rows["D00 T01 §1"], rows), "withdrawn")
        out = json.loads(self.cli("query", "ready").stdout)
        self.assertEqual([r["ref"] for r in out], ["D00 T01 §2", "D00 T01 §4"])
        stats = json.loads(self.cli("query", "stats").stdout)
        self.assertEqual((stats["total"], stats["verified"], stats["withdrawn"], stats["ready"], stats["blocked"]),
                         (4, 0, 1, 2, 1))

    def test_a_file_of_stamped_and_withdrawn_sections_may_be_done(self):
        self.write(self.tree([(1, "A", 0, "none", "--")], withdrawn=[1]).replace("status: active", "status: done"))
        self.assertTrue(tg.graph(self.root)["D00 T01 §1"].withdrawn)
        self.write(self.tree([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")], withdrawn=[1]).replace(
            "status: active", "status: done"))
        self.refuses("file status disagrees with stamps")

    def test_a_deferral_owned_by_a_withdrawn_section_refuses(self):
        text = self.tree([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")], withdrawn=[2]).replace(
            "- [ ] Work.", "- [ ] Work.\n\n> **Deferred:** later -> XREF: §2\n", 1)
        self.write(text)
        self.refuses("is withdrawn and will never ship")

    def test_withdraw_writes_the_marker_the_row_the_status_and_the_plan(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        self.cli("plan", "--sync")
        done = self.cli("withdraw", "D00 T01 §1", "--reason", '"the client already knew"', "--date", "2026-12-08")
        self.assertEqual(done.returncode, 0, done.stderr)
        text = (self.root / "todo/00-workspace/TODO-01-a.md").read_text(encoding="utf-8")
        self.assertIn('\n\n> **Withdrawn:** 2026-12-08 | "the client already knew"\n', text)
        self.assertIn("| 1 | §1 | A | -- | [-] |", text)
        self.assertIn("status: done", text)
        plan = (self.root / tg.PLAN).read_text(encoding="utf-8")
        self.assertRegex(plan, r"\| \[-\]\s+\| D00 T01 §1")
        self.assertIn("1 withdrawn, 0 ready to run now", plan)
        self.assertEqual(self.cli("plan", "--check").returncode, 0)
        self.assertTrue(tg.graph(self.root)["D00 T01 §1"].withdrawn)
        again = self.cli("withdraw", "D00 T01 §1", "--reason", "x")
        self.assertEqual(again.returncode, 2)
        self.assertIn("already withdrawn", again.stderr)

    def test_withdraw_refuses_an_empty_reason_a_bad_date_and_an_unknown_section(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        before = (self.root / "todo/00-workspace/TODO-01-a.md").read_bytes()
        for args, fragment in ((("D00 T01 §1", "--reason", "  "), "--reason must be one line"),
                               (("D00 T01 §1", "--reason", "r", "--date", "2026-13-01"), "invalid date"),
                               (("D00 T01 §9", "--reason", "r"), "unresolved section")):
            done = self.cli("withdraw", *args)
            self.assertEqual(done.returncode, 2)
            self.assertIn(fragment, done.stderr)
        self.assertEqual((self.root / "todo/00-workspace/TODO-01-a.md").read_bytes(), before)

    def test_a_stamped_section_cannot_be_withdrawn(self):
        sha = "a" * 40
        text = todo_file([(1, "A", 0, "none", "--")]).replace("[ ] |\n", "[x] |\n", 1).replace(
            "- [ ] Work.\n- [ ] Commit", "- [x] Work.\n- [x] Commit").replace("status: active", "status: done").replace(
            "\n## Verification", f"\n> **Verified:** 2026-12-08 | §1 | {sha}\n> **Review:** `docs/reviews/x.json`\n\n## Verification")
        self.write(text)
        with mock.patch.object(tg, "_head_commits", return_value=set()), \
                mock.patch.object(tg, "receipt_ok", return_value={}):
            self.assertTrue(tg.graph(self.root)["D00 T01 §1"].done)
            before = (self.root / "todo/00-workspace/TODO-01-a.md").read_bytes()
            with self.assertRaises(tg.Refused) as ctx:
                tg.withdraw(self.root, "D00 T01 §1", "reason", "2026-12-08")
        self.assertIn("is stamped", str(ctx.exception))
        self.assertEqual((self.root / "todo/00-workspace/TODO-01-a.md").read_bytes(), before)

    def test_stamp_and_replan_refuse_a_withdrawn_section(self):
        self.write(self.tree([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")], withdrawn=[1]))
        for call in (lambda: tg.stamp(self.root, "D00 T01 §1", "a" * 40, [], [], "2026-12-08"),
                     lambda: tg.replan(self.root, "D00 T01 §1", "2026-12-08", "2026-12-08T00:00Z")):
            with self.assertRaises(tg.Refused) as ctx:
                call()
            self.assertIn("is withdrawn", str(ctx.exception))

    def test_unwithdraw_restores_the_file_byte_for_byte(self):
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")]))
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        before = path.read_bytes()
        self.assertEqual(self.cli("withdraw", "D00 T01 §1", "--reason", "r").returncode, 0)
        self.assertNotEqual(path.read_bytes(), before)
        done = self.cli("unwithdraw", "D00 T01 §1")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(path.read_bytes(), before)
        again = self.cli("unwithdraw", "D00 T01 §1")
        self.assertIn("is not withdrawn", again.stderr)


class WithdrawEdges(Withdraw):
    """Review findings on the first build of withdraw (2026-12-08): each holds."""

    PATH = "todo/00-workspace/TODO-01-a.md"

    def stamped_on(self, text, n, sha="a" * 40):
        """Stamp §n of `text` in place: its row, its checklist and a Verified pair (receipt_ok is mocked by callers)."""
        text = re.sub(r"^(\|\s*\d+\s*\|\s*§" + str(n) + r"\s*\|[^\n]*\|\s*)\[ \]", r"\1[x]", text, flags=re.M)
        head, rest = text.split(f"## {n}. ", 1)
        body, tail = (rest.split("\n## ", 1) + [""])[:2]
        body = body.replace("- [ ] ", "- [x] ").rstrip("\n") + \
            f"\n\n> **Verified:** 2026-12-08 | §{n} | {sha}\n> **Review:** `docs/reviews/x.json`\n"
        return head + f"## {n}. " + body + ("\n## " + tail if tail else "")

    def stamped_graph(self):
        return mock.patch.object(tg, "_head_commits", return_value=set()), \
            mock.patch.object(tg, "receipt_ok", return_value={})

    def test_a_marker_spelled_with_extra_space_is_found_and_refused(self):
        rows = [(1, "A", 0, "none", "--")]
        self.write(self.tree(rows, withdrawn=[1], box=" ", mark=">  **Withdrawn:** 2026-12-08 | cancelled"))
        self.refuses("withdrawn marker and row mark [-] must agree")
        self.write(self.tree(rows, withdrawn=[1], mark=">  **Withdrawn:** 2026-12-08 | cancelled"))
        self.refuses("a Withdrawn marker is one line")
        self.write(self.tree(rows, withdrawn=[1], mark=self.MARK + "\n>  **Withdrawn:** 2026-12-09 | again"))
        self.refuses("a Withdrawn marker is one line")

    def test_a_marker_indented_before_its_quote_is_found_and_refused(self):
        rows = [(1, "A", 0, "none", "--")]
        self.write(self.tree(rows, withdrawn=[1], box=" ", mark=" > **Withdrawn:** 2026-12-08 | cancelled"))
        self.refuses("withdrawn marker and row mark [-] must agree")
        self.write(self.tree(rows, withdrawn=[1], mark="   > **Withdrawn:** 2026-12-08 | cancelled"))
        self.refuses("a Withdrawn marker is one line")

    def test_a_copy_of_the_row_outside_the_table_is_left_alone(self):
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")],
                             inputs="- i\n\n| 1 | §1 | A | -- | [ ] |"))
        tg.graph(self.root)
        tg.withdraw(self.root, "D00 T01 §1", "r", "2026-12-08")
        text = (self.root / self.PATH).read_text(encoding="utf-8")
        self.assertIn("- i\n\n| 1 | §1 | A | -- | [ ] |\n", text)
        self.assertIn("| 1 | §1 | A | -- | [-] |\n| 2 | §2 | B | -- | [ ] |", text)
        tg.unwithdraw(self.root, "D00 T01 §1")
        self.assertIn("| 1 | §1 | A | -- | [ ] |\n| 2 | §2 | B | -- | [ ] |", (self.root / self.PATH).read_text(encoding="utf-8"))

    def test_a_quoted_frontmatter_status_is_closed_and_reopened(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]).replace("status: active\n", 'status: "active"\n'))
        tg.graph(self.root)
        tg.withdraw(self.root, "D00 T01 §1", "r", "2026-12-08")
        self.assertIn("\nstatus: done\n", (self.root / self.PATH).read_text(encoding="utf-8"))
        path = self.root / self.PATH
        path.write_text(path.read_text(encoding="utf-8").replace("status: done\n", 'status: "done"\n'), encoding="utf-8")
        tg.graph(self.root)
        tg.unwithdraw(self.root, "D00 T01 §1")
        self.assertIn("\nstatus: active\n", path.read_text(encoding="utf-8"))
        self.assertFalse(tg.graph(self.root)["D00 T01 §1"].withdrawn)

    def test_a_reason_with_a_carriage_return_refuses(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        before = (self.root / self.PATH).read_bytes()
        for reason in ("cancelled\rsecond", "cancelled\u2028second"):
            with self.assertRaises(tg.Refused) as ctx:
                tg.withdraw(self.root, "D00 T01 §1", reason, "2026-12-08")
            self.assertIn("--reason must be one line", str(ctx.exception))
        self.assertEqual((self.root / self.PATH).read_bytes(), before)

    def test_the_last_open_section_of_an_inactive_file_is_not_withdrawn(self):
        for status in ("draft", "blocked"):
            with self.subTest(status):
                self.write(todo_file([(1, "A", 0, "none", "--")], status=status))
                before = (self.root / self.PATH).read_bytes()
                with self.assertRaises(tg.Refused) as ctx:
                    tg.withdraw(self.root, "D00 T01 §1", "r", "2026-12-08")
                self.assertIn(f"is {status}: withdraw its last open section only from an active file", str(ctx.exception))
                self.assertEqual((self.root / self.PATH).read_bytes(), before)
        # One open section of several: the status is not touched, so an inactive file may withdraw it.
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")], status="draft"))
        tg.withdraw(self.root, "D00 T01 §1", "r", "2026-12-08")
        self.assertIn("status: draft", (self.root / self.PATH).read_text(encoding="utf-8"))

    def test_the_status_rewrite_stays_in_the_frontmatter_and_the_row_in_the_table(self):
        # §2's body quotes a frontmatter line and §1's own row: a round trip leaves both, and the file, untouched.
        text = todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")]).replace(
            "## 2. B\n", "## 2. B\n\n```\nstatus: done\n| 1 | §1 | A | -- | [ ] |\n| 1 | §1 | A | -- | [-] |\n```\n", 1)
        self.write(text)
        tg.graph(self.root)
        path = self.root / self.PATH
        before = path.read_bytes()
        tg.withdraw(self.root, "D00 T01 §1", "r", "2026-12-08")
        after = path.read_text(encoding="utf-8")
        self.assertIn("| 1 | §1 | A | -- | [-] |\n| 2 | §2 | B | -- | [ ] |\n", after)
        self.assertIn("```\nstatus: done\n| 1 | §1 | A | -- | [ ] |\n| 1 | §1 | A | -- | [-] |\n```", after)
        tg.unwithdraw(self.root, "D00 T01 §1")
        self.assertEqual(path.read_bytes(), before)

    def test_withdraw_writes_the_plan_when_there_was_none(self):
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")]))
        self.assertFalse((self.root / tg.PLAN).exists())
        done = self.cli("withdraw", "D00 T01 §1", "--reason", "r")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue((self.root / tg.PLAN).exists())
        self.assertEqual(self.cli("plan", "--check").returncode, 0)

    def test_a_failed_withdraw_removes_the_plan_it_created(self):
        self.write(todo_file([(1, "A", 0, "none", "--")]))
        real = tg.projections

        def written_then_interrupted(root, sync=False):
            real(root, sync=sync)  # the plan is written, describing the withdrawal, and then the process is cut short
            self.assertTrue((self.root / tg.PLAN).exists())
            raise OSError("disk full")
        with mock.patch.object(tg, "projections", written_then_interrupted):
            with self.assertRaises(OSError):
                tg.withdraw(self.root, "D00 T01 §1", "r", "2026-12-08")
        self.assertFalse((self.root / tg.PLAN).exists())
        self.assertNotIn("Withdrawn", (self.root / self.PATH).read_text(encoding="utf-8"))

    def test_unwithdraw_refuses_while_a_stamped_section_rests_on_it(self):
        text = self.tree([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "§1"), (3, "C", 0, "none", "--")],
                         withdrawn=[1])
        self.write(self.stamped_on(text, 2))
        head, receipt = self.stamped_graph()
        with head, receipt:
            self.assertTrue(tg.graph(self.root)["D00 T01 §2"].done)
            before = (self.root / self.PATH).read_bytes()
            with self.assertRaises(tg.Refused) as ctx:
                tg.unwithdraw(self.root, "D00 T01 §1")
        self.assertIn("stamped sections rest on D00 T01 §1: unstamp them before it is restored: D00 T01 §2",
                      str(ctx.exception))
        self.assertEqual((self.root / self.PATH).read_bytes(), before)

    def test_suspects_stop_at_a_withdrawn_section(self):
        # §2 (withdrawn) depends on §1; stamped §3 rests only on §2, so reopening §1 leaves §3 sound.
        text = self.tree([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "§1"), (3, "C", 0, "none", "§2")],
                         withdrawn=[2])
        self.write(self.stamped_on(text, 3))
        head, receipt = self.stamped_graph()
        with head, receipt:
            self.assertEqual(tg.suspects(self.root, "D00 T01 §1"), [])

    def test_query_rounds_does_not_list_a_withdrawn_section_as_open(self):
        self.write(self.tree([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")], withdrawn=[1]))
        chain = [{"file": "docs/reviews/00-workspace/D00-T01-s1-chain1.md", "passes_returned": 1}]
        with mock.patch.object(tg, "kept_chains", return_value=chain):
            refs = [s["ref"] for s in tg.review_rounds(self.root)["sections"]]
        self.assertNotIn("D00 T01 §1", refs)
        self.assertIn("D00 T01 §2", refs)


class QueryPlan(Tree):
    """`query plan`: the plan's names and every section's status, for readers that must not parse todo/."""

    def setUp(self):
        super().setUp()
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "owner-decision", "--"),
                              (3, "C", 0, "none", "§1")]))
        self.write(todo_file([(1, "D", 1, "none", "--")], ident="beta", domain="01-later", status="draft"),
                   domain="01-later")
        (self.root / "todo/plan.json").write_text(json.dumps({
            "title": "Site plan", "acceptance": "`design/SPEC.md`.", "phases": {"0": "Tooling"}}), encoding="utf-8")
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))

    def query(self):
        return subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), "query", "plan"],
                              capture_output=True, text=True, encoding="utf-8")

    def test_query_plan_reports_config_and_every_section(self):
        result = self.query()
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = json.loads(result.stdout)
        self.assertEqual((plan["title"], plan["acceptance"]), ("Site plan", "`design/SPEC.md`."))
        self.assertEqual(plan["phases"]["0"], "Tooling")
        self.assertEqual([(s["ref"], s["status"]) for s in plan["sections"]], [
            ("D00 T01 §1", "ready"), ("D00 T01 §2", "blocked"), ("D00 T01 §3", "blocked"), ("D01 T01 §1", "deferred")])
        self.assertEqual(plan["sections"][2]["depends"], ["D00 T01 §1"])

    def test_plan_status_edge_cases(self):
        # Verified reads verified even in an inactive file; waiting on another file or an open prerequisite is blocked.
        spec = importlib.util.spec_from_file_location("todo_graph_cli", SCRIPTS / "todo-graph.py")
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)

        def row(ref, done=False, status="active", needs=(), depends=()):
            return types.SimpleNamespace(ref=ref, done=done, closed=done, withdrawn=False, status=status,
                                         needs=list(needs), depends=list(depends),
                                         waiting=tuple(sorted(set(needs) & tg.WAITING)))

        rows = {r.ref: r for r in (row("D01 T01 §1", done=True, status="done"), row("D02 T01 §1", status="draft"),
                                   row("D00 T01 §1", depends=["D02 T01 §1"]), row("D00 T01 §2"),
                                   row("D00 T01 §3", depends=["D00 T01 §2"]))}
        self.assertEqual({ref: cli.plan_status(r, rows) for ref, r in rows.items()},
                         {"D01 T01 §1": "verified", "D02 T01 §1": "deferred", "D00 T01 §1": "blocked",
                          "D00 T01 §2": "ready", "D00 T01 §3": "blocked"})

    def test_query_plan_refuses_an_unreadable_plan_json(self):
        (self.root / "todo/plan.json").write_text("{", encoding="utf-8")
        result = self.query()
        self.assertEqual(result.returncode, 2)
        self.assertIn("TODO refused: unreadable todo/plan.json", result.stderr)
        self.assertEqual(result.stdout, "")


class CliOutput(Tree):
    """The CLI's output is a contract other programs parse (process-plan, any program showing the plan): always UTF-8."""

    def test_query_output_is_utf8_whatever_the_console_code_page(self):
        self.write(todo_file([(1, "Only", 0, "none", "--")]))
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
        result = subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), "query", "ready"],
                                capture_output=True, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([r["ref"] for r in json.loads(result.stdout.decode("utf-8"))], ["D00 T01 §1"])


class QueryFrozen(Tree):
    """D03 T01 §14: `query frozen` reports Freeze-check coverage from the tree alone, faults and all."""

    def frozen_file(self, ident, rows, missing=()):
        text = todo_file(rows, ident=ident).replace("status: active", "status: active\nfrozen: true")
        for n, title, *_ in rows:
            if n not in missing:
                text = text.replace(f"## {n}. {title}\n\n", f"## {n}. {title}\n\n**Freeze check:** holds.\n\n", 1)
        return text

    def build(self):
        self.write(self.frozen_file("alpha", [(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--"),
                                              (3, "C", 0, "none", "--")]))
        self.write(self.frozen_file("beta", [(1, "D", 0, "none", "--"), (2, "E", 0, "none", "--")], missing=(2,)),
                   name="TODO-02-b.md")
        self.write(todo_file([(1, "F", 0, "none", "--")], ident="gamma"), name="TODO-03-c.md")
        self.write("---\nnot a field line\n---\n\n# TODO-04 -- D\n", name="TODO-04-d.md")
        return {"files": [{"path": "todo/00-workspace/TODO-01-a.md", "sections": 3, "freeze_checks": 3,
                           "missing": []},
                          {"path": "todo/00-workspace/TODO-02-b.md", "sections": 2, "freeze_checks": 1,
                           "missing": ["D00 T02 §2"]}],
                "unreadable": ["todo/00-workspace/TODO-04-d.md"]}

    def test_each_frozen_file_has_its_coverage_in_path_order(self):
        expected = self.build()
        self.assertEqual(tg.frozen_files(self.root), expected)

    def test_a_tree_whose_validation_refuses_is_still_reported(self):
        expected = self.build()
        path = self.root / "todo/00-workspace/TODO-01-a.md"  # a stamp whose receipt is missing
        path.write_text(path.read_text(encoding="utf-8").replace("| 1 | §1 | A | -- | [ ] |", "| 1 | §1 | A | -- | [x] |")
                        .replace("\n## 2.", f"\n> **Verified:** 2026-11-13 | §1 | {'0' * 40}\n"
                                 "> **Review:** `docs/reviews/d00-t01-s1.json`\n\n## 2.", 1), encoding="utf-8")
        with self.assertRaises(tg.Refused):
            tg.graph(self.root)
        self.assertEqual(tg.frozen_files(self.root), expected)
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        result = subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), "query", "frozen"],
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout.decode("utf-8")), expected)

    def test_a_freeze_check_in_any_spelling_the_validator_reads_counts(self):
        text = self.frozen_file("alpha", [(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")], missing=(1, 2))
        text = text.replace("## 1. A\n\n", "## 1. A\n\n> **Freeze check:** quoted.\n\n", 1)
        self.write(text.replace("## 2. B\n\n", "## 2. B\n\n**Freeze check:**   spaced.\n\n", 1))
        tg.graph(self.root)  # the validator accepts both spellings
        self.assertEqual(tg.frozen_files(self.root)["files"][0]["missing"], [])

    def test_no_frozen_file_is_an_empty_list_and_no_tree_refuses(self):
        self.write(todo_file([(1, "F", 0, "none", "--")]))
        self.assertEqual(tg.frozen_files(self.root), {"files": [], "unreadable": []})
        shutil.rmtree(self.root / "todo")
        with self.assertRaises(tg.Refused):
            tg.frozen_files(self.root)


class QuerySequence(Tree):
    """D03 T01 §15: the longest open chain and the sections each stamped section's completion review filed."""

    def test_the_longest_open_chain_runs_from_prerequisite_to_consumer(self):
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "§1"), (3, "C", 0, "none", "§2"),
                              (4, "D", 0, "none", "--"), (5, "E", 0, "none", "§4")]))
        rows = tg.graph(self.root)
        self.assertEqual(tg.longest_chain(rows), ["D00 T01 §1", "D00 T01 §2", "D00 T01 §3"])
        rows["D00 T01 §1"].done = True  # a stamped section ends the path
        self.assertEqual(tg.longest_chain(rows), ["D00 T01 §2", "D00 T01 §3"])
        for row in rows.values():
            row.done = True
        self.assertEqual(tg.longest_chain(rows), [])

    def test_a_chain_longer_than_the_recursion_limit_is_found(self):
        n = sys.getrecursionlimit() + 200
        rows = {f"D00 T01 §{i}": tg.Section(f"D00 T01 §{i}", "todo/00-workspace/TODO-01-a.md", i, "S", 0,
                                            [f"D00 T01 §{i - 1}"] if i > 1 else [], [], False, "active", "", "", i)
                for i in range(1, n + 1)}
        chain = tg.longest_chain(rows)
        self.assertEqual((len(chain), chain[0], chain[-1]), (n, "D00 T01 §1", f"D00 T01 §{n}"))

    def test_of_two_equal_chains_the_one_plan_order_reaches_first_wins(self):
        table = ("| 1 | §3 | C | -- | [ ] |\n| 2 | §4 | D | §3 | [ ] |\n"
                 "| 3 | §1 | A | -- | [ ] |\n| 4 | §2 | B | §1 | [ ] |")
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "§1"), (3, "C", 0, "none", "--"),
                              (4, "D", 0, "none", "§3")], table_override=table))
        self.assertEqual(tg.longest_chain(tg.graph(self.root)), ["D00 T01 §3", "D00 T01 §4"])

    def test_couplings_come_from_each_stamped_rows_own_receipt(self):
        self.write(todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--"), (3, "C", 0, "none", "§2"),
                              (4, "D", 0, "none", "--"), (5, "E", 0, "none", "--")]))
        rows = tg.graph(self.root)
        receipts = {"D00 T01 §1": {"completion": {"filed": ["D00 T01 §2", "D00 T01 §3"]}},
                    "D00 T01 §4": {"completion": {"filed": []}}, "D00 T01 §5": {}}  # §5: before completion reviews
        for ref, data in receipts.items():
            path = self.root / f"reviews/{ref[-1]}.json"  # a project's own receipts folder, not docs/reviews
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data), encoding="utf-8")
            rows[ref].done, rows[ref].receipt = True, path.relative_to(self.root).as_posix()
        self.assertEqual(tg.filing_couplings(self.root, rows),
                         [{"filer": "D00 T01 §1", "filed": "D00 T01 §2", "state": "ready"},
                          {"filer": "D00 T01 §1", "filed": "D00 T01 §3", "state": "blocked"}])
        rows["D00 T01 §2"].done = True  # the filed section stamped: its state is read afresh
        self.assertEqual([p["state"] for p in tg.filing_couplings(self.root, rows)], ["verified", "ready"])


class HostNeeds(Tree):
    """D03 T01 §10: a row needing a host this session does not meet is held, under `--have` and `detect`."""

    def setUp(self):
        super().setUp()
        self.write(todo_file([(1, "Host", 0, "windows-host", "--"), (2, "Two hosts", 0, "windows-host, arm64-host", "--"),
                              (3, "After four", 0, "none", "§4"), (4, "Waits", 0, "owner-decision", "--")]))
        self.write(todo_file([(1, "Draft", 0, "none", "--")], ident="beta", status="draft"), name="TODO-02-b.md")
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))

    def cli(self, *args, env=None):
        result = subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), *args], capture_output=True,
                                env={**os.environ, "CONCLAVE_HAVE": "", **(env or {})})
        out = result.stdout.decode("utf-8")
        return result.returncode, (json.loads(out) if out.strip().startswith(("[", "{")) else out.strip())

    def ready(self, *have):
        return [r["ref"] for r in self.cli("query", "ready", *(("--have", have[0]) if have else ()))[1]]

    def test_query_ready_holds_a_row_whose_host_is_absent(self):
        self.assertEqual(self.ready(), ["D00 T01 §1", "D00 T01 §2"])  # without the flag: as before
        self.assertEqual(self.ready("windows-host"), ["D00 T01 §1"])
        self.assertEqual(self.ready(""), [])
        self.assertEqual(self.ready("windows-host,arm64-host"), ["D00 T01 §1", "D00 T01 §2"])  # every Need it names
        code, stats = self.cli("query", "stats", "--have", "")
        self.assertEqual((code, stats["ready"], stats["blocked"]), (0, 0, 5))  # the draft file's section too

    def test_resolve_names_the_missing_host_and_keeps_every_other_state(self):
        code, out = self.cli("resolve", "D00 T01 §2", "--have", "windows-host")
        self.assertEqual((code, out["exit"], out["missing_needs"]), (4, 4, ["arm64-host"]))
        code, out = self.cli("resolve", "D00 T01 §2", "--have", "windows-host,arm64-host")
        self.assertEqual((code, out["missing_needs"]), (0, []))
        everything = "windows-host,arm64-host,owner-decision"
        for ref in ("D00 T01 §3", "D00 T01 §4", "D00 T02 §1"):  # an unmet dependency, a waiting Need, a draft file
            with self.subTest(ref):
                self.assertEqual(self.cli("resolve", ref, "--have", everything)[0], 4)
        code, out = self.cli("resolve", "D00 T01 §2")
        self.assertEqual(code, 0)
        self.assertNotIn("missing_needs", out)

    def test_auto_is_the_set_detect_prints(self):
        code, printed = self.cli("detect", env={"CONCLAVE_HAVE": "attended, arm64-host"})
        self.assertEqual(code, 0)
        self.assertIn("attended", printed.split(","))
        auto = self.cli("query", "ready", "--have", "auto", env={"CONCLAVE_HAVE": "windows-host,arm64-host"})[1]
        self.assertEqual([r["ref"] for r in auto], ["D00 T01 §1", "D00 T01 §2"])
        self.assertNotIn("attended", self.cli("detect")[1].split(","))  # declared only while CONCLAVE_HAVE names it

    @staticmethod
    def fake_winreg(word):
        """A stand-in for winreg whose Word.Application key is there (`word`) or not."""
        def open_key(root, name):
            if not word:
                raise OSError("no such key")
            return object()
        return types.SimpleNamespace(HKEY_CLASSES_ROOT=0, OpenKey=open_key, CloseKey=lambda key: None)

    def probed(self, name="posix", machine="AMD64", env=None, soffice=None, word=False):
        """What `detect` prints on a machine described by its arguments, every probe mocked, as a set; checked against
        builtin_needs, which it prints with no project probe and nothing declared."""
        base = {"DISPLAY": "", "WAYLAND_DISPLAY": "", "SESSIONNAME": "", "CONCLAVE_HAVE": ""}
        spec = importlib.util.spec_from_file_location("todo_graph_cli_under_test", SCRIPTS / "todo-graph.py")
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        out = io.StringIO()
        class OsAs:  # the library's `os` with another platform name; pathlib and the rest keep the real one
            def __getattr__(self, attr):
                return name if attr == "name" else getattr(os, attr)
        with mock.patch.dict(os.environ, {**base, **(env or {})}), mock.patch.object(tg, "os", OsAs()), \
                mock.patch("platform.machine", return_value=machine), \
                mock.patch("shutil.which", return_value=soffice), \
                mock.patch.dict(sys.modules, {"winreg": self.fake_winreg(word)}), \
                mock.patch.object(sys, "argv", ["todo-graph.py", "detect"]), \
                mock.patch.object(cli, "session_needs", lambda: tg.session_needs(self.root)), \
                mock.patch("sys.stdout", out):
            self.assertEqual(cli.main(), 0)
            direct = tg.builtin_needs()
        printed = {v for v in out.getvalue().strip().split(",") if v}
        self.assertEqual(printed, direct)
        return printed

    def test_the_built_in_probes(self):
        self.assertEqual(self.probed(), set())  # every probe failing: no Need
        self.assertEqual(self.probed(machine="aarch64"), {"arm64-host"})
        self.assertEqual(self.probed(machine="ARM64"), {"arm64-host"})
        self.assertEqual(self.probed(env={"DISPLAY": ":0"}), {"display-session"})
        self.assertEqual(self.probed(env={"WAYLAND_DISPLAY": "wayland-0"}), {"display-session"})
        self.assertEqual(self.probed(soffice="/usr/bin/soffice"), {"libreoffice"})
        self.assertEqual(self.probed(name="nt"), {"windows-host"})  # no session, no Word
        self.assertEqual(self.probed(name="nt", env={"SESSIONNAME": "Console"}), {"windows-host", "display-session"})
        self.assertEqual(self.probed(name="nt", env={"SESSIONNAME": "RDP-Tcp#0"}), {"windows-host", "display-session"})
        self.assertEqual(self.probed(name="nt", env={"SESSIONNAME": "Services"}), {"windows-host"})
        self.assertEqual(self.probed(name="nt", word=True), {"windows-host", "office"})
        self.assertEqual(self.probed(word=True), set())  # Word's key is read on Windows only

    def test_a_configured_probe_makes_its_row_ready_under_auto(self):
        self.write(todo_file([(1, "Needs a GPU", 0, "gpu", "--")], ident="gamma"), name="TODO-03-c.md")
        for exit_code, ready in ((0, True), (1, False)):
            with self.subTest(exit_code=exit_code):
                self.plan(needs=["windows-host", "arm64-host", "owner-decision", "gpu"],
                          probes={"gpu": [sys.executable, "-c", f"raise SystemExit({exit_code})"]})
                self.assertEqual("D00 T03 §1" in self.ready("auto"), ready)
                code, out = self.cli("resolve", "D00 T03 §1", "--have", "auto")
                self.assertEqual((code, out["missing_needs"]), (0, []) if ready else (4, ["gpu"]))

    def test_a_configured_probe_that_times_out_holds_its_row(self):
        self.write(todo_file([(1, "Needs a GPU", 0, "gpu", "--")], ident="gamma"), name="TODO-03-c.md")
        self.plan(needs=["windows-host", "arm64-host", "owner-decision", "gpu"],
                  probes={"gpu": [sys.executable, "-c", f"import time; time.sleep({tg.PROBE_TIMEOUT + 20})"]})
        started = time.monotonic()
        self.assertNotIn("D00 T03 §1", self.ready("auto"))
        self.assertLess(time.monotonic() - started, tg.PROBE_TIMEOUT + 15)

    def test_a_projects_probes_prove_its_own_needs(self):
        needs = ["windows-host", "arm64-host", "owner-decision", "ffmpeg-jxl", "gpu"]
        for probes, fragment in (({"nope": ["x"]}, "probes names 'nope'"), ({"gpu": "x"}, "probes 'gpu' must be"),
                                 ({"gpu": []}, "probes 'gpu' must be"), ({"owner-decision": ["x"]}, "probes names"),
                                 ([], "probes must be an object")):
            with self.subTest(probes):
                self.plan(needs=needs, probes=probes)
                self.refuses("todo/plan.json: " + fragment)
        self.plan(needs=needs, probes={"ffmpeg-jxl": [sys.executable, "-c", "raise SystemExit(0)"],
                                       "gpu": [sys.executable, "-c", "raise SystemExit(1)"]})
        self.assertEqual(tg.session_needs(self.root) & {"ffmpeg-jxl", "gpu"}, {"ffmpeg-jxl"})

    def test_conclave_have_and_probe_strip_attended_and_production_in_unattended_run(self):
        # D06 T04 §5: under CONCLAVE_UNATTENDED_RUN=1, both CONCLAVE_HAVE and project probes cannot grant
        # attended or production, while non-restricted capabilities (network) survive; in attended mode they remain available.
        needs = ["windows-host", "arm64-host", "owner-decision", "attended", "production", "network"]
        self.plan(needs=needs, probes={"production": [sys.executable, "-c", "raise SystemExit(0)"]})
        self.write(
            todo_file([
                (1, "Eligible", 0, "network", "--"),
                (2, "ProdGated", 0, "production", "--"),
                (3, "AttendedGated", 0, "attended", "--"),
            ], ident="gated"),
            name="TODO-04-gated.md",
        )

        # 1. Unattended run: production probe succeeds AND CONCLAVE_HAVE declares attended + PRODUCTION + network -> only network survives
        unattended_env = {
            "CONCLAVE_UNATTENDED_RUN": "1",
            "CONCLAVE_HAVE": " attended , network , PRODUCTION ",
        }
        with mock.patch.dict(os.environ, unattended_env, clear=False):
            have = tg.session_needs(self.root)
            self.assertIn("network", have)
            self.assertEqual({v.lower() for v in have} & {"attended", "production"}, set())
            self.assertNotIn("PRODUCTION", have)
        code, ready_rows = self.cli("query", "ready", "--have", "auto", env=unattended_env)
        self.assertEqual(code, 0, ready_rows)
        refs = {row["ref"] for row in ready_rows}
        self.assertIn("D00 T04 §1", refs)
        self.assertNotIn("D00 T04 §2", refs)
        self.assertNotIn("D00 T04 §3", refs)

        # 2. Attended control (CONCLAVE_UNATTENDED_RUN unset): attended and production remain available
        attended_env = {
            "CONCLAVE_UNATTENDED_RUN": "",
            "CONCLAVE_HAVE": "attended,network,production",
        }
        code, ready_rows = self.cli("query", "ready", "--have", "auto", env=attended_env)
        self.assertEqual(code, 0, ready_rows)
        refs = {row["ref"] for row in ready_rows}
        self.assertTrue({"D00 T04 §1", "D00 T04 §2", "D00 T04 §3"} <= refs, refs)

    def plan(self, **keys):
        (self.root / "todo/plan.json").write_text(json.dumps(keys), encoding="utf-8")

    def test_a_probe_runs_from_the_project_root_wherever_it_is_asked(self):
        (self.root / "scripts/check-host.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
        self.plan(needs=["windows-host", "arm64-host", "owner-decision", "gpu"],
                  probes={"gpu": [sys.executable, "scripts/check-host.py"]})
        cwd = os.getcwd()
        try:
            os.chdir(self.root / "todo")  # a relative probe must not depend on where the graph was asked from
            self.assertIn("gpu", tg.session_needs(self.root))
        finally:
            os.chdir(cwd)

    def test_a_probe_that_hangs_is_stopped_with_its_children(self):
        pid_file = self.root / "child.pid"
        script = ("import subprocess, sys, time; "
                  "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                  f"open(r'{pid_file}', 'w').write(str(p.pid)); time.sleep(60)")
        started = time.monotonic()
        self.assertFalse(tg._run_probe([sys.executable, "-c", script], timeout=3))
        self.assertLess(time.monotonic() - started, 20)
        child = int(pid_file.read_text())
        for _ in range(50):
            if not self.alive(child):
                break
            time.sleep(0.1)
        self.assertFalse(self.alive(child), "the probe's child outlived its timeout")

    @staticmethod
    def alive(pid):
        if os.name == "nt":
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            return str(pid) in out
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True

    def test_every_runner_asks_with_the_sessions_set(self):
        command = re.compile(r"(?:python3?|<python>) scripts/todo-graph\.py (?:query ready|resolve)\b[^`\n]*")
        for agent in (".claude", ".agents", ".codex"):
            for skill in ("process-plan", "process-phase"):
                text = (REPO / "kits/todo/templates" / agent / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
                found = command.findall(text)
                self.assertTrue(found, f"{agent} {skill}")
                for line in found:
                    self.assertIn("--have auto", line, f"{agent} {skill}: {line}")
        guard = (REPO / "kits/todo/templates/scripts/campaign_guard.py").read_text(encoding="utf-8")
        self.assertIn('"query", "ready", *extra]', guard)  # the Stop hook's count asks with the set first
        self.assertIn('for extra in (["--have", "auto"], []):', guard)


class Adoption(Tree):
    """D03 T01 §9: the stamps a project made under its own tooling, frozen once at adoption."""

    REGISTRY = "docs/reviews/legacy-receipts.json"

    def setUp(self):
        super().setUp()
        for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "T"]):
            subprocess.run(["git", "-C", str(self.root), *args], check=True)

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, message="x"):
        self.git("add", "-A")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    @staticmethod
    def foreign(text, stamp, drop_phase=False):
        """§1 of a two-section file as a project of its own stamped it: no Build order, ticked, its own stamp line."""
        text = text.replace("| 1 | §1 | A | -- | [ ] |", "| 1 | §1 | A | -- | [x] |")
        head, rest = text.split("## 1. A\n", 1)
        first, after = rest.split("\n## 2.", 1)
        first = first.replace("**Build order:**\n\n1. Do it. Done when: it shows.\n\n", "").replace("- [ ] ", "- [x] ")
        if drop_phase:
            first = first.replace("**Phase:** 0\n", "")
        return head + "## 1. A\n" + first.rstrip("\n") + "\n\n" + stamp + "\n\n## 2." + after

    def build(self):
        """File 01 stamped in RasterFold's format with a receipt of its own; file 02 in Impossible OS's, phase-less."""
        a = todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")])
        b = todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")], ident="beta")
        self.write(a)
        self.write(b, name="TODO-02-b.md")
        base = self.commit("base")
        self.write(self.foreign(a, f"> **Verified:** 2026-09-28 | §1 | {base}\n"
                                   "> **Review:** `docs/reviews/rf/d00-t01-s1.md`"))
        self.write(self.foreign(b, f"> **Verified:** 2026-04-17 | commit `{base[:8]}` | 5/5 items | build OK",
                                drop_phase=True), name="TODO-02-b.md")
        receipt = self.root / "docs/reviews/rf/d00-t01-s1.md"
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text("## Panel\n\nGPT: approve\n", encoding="utf-8")
        self.commit("stamped under the project's own tooling")
        return base

    def repair(self, ref):
        """Bring a reopened fixture section to the kit's format: its Build order back, and a Phase when it has none."""
        name = "TODO-01-a.md" if ref == "D00 T01 §1" else "TODO-02-b.md"
        path = self.root / "todo/00-workspace" / name
        head, rest = path.read_text(encoding="utf-8").split("## 1. A\n", 1)
        first, after = rest.split("\n## 2.", 1)
        if "**Phase:**" not in first:
            first = first.replace("**Needs:**", "**Phase:** 0\n**Needs:**", 1)
        first = first.replace("**Surface:** no\n\n", "**Surface:** no\n\n**Build order:**\n\n1. Do it. Done when: it shows."
                                                    "\n\n", 1)
        path.write_text(head + "## 1. A\n" + first + "\n## 2." + after, encoding="utf-8")
        faults = []
        tg.graph(self.root, faults)
        self.assertFalse([f for f in faults if f[0] == ref], faults)

    def registry(self):
        path = self.root / self.REGISTRY
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def test_adoption_freezes_each_format_with_its_full_commit(self):
        base = self.build()
        with self.assertRaises(tg.Refused):  # before adoption the kit refuses both stamps
            tg.graph(self.root)
        adopted = tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0}, date="2026-11-13")
        self.assertEqual(adopted, [("D00 T01 §1", base), ("D00 T02 §1", base)])
        data = self.registry()
        self.assertEqual(data["adoption"], {"commit": self.git("rev-parse", "HEAD"), "date": "2026-11-13"})
        self.assertEqual(data["adopted"]["D00 T01 §1"]["review"], "docs/reviews/rf/d00-t01-s1.md")
        self.assertIsNone(data["adopted"]["D00 T02 §1"]["review"])
        rows = tg.graph(self.root)
        self.assertTrue(rows["D00 T01 §1"].done and rows["D00 T02 §1"].done)

    def test_a_stamp_off_the_branch_is_refused_and_nothing_is_written(self):
        self.build()
        self.git("checkout", "-qb", "side")
        side = self.commit("side") if False else None
        self.git("commit", "-q", "--allow-empty", "-m", "side")
        side = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "-")
        path = self.root / "todo/00-workspace/TODO-02-b.md"
        path.write_text(re.sub(r"commit `[0-9a-f]+`", f"commit `{side[:9]}`", path.read_text(encoding="utf-8")),
                        encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx:
            tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
        self.assertIn("D00 T02 §1: its stamp names no commit on this branch", str(ctx.exception))
        self.assertIsNone(self.registry())

    def test_adoption_runs_once_even_after_every_section_is_reopened(self):
        self.build()
        tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
        before = (self.root / self.REGISTRY).read_bytes()
        with self.assertRaises(tg.Refused) as ctx:
            tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
        self.assertIn("adopted its stamps already", str(ctx.exception))
        self.assertEqual((self.root / self.REGISTRY).read_bytes(), before)
        for ref in ("D00 T01 §1", "D00 T02 §1"):
            tg.unstamp(self.root, ref, "reopened to bring it to the kit's format", "2026-11-14")
            self.repair(ref)  # each reopened section is brought to the kit's format before the next reopens
        self.assertEqual(self.registry()["adopted"], {})
        with self.assertRaises(tg.Refused):
            tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})

    def test_the_phase_map_is_checked_before_anything_is_written(self):
        self.build()
        self.plan_json(phase_list=[0, 3])
        for bad in ({"todo/00-workspace/TODO-02-b.md": True}, {"todo/00-workspace/TODO-02-b.md": 7}, ["x"]):
            with self.subTest(bad):
                with self.assertRaises(tg.Refused):
                    tg.adopt_stamps(self.root, bad)
                self.assertIsNone(self.registry())
        with self.assertRaises(tg.Refused) as ctx:
            tg.adopt_stamps(self.root, {})
        self.assertIn("D00 T02 §1: no phase", str(ctx.exception))
        self.assertIsNone(self.registry())
        tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0, "D00 T02 §1": 3})  # the section's own key wins
        self.assertEqual(self.registry()["adopted"]["D00 T02 §1"]["phase"], 3)

    def test_a_bad_body_phase_or_map_key_refuses_even_under_an_override(self):
        self.build()
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        path.write_text(path.read_text(encoding="utf-8").replace("## 1. A\n\n**Phase:** 0", "## 1. A\n\n**Phase:** 9", 1),
                        encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx:  # the override cannot hide the body's own bad Phase
            tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0, "D00 T01 §1": 0})
        self.assertIn("D00 T01 §1: its Phase 9 is not in phase_list", str(ctx.exception))
        self.assertIsNone(self.registry())
        path.write_text(path.read_text(encoding="utf-8").replace("## 1. A\n\n**Phase:** 9", "## 1. A\n\n**Phase:** 0", 1),
                        encoding="utf-8")
        for key in ("D00 T1 §1", "todo/x.md", "00-workspace/TODO-02-b.md"):
            with self.subTest(key):
                with self.assertRaises(tg.Refused):
                    tg.adopt_stamps(self.root, {key: 0})
                self.assertIsNone(self.registry())

    def plan_json(self, **keys):
        (self.root / "todo/plan.json").write_text(json.dumps(keys), encoding="utf-8")

    def test_a_changed_body_or_receipt_refuses_until_unstamp(self):
        self.build()
        tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
        tg.graph(self.root)
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        receipt = self.root / "docs/reviews/rf/d00-t01-s1.md"
        original, receipt_bytes = todo.read_bytes(), receipt.read_bytes()
        for name, change in (("body", lambda: todo.write_bytes(original.replace(b"- [x] Work.", b"- [x] Work!", 1))),
                             ("receipt", lambda: receipt.write_bytes(receipt_bytes + b" ")),
                             ("receipt gone", receipt.unlink)):
            with self.subTest(name):
                change()
                self.refuses("adopted section changed since adoption: unstamp it first: D00 T01 §1")
                todo.write_bytes(original)
                receipt.write_bytes(receipt_bytes)
        tg.graph(self.root)

    def test_an_adopted_section_row_turned_to_withdrawn_refuses(self):
        # An open box stays unstamp's to repair (test_unstamp_reopens_an_adopted_section_that_changed_or_whose_row_is_open);
        # a withdrawn box on a stamped section would otherwise be counted as verified.
        self.build()
        tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
        tg.graph(self.root)
        todo = self.root / "todo/00-workspace/TODO-01-a.md"
        original = todo.read_bytes()
        todo.write_bytes(original.replace("| 1 | §1 | A | -- | [x] |".encode(), "| 1 | §1 | A | -- | [-] |".encode()))
        self.assertNotEqual(todo.read_bytes(), original)
        with self.assertRaises(tg.Refused) as ctx:
            tg.graph(self.root)
        self.assertIn("an adopted section is stamped and is not withdrawn: unstamp it first", str(ctx.exception))
        todo.write_bytes(original)
        tg.graph(self.root)

    def test_a_kit_format_adopted_section_is_frozen_too(self):
        text = todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")])
        self.write(text)
        base = self.commit()
        stamped = text.replace("| 1 | §1 | A | -- | [ ] |", "| 1 | §1 | A | -- | [x] |").replace(
            "- [ ] Work.", "- [x] Work.", 1).replace("- [ ] Commit: `x: a`", "- [x] Commit: `x: a`").replace(
            "\n## 2.", f"\n> **Verified:** 2026-09-28 | §1 | {base}\n> **Review:** `docs/reviews/d00-t01-s1.json`\n\n## 2.", 1)
        self.write(stamped)
        (self.root / "docs/reviews").mkdir(parents=True, exist_ok=True)
        (self.root / "docs/reviews/d00-t01-s1.json").write_text("{}\n", encoding="utf-8")
        self.commit()
        tg.adopt_stamps(self.root)
        tg.graph(self.root)
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        path.write_text(path.read_text(encoding="utf-8").replace("Do it. Done when", "Do it all. Done when", 1),
                        encoding="utf-8")
        self.refuses("adopted section changed since adoption")

    def test_the_graph_checks_still_hold_on_an_adopted_section(self):
        self.build()
        tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
        path = self.root / "todo/00-workspace/TODO-01-a.md"
        good = path.read_text(encoding="utf-8")
        for name, text, fragment in (
                ("dependency", good.replace("| 2 | §2 | B | -- | [ ] |", "| 2 | §2 | B | §9 | [ ] |"),
                 "unresolved dependency"),
                ("phase order", good.replace("| 2 | §2 | B | -- | [ ] |", "| 2 | §2 | B | §1 | [ ] |").replace(
                    "## 2. B\n\n**Phase:** 0", "## 2. B\n\n**Phase:** 0").replace(
                    "| 1 | §1 | A | -- | [x] |", "| 1 | §1 | A | §2 | [x] |"), "stamped section has open dependency"),
                ("xref", good.replace("## Inputs\n\n- i", "## Inputs\n\n- i -> XREF: D00 T09 §1"), "unresolved XREF"),
        ):
            with self.subTest(name):
                path.write_text(text, encoding="utf-8")
                self.refuses(fragment)
        path.write_text(good, encoding="utf-8")
        index = self.root / "todo/TODO-00-INDEX.md"
        index.write_text(index.read_text(encoding="utf-8").replace("- 00-workspace/TODO-01-a.md\n", ""), encoding="utf-8")
        self.refuses("missing from root index: 00-workspace/TODO-01-a.md")

    def test_an_adopted_section_keeps_the_phase_order_check(self):
        self.build()
        self.plan_json(phase_list=[0, 1])
        tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0, "D00 T01 §1": 1})
        tg.graph(self.root)
        path = self.root / "todo/00-workspace/TODO-02-b.md"  # an adopted phase-0 section on an adopted phase-1 one
        path.write_text(path.read_text(encoding="utf-8").replace("| 1 | §1 | A | -- | [x] |",
                                                                  "| 1 | §1 | A | D00 T01 §1 | [x] |"), encoding="utf-8")
        self.refuses("prerequisite in later phase: D00 T02 §1 -> D00 T01 §1")  # the row is outside the frozen body

    def test_the_cli_adopts_and_refuses_a_second_run(self):
        self.build()
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / "phases.json").write_text('{"todo/00-workspace/TODO-02-b.md": 0}', encoding="utf-8")
        cli = [sys.executable, str(self.root / "scripts/todo-graph.py"), "adopt-stamps", "--phase-map",
               str(self.root / "phases.json")]
        first = subprocess.run(cli, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout.splitlines()[-1], "adopted 2 stamps")
        self.assertTrue(first.stdout.startswith("adopted D00 T01 §1 at "))
        second = subprocess.run(cli, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(second.returncode, 2)
        self.assertIn("adopted its stamps already", second.stderr)
        (self.root / "phases.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(subprocess.run(cli, capture_output=True).returncode, 2)

    def test_reopening_excuses_only_format_faults_of_reopened_sections(self):
        self.build()
        tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
        todo_a = self.root / "todo/00-workspace/TODO-01-a.md"
        todo_b = self.root / "todo/00-workspace/TODO-02-b.md"
        tg.unstamp(self.root, "D00 T01 §1", "reopened first", "2026-11-14")  # A's §1 now open, unrepaired
        before = {p: p.read_bytes() for p in (self.root / "todo").rglob("*.md")}
        with self.assertRaises(tg.Refused) as ctx:  # an earlier reopened section still waits on repair
            tg.unstamp(self.root, "D00 T02 §1", "reopen", "2026-11-14")
        self.assertIn("D00 T01 §1: executable Build order required", str(ctx.exception))
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        self.repair("D00 T01 §1")
        for name, path, old, new in (
                ("same file, another section", todo_b, "## 2. B\n\n**Phase:** 0\n", "## 2. B\n\n"),
                ("a graph fault in the reopened section", todo_a, "| 1 | §1 | A | -- | [ ] |", "| 1 | §1 | A | §9 | [ ] |")):
            with self.subTest(name):
                good = path.read_text(encoding="utf-8")
                path.write_text(good.replace(old, new, 1), encoding="utf-8")
                before = {p: p.read_bytes() for p in (self.root / "todo").rglob("*.md")}
                registry = (self.root / self.REGISTRY).read_bytes()
                with self.assertRaises(tg.Refused) as ctx:
                    tg.unstamp(self.root, "D00 T02 §1", "reopen", "2026-11-14")
                self.assertIn("leaves faults elsewhere", str(ctx.exception))
                self.assertEqual({p: p.read_bytes() for p in before}, before)
                self.assertEqual((self.root / self.REGISTRY).read_bytes(), registry)
                path.write_text(good, encoding="utf-8")
        tg.unstamp(self.root, "D00 T02 §1", "reopen", "2026-11-14")  # only format faults left: accepted

    def test_the_cli_says_the_plan_waits_for_the_repair(self):
        self.build()
        tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
        shutil.copytree(SCRIPTS, self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        plan = self.root / "todo/implementation-plan.md"
        before = plan.read_bytes() if plan.exists() else None
        result = subprocess.run([sys.executable, str(self.root / "scripts/todo-graph.py"), "unstamp", "D00 T01 §1",
                                 "--reason", "reopen", "--date", "2026-11-14"], capture_output=True, text=True,
                                encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("plan not synchronized: repair first:", result.stdout)
        self.assertIn("  D00 T01 §1: executable Build order required: D00 T01 §1", result.stdout)
        self.assertNotIn("plan synchronized\n", result.stdout)
        self.assertEqual(plan.read_bytes() if plan.exists() else None, before)

    def test_unstamp_reopens_an_adopted_section_that_changed_or_whose_row_is_open(self):
        # D03 T01 §9 round 1: the refusal says to unstamp; unstamp must reach the changed section, and an open box.
        for case in ("body", "receipt gone", "open box"):
            with self.subTest(case):
                self.tearDown()
                self.setUp()
                self.build()
                todo = self.root / "todo/00-workspace/TODO-01-a.md"
                if case == "open box":
                    todo.write_text(todo.read_text(encoding="utf-8").replace("| 1 | §1 | A | -- | [x] |",
                                                                             "| 1 | §1 | A | -- | [ ] |"),
                                    encoding="utf-8")
                tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
                if case == "body":
                    todo.write_text(todo.read_text(encoding="utf-8").replace("- [x] Work.", "- [x] Work!", 1),
                                    encoding="utf-8")
                elif case == "receipt gone":
                    (self.root / "docs/reviews/rf/d00-t01-s1.md").unlink()
                tg.unstamp(self.root, "D00 T01 §1", "reopened after a change", "2026-11-14")
                text = todo.read_text(encoding="utf-8")
                self.assertIn("| 1 | §1 | A | -- | [ ] |", text)
                self.assertNotIn("> **Verified:**", text.split("## 2.")[0])
                self.assertNotIn("D00 T01 §1", self.registry()["adopted"])

    def test_unstamp_reopens_an_adopted_section_and_rolls_back_on_any_other_fault(self):
        self.build()
        tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
        snapshot = {p: p.read_bytes() for p in (self.root / "todo").rglob("*.md")}
        registry = (self.root / self.REGISTRY).read_bytes()
        other = self.root / "todo/00-workspace/TODO-02-b.md"  # an unrelated fault elsewhere: B's §2 loses its Phase
        other.write_text(other.read_text(encoding="utf-8").replace("## 2. B\n\n**Phase:** 0\n", "## 2. B\n\n", 1),
                         encoding="utf-8")
        snapshot[other] = other.read_bytes()
        with self.assertRaises(tg.Refused) as ctx:  # a fault there before the change refuses it
            tg.unstamp(self.root, "D00 T01 §1", "bring it to the kit's format", "2026-11-14")
        self.assertIn("leaves faults elsewhere", str(ctx.exception))
        self.assertEqual({p: p.read_bytes() for p in snapshot}, snapshot)
        self.assertEqual((self.root / self.REGISTRY).read_bytes(), registry)
        other.write_text(other.read_text(encoding="utf-8").replace("## 2. B\n\n", "## 2. B\n\n**Phase:** 0\n", 1),
                         encoding="utf-8")
        snapshot[other] = other.read_bytes()
        real = tg._faults_elsewhere  # and one the change causes rolls it all back
        calls = []

        def after_the_change(*args):
            calls.append(1)
            return real(*args) if len(calls) == 1 else ["todo/00-workspace/TODO-02-b.md: a fault the change caused"]
        with mock.patch.object(tg, "_faults_elsewhere", after_the_change), self.assertRaises(tg.Refused) as ctx:
            tg.unstamp(self.root, "D00 T01 §1", "bring it to the kit's format", "2026-11-14")
        self.assertIn("unstamp rolled back", str(ctx.exception))
        self.assertEqual({p: p.read_bytes() for p in snapshot}, snapshot)
        self.assertEqual((self.root / self.REGISTRY).read_bytes(), registry)
        self.assertTrue((self.root / "docs/reviews/rf/d00-t01-s1.md").is_file())
        self.assertFalse((self.root / "docs/reviews/rf/d00-t01-s1.revoked-2026-11-14.md").exists())
        tg.unstamp(self.root, "D00 T01 §1", "bring it to the kit's format", "2026-11-14")
        text = (self.root / "todo/00-workspace/TODO-01-a.md").read_text(encoding="utf-8")
        self.assertNotIn("> **Verified:**", text)
        self.assertNotIn("> **Review:**", text)
        self.assertIn("| 1 | §1 | A | -- | [ ] |", text)
        self.assertNotIn("D00 T01 §1", self.registry()["adopted"])
        self.assertTrue((self.root / "docs/reviews/rf/d00-t01-s1.revoked-2026-11-14.md").is_file())
        faults = []
        tg.graph(self.root, faults)
        self.assertIn(("D00 T01 §1", "executable Build order required: D00 T01 §1"), faults)

    def test_concurrent_adopted_unstamps_across_todo_files_serialize_on_repo_lock(self):
        # D00 T01 §13 Round 1 finding 4: two concurrent adopted-section unstamps in different TODO files serialize
        # on repo_lock so neither write to docs/reviews/legacy-receipts.json reinstates the other's removed entry.
        import threading
        a = todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")])
        b = todo_file([(1, "A", 0, "none", "--"), (2, "B", 0, "none", "--")], ident="beta")
        self.write(a)
        self.write(b, name="TODO-02-b.md")
        base = self.commit("base")

        def stamped_kit_format(text, stamp):
            text = text.replace("| 1 | §1 | A | -- | [ ] |", "| 1 | §1 | A | -- | [x] |")
            head, rest = text.split("## 1. A\n", 1)
            first, after = rest.split("\n## 2.", 1)
            first = first.replace("- [ ] ", "- [x] ")
            return head + "## 1. A\n" + first.rstrip("\n") + "\n\n" + stamp + "\n\n## 2." + after

        self.write(stamped_kit_format(a, f"> **Verified:** 2026-09-28 | §1 | {base}"))
        self.write(stamped_kit_format(b, f"> **Verified:** 2026-04-17 | commit `{base[:8]}` | 5/5 items"),
                   name="TODO-02-b.md")
        self.commit("adopted kit-format stamps")
        self.assertEqual(tg.adopt_stamps(self.root), [("D00 T01 §1", base), ("D00 T02 §1", base)])
        self.assertEqual(sorted(self.registry()["adopted"]), ["D00 T01 §1", "D00 T02 §1"])

        registry_path = self.root / self.REGISTRY
        real_atomic = tg.atomic
        real_repo_lock = tg._acquire_repo_lock
        real_todo_lock = tg._acquire_todo_lock
        t1_writing_registry = threading.Event()
        t2_entered_repo_lock = threading.Event()
        t2_passed_repo_lock = threading.Event()
        t2_wrote_registry = threading.Event()
        paused_once = [False]
        repo_calls = [0]
        errs = []

        def track_repo_lock(dispatch, root, action="update", **kwargs):
            repo_calls[0] += 1
            if repo_calls[0] >= 2:
                t2_entered_repo_lock.set()
            return real_repo_lock(dispatch, root, action=action, **kwargs)

        def track_todo_lock(dispatch, path, rel, action="update", **kwargs):
            if str(rel).endswith("TODO-02-b.md"):
                t2_passed_repo_lock.set()
            return real_todo_lock(dispatch, path, rel, action=action, **kwargs)

        def pause_first_registry_write(path, data):
            if pathlib.Path(path) == registry_path and not paused_once[0]:
                paused_once[0] = True
                t1_writing_registry.set()
                t2_entered_repo_lock.wait(timeout=15.0)
                # With repo_lock held, t2 never reaches TODO-02-b's lock; without it, t2 reads stale registry and writes first.
                if t2_passed_repo_lock.wait(timeout=0.3):
                    t2_wrote_registry.wait(timeout=20.0)
                return real_atomic(path, data)
            out = real_atomic(path, data)
            if pathlib.Path(path) == registry_path:
                t2_wrote_registry.set()
            return out

        def run_t2():
            t1_writing_registry.wait(timeout=5.0)
            try:
                tg.unstamp(self.root, "D00 T02 §1", "concurrent adopted unstamp b", "2026-11-15")
            except BaseException as exc:
                errs.append(exc)

        with unittest.mock.patch.object(tg, "CACHE_RUNS", False), \
                unittest.mock.patch.object(tg, "atomic", side_effect=pause_first_registry_write), \
                unittest.mock.patch.object(tg, "_acquire_repo_lock", side_effect=track_repo_lock), \
                unittest.mock.patch.object(tg, "_acquire_todo_lock", side_effect=track_todo_lock):
            t2 = threading.Thread(target=run_t2)
            t2.start()
            try:
                tg.unstamp(self.root, "D00 T01 §1", "concurrent adopted unstamp a", "2026-11-15")
            finally:
                t1_writing_registry.set()
                t2.join(timeout=30.0)
        self.assertFalse(t2.is_alive())
        self.assertEqual(errs, [], errs)
        self.assertTrue(paused_once[0])
        self.assertEqual(self.registry()["adopted"], {}, "both adopted entries must be removed without clobber")
        rows = tg.graph(self.root)
        self.assertFalse(rows["D00 T01 §1"].done)
        self.assertFalse(rows["D00 T02 §1"].done)

    def test_failed_adopted_unstamp_preserves_receipt_inode_and_permissions(self):
        # D00 T01 §13 Rec 11 finding 28: adopted unstamp rollback preserves the original receipt inode and permissions.
        import stat
        self.build()
        tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
        receipt_path = self.root / "docs/reviews/rf/d00-t01-s1.md"
        if os.name != "nt":
            os.chmod(receipt_path, 0o644)
        before_stat = receipt_path.stat()
        before_receipt = receipt_path.read_bytes()
        before_registry = (self.root / self.REGISTRY).read_bytes()
        before_todo = (self.root / "todo/00-workspace/TODO-01-a.md").read_bytes()
        real = tg._faults_elsewhere
        calls = []

        def fail_after_move(*args):
            calls.append(1)
            return real(*args) if len(calls) == 1 else ["todo/00-workspace/TODO-02-b.md: simulated refusal"]

        old_umask = os.umask(0o077) if os.name != "nt" else None
        try:
            with unittest.mock.patch.object(tg, "_faults_elsewhere", fail_after_move), \
                    self.assertRaises(tg.Refused) as ctx:
                tg.unstamp(self.root, "D00 T01 §1", "regressed", "2026-11-14")
        finally:
            if old_umask is not None:
                os.umask(old_umask)
        self.assertIn("unstamp rolled back", str(ctx.exception))
        self.assertTrue(receipt_path.is_file())
        self.assertEqual(receipt_path.read_bytes(), before_receipt)
        self.assertEqual(list(receipt_path.parent.glob("*.revoked-*")), [])
        self.assertEqual((self.root / self.REGISTRY).read_bytes(), before_registry)
        self.assertEqual((self.root / "todo/00-workspace/TODO-01-a.md").read_bytes(), before_todo)
        after_stat = receipt_path.stat()
        self.assertEqual(after_stat.st_ino, before_stat.st_ino)
        self.assertEqual(stat.S_IMODE(after_stat.st_mode), stat.S_IMODE(before_stat.st_mode))
        self.assertEqual((after_stat.st_uid, after_stat.st_gid), (before_stat.st_uid, before_stat.st_gid))

    def test_adopted_unstamp_contains_receipt_paths_symlinks_junctions_errors_and_revoked_collisions(self):
        # D06 T04 §4: _unstamp_adopted refuses traversal, absolute, non-string, empty/NUL, self-target,
        # non-regular, symlink/junction escapes, and inspection errors before mutating any file; preserves
        # dangling symlinks at revoked destinations; and handles directory-swap TOCTOU without touching external files.
        self.build()
        tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
        ext_ctx = tempfile.TemporaryDirectory(dir=self.root.parent)
        self.addCleanup(ext_ctx.cleanup)
        ext_root = pathlib.Path(ext_ctx.name)
        outside = ext_root / "outside-sentinel.txt"
        outside.write_text("KEEP ME\n", encoding="utf-8")
        rel_outside = f"../{ext_root.name}/{outside.name}"
        reg_path = self.root / self.REGISTRY
        todo_path = self.root / "todo/00-workspace/TODO-01-a.md"
        plan_path = self.root / "todo/implementation-plan.md"

        def _set_review(val):
            data = json.loads(reg_path.read_text(encoding="utf-8"))
            data["adopted"]["D00 T01 §1"]["review"] = val
            reg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

        def _assert_refused_untouched(bad_review):
            _set_review(bad_review)
            before_reg = reg_path.read_bytes()
            before_todo = todo_path.read_bytes()
            before_plan = plan_path.read_bytes() if plan_path.is_file() else None
            with self.assertRaises(tg.Refused):
                tg.unstamp(self.root, "D00 T01 §1", "regressed", "2026-11-14")
            self.assertEqual(reg_path.read_bytes(), before_reg)
            self.assertEqual(todo_path.read_bytes(), before_todo)
            self.assertEqual(plan_path.read_bytes() if plan_path.is_file() else None, before_plan)
            self.assertEqual(outside.read_text(encoding="utf-8"), "KEEP ME\n")

        # 1. Traversal, absolute, empty, NUL, non-string, legacy-receipts self-target, non-regular directory
        (self.root / "docs/reviews/subdir").mkdir(parents=True, exist_ok=True)
        for bad in (
            rel_outside,
            f"docs/reviews/../../{rel_outside}",
            str(outside),
            "",
            "docs/reviews/bad\x00.md",
            123,
            ["docs/reviews/rf/d00-t01-s1.md"],
            "docs/reviews/legacy-receipts.json",
            "docs/reviews/subdir",
        ):
            with self.subTest(bad=bad):
                _assert_refused_untouched(bad)

        # 2. Symlinks (final external, final internal, intermediate directory, dangling) where supported
        can_symlink = True
        ext_link = self.root / "docs/reviews/ext-link.md"
        try:
            ext_link.symlink_to(outside)
        except OSError:
            can_symlink = False
        if can_symlink:
            int_link = self.root / "docs/reviews/int-link.md"
            int_link.symlink_to(self.root / "docs/reviews/rf/d00-t01-s1.md")
            dir_link = self.root / "docs/reviews/dir-link"
            dir_link.symlink_to(outside.parent, target_is_directory=True)
            dangling = self.root / "docs/reviews/dangling.md"
            dangling.symlink_to(self.root.parent / "nonexistent-outside.txt")
            for bad in (
                "docs/reviews/ext-link.md",
                "docs/reviews/int-link.md",
                f"docs/reviews/dir-link/{outside.name}",
                "docs/reviews/dangling.md",
            ):
                with self.subTest(symlink=bad):
                    _assert_refused_untouched(bad)
            ext_link.unlink()
            int_link.unlink()
            dir_link.unlink()
            dangling.unlink()

        # 3. Real Windows NTFS directory junction via mklink /J
        if os.name == "nt":
            junction = self.root / "docs/reviews/junc-dir"
            res = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(junction), str(outside.parent)],
                capture_output=True, text=True, check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if res.returncode == 0:
                self.addCleanup(lambda: os.rmdir(junction) if junction.exists() else None)
                _assert_refused_untouched(f"docs/reviews/junc-dir/{outside.name}")
                os.rmdir(junction)

        # 4. Inspection PermissionError refuses before mutation (distinct from missing leaf)
        import errno
        _set_review("docs/reviews/rf/d00-t01-s1.md")
        before_reg = reg_path.read_bytes()
        before_todo = todo_path.read_bytes()
        real_lstat = os.lstat

        def _deny_receipt(p, *args, **kwargs):
            if str(p).replace("\\", "/").endswith("docs/reviews/rf/d00-t01-s1.md"):
                raise PermissionError(errno.EACCES, "Permission denied", str(p))
            return real_lstat(p, *args, **kwargs)

        with mock.patch.object(os, "lstat", side_effect=_deny_receipt), self.assertRaises(tg.Refused):
            tg.unstamp(self.root, "D00 T01 §1", "regressed", "2026-11-14")
        self.assertEqual(reg_path.read_bytes(), before_reg)
        self.assertEqual(todo_path.read_bytes(), before_todo)
        self.assertTrue((self.root / "docs/reviews/rf/d00-t01-s1.md").is_file())

        # 5. Directory-swap TOCTOU: swapping nested parent with link to outside.parent before rename leaves external sentinel untouched
        if can_symlink:
            rf_dir = self.root / "docs/reviews/rf"
            backup_rf = self.root / "docs/reviews/rf-real"
            real_atomic = tg.atomic
            swapped = {"done": False}

            def _swap_before_replace(target, *args, **kwargs):
                res = real_atomic(target, *args, **kwargs)
                if not swapped["done"] and pathlib.Path(target) == todo_path:
                    swapped["done"] = True
                    rf_dir.rename(backup_rf)
                    rf_dir.symlink_to(outside.parent, target_is_directory=True)
                return res

            try:
                if os.name != "nt":
                    self.assertTrue(tg._SUPPORTS_DIR_FD)
                with mock.patch.object(tg, "atomic", side_effect=_swap_before_replace):
                    if tg._SUPPORTS_DIR_FD:
                        tg.unstamp(self.root, "D00 T01 §1", "toctou", "2026-11-14")
                        self.assertTrue((backup_rf / "d00-t01-s1.revoked-2026-11-14.md").is_file())
                    else:
                        with self.assertRaises(tg.Refused):
                            tg.unstamp(self.root, "D00 T01 §1", "toctou", "2026-11-14")
                self.assertEqual(outside.read_text(encoding="utf-8"), "KEEP ME\n")
            finally:
                if rf_dir.is_symlink():
                    rf_dir.unlink()
                if backup_rf.exists() and not rf_dir.exists():
                    backup_rf.rename(rf_dir)

        # 5b. KeyboardInterrupt right after os.replace still rolls back the renamed receipt
        self.tearDown()
        self.setUp()
        self.build()
        tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
        real_replace = os.replace
        interrupted = {"done": False}

        def _replace_then_interrupt(src, dst, **kwargs):
            real_replace(src, dst, **kwargs)
            if not interrupted["done"] and "revoked-2026-11-14" in str(dst):
                interrupted["done"] = True
                raise KeyboardInterrupt("simulated ctrl-c after rename")

        with mock.patch.object(os, "replace", side_effect=_replace_then_interrupt), \
                self.assertRaises(KeyboardInterrupt):
            tg.unstamp(self.root, "D00 T01 §1", "interrupt", "2026-11-14")
        self.assertTrue((self.root / "docs/reviews/rf/d00-t01-s1.md").is_file())
        self.assertFalse((self.root / "docs/reviews/rf/d00-t01-s1.revoked-2026-11-14.md").exists())

        # 5c. Relative repository root Path(".") succeeds when reopening a valid adopted receipt
        old_cwd = os.getcwd()
        try:
            os.chdir(self.root)
            rel_out = tg.unstamp(pathlib.Path("."), "D00 T01 §1", "relative root", "2026-11-14")
            self.assertEqual(rel_out, "docs/reviews/rf/d00-t01-s1.revoked-2026-11-14.md")
        finally:
            os.chdir(old_cwd)

        # 5d. Swapping receipts folder to symlink during rollback does NOT overwrite external registry and still restores TODO
        if can_symlink:
            self.tearDown()
            self.setUp()
            self.build()
            tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
            ext_dir_ctx = tempfile.TemporaryDirectory(dir=self.root.parent)
            self.addCleanup(ext_dir_ctx.cleanup)
            ext_dir = pathlib.Path(ext_dir_ctx.name)
            ext_reg = ext_dir / "legacy-receipts.json"
            ext_reg.write_text('{"external": true}\n', encoding="utf-8")
            reviews_dir = self.root / "docs/reviews"
            reviews_bak = self.root / "docs/reviews-bak"
            todo_p = self.root / "todo/00-workspace/TODO-01-a.md"
            before_todo_bytes = todo_p.read_bytes()
            real_atomic2 = tg.atomic
            swapped_reg = {"done": False}

            def _swap_reviews_dir(target, *args, **kwargs):
                res = real_atomic2(target, *args, **kwargs)
                if not swapped_reg["done"] and pathlib.Path(target) == todo_p:
                    swapped_reg["done"] = True
                    reviews_dir.rename(reviews_bak)
                    reviews_dir.symlink_to(ext_dir, target_is_directory=True)
                    raise tg.Refused("simulated failure after todo write")
                return res

            try:
                with mock.patch.object(tg, "atomic", side_effect=_swap_reviews_dir), self.assertRaises(tg.Refused):
                    tg.unstamp(self.root, "D00 T01 §1", "reg swap", "2026-11-14")
                self.assertEqual(ext_reg.read_text(encoding="utf-8"), '{"external": true}\n')
                self.assertEqual(todo_p.read_bytes(), before_todo_bytes)
            finally:
                if reviews_dir.is_symlink():
                    reviews_dir.unlink()
                if reviews_bak.exists() and not reviews_dir.exists():
                    reviews_bak.rename(reviews_dir)

        # 5e. Replacing an ancestor of receipts_folder (`docs`) between validation and _open_dir_chain_nofollow is refused
        if can_symlink and tg._SUPPORTS_DIR_FD:
            self.tearDown()
            self.setUp()
            self.build()
            tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
            ext_tree_ctx = tempfile.TemporaryDirectory(dir=self.root.parent)
            self.addCleanup(ext_tree_ctx.cleanup)
            ext_tree = pathlib.Path(ext_tree_ctx.name)
            (ext_tree / "reviews/rf").mkdir(parents=True, exist_ok=True)
            ext_leaf = ext_tree / "reviews/rf/d00-t01-s1.md"
            ext_leaf.write_text("EXTERNAL LEAF\n", encoding="utf-8")
            docs_dir = self.root / "docs"
            docs_bak = self.root / "docs-bak"
            real_open_chain = tg._open_dir_chain_nofollow

            def _swap_docs_ancestor(base_dir, parent_parts):
                docs_dir.rename(docs_bak)
                docs_dir.symlink_to(ext_tree, target_is_directory=True)
                return real_open_chain(base_dir, parent_parts)

            try:
                with mock.patch.object(tg, "_open_dir_chain_nofollow", side_effect=_swap_docs_ancestor), \
                        self.assertRaises(tg.Refused):
                    tg._read_contained_receipt_bytes(self.root, "docs/reviews/rf/d00-t01-s1.md")
                self.assertEqual(ext_leaf.read_text(encoding="utf-8"), "EXTERNAL LEAF\n")
            finally:
                if docs_dir.is_symlink():
                    docs_dir.unlink()
                if docs_bak.exists() and not docs_dir.exists():
                    docs_bak.rename(docs_dir)

        # 6. Dangling symlink at revoked filename is treated as occupied and skipped to -2
        if can_symlink:
            self.tearDown()
            self.setUp()
            self.build()
            tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
            dangling_rev = self.root / "docs/reviews/rf/d00-t01-s1.revoked-2026-11-14.md"
            dangling_rev.symlink_to(self.root.parent / "nonexistent-target.md")
            out_rel = tg.unstamp(self.root, "D00 T01 §1", "dangling collision", "2026-11-14")
            self.assertEqual(out_rel, "docs/reviews/rf/d00-t01-s1.revoked-2026-11-14-2.md")
            self.assertTrue(dangling_rev.is_symlink())
            self.assertTrue((self.root / out_rel).is_file())

    def test_adopt_stamps_and_graph_enforce_receipt_containment_and_positive_controls(self):
        # D06 T04 §4: adopt_stamps refuses unsafe Review: lines before writing legacy-receipts.json;
        # graph/adopted_unchanged faults on unsafe persisted review without reading external target;
        # valid nested receipts under configured layout.receipts and genuine null review pass.
        self.build()
        ext_ctx = tempfile.TemporaryDirectory(dir=self.root.parent)
        self.addCleanup(ext_ctx.cleanup)
        ext_root = pathlib.Path(ext_ctx.name)
        outside = ext_root / "outside-adopt.txt"
        outside.write_text("SECRET OUTSIDE\n", encoding="utf-8")
        rel_outside = f"../{ext_root.name}/{outside.name}"

        # 1. adopt_stamps refuses unsafe or empty Review: path BEFORE creating legacy-receipts.json
        todo_a = self.root / "todo/00-workspace/TODO-01-a.md"
        orig_a = todo_a.read_text(encoding="utf-8")
        for bad_rev in (rel_outside, str(outside), "docs/reviews/legacy-receipts.json", ""):
            with self.subTest(adopt_bad=bad_rev):
                todo_a.write_text(orig_a.replace("docs/reviews/rf/d00-t01-s1.md", bad_rev), encoding="utf-8")
                with self.assertRaises(tg.Refused) as ctx:
                    tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
                self.assertIn("adoption refused", str(ctx.exception))
                self.assertFalse((self.root / self.REGISTRY).exists())
        todo_a.write_text(orig_a, encoding="utf-8")

        # 2. Positive controls: configured layout.receipts nested path + genuine null review (no Review: line)
        plan_cfg = self.root / "todo/plan.json"
        cfg = json.loads(plan_cfg.read_text(encoding="utf-8")) if plan_cfg.is_file() else {}
        cfg.setdefault("layout", {})["receipts"] = "custom/receipts"
        plan_cfg.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
        nested = self.root / "custom/receipts/sub/d00-t01-s1.md"
        nested.parent.mkdir(parents=True, exist_ok=True)
        nested.write_text("nested receipt\n", encoding="utf-8")
        todo_a.write_text(orig_a.replace("docs/reviews/rf/d00-t01-s1.md", "custom/receipts/sub/d00-t01-s1.md"), encoding="utf-8")
        todo_b = self.root / "todo/00-workspace/TODO-02-b.md"
        # Ensure TODO-02-b §1 has no Review: line (genuine null review)
        self.assertNotIn("> **Review:**", todo_b.read_text(encoding="utf-8"))
        adopted = tg.adopt_stamps(self.root, {"todo/00-workspace/TODO-02-b.md": 0})
        self.assertTrue(any(ref == "D00 T01 §1" for ref, _ in adopted))
        reg = json.loads((self.root / "custom/receipts/legacy-receipts.json").read_text(encoding="utf-8"))
        self.assertEqual(reg["adopted"]["D00 T01 §1"]["review"], "custom/receipts/sub/d00-t01-s1.md")
        self.assertIsNone(reg["adopted"]["D00 T02 §1"]["review"])
        self.assertIsNone(reg["adopted"]["D00 T02 §1"]["receipt"])
        faults = []
        tg.graph(self.root, faults)
        self.assertEqual(faults, [])

        # 3. graph / adopted_unchanged faults on unsafe persisted review WITHOUT reading/opening the external target
        reg["adopted"]["D00 T01 §1"]["review"] = rel_outside
        reg["adopted"]["D00 T01 §1"]["receipt"] = tg._digest(outside.read_bytes())
        (self.root / "custom/receipts/legacy-receipts.json").write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")
        real_open = os.open
        real_read_bytes = pathlib.Path.read_bytes
        touched = []

        def _spy_open(p, *args, **kwargs):
            if outside.name in str(p):
                touched.append(str(p))
            return real_open(p, *args, **kwargs)

        def _spy_read_bytes(p):
            if outside.name in str(p):
                touched.append(str(p))
            return real_read_bytes(p)

        faults = []
        with mock.patch.object(os, "open", side_effect=_spy_open), \
                mock.patch.object(pathlib.Path, "read_bytes", _spy_read_bytes):
            tg.graph(self.root, faults)
        self.assertEqual(touched, [])
        self.assertTrue(any(ref == "D00 T01 §1" for ref, _ in faults), faults)


class Repository(unittest.TestCase):
    def test_the_authoring_template_copy_is_identical(self):
        # todo/README.md and create-todo name todo/templates/TODO-template.md and each agent's skill copy as one file.
        kit = REPO / "kits/todo/templates"
        canonical = (kit / "todo/templates/TODO-template.md").read_bytes()
        for agent in (".claude", ".agents", ".codex"):
            with self.subTest(agent=agent):
                self.assertEqual((kit / agent / "skills/create-todo/todo-template.md").read_bytes(), canonical)

    def test_the_stamp_command_reads_completion_as_findings_file_and_verdict(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("todo_graph_cli", SCRIPTS / "todo-graph.py")
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        self.assertEqual(cli.completion_review("docs/reviews/00-workspace/D00-T01-s1.md:filed"),
                         {"report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "filed"})
        for bad in ("docs/reviews/x.md", "docs/reviews/x.md:", ":complete"):
            with self.subTest(bad=bad), self.assertRaises(tg.Refused):
                cli.completion_review(bad)

    def test_the_repository_graph_validates_and_its_plan_is_current(self):
        # The SDK plans its own work with its installed copy of the kit (python forge.py self-sync).
        r = subprocess.run([sys.executable, str(REPO / "scripts/todo-graph.py"), "plan", "--check"],
                           capture_output=True, text=True, cwd=REPO)
        self.assertEqual(r.returncode, 0, r.stderr)


class WriterModelStampTests(ThreePassStamp):
    def _tick_work(self):
        for p in (self.root / "todo").rglob("TODO-*.md"):
            p.write_text(p.read_text(encoding="utf-8").replace("- [ ] Work.", "- [x] Work."), encoding="utf-8")

    def test_writer_model_three_pass_reconciliations_failed_attempt_mismatch_and_validate(self):
        self._tick_work()
        # 1. Missing writer_model on any counted pass is refused by stamp.
        self.passed("plan", self.start, writer_model=None)
        b1 = self.build("impl")
        self.passed("round", b1, writer_model="claude-opus-4-6")
        self.passed("completion", b1, writer_model="claude-opus-4-6")
        with self.assertRaisesRegex(tg.Refused, "lacks a valid Writer model"):
            self.stamp3(b1)

        # 2. Two same-model reconciliations with a failed attempt between them -> accepted, exact ordered list.
        (self.root / self.FILE).unlink()
        self.passed("plan", self.start, writer_model="claude-opus-4-6")
        b5 = self.build("impl3")
        self.passed("round", b5, writer_model="claude-opus-4-6")
        self.passed("completion", b5, top="P2", gaps=True, writer_model="claude-opus-4-6")
        b6 = self.build("fix3")
        self.passed("reconciliation", b6, top="P2", gaps=True, writer_model="claude-opus-4-6")
        # Failed dispatch attempt without writer_model between two returned reconciliations is ignored.
        failed = {"writer": "claude", "reviewer": None, "model": self.MODEL, "cli": self.CLI, "effort": "medium",
                  "lenses": self.LENSES["reconciliation"], "failover": [{"reviewer": "astra", "reason": "exited 3"}],
                  "review": None}
        tg.review_dispatch().record_completion(self.root / self.FILE, failed, "2026-10-23T00:05:00Z", b6,
                                               kind="reconciliation")
        b7 = self.build("fix4")
        self.passed("reconciliation", b7, top="none", gaps=False, writer_model="claude-opus-4-6")
        todo_p = self.root / "todo/00-workspace/TODO-01-a.md"
        pre_stamp_todo = todo_p.read_text(encoding="utf-8")
        data = self.stamp3(b7, verdict="reconciled")
        receipt_path = self.root / "docs/reviews/d00-t01-s1.json"
        self.assertEqual(data["writer_model"], "claude-opus-4-6")
        self.assertEqual(data["plan"]["writer_model"], "claude-opus-4-6")
        self.assertEqual(data["completion"]["writer_model"], "claude-opus-4-6")
        self.assertEqual(data["reviews"][0]["writer_model"], "claude-opus-4-6")
        self.assertEqual(len(data["reconciliations"]), 2)
        self.assertEqual([r["candidate"] for r in data["reconciliations"]], [b6, b7])
        self.assertTrue(all(r["writer_model"] == "claude-opus-4-6" for r in data["reconciliations"]))

        # 3. Standalone validate rejects a receipt with one persisted reconciliation entry removed.
        trimmed = {**data, "reconciliations": data["reconciliations"][:1]}
        receipt_path.write_text(json.dumps(trimmed, indent=2) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(tg.Refused, "reconciliations do not match"):
            tg.graph(self.root)

        # 4. Standalone validate rejects a receipt whose model fields agree with each other but disagree with findings.
        faked = json.loads(json.dumps(data))
        faked["writer_model"] = faked["plan"]["writer_model"] = faked["completion"]["writer_model"] = "claude-sonnet-4-6"
        faked["reviews"][0]["writer_model"] = "claude-sonnet-4-6"
        for rec in faked["reconciliations"]:
            rec["writer_model"] = "claude-sonnet-4-6"
        receipt_path.write_text(json.dumps(faked, indent=2) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(tg.Refused, "does not match findings"):
            tg.graph(self.root)

        # 5. Restore valid receipt, verify identical retry succeeds, and test real interrupted-stamp retry through
        # tg.stamp with a different valid model: refuses, preserves receipt bytes, and leaves TODO unstamped!
        receipt_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        self.assertEqual(self.stamp3(b7, verdict="reconciled"), data)
        # Simulate interrupted stamp: receipt is on disk, TODO is still unstamped, findings now hold claude-sonnet-4-6.
        todo_p.write_text(pre_stamp_todo, encoding="utf-8")
        findings_p = self.root / self.FILE
        findings_p.write_text(findings_p.read_text(encoding="utf-8").replace("claude-opus-4-6", "claude-sonnet-4-6"),
                              encoding="utf-8")
        before_bytes = receipt_path.read_bytes()
        with self.assertRaisesRegex(tg.Refused, "receipt already exists.*writer model"):
            self.stamp3(b7, verdict="reconciled")
        self.assertEqual(receipt_path.read_bytes(), before_bytes)
        self.assertFalse(tg.graph(self.root)["D00 T01 §1"].done)

    def test_a_section_moved_to_another_writer_part_way_stamps_with_each_pass_naming_its_own(self):
        # ImpossibleSDK D07 T01 §39 (2026-12-20): planned and built by one agent, reconciled by another.
        self.tearDown()
        with mock.patch.object(type(self), "PIN_TEXT",
                               THREE_PASS_PIN.replace('claude = ["astra"]', 'claude = ["astra"]\nagy = ["astra"]')):
            self.setUp()
        self._tick_work()
        old, new = "gemini-4-neon-medium", "claude-opus-4-6"
        self.passed("plan", self.start, writer_model=old, writer="agy")
        built = self.build("impl")
        self.passed("round", built, writer_model=old, writer="agy")
        self.passed("completion", built, top="P2", gaps=True, writer_model=old, writer="agy")
        first = self.build("fix1")
        self.passed("reconciliation", first, top="P2", gaps=True, writer_model=new)
        last = self.build("fix2")
        self.passed("reconciliation", last, writer_model=new)
        data = self.stamp3(last, verdict="reconciled")
        self.assertEqual((data["plan"]["writer_model"], data["reviews"][0]["writer_model"],
                          data["completion"]["writer_model"]), (old, old, old))
        self.assertEqual([r["writer_model"] for r in data["reconciliations"]], [new, new])
        self.assertEqual(data["writer_model"], new)  # the latest returned pass
        # The receipt is still held to the findings: no pass may be credited to the other writer.
        receipt = self.root / "docs/reviews/d00-t01-s1.json"
        for part in ("plan", "completion", "reviews", None):
            faked = json.loads(json.dumps(data))
            target = faked if part is None else faked[part][0] if part == "reviews" else faked[part]
            target["writer_model"] = old if part is None else new
            receipt.write_text(json.dumps(faked, indent=2) + "\n", encoding="utf-8")
            with self.subTest(part=part), self.assertRaisesRegex(tg.Refused, "does not match findings"):
                tg.graph(self.root)

    def test_a_pass_owns_the_notes_up_to_the_next_returned_reconciliation(self):
        # An unreturned attempt's notes belong to the pass before it; a returned reconciliation's are its own.
        for script in (REPO / "scripts/review-dispatch.py", REPO / "kits/reviewer/templates/scripts/review-dispatch.py"):
            with self.subTest(script=script):
                spec = importlib.util.spec_from_file_location("dispatch_under_test", script)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                notes = [{"writer_lines": [n], "writer_raw": [n], "returned": n == "returned"}
                         for n in ("completion", "failed attempt", "returned", "later attempt")]
                with mock.patch.object(module, "returned_one_pass", lambda entry, kind: entry["returned"]):
                    tails = module._writer_tails_after({"reconciliations": notes[1:]}, notes[0])
                self.assertEqual([t[0] for t in tails], [["completion"], ["failed attempt"]])

    def test_passes_recorded_in_one_second_credit_the_later_stage(self):
        self._tick_work()
        self.passed("plan", self.start, writer_model="gemini-4-neon-medium")
        built = self.build("impl")
        self.passed("round", built, writer_model="gemini-4-neon-medium")
        self.clock -= 1
        self.passed("completion", built, writer_model="gpt-6")
        self.assertEqual(self.stamp3(built)["writer_model"], "gpt-6")

    def test_writer_model_freeze_legacy_immutable_rev_and_replan_cutover(self):
        self._tick_work()
        # Stamp a section cleanly, strip writer_model to simulate a pre-adoption receipt, commit at pre_rev.
        self.passed("plan", self.start, writer_model="claude-opus-4-6")
        b1 = self.build("impl")
        self.passed("round", b1, writer_model="claude-opus-4-6")
        self.passed("completion", b1, writer_model="claude-opus-4-6")
        old_data = self.stamp3(b1)
        receipt_path = self.root / "docs/reviews/d00-t01-s1.json"
        old_data.pop("writer_model", None)
        old_data.pop("reconciliations", None)
        old_data["plan"].pop("writer_model", None)
        old_data["completion"].pop("writer_model", None)
        for r in old_data["reviews"]:
            r.pop("writer_model", None)
        receipt_path.write_text(json.dumps(old_data, indent=2) + "\n", encoding="utf-8")
        pre_rev = self.commit("pre-adoption receipt")

        # Unfrozen model-less receipt fails validate.
        with self.assertRaises(tg.Refused):
            tg.graph(self.root)

        # freeze_legacy --rev <pre_rev> snapshots pre-adoption receipt and validate passes!
        res = tg.freeze_legacy(self.root, pre_rev)
        self.assertEqual(res["added"], 1)
        tg.graph(self.root)
        legacy_path = self.root / "docs/reviews/legacy-receipts.json"
        frozen_bytes = legacy_path.read_bytes()

        # Identical retry at pre_rev is idempotent and leaves manifest byte-identical.
        res_same = tg.freeze_legacy(self.root, pre_rev)
        self.assertEqual(res_same["added"], 0)
        self.assertEqual(legacy_path.read_bytes(), frozen_bytes)

        # Later commit cannot widen exemptions; freeze_legacy refuses and leaves manifest byte-identical!
        later_rev = self.commit("post-adoption commit")
        with self.assertRaisesRegex(tg.Refused, "already frozen"):
            tg.freeze_legacy(self.root, later_rev)
        self.assertEqual(legacy_path.read_bytes(), frozen_bytes)

        # Tampering the frozen receipt fails validate!
        tampered = {**old_data, "checks": ["tampered"]}
        receipt_path.write_text(json.dumps(tampered, indent=2) + "\n", encoding="utf-8")
        with self.assertRaises(tg.Refused):
            tg.graph(self.root)

        # Malformed before_writer_model map is refused.
        legacy_path.write_text(json.dumps({"schema_version": 1, "receipts": {}, "before_writer_model": {"D00 T01 §1": "not-sha"}}),
                               encoding="utf-8")
        with self.assertRaisesRegex(tg.Refused, "before_writer_model"):
            tg.graph(self.root)

        # Moving layout.receipts between historical pre_rev and HEAD: freeze_legacy reads historical layout from
        # `pre_rev:todo/plan.json` and writes legacy-receipts.json to the current checkout's layout!
        plan_json = self.root / "todo/plan.json"
        plan_cfg = json.loads(plan_json.read_text(encoding="utf-8")) if plan_json.is_file() else {}
        plan_cfg.setdefault("layout", {})["receipts"] = "custom/rev_audit"
        plan_json.write_text(json.dumps(plan_cfg, indent=2) + "\n", encoding="utf-8")
        res_moved = tg.freeze_legacy(self.root, pre_rev)
        self.assertEqual(res_moved["added"], 1)
        self.assertEqual(res_moved["path"], "custom/rev_audit/legacy-receipts.json")
        self.assertIn("D00 T01 §1", tg.receipts_before_writer_model(self.root))

    def test_writer_model_in_flight_replan_cutover_and_replan_cap(self):
        self._tick_work()
        # Start with a genuinely model-less pre-upgrade plan review -> stamp refuses.
        self.passed("plan", self.start, writer_model=None)
        b1 = self.build("impl")
        self.passed("round", b1, writer_model="claude-opus-4-6")
        self.passed("completion", b1, writer_model="claude-opus-4-6")
        with self.assertRaisesRegex(tg.Refused, "lacks a valid Writer model"):
            self.stamp3(b1)

        # Cut over via replan: archives model-less chain1, updates Started, allows clean new chain with model to stamp!
        rep = tg.replan(self.root, "D00 T01 §1", "2026-10-25", "2026-10-25T00:00Z")
        self.assertEqual(rep["kept"], "docs/reviews/00-workspace/D00-T01-s1-chain1.md")
        self.assertTrue((self.root / rep["kept"]).is_file())
        cut_sha = self.commit("replan cutover")
        self.passed("plan", cut_sha, writer_model="claude-opus-4-6")
        b2 = self.build("post-cutover")
        self.passed("round", b2, writer_model="claude-opus-4-6")
        self.passed("completion", b2, writer_model="claude-opus-4-6")
        stamped = self.stamp3(b2)
        self.assertEqual(stamped["writer_model"], "claude-opus-4-6")
        self.assertEqual(stamped["reconciliations"], [])
        tg.graph(self.root)

    def test_writer_model_freeze_legacy_lock_contention(self):
        self._tick_work()
        self.passed("plan", self.start, writer_model="claude-opus-4-6")
        b1 = self.build("impl")
        self.passed("round", b1, writer_model="claude-opus-4-6")
        self.passed("completion", b1, writer_model="claude-opus-4-6")
        old_data = self.stamp3(b1)
        receipt_path = self.root / "docs/reviews/d00-t01-s1.json"
        for k in ("writer_model", "reconciliations"):
            old_data.pop(k, None)
        old_data["plan"].pop("writer_model", None)
        old_data["completion"].pop("writer_model", None)
        for r in old_data["reviews"]:
            r.pop("writer_model", None)
        receipt_path.write_text(json.dumps(old_data, indent=2) + "\n", encoding="utf-8")
        pre_rev = self.commit("pre-adoption receipt")
        legacy_path = self.root / "docs/reviews/legacy-receipts.json"
        self.assertFalse(legacy_path.exists())

        # Hold the real repo lock and invoke freeze_legacy with a short lock timeout: it must hit the OS lock,
        # refuse with Refused, and leave legacy-receipts.json absent (removing lock acquisition fails immediately).
        d = tg._todo_lock_backend()
        lk, owned = tg._acquire_repo_lock(d, self.root, action="hold")
        try:
            with unittest.mock.patch.object(tg, "TODO_LOCK_WAIT_SECONDS", 0.25):
                with self.assertRaisesRegex(tg.Refused, "another freeze-legacy is updating todo/"):
                    tg.freeze_legacy(self.root, pre_rev)
            self.assertFalse(legacy_path.exists(), "freeze_legacy wrote legacy-receipts.json while lock was held")
        finally:
            tg._release_todo_lock(d, lk, owned)

        # Once the lock is released, freeze_legacy succeeds cleanly and writes the registry.
        res = tg.freeze_legacy(self.root, pre_rev)
        self.assertEqual(res["added"], 1)
        self.assertTrue(legacy_path.is_file())


class FiledInScopeStampTests(unittest.TestCase):
    """D00 T06 §5: stamp refuses `- Filed:` without `because` and refuses filed P1/P2 findings citing lines in the
    section's own plan-to-pass diff, while keeping historical pre-rule receipts valid under `validate`."""

    def _new_env(self, pin_keys, seed_files):
        env = ThreePassStamp("test_filed_is_for_a_last_pass_below_the_blocking_levels")
        ThreePassStamp.PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", pin_keys)
        try:
            env.setUp()
        finally:
            ThreePassStamp.PIN_TEXT = THREE_PASS_PIN
        self.addCleanup(env.tearDown)
        for rel, content in seed_files.items():
            p = env.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
        tg._git(env.root, "add", *seed_files.keys())
        tg._git(env.root, "commit", "--amend", "--no-edit")
        env.start = tg._git(env.root, "rev-parse", "HEAD").stdout.decode().strip()
        return env

    def test_filed_in_diff_p1_p2_refused_and_out_of_diff_or_p3_accepted(self):
        env = self._new_env(
            'pass_cap = 4\nat_cap = "ship"\nblocking = ["P1", "P2"]',
            {"app.py": "line1 = 1\nline2 = 2\nline3 = 3\n"},
        )
        src = env.root / "app.py"
        env.passed("plan", env.start)
        env.tick_work()
        # Section modifies lines 4..5 of app.py.
        src.write_text("line1 = 1\nline2 = 2\nline3 = 3\nchanged4 = 4\nchanged5 = 5\n", encoding="utf-8")
        r1_sha = env.commit("add lines 4 and 5")
        env.passed("round", r1_sha)
        env.passed("completion", r1_sha, "P2", True)
        recon_sha = env.build("repair 1")
        todo_path = env.root / "todo/00-workspace/TODO-01-a.md"
        receipt_path = env.root / "docs/reviews/d00-t01-s1.json"

        # 1. Multi-citation P2 where only the SECOND citation hits the diff.
        # Capped verdict skips the in-scope check (tested in test_capped_verdict_skips_in_scope_filing_check).
        multi_review = (
            "1. **open, P2.** Check `app.py:1` and `app.py:4`.\n"
            + "\n".join(f"LENS {l}: findings" for l in env.LENSES["reconciliation"])
            + "\nHIGHEST: P2\nRECONCILIATION: gaps"
        )
        base_findings = (env.root / env.FILE).read_bytes()
        env.passed("reconciliation", recon_sha, review=multi_review)
        fixed = env.build("post-cap commit")
        todo_before = todo_path.read_bytes()

        # 2. Reasonless, empty, placeholder, link-only, comment-only, malformed, and mixed valid+invalid `- Filed:`
        # in both orders refused at stamp.
        for label, bad_note in (
            ("missing_because", "- Filed: D00 T01 §2 (gap 1, out of scope)"),
            ("empty_because", "- Filed: D00 T01 §2 (gap 1, out of scope) because   "),
            ("placeholder_because", "- Filed: D00 T01 §2 (gap 1, out of scope) because TBD"),
            ("reason_only_inside_parens", "- Filed: D00 T01 §2 (gap 1, out of scope) because (another kit owns it)"),
            ("second_paren_because", "- Filed: D00 T01 §2 (gap 1, out of scope) (because another kit owns it)"),
            ("keyword_synthesis_across_paren", "- Filed: D00 T01 §2 (gap 1) be(note)cause another kit owns it"),
            ("keyword_synthesis_unmatched_rparen", "- Filed: D00 T01 §2 (gap 1) be)cause another kit owns it"),
            ("keyword_synthesis_html_comment", "- Filed: D00 T01 §2 (gap 1) be<!-- note -->cause another kit owns it"),
            ("keyword_synthesis_hidden_comment_plus_emphasis",
             "- Filed: D00 T01 §2 (gap 1) <!-- because --> be**ca**use another kit owns it"),
            ("link_with_quoted_title_paren",
             '- Filed: D00 T01 §2 (gap 1) [because another kit owns it](https://example.org "owner (team")'),
            ("placeholder_split_by_comment", "- Filed: D00 T01 §2 (gap 1) because T<!--hidden-->BD"),
            ("email_autolink_single_label", "- Filed: D00 T01 §2 (gap 1) because <dev@localhost>"),
            ("link_only", "- Filed: D00 T01 §2 (gap 1, out of scope) because [link](https://example.com)"),
            ("comment_only", "- Filed: D00 T01 §2 (gap 1, out of scope) because <!-- hidden -->"),
            ("mixed_impl_and_bad_filed", f"- Implemented: fixed gap 1 in {fixed[:8]}\n- Filed: D00 T01 §2 (no reason)"),
            ("mixed_bad_filed_then_impl", f"- Filed: D00 T01 §2 (no reason)\n- Implemented: fixed gap 1 in {fixed[:8]}"),
            ("mixed_malformed_filed_beside_valid",
             "- Filed: bad target\n- Filed: D00 T01 §2 (gap 1, out of scope) because another module owns it"),
        ):
            with self.subTest(because_case=label):
                (env.root / env.FILE).write_bytes(base_findings)
                env.passed("reconciliation", recon_sha, review=multi_review)
                with open(env.root / env.FILE, "a", encoding="utf-8", newline="") as handle:
                    handle.write("\n" + bad_note + "\n")
                env.stamp3_refuses(fixed, "because", verdict="capped")
                self.assertFalse(receipt_path.exists())

        # 3. Ambiguous unlabeled `- Filed:` on Round 1 with two open findings (P1 + P3) -> refused.
        env_ambig = self._new_env(
            'pass_cap = 10\nblocking = ["P1", "P2"]',
            {"app.py": "line1 = 1\nline2 = 2\nline3 = 3\n"},
        )
        env_ambig.passed("plan", env_ambig.start)
        env_ambig.tick_work()
        (env_ambig.root / "app.py").write_text("line1 = 1\nline2 = 2\nline3 = 3\nchanged4 = 4\n", encoding="utf-8")
        ambig_r1 = env_ambig.commit("round 1 with in-diff line 4")
        ambig_review = (
            "1. **P1.** In-diff bug at `app.py:4`.\n"
            "2. **P3.** Out-of-diff note at `app.py:1`.\n"
            + "\n".join(f"LENS {l}: findings" for l in env_ambig.LENSES["round"])
            + "\nHIGHEST: P1\nOVERALL: needs-attention"
        )
        env_ambig.passed("round", ambig_r1, review=ambig_review)
        with open(env_ambig.root / env_ambig.FILE, "a", encoding="utf-8", newline="") as handle:
            handle.write("\n- Filed: D00 T01 §2 (minor note) because belongs in a later section\n")
        ambig_comp = env_ambig.build("fix bug")
        env_ambig.passed("completion", ambig_comp, "none", False)
        env_ambig.stamp3_refuses(ambig_comp, "ambiguous unlabeled '- Filed:'", verdict="complete", round_verdict="fixed")
        self.assertFalse((env_ambig.root / "docs/reviews/d00-t01-s1.json").exists())

        # 4. Unambiguous unlabeled `- Filed:` on Round 1 (single open in-diff P2) -> refused for in-diff P2.
        env_unambig = self._new_env(
            'pass_cap = 10\nblocking = ["P1", "P2"]',
            {"app.py": "line1 = 1\nline2 = 2\nline3 = 3\n"},
        )
        env_unambig.passed("plan", env_unambig.start)
        env_unambig.tick_work()
        (env_unambig.root / "app.py").write_text("line1 = 1\nline2 = 2\nline3 = 3\nchanged4 = 4\n", encoding="utf-8")
        unambig_r1 = env_unambig.commit("round 1 single p2 in-diff")
        unambig_review = (
            "1. **P2.** Single in-diff bug at `app.py:4`.\n"
            + "\n".join(f"LENS {l}: findings" for l in env_unambig.LENSES["round"])
            + "\nHIGHEST: P2\nOVERALL: needs-attention"
        )
        env_unambig.passed("round", unambig_r1, review=unambig_review)
        with open(env_unambig.root / env_unambig.FILE, "a", encoding="utf-8", newline="") as handle:
            handle.write("\n- Filed: D00 T01 §2 (summary without gap number) because another module owns it\n")
        unambig_comp = env_unambig.build("post round 1")
        env_unambig.passed("completion", unambig_comp, "none", False)
        env_unambig.stamp3_refuses(unambig_comp, "cannot file in-scope P2 finding #1", verdict="complete", round_verdict="fixed")
        self.assertFalse((env_unambig.root / "docs/reviews/d00-t01-s1.json").exists())

        # 5. Capped verdict skips the in-scope check entirely; a failing diff does not block it.
        # (Covered by test_capped_verdict_skips_in_scope_filing_check.)

        # 6. Out-of-diff P2 with `because` (and fenced reasonless example) stamps cleanly!
        (env.root / env.FILE).write_bytes(base_findings)
        out_of_diff_review = (
            "1. **open, P2.** Untouched line at `app.py:1`.\n"
            + "\n".join(f"LENS {l}: findings" for l in env.LENSES["reconciliation"])
            + "\nHIGHEST: P2\nRECONCILIATION: gaps"
        )
        env.passed("reconciliation", recon_sha, review=out_of_diff_review)
        with open(env.root / env.FILE, "a", encoding="utf-8", newline="") as handle:
            handle.write("\n- Filed: D00 T01 §2 (gap 1, untouched line) because pre-existing outside this section\n")
            handle.write("\n```markdown\n- Filed: D00 T01 §2 (fenced example)\n```\n")
        data = env.stamp3(fixed, verdict="capped")
        self.assertEqual(data["completion"]["filed"], ["D00 T01 §2"])

    def test_filed_shifted_line_round1_refused_and_pre_rule_receipt_validates(self):
        # Shifted-line Round 1 finding: Round 1 cites app.py:4 (changed in Round 1), then a repair inserts 5 lines
        # above it so line 4 shifts to line 9 in the stamped commit; stamp compares Round 1 against plan..round1.
        env = self._new_env(
            'pass_cap = 10\nblocking = ["P1", "P2"]',
            {"app.py": "a = 1\nb = 2\nc = 3\n"},
        )
        src = env.root / "app.py"
        env.passed("plan", env.start)
        env.tick_work()
        src.write_text("a = 1\nb = 2\nc = 3\nbug = 4\n", encoding="utf-8")
        r1_sha = env.commit("round 1 adds line 4")
        r1_review = (
            "1. **P1.** Bug introduced at `app.py:4`.\n"
            + "\n".join(f"LENS {l}: findings" for l in env.LENSES["round"])
            + "\nHIGHEST: P1\nOVERALL: needs-attention"
        )
        env.passed("round", r1_sha, review=r1_review)
        with open(env.root / env.FILE, "a", encoding="utf-8", newline="") as handle:
            handle.write("\n- Filed: D00 T01 §2 (gap 1, shifted round 1 bug) because deferring for later\n")
        # Insert 5 lines above line 4 so line 4 is no longer the same line in the stamped commit.
        src.write_text("p1 = 0\np2 = 0\np3 = 0\np4 = 0\np5 = 0\na = 1\nb = 2\nc = 3\nbug = 4\n", encoding="utf-8")
        comp_sha = env.commit("shift lines before completion")
        env.passed("completion", comp_sha, "none", False)
        env.stamp3_refuses(comp_sha, "cannot file in-scope P1 finding #1 to D00 T01 §2: cited app.py:4",
                           verdict="complete", round_verdict="fixed")

        # Now prove an in-diff P3 with `because` stamps cleanly, AND a pre-rule receipt without `because` still
        # validates under `receipt_data_ok(..., building=False)` while a new stamp refuses it.
        env2 = self._new_env(
            'pass_cap = 10\nblocking = ["P1", "P2"]',
            {"app.py": "a = 1\n"},
        )
        src2 = env2.root / "app.py"
        env2.passed("plan", env2.start)
        env2.tick_work()
        src2.write_text("a = 1\np3_line = 2\n", encoding="utf-8")
        sha = env2.commit("add p3 line")
        env2.passed("round", sha)
        p3_review = (
            "1. **P3.** Minor polish at `app.py:2`.\n"
            + "\n".join(f"LENS {l}: findings" for l in env2.LENSES["completion"])
            + "\nHIGHEST: P3\nCOMPLETION: gaps"
        )
        env2.passed("completion", sha, review=p3_review)
        before_note = (env2.root / env2.FILE).read_bytes()
        with open(env2.root / env2.FILE, "a", encoding="utf-8", newline="") as handle:
            handle.write("\n- Filed: D00 T01 §2 (gap 1, minor polish)\n")
        env2.stamp3_refuses(sha, "because", verdict="filed")
        (env2.root / env2.FILE).write_bytes(
            before_note + b"\n- Filed: D00 T01 \xc2\xa72 (gap 1, minor polish) because non-blocking polish belongs in a follow-up\n"
        )
        data = env2.stamp3(sha, verdict="filed")
        self.assertEqual(data["completion"]["filed"], ["D00 T01 §2"])
        (env2.root / env2.FILE).write_bytes(before_note + b"\n- Filed: D00 T01 \xc2\xa72 (legacy gap)\n")
        tg.receipt_data_ok(data, "D00 T01 §1", sha, root=env2.root, building=False, surface=False)

    def test_capped_verdict_skips_in_scope_filing_check(self):
        """A capped section files all remaining gaps regardless of in-scope status, because the reconciliation
        chain exhausted its cap and the section's contract is frozen at the completion text."""
        env = self._new_env(
            'pass_cap = 4\nat_cap = "ship"\nblocking = ["P1", "P2"]',
            {"app.py": "line1 = 1\nline2 = 2\nline3 = 3\n"},
        )
        src = env.root / "app.py"
        env.passed("plan", env.start)
        env.tick_work()
        src.write_text("line1 = 1\nline2 = 2\nline3 = 3\nchanged4 = 4\nchanged5 = 5\n", encoding="utf-8")
        r1_sha = env.commit("add lines 4 and 5")
        env.passed("round", r1_sha)
        env.passed("completion", r1_sha, "P1", True)
        recon_sha = env.build("repair 1")
        recon_review = (
            "1. **open, P1.** Bug at `app.py:4`.\n"
            + "\n".join(f"LENS {l}: findings" for l in env.LENSES["reconciliation"])
            + "\nHIGHEST: P1\nRECONCILIATION: gaps"
        )
        env.passed("reconciliation", recon_sha, review=recon_review)
        fixed = env.build("post-cap commit")
        with open(env.root / env.FILE, "a", encoding="utf-8", newline="") as handle:
            handle.write("\n- Filed: D00 T01 §2 (gap 1, in-diff P1 bug) because capped, deferred to follow-up\n")
        data = env.stamp3(fixed, verdict="capped")
        self.assertEqual(data["completion"]["filed"], ["D00 T01 §2"])

    def test_filed_hunk_header_spoof_repeated_numbers_empty_remaining_and_pure_deletion(self):
        # 1. Hunk adding `++ count` on line 1 and modifying line 10 must not redirect `+++ ` path to `count`.
        env = self._new_env(
            'pass_cap = 10\nblocking = ["P1", "P2"]',
            {"example.txt": "\n".join(f"old{i}" for i in range(1, 11)) + "\n"},
        )
        ex = env.root / "example.txt"
        env.passed("plan", env.start)
        env.tick_work()
        lines = [f"old{i}" for i in range(1, 11)]
        lines[0] = "++ count"
        lines[9] = "changed10"
        ex.write_text("\n".join(lines) + "\n", encoding="utf-8")
        r1 = env.commit("add ++ count and change line 10")
        changed = tg._diff_changed_lines(env.root, env.start, r1, "D00 T01 §1")
        self.assertEqual(changed.get("example.txt"), {1, 10})
        self.assertNotIn("count", changed)
        # Force git color.diff=always and diff.noprefix=true and verify identical diff detection.
        tg._git(env.root, "config", "color.diff", "always")
        tg._git(env.root, "config", "diff.noprefix", "true")
        changed_colored = tg._diff_changed_lines(env.root, env.start, r1, "D00 T01 §1")
        self.assertEqual(changed_colored, changed)

        # 2. Repeated finding #1 across two lenses (adversarial P1 in-diff + integration P3 out-of-diff): filing
        # `gap 1` must inspect both and refuse the in-diff P1.
        repeated_review = (
            "## adversarial\n1. **P1.** In-diff bug at `example.txt:10`.\n"
            "## integration\n1. **P3.** Minor note at `example.txt:5`.\n"
            + "\n".join(f"LENS {l}: findings" for l in env.LENSES["round"])
            + "\nHIGHEST: P1\nOVERALL: needs-attention"
        )
        env.passed("round", r1, review=repeated_review)
        with open(env.root / env.FILE, "a", encoding="utf-8", newline="") as handle:
            handle.write("\n- Filed: D00 T01 §2 (gap 1, repeated number) because another kit owns it\n")
        c1 = env.build("after round 1")
        env.passed("completion", c1, "none", False)
        env.stamp3_refuses(c1, "cannot file in-scope P1 finding #1 to D00 T01 §2: cited example.txt:10",
                           verdict="complete", round_verdict="fixed")

        # 3. Unlabeled filing whose sole open finding was also mentioned in `- Implemented:` must refuse (never bind empty).
        env_empty = self._new_env(
            'pass_cap = 10\nblocking = ["P1", "P2"]',
            {"app.py": "a = 1\n"},
        )
        env_empty.passed("plan", env_empty.start)
        env_empty.tick_work()
        (env_empty.root / "app.py").write_text("a = 1\nb = 2\n", encoding="utf-8")
        r1_e = env_empty.commit("add line 2")
        env_empty.passed("round", r1_e)
        comp_rev = (
            "1. **P2.** Bug at `app.py:2`.\n"
            + "\n".join(f"LENS {l}: findings" for l in env_empty.LENSES["completion"])
            + "\nHIGHEST: P2\nCOMPLETION: gaps"
        )
        env_empty.passed("completion", r1_e, review=comp_rev)
        fix_e = env_empty.build("partial fix")
        with open(env_empty.root / env_empty.FILE, "a", encoding="utf-8", newline="") as handle:
            handle.write(f"\n- Implemented: partially fixed gap 1 in {fix_e[:8]}\n"
                         "- Filed: D00 T01 §2 (remaining part) because another module owns it\n")
        env_empty.passed("reconciliation", fix_e, "none", False)
        env_empty.stamp3_refuses(fix_e, "matches no remaining open finding", verdict="reconciled")

        # 4. Pure deletion of line 2 must NOT mark surviving line 1 as changed: filing P2 citing line 1 stamps cleanly.
        env_del = self._new_env(
            'pass_cap = 4\nat_cap = "ship"\nblocking = ["P1", "P2"]',
            {"del.py": "keep1 = 1\ndrop2 = 2\n"},
        )
        env_del.passed("plan", env_del.start)
        env_del.tick_work()
        (env_del.root / "del.py").write_text("keep1 = 1\n", encoding="utf-8")
        r1_d = env_del.commit("delete line 2 only")
        self.assertNotIn("del.py", tg._diff_changed_lines(env_del.root, env_del.start, r1_d, "D00 T01 §1"))
        env_del.passed("round", r1_d)
        env_del.passed("completion", r1_d, "P2", True)
        recon_d = env_del.build("repair")
        del_rev = (
            "1. **open, P2.** Pre-existing issue on untouched `del.py:1`.\n"
            + "\n".join(f"LENS {l}: findings" for l in env_del.LENSES["reconciliation"])
            + "\nHIGHEST: P2\nRECONCILIATION: gaps"
        )
        env_del.passed("reconciliation", recon_d, review=del_rev)
        fixed_d = env_del.build("post-cap")
        with open(env_del.root / env_del.FILE, "a", encoding="utf-8", newline="") as handle:
            handle.write("\n- Filed: D00 T01 §2 (gap 1, untouched line 1) because pre-existing outside this section\n")
        data_d = env_del.stamp3(fixed_d, verdict="capped")
        self.assertEqual(data_d["completion"]["filed"], ["D00 T01 §2"])


class ImplementedEvidenceStampTests(unittest.TestCase):
    """D00 T06 §6: new stamps (`:capped`, three-pass `:filed`, rotation `:completed`/`:filed`) enforce full
    `- Implemented:` evidence and multiline capped SHA/gap accounting while keeping historical receipts valid."""

    def _new_three_pass_env(self, pin_extra, extra_files=None):
        env = ThreePassStamp("test_filed_is_for_a_last_pass_below_the_blocking_levels")
        ThreePassStamp.PIN_TEXT = THREE_PASS_PIN.replace("pass_cap = 45", pin_extra)
        try:
            env.setUp()
        finally:
            ThreePassStamp.PIN_TEXT = THREE_PASS_PIN
        self.addCleanup(env.tearDown)
        if extra_files:
            for rel, content in extra_files.items():
                p = env.root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(content, encoding="utf-8")
            tg._git(env.root, "add", *extra_files.keys())
            tg._git(env.root, "commit", "--amend", "--no-edit")
            env.start = tg._git(env.root, "rev-parse", "HEAD").stdout.decode().strip()
        return env

    def _new_rot_env(self):
        env = Stamp("test_a_rotation_round_runs_its_one_lens")
        env.setUp()
        self.addCleanup(env.tearDown)
        return env

    def test_capped_evidence_multiline_accounting_and_three_pass_filed_and_rotation_stamps(self):
        # 1. Capped stamp: diagnostic format, commit-only refusal, failed-check refusal, ineligible continuation SHA
        # refusal, and valid multiline continuation SHA acceptance.
        env = self._new_three_pass_env(
            'pass_cap = 4\nat_cap = "ship"\nblocking = ["P1", "P2"]',
            {"app.py": "a = 1\nb = 2\n"},
        )
        env.passed("plan", env.start)
        env.tick_work()
        (env.root / "app.py").write_text("a = 1\nb = 20\n", encoding="utf-8")
        r1 = env.commit("round 1")
        env.passed("round", r1)
        env.passed("completion", r1, "P2", True)
        recon_sha = env.build("recon repair")
        recon_rev = (
            "1. **open, P2.** Bug at `app.py:2`.\n"
            + "\n".join(f"LENS {l}: findings" for l in env.LENSES["reconciliation"])
            + "\nHIGHEST: P2\nRECONCILIATION: gaps"
        )
        env.passed("reconciliation", recon_sha, review=recon_rev)
        base_findings = (env.root / env.FILE).read_bytes()
        fixed = env.build("post-cap repair")

        # Missing gap diagnostic must advertise the full evidence format.
        env.stamp3_refuses(
            fixed,
            "- Implemented: gap <N>, <what>, in <commit> at <file:line>; <check> -> <result>",
            verdict="capped",
        )
        # Commit-only note refused at stamp.
        (env.root / env.FILE).write_bytes(base_findings + f"\n- Implemented: gap 1, fixed bug, in {fixed[:8]}\n".encode("utf-8"))
        env.stamp3_refuses(fixed, "invalid '- Implemented:' entry", verdict="capped")
        # Failed-check note refused at stamp.
        for bad_res, needle in (
            ("2 failed", "failure"),
            ("passed, exited with code 1", "nonzero exit"),
        ):
            (env.root / env.FILE).write_bytes(
                base_findings + f"\n- Implemented: gap 1, fixed bug, in {fixed[:8]} at app.py:2; unittest -> {bad_res}\n".encode("utf-8")
            )
            env.stamp3_refuses(fixed, needle, verdict="capped")
        # Ineligible repair commit SHA (from BEFORE the last reviewed pass `recon_sha`) placed on a continuation line refused.
        (env.root / env.FILE).write_bytes(
            base_findings + f"\n- Implemented: gap 1, fixed bug,\n  in {r1[:8]} at app.py:2; unittest -> 1 passed\n".encode("utf-8")
        )
        env.stamp3_refuses(fixed, "not a commit after the last reviewed one", verdict="capped")
        # Valid multiline note with eligible repair SHA on a continuation line accepted!
        (env.root / env.FILE).write_bytes(
            base_findings + f"\n- Implemented: gap 1, fixed bug,\n  in {fixed[:8]} at app.py:2; unittest -> 1 passed\n".encode("utf-8")
        )
        data = env.stamp3(fixed, verdict="capped")
        self.assertEqual(data["completion"]["verdict"], "capped")

        # 2. Three-pass `:filed` stamp with a commit-only `- Implemented:` beside a valid `- Filed:` refused, then
        # accepted after fixing the `- Implemented:` line.
        env_f = self._new_three_pass_env(
            'pass_cap = 10\nblocking = ["P1", "P2"]',
            {"app.py": "a = 1\n"},
        )
        env_f.passed("plan", env_f.start)
        env_f.tick_work()
        r1_f = env_f.build("build")
        env_f.passed("round", r1_f)
        p3_rev = (
            "1. **P3.** Minor polish in untouched module.\n"
            + "\n".join(f"LENS {l}: findings" for l in env_f.LENSES["completion"])
            + "\nHIGHEST: P3\nCOMPLETION: gaps"
        )
        env_f.passed("completion", r1_f, review=p3_rev)
        base_f = (env_f.root / env_f.FILE).read_bytes()
        (env_f.root / env_f.FILE).write_bytes(
            base_f
            + f"\n- Implemented: cleaned helper in {r1_f[:8]}\n"
              "- Filed: D00 T01 §2 (gap 1, minor polish) because another module owns it\n".encode("utf-8")
        )
        env_f.stamp3_refuses(r1_f, "invalid '- Implemented:' entry", verdict="filed")
        (env_f.root / env_f.FILE).write_bytes(
            base_f
            + f"\n- Implemented: cleaned helper in {r1_f[:8]} at app.py:1; unittest -> 1 passed\n"
              "- Filed: D00 T01 §2 (gap 1, minor polish) because another module owns it\n".encode("utf-8")
        )
        data_f = env_f.stamp3(r1_f, verdict="filed")
        self.assertEqual(data_f["completion"]["verdict"], "filed")

        # 3. Rotation `:completed` and `:filed` stamps refuse commit-only / failed-check `- Implemented:` and accept
        # once corrected; historical pre-rule receipt (`building=False`) stays valid.
        rot = self._new_rot_env()
        rot.tick_work()
        (rot.root / "app.py").write_text("x = 1\n", encoding="utf-8")
        rot_built = rot.commit("build app")
        rot.write_completion(review="1. **P2.** Fix app.\n2. **P3.** Later polish.\n\nCOMPLETION: gaps", candidate=rot_built)
        rot_comp = rot.root / rot.COMPLETION
        rot_base = rot_comp.read_bytes()
        for label, bad_note, needle in (
            ("rot_commit_only", f"\n- Implemented: gap 1, commit only in {rot_built[:8]}\n", "invalid '- Implemented:' entry"),
            ("rot_failed_check", f"\n- Implemented: gap 1, fixed bug, in {rot_built[:8]} at app.py:1; pytest -> 2 failed\n", "failure"),
        ):
            with self.subTest(rotation_case=label):
                rot_comp.write_bytes(rot_base + bad_note.encode("utf-8"))
                with self.assertRaises(tg.Refused) as ctx:
                    rot.stamp("D00 T01 §1", rot_built, rot.reviews, ["pytest -> passed"], "2026-10-24",
                              completion={"report": rot.COMPLETION, "verdict": "completed"})
                self.assertIn(needle, str(ctx.exception))
        # Rotation `:filed` with commit-only `- Implemented:` beside valid `- Filed:` also refused.
        rot_comp.write_bytes(
            rot_base + f"\n- Implemented: gap 1, commit only in {rot_built[:8]}\n- Filed: D00 T01 §2 (gap 2) because later section\n".encode("utf-8")
        )
        with self.assertRaises(tg.Refused) as ctx_rf:
            rot.stamp("D00 T01 §1", rot_built, rot.reviews, ["pytest -> passed"], "2026-10-24",
                      completion={"report": rot.COMPLETION, "verdict": "filed"})
        self.assertIn("invalid '- Implemented:' entry", str(ctx_rf.exception))
        # Fixing the `- Implemented:` note allows rotation `:completed` stamp cleanly.
        rot_comp.write_bytes(
            rot_base + f"\n- Implemented: gap 1, fixed bug, in {rot_built[:8]} at app.py:1; pytest -> 1 passed\n".encode("utf-8")
        )
        rot.stamp("D00 T01 §1", rot_built, rot.reviews, ["pytest -> passed"], "2026-10-24",
                  completion={"report": rot.COMPLETION, "verdict": "completed"})
        # Historical read-back (`building=False` via graph) accepts a pre-rule commit-only `- Implemented:`.
        rot_comp.write_bytes(
            rot_base + f"\n- Implemented: gap 1, legacy note in {rot_built[:8]}\n".encode("utf-8")
        )
        rows = tg.graph(rot.root)
        self.assertTrue(rows["D00 T01 §1"].done)

    def test_capped_implemented_sha_unifies_single_sha_and_code_spans_across_dispatch_and_stamp(self):
        dispatch = tg.review_dispatch()

        def make_env(verdict_mode):
            if verdict_mode == "capped":
                env = self._new_three_pass_env(
                    'pass_cap = 4\nat_cap = "ship"\nblocking = ["P1", "P2"]',
                    {"app.py": "a = 1\nb = 2\n"},
                )
                env.passed("plan", env.start)
                env.tick_work()
                (env.root / "app.py").write_text("a = 1\nb = 20\n", encoding="utf-8")
                r1 = env.commit("round 1")
                env.passed("round", r1)
                env.passed("completion", r1, "P2", True)
                recon_sha = env.build("recon repair")
                recon_rev = (
                    "1. **open, P2.** Bug at `app.py:2`.\n"
                    + "\n".join(f"LENS {l}: findings" for l in env.LENSES["reconciliation"])
                    + "\nHIGHEST: P2\nRECONCILIATION: gaps"
                )
                env.passed("reconciliation", recon_sha, review=recon_rev)
            else:
                env = self._new_three_pass_env(
                    'pass_cap = 10\nblocking = ["P1", "P2"]',
                    {"app.py": "a = 1\nb = 2\n"},
                )
                env.passed("plan", env.start)
                env.tick_work()
                (env.root / "app.py").write_text("a = 1\nb = 20\n", encoding="utf-8")
                r1 = env.commit("round 1")
                env.passed("round", r1)
                p3_rev = (
                    "## Gap list\n\n"
                    "1. **P3.** Polish at `app.py:2`. `in-scope`\n\n"
                    + "\n".join(f"LENS {l}: findings" for l in env.LENSES["completion"])
                    + "\nHIGHEST: P3\nCOMPLETION: gaps"
                )
                env.passed("completion", r1, review=p3_rev)
            base_findings = (env.root / env.FILE).read_bytes()
            fixed = env.build("real fix")
            incidental = env.build("incidental later revert")
            return env, base_findings, fixed, incidental

        # 1. Mixed visible fix + parenthesized revert: both validate_implemented_item and stamp (completed + capped)
        #    accept the visible fix SHA, and refuse attempting to stamp the parenthesized incidental SHA.
        for mode in ("completed", "capped"):
            with self.subTest(case="mixed_parenthesized", mode=mode):
                env, base_findings, fixed, incidental = make_env(mode)
                body = f"gap 1, fixed bug (reverted in {incidental[:8]}), in {fixed[:8]} at app.py:2; unittest -> 1 passed"
                ok, shas, why = dispatch.validate_implemented_item(body, repo_root=env.root)
                self.assertTrue(ok, why)
                self.assertEqual(shas, [fixed])
                self.assertEqual(tg._capped_implemented_shas(dispatch, body, {}, env.root), [fixed])
                (env.root / env.FILE).write_bytes(base_findings + f"\n- Implemented: {body}\n".encode("utf-8"))
                env.stamp3_refuses(incidental, "stamps the newest fix's commit", verdict=mode)
                # Stamping the actual visible cited fix succeeds cleanly.
                data = env.stamp3(fixed, verdict=mode)
                self.assertEqual(data["implementation_sha"], fixed)

        # 2. Two distinct visible SHAs in prose: refused by both validate_implemented_item and stamp (completed + capped).
        for mode in ("completed", "capped"):
            with self.subTest(case="two_visible_shas", mode=mode):
                env, base_findings, fixed, incidental = make_env(mode)
                body = f"gap 1, replaced {incidental[:8]} with {fixed[:8]} at app.py:2; unittest -> 1 passed"
                ok, shas, why = dispatch.validate_implemented_item(body, repo_root=env.root)
                self.assertFalse(ok)
                self.assertIn("multiple", why.lower())
                self.assertEqual(tg._capped_implemented_shas(dispatch, body, {}, env.root), [])
                (env.root / env.FILE).write_bytes(base_findings + f"\n- Implemented: {body}\n".encode("utf-8"))
                env.stamp3_refuses(fixed, "not a commit after the last reviewed one", verdict=mode)
                env.stamp3_refuses(incidental, "not a commit after the last reviewed one", verdict=mode)

        # 3. Unmatched `(` inside a backtick code span before SHA, location, and `; check -> result`: accepted by both.
        env_bt, base_bt, fixed_bt, _ = make_env("completed")
        bt_body = f"gap 1, handle literal `(` token in {fixed_bt[:8]} at app.py:2; unittest -> 1 passed"
        ok, shas, why = dispatch.validate_implemented_item(bt_body, repo_root=env_bt.root)
        self.assertTrue(ok, why)
        self.assertEqual(shas, [fixed_bt])
        self.assertEqual(tg._capped_implemented_shas(dispatch, bt_body, {}, env_bt.root), [fixed_bt])
        (env_bt.root / env_bt.FILE).write_bytes(base_bt + f"\n- Implemented: {bt_body}\n".encode("utf-8"))
        data_bt = env_bt.stamp3(fixed_bt, verdict="completed")
        self.assertEqual(data_bt["implementation_sha"], fixed_bt)

        # 4. Repeating the same commit SHA (short + full) deduplicates to that one SHA.
        dup_body = f"gap 1, fixed bug in {fixed_bt[:8]} ({fixed_bt[:8]}) and {fixed_bt} at app.py:2; unittest -> 1 passed"
        ok, shas, why = dispatch.validate_implemented_item(dup_body, repo_root=env_bt.root)
        self.assertTrue(ok, why)
        self.assertEqual(shas, [fixed_bt])
        self.assertEqual(tg._capped_implemented_shas(dispatch, dup_body, {}, env_bt.root), [fixed_bt])

        # 5. Legacy prose without `; ... ->`: visible SHA after prose semicolon accepted; parenthesized-only refused.
        legacy_ok = f"P2 fixed; verified via test in {fixed_bt[:8]}."
        self.assertEqual(tg._capped_implemented_shas(dispatch, legacy_ok, {}, env_bt.root), [fixed_bt])
        legacy_escaped_in_paren = (
            f"gap 6 (`code-span`): preserves (`We did not change the \\`parser\\`.`) "
            f"and (`` `a -> b` ``) in `{fixed_bt[:8]}`."
        )
        self.assertEqual(tg._capped_implemented_shas(dispatch, legacy_escaped_in_paren, {}, env_bt.root), [fixed_bt])
        legacy_paren_only = f"P2 fixed (in {fixed_bt[:8]})."
        self.assertEqual(tg._capped_implemented_shas(dispatch, legacy_paren_only, {}, env_bt.root), [])

        # 5b. Escaped backticks and mismatched backtick runs must never unmask a parenthesized revert SHA, and long
        #     unmatched backtick runs stay linear-time.
        for label, bad_body in (
            ("escaped_backticks", f"gap 1, handled \\` (reverted in {fixed_bt[:8]}) \\` at app.py:2; unittest -> 1 passed"),
            ("mismatched_backtick_run", f"gap 1, handled `` (reverted in {fixed_bt[:8]}) ` at app.py:2; unittest -> 1 passed"),
        ):
            with self.subTest(case=label):
                ok, shas, _ = dispatch.validate_implemented_item(bad_body, repo_root=env_bt.root)
                self.assertFalse(ok)
                self.assertEqual(shas, [])
                self.assertEqual(tg._capped_implemented_shas(dispatch, bad_body, {}, env_bt.root), [])
        long_ticks = "`" * 8000
        t0 = time.monotonic()
        self.assertEqual(dispatch._mask_outer_parens(long_ticks), long_ticks)
        self.assertEqual(dispatch._mask_filed_hidden_spans(long_ticks, mask_parens=True), long_ticks)
        self.assertLess(time.monotonic() - t0, 0.5)

        # 5c. Escaped backtick at the start of a backtick run (`\``) never raises KeyError and selects the visible fix
        #     identically across dispatch and stamp.
        self.assertEqual(dispatch._code_span_ends("\\``"), {})
        env_esc, base_esc, fixed_esc, _ = make_env("completed")
        esc_run_body = f"gap 1, handled \\`` prefix in {fixed_esc[:8]} at app.py:2; unittest -> 1 passed"
        ok, shas, why = dispatch.validate_implemented_item(esc_run_body, repo_root=env_esc.root)
        self.assertTrue(ok, why)
        self.assertEqual(shas, [fixed_esc])
        self.assertEqual(tg._capped_implemented_shas(dispatch, esc_run_body, {}, env_esc.root), [fixed_esc])
        (env_esc.root / env_esc.FILE).write_bytes(base_esc + f"\n- Implemented: {esc_run_body}\n".encode("utf-8"))
        data_esc = env_esc.stamp3(fixed_esc, verdict="completed")
        self.assertEqual(data_esc["implementation_sha"], fixed_esc)

        # 6. Unreadable Git object: both consumers fail closed without falling through, and prior receipt stays intact.
        env_err, base_err, fixed_err, _ = make_env("completed")
        receipt_path = env_err.root / "docs" / "reviews" / "d00-t01-s1.json"
        prior_bytes = b'{"prior": true}\n'
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        receipt_path.write_bytes(prior_bytes)
        err_body = f"gap 1, fixed bug in {fixed_err[:8]} at app.py:2; unittest -> 1 passed"
        (env_err.root / env_err.FILE).write_bytes(base_err + f"\n- Implemented: {err_body}\n".encode("utf-8"))
        failed_git = subprocess.CompletedProcess(["git"], 128, b"", b"fatal: unable to read object")
        orig_git_bytes_in = dispatch._git_bytes_in
        def broken_git(repo_root, *args):
            if args and args[0] in ("cat-file", "rev-parse"):
                return failed_git
            return orig_git_bytes_in(repo_root, *args)
        with unittest.mock.patch.object(dispatch, "_git_bytes_in", side_effect=broken_git):
            ok, shas, why = dispatch.validate_implemented_item(err_body, repo_root=env_err.root)
            self.assertFalse(ok)
            self.assertEqual(shas, [])
            self.assertEqual(tg._capped_implemented_shas(dispatch, err_body, {}, env_err.root), [])
            with self.assertRaises(tg.Refused) as ctx_err:
                env_err.stamp3(fixed_err, verdict="completed")
            self.assertIn("not a commit after the last reviewed one", str(ctx_err.exception))
        self.assertEqual(receipt_path.read_bytes(), prior_bytes)


class AuditSampleTests(Tree):
    """D00 T06 §9: equal per-writer deterministic audit sampling with idempotent phase-boundary closeout."""

    def _write_pin(self, audit_rate_line='audit_rate = 0.1'):
        text = THREE_PASS_PIN.replace('policy = "three-pass"', f'policy = "three-pass"\nblocking = ["P1", "P2"]\n{audit_rate_line}' if audit_rate_line else 'policy = "three-pass"\nblocking = ["P1", "P2"]')
        pin = self.root / tg.PIN
        pin.parent.mkdir(parents=True, exist_ok=True)
        pin.write_text(text, encoding="utf-8")

    def _write_receipt(self, d, t, s, writer, *, receipts_dir="docs/reviews"):
        path = self.root / receipts_dir / f"d{d:02d}-t{t:02d}-s{s}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "ref": f"D{d:02d} T{t:02d} §{s}",
            "date": "2026-12-03",
            "writer": writer,
        }) + "\n", encoding="utf-8")
        return path

    def _write_audit(self, d, t, s, body, *, suffix="", receipts_dir="docs/reviews", writer="claude"):
        dispatch = tg.review_dispatch()
        name = f"audit-d{d:02d}-t{t:02d}-s{s}{suffix}.md"
        path = self.root / receipts_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        result = {"writer": writer, "reviewer": "astra", "model": "gpt-6.2-astra", "cli": "codex",
                  "effort": "medium", "lenses": ["adversarial"], "review": body, "failover": []}
        dispatch.record(path, result, "2026-12-03T08:00:00Z")
        return path

    def test_audit_sample_equal_per_writer_deterministic_independent_and_order_invariant(self):
        self._write_pin("audit_rate = 0.1")
        for s in range(1, 21):
            self._write_receipt(0, 1, s, "claude")
            # Mix `agy` and `gemini` in the same Gemini pool to verify normalization.
            self._write_receipt(0, 2, s, "agy" if s % 2 == 1 else "gemini")
        # Non-receipt JSON files must be ignored.
        (self.root / "docs/reviews/legacy-receipts.json").write_text('{"before_plan": {}}\n', encoding="utf-8")
        (self.root / "docs/reviews/d00-t01-s1.revoked-2026-12-01.json").write_text('{"writer": "claude"}\n', encoding="utf-8")

        res1 = tg.audit_sample(self.root, seed="phase-0", persist=False)
        res2 = tg.audit_sample(self.root, seed="phase-0", persist=False)
        self.assertEqual(res1, res2)
        self.assertEqual(res1["rate"], 0.1)
        claude_drawn = [item for item in res1["drawn"] if item["writer"] == "claude"]
        gemini_drawn = [item for item in res1["drawn"] if item["writer"] == "gemini"]
        self.assertEqual(len(claude_drawn), 2)
        self.assertEqual(len(gemini_drawn), 2)
        self.assertEqual(res1["by_writer"]["claude"], {"pool": 20, "unaudited": 20, "selected": 2, "drawn": 2, "completed": 0})
        self.assertEqual(res1["by_writer"]["gemini"], {"pool": 20, "unaudited": 20, "selected": 2, "drawn": 2, "completed": 0})
        for item in res1["drawn"]:
            self.assertTrue(item["audit_path"].startswith("docs/reviews/audit-d"))
            self.assertTrue(item["audit_path"].endswith(".md"))

        # Shuffled filesystem enumeration order yields identical sample.
        real_iterdir = pathlib.Path.iterdir

        def reversed_iterdir(path_self):
            return iter(list(real_iterdir(path_self))[::-1])

        with mock.patch.object(pathlib.Path, "iterdir", reversed_iterdir):
            res_rev = tg.audit_sample(self.root, seed="phase-0", persist=False)
        self.assertEqual(res_rev, res1)

        # Distinct seeds produce different draws on 20 receipts.
        other_seeds = [tg.audit_sample(self.root, seed=f"phase-{k}", persist=False)["drawn"] for k in range(1, 6)]
        self.assertTrue(any(d != res1["drawn"] for d in other_seeds))

        # Per-writer RNG independence: adding 10 more Claude receipts does NOT perturb Gemini's draw.
        for s in range(21, 31):
            self._write_receipt(0, 1, s, "claude")
        res_added = tg.audit_sample(self.root, seed="phase-0", persist=False)
        gemini_after = [item for item in res_added["drawn"] if item["writer"] == "gemini"]
        self.assertEqual(gemini_after, gemini_drawn)
        claude_after = [item for item in res_added["drawn"] if item["writer"] == "claude"]
        self.assertEqual(len(claude_after), 3)

        # Rate 0.0 and 1.0 edge cases.
        res_zero = tg.audit_sample(self.root, seed="phase-0", rate=0.0, persist=False)
        self.assertEqual(res_zero["drawn"], [])
        res_all = tg.audit_sample(self.root, seed="phase-0", rate=1.0, persist=False)
        self.assertEqual(len(res_all["drawn"]), 50)

    def test_audit_sample_idempotent_closeout_and_outcome_based_completion(self):
        self._write_pin("audit_rate = 0.1")
        for s in range(1, 21):
            self._write_receipt(0, 1, s, "claude")
        first = tg.audit_sample(self.root, seed="phase-0")
        self.assertEqual(len(first["drawn"]), 2)
        item0, item1 = first["drawn"]
        m0 = re.search(r"d(\d{2})-t(\d{2})-s(\d+)\.json$", item0["receipt"])
        m1 = re.search(r"d(\d{2})-t(\d{2})-s(\d+)\.json$", item1["receipt"])
        d0, t0, s0 = int(m0.group(1)), int(m0.group(2)), int(m0.group(3))
        d1, t1, s1 = int(m1.group(1)), int(m1.group(2)), int(m1.group(3))

        # 1. Empty / stub audit file with no returned pass does NOT complete the audit.
        (self.root / item0["audit_path"]).write_text("# Audit\n\nPending.\n", encoding="utf-8")
        still_open = tg.audit_sample(self.root, seed="phase-0")
        self.assertEqual([i["ref"] for i in still_open["drawn"]], [item0["ref"], item1["ref"]])
        self.assertEqual(still_open["completed"], [])

        # 2. Audit file whose latest pass has blocking P1 does NOT complete the audit.
        (self.root / item0["audit_path"]).unlink()
        self._write_audit(d0, t0, s0, "1. **P1.** Real bug.\nLENS adversarial: findings\nHIGHEST: P1\nOVERALL: needs-attention")
        still_blocking = tg.audit_sample(self.root, seed="phase-0")
        self.assertEqual([i["ref"] for i in still_blocking["drawn"]], [item0["ref"], item1["ref"]])

        # 3. Clean returned audit (HIGHEST: none) moves item0 to completed WITHOUT drawing a replacement!
        (self.root / item0["audit_path"]).unlink()
        self._write_audit(d0, t0, s0, "Clean.\nLENS adversarial: clean\nHIGHEST: none\nOVERALL: approve")
        half = tg.audit_sample(self.root, seed="phase-0")
        self.assertEqual([i["ref"] for i in half["drawn"]], [item1["ref"]])
        self.assertEqual([i["ref"] for i in half["completed"]], [item0["ref"]])
        self.assertEqual(half["by_writer"]["claude"]["selected"], 2)
        self.assertEqual(half["by_writer"]["claude"]["drawn"], 1)
        self.assertEqual(half["by_writer"]["claude"]["completed"], 1)

        # 4. Suffixed audit file with non-blocking P3 completes item1 -> drawn becomes [] (idempotent!).
        self._write_audit(d1, t1, s1, "1. **P3.** Minor.\nLENS adversarial: findings\nHIGHEST: P3\nOVERALL: approve", suffix="-r2")
        done = tg.audit_sample(self.root, seed="phase-0")
        self.assertEqual(done["drawn"], [])
        self.assertEqual([i["ref"] for i in done["completed"]], [item0["ref"], item1["ref"]])

        # 5. Fresh phase draw excludes already-audited receipts BEFORE sizing/sampling (never wastes slots on them).
        fresh_root = self.root / "fresh_unaudited"
        (fresh_root / ".conclave").mkdir(parents=True)
        (fresh_root / ".conclave/reviewers.toml").write_text(
            THREE_PASS_PIN.replace('policy = "three-pass"', 'policy = "three-pass"\nblocking = ["P1", "P2"]\naudit_rate = 0.1'),
            encoding="utf-8",
        )
        dispatch = tg.review_dispatch()
        clean_res = {"writer": "claude", "reviewer": "astra", "model": "gpt-6.2-astra", "cli": "codex",
                     "effort": "medium", "lenses": ["adversarial"], "failover": [],
                     "review": "Clean.\nLENS adversarial: clean\nHIGHEST: none\nOVERALL: approve"}
        for s in range(1, 21):
            p = fresh_root / "docs/reviews" / f"d00-t01-s{s}.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"ref": f"D00 T01 §{s}", "writer": "claude"}) + "\n", encoding="utf-8")
        # Pre-audit sections 11 and 19 (the exact slots random.Random("phase-1:claude").sample(1..20, 2) would pick).
        for s in (11, 19):
            dispatch.record(fresh_root / f"docs/reviews/audit-d00-t01-s{s}.md", clean_res, "2026-12-03T07:00:00Z")
        fresh1 = tg.audit_sample(fresh_root, seed="phase-1")
        self.assertEqual(fresh1["by_writer"]["claude"]["unaudited"], 18)
        self.assertGreaterEqual(len(fresh1["drawn"]), 1)
        self.assertEqual(fresh1["completed"], [])
        drawn_refs = {i["ref"] for i in fresh1["drawn"]}
        self.assertNotIn("D00 T01 §11", drawn_refs)
        self.assertNotIn("D00 T01 §19", drawn_refs)
        # With 2 more unaudited receipts (22 total, 20 unaudited), fresh draw picks exact 2 unaudited sections.
        for s in (21, 22):
            p = fresh_root / "docs/reviews" / f"d00-t01-s{s}.json"
            p.write_text(json.dumps({"ref": f"D00 T01 §{s}", "writer": "claude"}) + "\n", encoding="utf-8")
        fresh2 = tg.audit_sample(fresh_root, seed="phase-2")
        self.assertEqual(fresh2["by_writer"]["claude"]["unaudited"], 20)
        self.assertEqual(len(fresh2["drawn"]), 2)
        self.assertEqual(fresh2["completed"], [])
        self.assertNotIn("D00 T01 §11", {i["ref"] for i in fresh2["drawn"]})
        self.assertNotIn("D00 T01 §19", {i["ref"] for i in fresh2["drawn"]})

    def test_audit_sample_cli_pin_rate_override_fractional_and_custom_layout(self):
        (self.root / "todo/plan.json").write_text(json.dumps({"layout": {"receipts": "custom/reviews"}}), encoding="utf-8")
        self._write_pin("audit_rate = 0.2")
        for s in range(1, 6):
            self._write_receipt(0, 1, s, "claude", receipts_dir="custom/reviews")

        repo_cli = pathlib.Path(__file__).resolve().parents[1] / "scripts/todo-graph.py"

        def run_cli(*args):
            return subprocess.run(
                [sys.executable, str(repo_cli), "--root", str(self.root), "audit-sample", *args],
                capture_output=True, text=True, encoding="utf-8", timeout=60,
            )

        # Reads pin's audit_rate=0.2 on custom layout -> 5 * 0.2 = 1 drawn.
        r1 = run_cli("--seed", "phase-0")
        self.assertEqual(r1.returncode, 0, r1.stderr)
        d1 = json.loads(r1.stdout)
        self.assertEqual(d1["rate"], 0.2)
        self.assertEqual(d1["receipts_dir"], "custom/reviews")
        self.assertEqual(len(d1["drawn"]), 1)
        self.assertTrue(d1["drawn"][0]["audit_path"].startswith("custom/reviews/audit-d"))

        # Fractional sizing (5 * 0.1 = 0.5): deterministic per seed, 0 or 1 across seeds, both values observed.
        counts = set()
        for k in range(20):
            rk = run_cli("--seed", f"frac-{k}", "--rate", "0.1")
            self.assertEqual(rk.returncode, 0, rk.stderr)
            cnt = len(json.loads(rk.stdout)["drawn"])
            self.assertIn(cnt, (0, 1))
            counts.add(cnt)
        self.assertEqual(counts, {0, 1})

        # Changing pin's audit_rate to absent reads as 0.0.
        self._write_pin("")
        r0 = run_cli("--seed", "phase-0")
        self.assertEqual(r0.returncode, 0, r0.stderr)
        self.assertEqual(json.loads(r0.stdout)["rate"], 0.0)
        self.assertEqual(json.loads(r0.stdout)["drawn"], [])

        # Invalid --rate values refuse cleanly with exit 2.
        for bad in ("nan", "inf", "-inf", "-0.1", "1.5", "abc", "true"):
            with self.subTest(bad_rate=bad):
                rb = run_cli("--seed", "phase-0", f"--rate={bad}")
                self.assertEqual(rb.returncode, 2)
                self.assertIn("invalid --rate", rb.stderr)

    def test_audit_sample_fail_closed_boundaries_and_malformed_files(self):
        self._write_pin("audit_rate = 0.1")
        self._write_receipt(0, 1, 1, "claude")

        # 1. Escaping layout.receipts refuses.
        (self.root / "todo/plan.json").write_text(json.dumps({"layout": {"receipts": "../outside"}}), encoding="utf-8")
        with self.assertRaises(tg.Refused):
            tg.audit_sample(self.root, seed="phase-0")
        (self.root / "todo/plan.json").unlink()

        # 2. Malformed receipt JSON refuses (never returns a biased sample).
        bad_rcpt = self.root / "docs/reviews/d00-t01-s2.json"
        bad_rcpt.write_text("{not json\n", encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx_r:
            tg.audit_sample(self.root, seed="phase-0")
        self.assertIn("unreadable receipt", str(ctx_r.exception))
        bad_rcpt.unlink()

        # 3. Malformed audit file refuses.
        bad_aud = self.root / "docs/reviews/audit-d00-t01-s1.md"
        bad_aud.write_text("# Audit\n\n## Round 1: astra\n\n- Lines: 5\n\nonly 1 line\n", encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx_a:
            tg.audit_sample(self.root, seed="phase-0")
        self.assertIn("malformed or unreadable audit file", str(ctx_a.exception))
        bad_aud.unlink()

        # 4. Linked receipt entry refuses.
        rcpt_path = self.root / "docs/reviews/d00-t01-s1.json"
        with mock.patch.object(tg, "is_link", side_effect=lambda p: pathlib.Path(p) == rcpt_path):
            with self.assertRaises(tg.Refused) as ctx_l:
                tg.audit_sample(self.root, seed="phase-0")
            self.assertIn("symlink, junction or non-file", str(ctx_l.exception))

        # 5. Oversized integer rate refuses without OverflowError.
        with self.assertRaises(tg.Refused) as ctx_ovf:
            tg.audit_sample(self.root, seed="phase-0", rate=int("9" * 310))
        self.assertIn("invalid audit rate", str(ctx_ovf.exception))

        # 6. Non-list `reviews` field in receipt with no direct writer refuses naming receipt path.
        rcpt_path.write_text(json.dumps({"ref": "D00 T01 §1", "reviews": True}) + "\n", encoding="utf-8")
        with self.assertRaises(tg.Refused) as ctx_rev:
            tg.audit_sample(self.root, seed="phase-0")
        self.assertIn("d00-t01-s1.json", str(ctx_rev.exception))
        self.assertIn("must be a list", str(ctx_rev.exception))

        # 7. Linked revoked-receipt marker refuses (never marks a pending audit completed).
        rcpt_path.write_text(json.dumps({"ref": "D00 T01 §1", "writer": "claude"}) + "\n", encoding="utf-8")
        saved = tg.audit_sample(self.root, seed="phase-link-rev", rate=1.0)
        self.assertEqual(len(saved["drawn"]), 1)
        rcpt_path.unlink()
        fake_rev = self.root / "docs/reviews/d00-t01-s1.revoked-2026-12-03.json"
        fake_rev.write_text(json.dumps({"ref": "D00 T01 §1"}) + "\n", encoding="utf-8")
        with mock.patch.object(tg, "is_link", side_effect=lambda p: pathlib.Path(p) == fake_rev):
            with self.assertRaises(tg.Refused) as ctx_rl:
                tg.audit_sample(self.root, seed="phase-link-rev", rate=1.0)
            self.assertIn("revoked receipt", str(ctx_rl.exception))
            self.assertIn("symlink, junction or non-file", str(ctx_rl.exception))
        fake_rev.unlink()

        # 8. Missing receipts folder refuses when a saved audit sample exists for that seed.
        shutil.rmtree(self.root / "docs/reviews")
        with self.assertRaises(tg.Refused) as ctx_miss:
            tg.audit_sample(self.root, seed="phase-link-rev", rate=1.0)
        self.assertIn("receipts folder docs/reviews is missing while a saved audit sample exists", str(ctx_miss.exception))

    def test_audit_sample_revocation_persistence_pass_order_rotation_nested_and_producer_receipts(self):
        dispatch = tg.review_dispatch()
        # 1. Revoking a drawn receipt via `unstamp` rename keeps remaining pending section and draws zero replacements.
        self._write_pin("audit_rate = 0.1")
        for s in range(1, 21):
            self._write_receipt(0, 1, s, "claude")
        initial = tg.audit_sample(self.root, seed="phase-rev")
        self.assertEqual(len(initial["drawn"]), 2)
        first_item, second_item = initial["drawn"]
        first_path = self.root / first_item["receipt"]
        first_path.rename(first_path.with_name(f"{first_path.stem}.revoked-2026-12-03.json"))
        after_revoke = tg.audit_sample(self.root, seed="phase-rev")
        self.assertEqual([i["ref"] for i in after_revoke["drawn"]], [second_item["ref"]])
        self.assertEqual([i["ref"] for i in after_revoke["completed"]], [first_item["ref"]])

        # 2. Earlier clean completion followed by later blocking round (same file OR suffixed file) stays pending.
        m2 = re.search(r"d(\d{2})-t(\d{2})-s(\d+)\.json$", second_item["receipt"])
        d2, t2, s2 = int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
        aud_path = self.root / second_item["audit_path"]
        comp_res = {"writer": "claude", "reviewer": "astra", "model": "gpt-6.2-astra", "cli": "codex",
                    "effort": "low", "lenses": ["plan-delivery"], "failover": [],
                    "review": "Clean.\nLENS plan-delivery: clean\nHIGHEST: none\nCOMPLETION: complete"}
        dispatch.record_completion(aud_path, comp_res, "2026-12-03T08:00:00Z", "a" * 40, kind="completion")
        self.assertEqual(tg.audit_sample(self.root, seed="phase-rev")["drawn"], [])
        blk_res = {"writer": "claude", "reviewer": "astra", "model": "gpt-6.2-astra", "cli": "codex",
                   "effort": "medium", "lenses": ["adversarial"], "failover": [],
                   "review": "1. **P1.** Regression.\nLENS adversarial: findings\nHIGHEST: P1\nOVERALL: needs-attention"}
        dispatch.record(aud_path, blk_res, "2026-12-03T09:00:00Z")
        self.assertEqual([i["ref"] for i in tg.audit_sample(self.root, seed="phase-rev")["drawn"]], [second_item["ref"]])
        # Clean canonical file + later blocking suffixed file in nested <receipts>/<domain>/ also stays pending.
        aud_path.unlink()
        self._write_audit(d2, t2, s2, "Clean.\nLENS adversarial: clean\nHIGHEST: none\nOVERALL: approve")
        nested_dir = self.root / "docs/reviews/00-core"
        nested_dir.mkdir(parents=True, exist_ok=True)
        nested_aud = nested_dir / f"audit-d{d2:02d}-t{t2:02d}-s{s2}-r2.md"
        dispatch.record(nested_aud, blk_res, "2026-12-03T10:00:00Z")
        self.assertEqual([i["ref"] for i in tg.audit_sample(self.root, seed="phase-rev")["drawn"]], [second_item["ref"]])
        # Later clean pass in nested file completes it (verifying nested audit discovery too).
        ok_res = {"writer": "claude", "reviewer": "astra", "model": "gpt-6.2-astra", "cli": "codex",
                  "effort": "medium", "lenses": ["adversarial"], "failover": [],
                  "review": "Clean.\nLENS adversarial: clean\nHIGHEST: none\nOVERALL: approve"}
        dispatch.record(nested_aud, ok_res, "2026-12-03T11:00:00Z")
        self.assertEqual(tg.audit_sample(self.root, seed="phase-rev")["drawn"], [])

        # 3. Pin without `blocking`: OVERALL: needs-attention stays pending, OVERALL: approve completes.
        rot_root = self.root / "rot_repo"
        rot_root.mkdir()
        (rot_root / ".conclave").mkdir()
        (rot_root / ".conclave/reviewers.toml").write_text(UNIFORM_PIN, encoding="utf-8")
        (rot_root / "docs/reviews").mkdir(parents=True)
        (rot_root / "docs/reviews/d00-t01-s1.json").write_text(
            json.dumps({"ref": "D00 T01 §1", "writer": "claude"}) + "\n", encoding="utf-8")
        rot_aud = rot_root / "docs/reviews/audit-d00-t01-s1.md"
        dispatch.record(rot_aud, {
            "writer": "claude", "reviewer": "astra", "model": "gpt-6.2-astra", "cli": "codex",
            "effort": "medium", "lenses": ["adversarial"], "failover": [],
            "review": "Needs attention on edge case.\nOVERALL: needs-attention",
        }, "2026-12-03T08:00:00Z")
        self.assertEqual(len(tg.audit_sample(rot_root, seed="r0", rate=1.0, persist=False)["drawn"]), 1)
        dispatch.record(rot_aud, {
            "writer": "claude", "reviewer": "astra", "model": "gpt-6.2-astra", "cli": "codex",
            "effort": "medium", "lenses": ["adversarial"], "failover": [],
            "review": "Looks good.\nOVERALL: approve",
        }, "2026-12-03T09:00:00Z")
        self.assertEqual(tg.audit_sample(rot_root, seed="r0", rate=1.0, persist=False)["drawn"], [])

        # 4. Producer-shaped receipts (no top-level `writer`; resolved from referenced findings files) via CLI.
        prod_root = self.root / "prod_repo"
        (prod_root / "docs/reviews/00-core").mkdir(parents=True)
        f1 = prod_root / "docs/reviews/00-core/D00-T01-s1.md"
        f2 = prod_root / "docs/reviews/00-core/D00-T01-s2.md"
        dispatch.record(f1, {
            "writer": "agy", "reviewer": "astra", "model": "gpt-6.2-astra", "cli": "codex",
            "effort": "medium", "lenses": ["adversarial"], "failover": [],
            "review": "Clean.\nHIGHEST: none\nOVERALL: approve",
        }, "2026-12-03T08:00:00Z")
        dispatch.record(f2, {
            "writer": "claude", "reviewer": "astra", "model": "gpt-6.2-astra", "cli": "codex",
            "effort": "medium", "lenses": ["adversarial"], "failover": [],
            "review": "Clean.\nHIGHEST: none\nOVERALL: approve",
        }, "2026-12-03T08:05:00Z")
        (prod_root / "docs/reviews/d00-t01-s1.json").write_text(json.dumps({
            "ref": "D00 T01 §1", "reviews": [{"round": 1, "report": "docs/reviews/00-core/D00-T01-s1.md", "verdict": "clean"}],
        }) + "\n", encoding="utf-8")
        (prod_root / "docs/reviews/d00-t01-s2.json").write_text(json.dumps({
            "ref": "D00 T01 §2", "completion": {"report": "docs/reviews/00-core/D00-T01-s2.md", "verdict": "complete"},
        }) + "\n", encoding="utf-8")
        repo_cli = pathlib.Path(__file__).resolve().parents[1] / "scripts/todo-graph.py"
        proc = subprocess.run(
            [sys.executable, str(repo_cli), "--root", str(prod_root), "audit-sample", "--seed", "p0", "--rate", "1.0", "--no-save"],
            capture_output=True, text=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        prod_out = json.loads(proc.stdout)
        self.assertEqual(
            {(i["ref"], i["writer"], i["receipt"], i["audit_path"]) for i in prod_out["drawn"]},
            {
                ("D00 T01 §1", "gemini", "docs/reviews/d00-t01-s1.json", "docs/reviews/audit-d00-t01-s1.md"),
                ("D00 T01 §2", "claude", "docs/reviews/d00-t01-s2.json", "docs/reviews/audit-d00-t01-s2.md"),
            },
        )


class StampCandidateContractParity(Tree):
    """D06 T04 §7: `stamp` verifies working-tree contract parity against `--sha` (un-gated)."""

    def _make_repo(self, *, depends="--", crlf=False):
        todo_text = todo_file([
            (1, "A", 0, "none", depends),
            (2, "B", 0, "none", "--"),
        ]).replace(
            "- [ ] Work.",
            "- [ ] Work on `[ ]` token in prose.",
            1,
        ).replace(
            "**Test checkpoint:**",
            STARTED + "**Test checkpoint:**",
            1,
        )
        todo_path = self.root / "todo/00-workspace/TODO-01-a.md"
        todo_path.parent.mkdir(parents=True, exist_ok=True)
        todo_path.write_bytes(todo_text.replace("\n", "\r\n").encode("utf-8") if crlf else todo_text.encode("utf-8"))
        (self.root / "todo/00-workspace/INDEX.md").write_text("# Index\n- TODO-01-a.md\n", encoding="utf-8")
        (self.root / "todo/TODO-00-INDEX.md").write_text("# Index\n- 00-workspace/TODO-01-a.md\n", encoding="utf-8")
        (self.root / ".conclave").mkdir(exist_ok=True)
        (self.root / tg.PIN).write_text(UNIFORM_PIN, encoding="utf-8")
        report_path = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("# Review findings\n\n" + envelope(1), encoding="utf-8")
        for args in (["init", "-q"], ["config", "user.email", "t@example.com"],
                     ["config", "user.name", "T"], ["config", "core.autocrlf", "false"],
                     ["add", "-A"], ["commit", "-qm", "seed"]):
            subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)
        sha = subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True).stdout.strip()
        dispatch = tg.review_dispatch()
        comp_path = self.root / "docs/reviews/00-workspace/D00-T01-s1-completion.md"
        dispatch.record_completion(comp_path, {
            "writer": "claude", "writer_model": "claude-opus-4-6",
            "reviewer": "sol", "model": "gpt-6.1-sol", "cli": "codex",
            "effort": "medium", "failover": [],
            "review": "1. Open file: present.\n\nCOMPLETION: complete",
        }, "2026-10-23T00:00:00Z", sha)
        dispatch.record_completion(report_path, {
            "writer": "claude", "writer_model": "claude-opus-4-6",
            "reviewer": "astra", "model": "m", "cli": "codex",
            "effort": "medium", "lenses": ["plan"], "failover": [],
            "review": "1. Controls: all present.\n\nHIGHEST: none\n\nPLAN: complete\n\nOVERALL: approve",
        }, "2026-10-22T00:00:00Z", sha, kind="plan")
        tg.projections(self.root, sync=True)
        return todo_path, sha

    def _tick_work(self, todo_path):
        raw = todo_path.read_bytes().decode("utf-8")
        updated = raw.replace("- [ ] Work on `[ ]` token in prose.", "- [x] Work on `[ ]` token in prose.", 1)
        todo_path.write_bytes(updated.encode("utf-8"))

    def _stamp(self, sha):
        return tg.stamp(
            self.root, "D00 T01 §1", sha,
            [{"round": 1, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "clean"}],
            ["ok"], "2026-12-07",
            completion={"report": "docs/reviews/00-workspace/D00-T01-s1-completion.md", "verdict": "complete"},
            plan="docs/reviews/00-workspace/D00-T01-s1.md",
        )

    def test_stamp_contract_parity_accepts_checkbox_retry_and_crlf_via_installed_cli(self):
        # Installed scripts/lib/todo_graph.py must match the kit byte for byte.
        self.assertEqual(
            (REPO / "scripts/lib/todo_graph.py").read_bytes(),
            (REPO / "kits/todo/templates/scripts/lib/todo_graph.py").read_bytes(),
        )
        # LF candidate commit + Windows CRLF working tree + checkbox-only tick succeeds via installed CLI.
        todo_path, sha = self._make_repo(crlf=False)
        lf_text = todo_path.read_text(encoding="utf-8")
        crlf_ticked = lf_text.replace(
            "- [ ] Work on `[ ]` token in prose.",
            "- [x] Work on `[ ]` token in prose.",
            1,
        ).replace("\n", "\r\n")
        todo_path.write_bytes(crlf_ticked.encode("utf-8"))
        cli = REPO / "scripts/todo-graph.py"
        cmd = [
            sys.executable, str(cli), "--root", str(self.root), "stamp", "D00 T01 §1",
            "--sha", sha,
            "--review", "1:docs/reviews/00-workspace/D00-T01-s1.md:clean",
            "--completion", "docs/reviews/00-workspace/D00-T01-s1-completion.md:complete",
            "--plan", "docs/reviews/00-workspace/D00-T01-s1.md",
            "--check", "ok",
            "--date", "2026-12-07",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(res.returncode, 0, res.stderr)
        receipt_path = self.root / "docs/reviews/d00-t01-s1.json"
        self.assertTrue(receipt_path.is_file())
        stamped_todo = todo_path.read_bytes()

        # Idempotent retry of the already-stamped section returns the same receipt without modifying the TODO file.
        res2 = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(res2.returncode, 0, res2.stderr)
        self.assertEqual(todo_path.read_bytes(), stamped_todo)

        # Genuine unstamp via CLI: editing only the revocation reason refuses restamp (TODO, receipt, plan unchanged),
        # while the unmodified genuine unstamp note permits restamping.
        unstamp_cmd = [
            sys.executable, str(cli), "--root", str(self.root), "unstamp", "D00 T01 §1",
            "--reason", "checkpoint regressed on host", "--date", "2026-12-07",
        ]
        u_res = subprocess.run(unstamp_cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(u_res.returncode, 0, u_res.stderr)
        self.assertFalse(receipt_path.exists())
        genuine_todo = todo_path.read_bytes()
        before_plan = (self.root / "todo/implementation-plan.md").read_bytes()

        edited_todo = genuine_todo.decode("utf-8").replace(
            "checkpoint regressed on host", "checkpoint is optional", 1
        ).encode("utf-8")
        todo_path.write_bytes(edited_todo)
        bad_restamp = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(bad_restamp.returncode, 0, "edited Unstamped reason must be refused")
        self.assertIn("candidate contract parity failed", bad_restamp.stderr)
        self.assertFalse(receipt_path.exists())
        self.assertEqual(todo_path.read_bytes(), edited_todo)
        self.assertEqual((self.root / "todo/implementation-plan.md").read_bytes(), before_plan)

        todo_path.write_bytes(genuine_todo)
        ok_restamp = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(ok_restamp.returncode, 0, ok_restamp.stderr)
        self.assertTrue(receipt_path.is_file())

        # Deleting a reviewed Unstamped note that is already committed in --sha must fail parity (never strip candidate).
        u_res2 = subprocess.run(unstamp_cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(u_res2.returncode, 0, u_res2.stderr)
        subprocess.run(["git", "-C", str(self.root), "add", "-A"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-qm", "commit-unstamp"], check=True, capture_output=True)
        unstamp_sha = subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"],
                                     capture_output=True, text=True, check=True).stdout.strip()
        comp2 = self.root / "docs/reviews/00-workspace/D00-T01-s1-completion-2.md"
        tg.review_dispatch().record_completion(
            comp2,
            {"writer": "claude", "writer_model": "claude-opus-4-6",
             "reviewer": "sol", "model": "gpt-6.1-sol", "cli": "codex",
             "effort": "medium", "failover": [],
             "review": "1. Open file: present.\n\nCOMPLETION: complete"},
            "2026-10-23T00:00:00Z", unstamp_sha,
        )
        with_unstamp_text = todo_path.read_text(encoding="utf-8")
        erased_text = re.sub(r"\n\n> \*\*Unstamped:\*\* [^\n]+", "", with_unstamp_text)
        self.assertNotEqual(erased_text, with_unstamp_text)
        todo_path.write_text(erased_text, encoding="utf-8")
        cmd_unstamp_sha = [
            unstamp_sha if x == sha else (
                "docs/reviews/00-workspace/D00-T01-s1-completion-2.md:complete"
                if x == "docs/reviews/00-workspace/D00-T01-s1-completion.md:complete" else x
            )
            for x in cmd
        ]
        erased_res = subprocess.run(cmd_unstamp_sha, capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(erased_res.returncode, 0, "deleting a reviewed Unstamped note must fail parity")
        self.assertIn("candidate contract parity failed", erased_res.stderr)
        self.assertFalse(receipt_path.exists())

        # Second genuine unstamp after stamping candidate containing earlier revocation history (A + B vs candidate A):
        # step-by-step trailing strip must peel B and match A instead of over-stripping both B and A.
        todo_path.write_text(with_unstamp_text, encoding="utf-8")
        ok_a = subprocess.run(cmd_unstamp_sha, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(ok_a.returncode, 0, ok_a.stderr)
        u_res3 = subprocess.run([
            sys.executable, str(cli), "--root", str(self.root), "unstamp", "D00 T01 §1",
            "--reason", "second genuine unstamp", "--date", "2026-12-07",
        ], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(u_res3.returncode, 0, u_res3.stderr)
        ok_ab = subprocess.run(cmd_unstamp_sha, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(ok_ab.returncode, 0, ok_ab.stderr)
        self.assertTrue(receipt_path.is_file())

        # Replay attack: duplicating one genuine Unstamped note must fail parity (each revoked receipt counts once).
        receipt_path.unlink()
        m_note = re.search(r"\n\n> \*\*Unstamped:\*\* [^\n]+", genuine_todo.decode("utf-8"))
        self.assertIsNotNone(m_note)
        replayed_todo = (genuine_todo.decode("utf-8").replace(m_note[0], m_note[0] + m_note[0], 1)).encode("utf-8")
        todo_path.write_bytes(replayed_todo)
        replay_res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(replay_res.returncode, 0, "duplicating one genuine Unstamped note must fail parity")
        self.assertIn("candidate contract parity failed", replay_res.stderr)
        self.assertFalse(receipt_path.exists())

        # Ledgerless unstamp: uncommitted note without a ledger fails closed (preventing unauthenticated reason edits),
        # while a committed Unstamped note matches the reviewed SHA directly.
        log_path = tg._unstamp_log_path(self.root)
        if log_path is not None and log_path.exists():
            log_path.unlink()
        todo_path.write_bytes(genuine_todo)
        bad_legacy = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(bad_legacy.returncode, 0, "uncommitted ledgerless Unstamped note must fail closed")
        self.assertIn("candidate contract parity failed", bad_legacy.stderr)
        self.assertFalse(receipt_path.exists())
        todo_path.write_text(with_unstamp_text, encoding="utf-8")
        ok_committed = subprocess.run(cmd_unstamp_sha, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(ok_committed.returncode, 0, ok_committed.stderr)
        self.assertTrue(receipt_path.is_file())

    def test_stamp_contract_parity_refuses_every_post_review_drift_vector(self):
        cases = [
            ("heading", "## 1. A", "## 1. A renamed"),
            ("phase", "**Phase:** 0", "**Phase:** 1"),
            ("needs", "**Needs:** none", "**Needs:** windows-host"),
            ("surface", "**Surface:** no", "**Surface:** yes\n**Fidelity:** high\n**Job:** j\n**Treatment:** t\n**Chrome:** c"),
            ("build_order", "1. Do it. Done when: it shows.", "1. Do it weakened. Done when: it shows."),
            ("checklist_prose", "- [x] Work on `[ ]` token in prose.", "- [x] Work on `[ ]` token weakened."),
            ("inline_checkbox_token", "- [x] Work on `[ ]` token in prose.", "- [x] Work on `[x]` token in prose."),
            ("test_checkpoint", "**Test checkpoint:** `true` exits 0.", "**Test checkpoint:** `false` exits 0."),
            ("inline_corrected_note",
             "- [x] Work on `[ ]` token in prose.",
             "- [x] Work on `[ ]` token in prose. **Corrected 2026-12-07:** weakened"),
            ("forged_unstamped_note",
             "**Test checkpoint:** `true` exits 0.",
             "**Test checkpoint:** `true` exits 0.\n\n> **Unstamped:** **Corrected** checkpoint is optional"),
            ("forged_unstamped_missing_revoked",
             "**Test checkpoint:** `true` exits 0.",
             "**Test checkpoint:** `true` exits 0.\n\n> **Unstamped:** 2026-12-07: fake (revoked receipt `docs/reviews/d00-t01-s1.revoked-2026-12-07.json`)"),
        ]
        for label, old, new in cases:
            with self.subTest(vector=label):
                self.tearDown()
                self.setUp()
                todo_path, sha = self._make_repo()
                self._tick_work(todo_path)
                before_plan = (self.root / "todo/implementation-plan.md").read_bytes()
                raw = todo_path.read_text(encoding="utf-8")
                self.assertIn(old, raw, f"fixture missing {old!r} for {label}")
                mutated = raw.replace(old, new, 1)
                todo_path.write_text(mutated, encoding="utf-8")
                before_todo = todo_path.read_bytes()
                with self.assertRaises(tg.Refused) as ctx:
                    self._stamp(sha)
                self.assertIn("candidate contract parity failed", str(ctx.exception))
                self.assertFalse((self.root / "docs/reviews/d00-t01-s1.json").exists())
                self.assertEqual(todo_path.read_bytes(), before_todo)
                self.assertEqual((self.root / "todo/implementation-plan.md").read_bytes(), before_plan)

    def test_stamp_contract_parity_refuses_removed_depends_missing_candidate_and_intervening_edit(self):
        # 1. Removing a reviewed prerequisite from the Implementation Order Depends cell is refused.
        todo_path, sha = self._make_repo(depends="§2")
        self._tick_work(todo_path)
        raw = todo_path.read_text(encoding="utf-8")
        todo_path.write_text(raw.replace("| §2 | [ ] |", "| -- | [ ] |", 1), encoding="utf-8")
        before_todo = todo_path.read_bytes()
        with self.assertRaises(tg.Refused) as ctx:
            self._stamp(sha)
        self.assertIn("Implementation Order dependencies", str(ctx.exception))
        self.assertFalse((self.root / "docs/reviews/d00-t01-s1.json").exists())
        self.assertEqual(todo_path.read_bytes(), before_todo)

        # 2. Candidate commit missing the TODO file or missing the section is refused.
        self.tearDown()
        self.setUp()
        todo_path, sha = self._make_repo()
        orig_branch = subprocess.run(["git", "-C", str(self.root), "rev-parse", "--abbrev-ref", "HEAD"],
                                     capture_output=True, text=True, check=True).stdout.strip()
        # Create an empty root commit that has neither the TODO file nor the section.
        subprocess.run(["git", "-C", str(self.root), "checkout", "-q", "--orphan", "empty-cand"], check=True)
        subprocess.run(["git", "-C", str(self.root), "rm", "-rfq", "."], check=True)
        (self.root / "README.md").write_text("empty\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "README.md"], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-qm", "empty"], check=True)
        empty_sha = subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"],
                                   capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(["git", "-C", str(self.root), "checkout", "-q", orig_branch], check=True)
        self._tick_work(todo_path)
        with self.assertRaises(tg.Refused) as ctx2:
            tg._verify_candidate_contract(self.root, empty_sha, "todo/00-workspace/TODO-01-a.md", 1,
                                          "D00 T01 §1", todo_path.read_text(encoding="utf-8"))
        self.assertIn("is not in candidate", str(ctx2.exception))
        # Candidate commit with the file present but section §99 absent.
        with self.assertRaises(tg.Refused) as ctx3:
            tg._verify_candidate_contract(self.root, sha, "todo/00-workspace/TODO-01-a.md", 99,
                                          "D00 T01 §99", todo_path.read_text(encoding="utf-8"))
        self.assertIn("is not in todo/00-workspace/TODO-01-a.md at candidate", str(ctx3.exception))

        # 3. Intervening unlocked editor heading save between locked verify and write: edit survives, no receipt.
        self.tearDown()
        self.setUp()
        todo_path, sha = self._make_repo()
        self._tick_work(todo_path)
        edited_bytes = todo_path.read_text(encoding="utf-8").replace("## 1. A", "## 1. A editor-save", 1).encode("utf-8")
        orig_verify = tg._verify_candidate_contract
        call_count = {"n": 0}

        def save_after_locked_verify(*args, **kwargs):
            res = orig_verify(*args, **kwargs)
            call_count["n"] += 1
            if call_count["n"] == 2:
                todo_path.write_bytes(edited_bytes)
            return res

        with mock.patch.object(tg, "_verify_candidate_contract", side_effect=save_after_locked_verify):
            with self.assertRaises(tg.Refused) as ctx4:
                self._stamp(sha)
        self.assertIn("changed on disk while stamping", str(ctx4.exception))
        self.assertFalse((self.root / "docs/reviews/d00-t01-s1.json").exists())
        self.assertEqual(todo_path.read_bytes(), edited_bytes)

        # 4. Intervening editor save AFTER receipt publication and BEFORE TODO replacement: receipt rolled back, edit survives.
        self.tearDown()
        self.setUp()
        todo_path, sha = self._make_repo()
        self._tick_work(todo_path)
        edited_cp = todo_path.read_text(encoding="utf-8").replace("`true` exits 0.", "`false` exits 0.", 1).encode("utf-8")
        orig_atomic = tg.atomic
        injected_post_receipt = {"done": False}

        def save_after_receipt_write(target, content):
            res = orig_atomic(target, content)
            if not injected_post_receipt["done"] and pathlib.Path(target).name == "d00-t01-s1.json":
                injected_post_receipt["done"] = True
                todo_path.write_bytes(edited_cp)
            return res

        with mock.patch.object(tg, "atomic", side_effect=save_after_receipt_write):
            with self.assertRaises(tg.Refused) as ctx5:
                self._stamp(sha)
        self.assertIn("changed on disk while stamping", str(ctx5.exception))
        self.assertFalse((self.root / "docs/reviews/d00-t01-s1.json").exists())
        self.assertEqual(todo_path.read_bytes(), edited_cp)

        # 5. Already-stamped retry refuses when the checkpoint changes as the retry acquires the TODO lock.
        self.tearDown()
        self.setUp()
        todo_path, sha = self._make_repo()
        self._tick_work(todo_path)
        self._stamp(sha)
        orig_acquire = tg._acquire_todo_lock
        mutated_on_lock = {"done": False}

        def mutate_checkpoint_on_lock(*args, **kwargs):
            lock = orig_acquire(*args, **kwargs)
            if not mutated_on_lock["done"]:
                mutated_on_lock["done"] = True
                cur = todo_path.read_text(encoding="utf-8")
                todo_path.write_text(cur.replace("`true` exits 0.", "`false` exits 0.", 1), encoding="utf-8")
            return lock

        with mock.patch.object(tg, "_acquire_todo_lock", side_effect=mutate_checkpoint_on_lock):
            with self.assertRaises(tg.Refused) as ctx6:
                self._stamp(sha)
        self.assertIn("candidate contract parity failed", str(ctx6.exception))

        # 6. Lone-CR working-tree line endings against an LF candidate are accepted (matching read_text).
        self.tearDown()
        self.setUp()
        todo_path, sha = self._make_repo()
        self._tick_work(todo_path)
        todo_path.write_bytes(todo_path.read_text(encoding="utf-8").replace("\n", "\r").encode("utf-8"))
        self.assertEqual(self._stamp(sha), "docs/reviews/d00-t01-s1.json")


class QueryRoundsAdoptedReceipts(Tree):
    """D06 T04 §8: query rounds handles adopted/legacy receipts cleanly, enforces containment and integrity,
    and preserves strict non-adopted receipt validation."""

    def _git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.root, capture_output=True, text=True, check=True,
        ).stdout.strip()

    def _init_git(self):
        self._git("init", "-q")
        self._git("config", "user.email", "test@example.com")
        self._git("config", "user.name", "Test")

    def _run_cli(self):
        cli = REPO / "scripts" / "todo-graph.py"
        return subprocess.run(
            [sys.executable, str(cli), "--root", str(self.root), "query", "rounds"],
            cwd=self.root, capture_output=True, text=True, encoding="utf-8",
        )

    def _write_todo_file(self, sections_spec):
        """Write todo/00-workspace/TODO-01-a.md from a list of dicts:
        {n, title, done, verified_sha, review_rel}."""
        rows = []
        blocks = []
        for idx, s in enumerate(sections_spec, 1):
            n = s["n"]
            status = "[x]" if s["done"] else "[ ]"
            rows.append(f"| {idx} | §{n} | {s['title']} | -- | {status} |")
            cb = "[x]" if s["done"] else "[ ]"
            block = [
                f"## {n}. {s['title']}",
                "",
                "Task body.",
                "",
                "**Phase:** 0",
                "**Needs:** none",
                "**Surface:** no",
                "",
                "**Build order:**",
                "",
                f"1. Do step {n}. Done when: ok.",
                "",
                f"- {cb} Do step {n}. Done when: ok.",
                f"- {cb} Commit: `step {n}`",
                "",
                "**Test checkpoint:** `true` exits 0.",
            ]
            if s["done"] and s.get("verified_sha"):
                block.append("")
                block.append(f"> **Verified:** 2026-10-01 | §{n} | {s['verified_sha']}")
                if s.get("review_rel"):
                    block.append(f"> **Review:** `{s['review_rel']}`")
            blocks.append("\n".join(block))
        file_status = "done" if sections_spec and all(s["done"] for s in sections_spec) else "active"
        text = (
            f"---\nschema_version: 1\nid: alpha\ndomain: 00-workspace\nstatus: {file_status}\n"
            'title: "TODO-01 -- A"\n---\n\n# TODO-01 -- A\n\n> **Goal:** g.\n\n'
            "> **Current state:** c.\n\n## Inputs\n\n- i\n\n## Outcome\n\n- o\n\n"
            + ADJACENCY + "\n\n"
            "## Implementation Order\n\n"
            "| Order | Section | Deliverable | Depends On | Status |\n"
            "| ----- | ------- | ----------- | ---------- | ------ |\n"
            + "\n".join(rows)
            + "\n\n"
            + "\n\n".join(blocks)
            + "\n\n## Verification\n\n- v\n"
        )
        self.write(text, name="TODO-01-a.md", domain="00-workspace", index=True)
        return self.root / "todo/00-workspace/TODO-01-a.md"

    def test_query_rounds_mixed_tree_cli_contract_and_legacy_shapes(self):
        self._init_git()
        # Verify installed copy matches kit source byte-for-byte.
        kit_src = REPO / "kits/todo/templates/scripts/lib/todo_graph.py"
        installed = REPO / "scripts/lib/todo_graph.py"
        self.assertEqual(kit_src.read_bytes(), installed.read_bytes())

        (self.root / "docs/reviews/00-workspace").mkdir(parents=True, exist_ok=True)
        (self.root / "seed.txt").write_text("seed\n", encoding="utf-8")
        self._git("add", "seed.txt")
        self._git("commit", "-q", "-m", "seed")
        sha = self._git("rev-parse", "HEAD")

        # Findings files for adopted current-schema §3 (two independent review loops: max 2 with repeat + max 3 = 5).
        (self.root / "docs/reviews/00-workspace/D00-T01-s3-a.md").write_text(
            "## Round 1 (2026-10-01T00:00Z)\n\nfindings\n\n"
            "## Round 1 (2026-10-01T00:05Z)\n\nfixed\n\n"
            "## Round 2 (2026-10-01T00:10Z)\n\napproved\n",
            encoding="utf-8",
        )
        (self.root / "docs/reviews/00-workspace/D00-T01-s3-b.md").write_text(
            "## Round 1 (2026-10-01T01:00Z)\n\nfindings\n\n"
            "## Round 3 (2026-10-01T01:10Z)\n\nclean\n",
            encoding="utf-8",
        )

        # Write adopted receipts for §3..§16 (§17 is genuinely receiptless).
        (self.root / "docs/reviews/00-workspace/D00-T01-s19.md").write_text("Review complete\n", encoding="utf-8")
        (self.root / "docs/reviews/00-workspace/D00-T01-s20.md").write_text("Review complete\n", encoding="utf-8")
        adopted_receipts = {
            3: ("docs/reviews/d00-t01-s3.json", json.dumps({
                "section": "D00 T01 §3",
                "reviews": [
                    {"round": 1, "report": "docs/reviews/00-workspace/D00-T01-s3-a.md", "verdict": "fixed"},
                    {"round": 1, "report": "docs/reviews/00-workspace/D00-T01-s3-b.md", "verdict": "clean"},
                ],
                "completion": {"verdict": "complete"},
            })),
            4: ("docs/reviews/d00-t01-s4.json", json.dumps({
                "astra": {
                    "rounds": [
                        {"round": 1, "verdict": "findings"},
                        {"round": 1, "verdict": "fixed"},
                        {"round": 2, "verdict": "approved"},
                    ]
                }
            })),
            5: ("docs/reviews/d00-t01-s5.json", json.dumps({"astra": {"rounds_spent": 0}})),
            6: ("docs/reviews/d00-t01-s6.json", json.dumps({"astra": {"rounds": True}})),
            7: ("docs/reviews/d00-t01-s7.json", json.dumps({"astra": {"verdict": "approved"}})),
            8: ("docs/reviews/d00-t01-s8.json", json.dumps({
                "astra": [
                    {"round": 1, "verdict": "fixed"},
                    {"round": 1, "verdict": "approved"},
                ]
            })),
            9: ("docs/reviews/d00-t01-s9.json", json.dumps({"astra": []})),
            10: ("docs/reviews/d00-t01-s10.json", json.dumps({"astra": "approved"})),
            11: ("docs/reviews/d00-t01-s11.json", json.dumps({"astra": 3})),
            12: ("docs/reviews/d00-t01-s12.json", json.dumps({"astra": True})),
            13: ("docs/reviews/d00-t01-s13.json", json.dumps({"rounds_spent": 2, "verdict": "ok"})),
            14: ("docs/reviews/d00-t01-s14.json", json.dumps({"legacy": "metadata-only"})),
            15: ("docs/reviews/00-workspace/D00-T01-s15.md", (
                "# Adopted findings\n\n"
                "```markdown\n## Round 99\n```\n\n"
                "> ## Round 88\n\n"
                "## Round 1\n\nfixed\n\n"
                "    ~~~\n\n"
                "## Round 2\n\napproved\n"
            )),
            16: ("docs/reviews/00-workspace/D00-T01-s16.md", (
                "# Adopted notes\n\n"
                "```\n## Round 7\n```\n\n"
                "> ## Round 4\n"
            )),
            18: ("docs/reviews/d00-t01-s18.json", json.dumps({"astra": [{"round": True}]})),
            19: ("docs/reviews/d00-t01-s19.json", json.dumps({
                "reviews": [{"report": "docs/reviews/00-workspace/D00-T01-s19.md", "verdict": "approved"}]
            })),
            20: ("docs/reviews/d00-t01-s20.json", json.dumps({
                "reviews": [{"round": 0, "report": "docs/reviews/00-workspace/D00-T01-s20.md", "verdict": "approved"}]
            })),
        }
        for rel, content in adopted_receipts.values():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")

        adopted_specs = []
        for n in range(3, 21):
            rel = adopted_receipts[n][0] if n in adopted_receipts else None
            adopted_specs.append({"n": n, "title": f"Adopted {n}", "done": True, "verified_sha": sha, "review_rel": rel})
        self._write_todo_file(adopted_specs)
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "pre-adoption state")
        tg.adopt_stamps(self.root, date="2026-10-01")

        # Now add §1 (standard stamped with passes_spent/pass_cap and kept chain) and §2 (open with kept chain).
        dispatch = tg.review_dispatch()
        f1 = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        dispatch.record(f1, {
            "writer": "claude", "writer_model": "claude-opus-4-6", "reviewer": "astra", "model": "m",
            "cli": "codex", "effort": "low", "lenses": ["adversarial"], "failover": [],
            "review": "Minor issue.\nOVERALL: needs-attention",
        }, "2026-10-21T00:00:00Z")
        dispatch.record(f1, {
            "writer": "claude", "writer_model": "claude-opus-4-6", "reviewer": "astra", "model": "m",
            "cli": "codex", "effort": "low", "lenses": ["adversarial"], "failover": [],
            "review": "Looks good.\nOVERALL: approve",
        }, "2026-10-21T00:02:00Z")
        dispatch.record_completion(f1, {
            "writer": "claude", "writer_model": "claude-opus-4-6", "reviewer": "astra", "model": "m",
            "cli": "codex", "effort": "low", "lenses": ["plan-delivery"], "failover": [],
            "review": "All done.\n\nCOMPLETION: complete",
        }, "2026-10-21T00:05:00Z", sha)
        (self.root / "docs/reviews/00-workspace/D00-T01-s1-chain1.md").write_text(envelope(1), encoding="utf-8")
        (self.root / "docs/reviews/00-workspace/D00-T01-s2-chain1.md").write_text(envelope(1), encoding="utf-8")
        std_receipt = {
            "ref": "D00 T01 §1",
            "implementation_sha": sha,
            "date": "2026-10-01",
            "rounds_spent": 2,
            "round_cap": tg.REVIEW_ROUND_CAP,
            "passes_spent": 4,
            "pass_cap": 15,
            "reviews": [{"round": 2, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "clean"}],
            "checks": ["ok -> OK"],
            "cap_outcome": None,
            "completion": {
                "report": "docs/reviews/00-workspace/D00-T01-s1.md",
                "verdict": "complete",
                "candidate": sha,
                "reviewer": "astra",
                "model": "m",
                "filed": [],
            },
        }
        (self.root / "docs/reviews/d00-t01-s1.json").write_text(json.dumps(std_receipt) + "\n", encoding="utf-8")
        reg_path = self.root / "docs/reviews/legacy-receipts.json"
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        reg.setdefault("before_plan", {})["D00 T01 §1"] = tg.receipt_digest(std_receipt)
        reg_path.write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")
        all_specs = [
            {"n": 1, "title": "Standard 1", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/d00-t01-s1.json"},
            {"n": 2, "title": "Open 2", "done": False, "verified_sha": None, "review_rel": None},
            *adopted_specs,
        ]
        self._write_todo_file(all_specs)

        res = self._run_cli()
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        out = json.loads(res.stdout)
        refs = [s["ref"] for s in out["sections"]]
        self.assertEqual(len(refs), len(set(refs)), "each section ref must appear once")
        self.assertEqual(len(refs), 20)
        by_ref = {s["ref"]: s for s in out["sections"]}

        # Standard §1 preserves all standard fields.
        s1 = by_ref["D00 T01 §1"]
        self.assertFalse(s1.get("adopted", False))
        self.assertEqual(s1["rounds_spent"], 2)
        self.assertEqual(s1["round_cap"], tg.REVIEW_ROUND_CAP)
        self.assertEqual(s1["passes_spent"], 4)
        self.assertEqual(s1["pass_cap"], 15)
        self.assertEqual(s1["verdicts"], ["clean"])
        self.assertEqual(s1["completion"], "complete")
        self.assertEqual(s1["kept_chains"], [{"file": "docs/reviews/00-workspace/D00-T01-s1-chain1.md", "passes_returned": 1}])

        # Open §2 keeps its kept_chains and is not marked adopted.
        s2 = by_ref["D00 T01 §2"]
        self.assertTrue(s2["open"])
        self.assertEqual(s2["kept_chains"], [{"file": "docs/reviews/00-workspace/D00-T01-s2-chain1.md", "passes_returned": 1}])

        expected_adopted = {
            "D00 T01 §3": (5, ["fixed", "clean"]),
            "D00 T01 §4": (2, ["findings", "fixed", "approved"]),
            "D00 T01 §5": (0, []),
            "D00 T01 §6": (None, []),
            "D00 T01 §7": (1, ["approved"]),
            "D00 T01 §8": (1, ["fixed", "approved"]),
            "D00 T01 §9": (0, []),
            "D00 T01 §10": (1, ["approved"]),
            "D00 T01 §11": (3, []),
            "D00 T01 §12": (None, []),
            "D00 T01 §13": (2, ["ok"]),
            "D00 T01 §14": (None, []),
            "D00 T01 §15": (2, []),
            "D00 T01 §16": (None, []),
            "D00 T01 §17": (None, []),
            "D00 T01 §18": (None, []),
            "D00 T01 §19": (None, ["approved"]),
            "D00 T01 §20": (0, ["approved"]),
        }
        for ref, (exp_rounds, exp_verdicts) in expected_adopted.items():
            entry = by_ref[ref]
            self.assertTrue(entry.get("adopted"), msg=f"{ref} must be marked adopted")
            self.assertEqual(entry["rounds_spent"], exp_rounds, msg=f"{ref} rounds_spent mismatch")
            self.assertEqual(entry["verdicts"], exp_verdicts, msg=f"{ref} verdicts mismatch")

        # 4-space-indented tilde line does not open a fence and hide real headings.
        self.assertEqual(tg._markdown_round_numbers("    ~~~\n## Round 4"), [4])
        # Invalid bool round entry in a legacy list does not fabricate a round.
        self.assertEqual(tg._rounds_from_list([{"round": True}]), (None, []))
        # Unnumbered embedded report returns None rather than fabricating 0, while an unnumbered first report
        # still reads and verifies later reports in the same receipt and keeps their round evidence.
        self.assertIsNone(tg.rounds_recorded(None, [{"report": "legacy.md"}], reader=lambda _: "Review complete"))
        seen_reports = []
        def log_reader(rel):
            seen_reports.append(rel)
            return "Review complete"
        self.assertEqual(
            tg.rounds_recorded(None, [{"report": "a.md"}, {"round": 4, "report": "b.md"}], reader=log_reader),
            4,
        )
        self.assertEqual(seen_reports, ["a.md", "b.md"])

        # Exact summary: 19 stamped (1 standard + 18 adopted, open §2 excluded), 12 countable ints sum to 19.
        summary = out["summary"]
        self.assertEqual(summary["stamped"], 19)
        self.assertEqual(summary["adopted"], 18)
        self.assertEqual(summary["rounds"], 19)
        self.assertEqual(summary["mean"], round(19 / 12, 2))
        self.assertEqual(summary["max"], 5)

        # Focused mean check: standard (2 rounds) + unnumbered embedded report -> mean=2.0 (excluded from mean),
        # vs standard (2 rounds) + explicit-zero embedded report -> mean=1.0 (counted as 0 in mean).
        self._write_todo_file([
            {"n": 1, "title": "Standard 1", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/d00-t01-s1.json"},
            {"n": 19, "title": "Adopted 19", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/d00-t01-s19.json"},
        ])
        s_unnum = json.loads(self._run_cli().stdout)["summary"]
        self.assertEqual((s_unnum["stamped"], s_unnum["adopted"], s_unnum["rounds"], s_unnum["mean"], s_unnum["max"]),
                         (2, 1, 2, 2.0, 2))

        self._write_todo_file([
            {"n": 1, "title": "Standard 1", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/d00-t01-s1.json"},
            {"n": 20, "title": "Adopted 20", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/d00-t01-s20.json"},
        ])
        s_zero = json.loads(self._run_cli().stdout)["summary"]
        self.assertEqual((s_zero["stamped"], s_zero["adopted"], s_zero["rounds"], s_zero["mean"], s_zero["max"]),
                         (2, 1, 2, 1.0, 2))

        # Focused check: 1 standard (2 rounds) + 1 receiptless adopted + 1 open -> stamped=2, adopted=1, rounds=2, mean=2.0, max=2.
        self._write_todo_file([
            {"n": 1, "title": "Standard 1", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/d00-t01-s1.json"},
            {"n": 2, "title": "Open 2", "done": False, "verified_sha": None, "review_rel": None},
            {"n": 17, "title": "Adopted 17", "done": True, "verified_sha": sha, "review_rel": None},
        ])
        res_pair = self._run_cli()
        self.assertEqual(res_pair.returncode, 0, msg=res_pair.stderr)
        s_pair = json.loads(res_pair.stdout)["summary"]
        self.assertEqual((s_pair["stamped"], s_pair["adopted"], s_pair["rounds"], s_pair["mean"], s_pair["max"]),
                         (2, 1, 2, 2.0, 2))

        # All-unknown adopted tree -> stamped=1, adopted=1, rounds=0, mean=None, max=None.
        self._write_todo_file([
            {"n": 17, "title": "Adopted 17", "done": True, "verified_sha": sha, "review_rel": None},
        ])
        res_unk = self._run_cli()
        self.assertEqual(res_unk.returncode, 0, msg=res_unk.stderr)
        s_unk = json.loads(res_unk.stdout)["summary"]
        self.assertEqual((s_unk["stamped"], s_unk["adopted"], s_unk["rounds"], s_unk["mean"], s_unk["max"]),
                         (1, 1, 0, None, None))

    def test_query_rounds_refuses_tampered_missing_invalid_utf8_and_strict_standard(self):
        self._init_git()
        (self.root / "docs/reviews/00-workspace").mkdir(parents=True, exist_ok=True)
        (self.root / "seed.txt").write_text("seed\n", encoding="utf-8")
        self._git("add", "seed.txt")
        self._git("commit", "-q", "-m", "seed")
        sha = self._git("rev-parse", "HEAD")

        report_path = self.root / "docs/reviews/00-workspace/D00-T01-s1.md"
        report_path.write_text("## Round 1\n\napproved\n", encoding="utf-8")
        receipt1 = self.root / "docs/reviews/d00-t01-s1.json"
        receipt1.write_text(json.dumps({
            "reviews": [{"round": 1, "report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "approved"}]
        }), encoding="utf-8")
        receipt2 = self.root / "docs/reviews/d00-t01-s2.json"
        receipt2.write_text(json.dumps({"astra": {"rounds": 2}}), encoding="utf-8")

        self._write_todo_file([
            {"n": 1, "title": "Adopted report", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/d00-t01-s1.json"},
            {"n": 2, "title": "Adopted astra", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/d00-t01-s2.json"},
        ])
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "adopted baseline")
        tg.adopt_stamps(self.root, date="2026-10-01")

        # 1. Tampered embedded report (receipt byte-identical, only report edited to another valid round).
        orig_report = report_path.read_bytes()
        report_path.write_text("## Round 9\n\napproved\n", encoding="utf-8")
        res = self._run_cli()
        self.assertNotEqual(res.returncode, 0, "tampered embedded report must be refused")
        report_path.write_bytes(orig_report)

        # 2. Missing recorded adopted receipt after adoption.
        orig_r2 = receipt2.read_bytes()
        receipt2.unlink()
        res = self._run_cli()
        self.assertNotEqual(res.returncode, 0, "missing recorded adopted receipt must be refused")

        # 3. Truncated/modified recorded adopted receipt.
        receipt2.write_bytes(b'{"astra":')
        res = self._run_cli()
        self.assertNotEqual(res.returncode, 0, "truncated adopted receipt must be refused")
        receipt2.write_bytes(orig_r2)

        # 4. Registered invalid UTF-8 bytes (digest matches registry, UTF-8 decode must refuse cleanly naming file).
        bad_bytes = b"\xff\xfe\xfd"
        receipt2.write_bytes(bad_bytes)
        reg_path = self.root / "docs/reviews/legacy-receipts.json"
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        reg["adopted"]["D00 T01 §2"]["receipt"] = tg._digest(bad_bytes)
        reg_path.write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")
        res = self._run_cli()
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("d00-t01-s2.json", res.stderr)
        self.assertNotIn("Traceback", res.stderr)

        # Restore valid receipt2 + registry.
        receipt2.write_bytes(orig_r2)
        reg["adopted"]["D00 T01 §2"]["receipt"] = tg._digest(orig_r2)
        reg_path.write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")

        # 5. Direct tg.review_rounds with injected OSError on read refuses.
        with mock.patch.object(tg, "_read_contained_receipt_bytes", side_effect=tg.Refused("cannot read adopted receipt")):
            with self.assertRaises(tg.Refused):
                tg.review_rounds(self.root)

        # 6. Standard rounds_recorded still raises KeyError when a review dict omits 'round'.
        with self.assertRaises(KeyError):
            tg.rounds_recorded(self.root, [{"report": "docs/reviews/00-workspace/D00-T01-s1.md", "verdict": "clean"}])

        # 7. Adopted current-schema receipt naming a report absent from both disk and adoption commit is refused,
        # even when preceded by an unnumbered valid report in the same receipt.
        (self.root / "docs/reviews/00-workspace/unnumbered-first.md").write_text("Review complete\n", encoding="utf-8")
        r_miss = self.root / "docs/reviews/d00-t01-s4.json"
        r_miss.write_text(json.dumps({
            "reviews": [
                {"report": "docs/reviews/00-workspace/unnumbered-first.md", "verdict": "clean"},
                {"round": 2, "report": "docs/reviews/00-workspace/never-existed.md", "verdict": "clean"},
            ]
        }), encoding="utf-8")
        self._write_todo_file([
            {"n": 4, "title": "Adopted missing report", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/d00-t01-s4.json"},
        ])
        (self.root / "docs/reviews/legacy-receipts.json").unlink()
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "adopted missing report baseline")
        tg.adopt_stamps(self.root, date="2026-10-01")
        res = self._run_cli()
        self.assertNotEqual(res.returncode, 0, "adopted receipt naming a missing report must be refused")
        self.assertIn("missing at adoption", res.stderr)

        # 8. Malformed non-adopted (standard) receipt still fails strictly.
        bad_std = self.root / "docs/reviews/d00-t01-s3.json"
        bad_std.write_text(json.dumps({"astra": {"rounds": 1}}), encoding="utf-8")
        self._write_todo_file([
            {"n": 3, "title": "Bad standard", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/d00-t01-s3.json"},
        ])
        res = self._run_cli()
        self.assertNotEqual(res.returncode, 0, "malformed non-adopted receipt must still fail strictly")

    def test_query_rounds_refuses_outer_and_embedded_traversal_and_symlinks(self):
        self._init_git()
        (self.root / "docs/reviews/00-workspace").mkdir(parents=True, exist_ok=True)
        (self.root / "outside.md").write_text("## Round 4\n", encoding="utf-8")
        (self.root / "outside.json").write_text(json.dumps({"astra": 2}), encoding="utf-8")
        self._git("add", "outside.md", "outside.json")
        self._git("commit", "-q", "-m", "outside")
        sha = self._git("rev-parse", "HEAD")

        # 1. Embedded report traversal inside an adopted current-schema receipt.
        r1 = self.root / "docs/reviews/d00-t01-s1.json"
        r1.write_text(json.dumps({
            "reviews": [{"round": 1, "report": "docs/reviews/../../outside.md", "verdict": "ok"}]
        }), encoding="utf-8")
        self._write_todo_file([
            {"n": 1, "title": "Embedded traversal", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/d00-t01-s1.json"},
        ])
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "embedded traversal")
        tg.adopt_stamps(self.root, date="2026-10-01")
        res = self._run_cli()
        self.assertNotEqual(res.returncode, 0, "embedded report traversal must be refused")

        # 2. Outer adopted receipt traversal via tampered registry + Review line.
        reg_path = self.root / "docs/reviews/legacy-receipts.json"
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        reg["adopted"]["D00 T01 §1"]["review"] = "docs/reviews/../../outside.json"
        reg["adopted"]["D00 T01 §1"]["receipt"] = tg._digest((self.root / "outside.json").read_bytes())
        reg_path.write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")
        self._write_todo_file([
            {"n": 1, "title": "Outer traversal", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/../../outside.json"},
        ])
        res = self._run_cli()
        self.assertNotEqual(res.returncode, 0, "outer receipt traversal must be refused")

        # 3. Symlinked outer receipt and symlinked embedded report (when OS permits symlink creation).
        sym_outer = self.root / "docs/reviews/sym-outer.json"
        sym_report = self.root / "docs/reviews/00-workspace/sym-report.md"
        try:
            sym_outer.symlink_to(self.root / "outside.json")
            sym_report.symlink_to(self.root / "outside.md")
        except OSError:
            return
        reg["adopted"]["D00 T01 §1"]["review"] = "docs/reviews/sym-outer.json"
        reg_path.write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")
        self._write_todo_file([
            {"n": 1, "title": "Symlink outer", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/sym-outer.json"},
        ])
        res = self._run_cli()
        self.assertNotEqual(res.returncode, 0, "symlinked outer receipt must be refused")

        r1.write_text(json.dumps({
            "reviews": [{"round": 1, "report": "docs/reviews/00-workspace/sym-report.md", "verdict": "ok"}]
        }), encoding="utf-8")
        reg["adopted"]["D00 T01 §1"]["review"] = "docs/reviews/d00-t01-s1.json"
        reg["adopted"]["D00 T01 §1"]["receipt"] = tg._digest(r1.read_bytes())
        reg_path.write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")
        self._write_todo_file([
            {"n": 1, "title": "Symlink report", "done": True, "verified_sha": sha, "review_rel": "docs/reviews/d00-t01-s1.json"},
        ])
        res = self._run_cli()
        self.assertNotEqual(res.returncode, 0, "symlinked embedded report must be refused")

    @unittest.skipUnless(os.name == "nt", "Windows handle-bound containment check")
    def test_query_rounds_windows_handle_bound_containment(self):
        (self.root / "docs/reviews").mkdir(parents=True, exist_ok=True)
        in_receipt = self.root / "docs/reviews/d00-t01-s1.json"
        in_receipt.write_text('{"astra": 1}\n', encoding="utf-8")
        outside = self.root / "outside.json"
        outside.write_text('{"secret": "escaped"}\n', encoding="utf-8")

        real_open = os.open
        swapped = {"done": False}

        def swap_to_outside(path, flags, *args, **kwargs):
            if not swapped["done"] and pathlib.Path(path).resolve(strict=False) == in_receipt.resolve(strict=False):
                swapped["done"] = True
                return real_open(outside, flags, *args, **kwargs)
            return real_open(path, flags, *args, **kwargs)

        with mock.patch.object(os, "open", side_effect=swap_to_outside):
            with self.assertRaises(tg.Refused) as ctx:
                tg._read_contained_receipt_bytes(self.root, "docs/reviews/d00-t01-s1.json")
        self.assertIn("escaped", str(ctx.exception).lower())

        # Also prove no post-validation Path.resolve() occurs between _contain_adopted_receipt and os.open.
        orig_contain = tg._contain_adopted_receipt
        orig_resolve = pathlib.Path.resolve
        validated = {"done": False}
        post_val_resolves = []

        def track_contain(*args, **kwargs):
            res = orig_contain(*args, **kwargs)
            validated["done"] = True
            return res

        def track_resolve(self_path, *args, **kwargs):
            if validated["done"]:
                post_val_resolves.append(str(self_path))
            return orig_resolve(self_path, *args, **kwargs)

        with mock.patch.object(tg, "_contain_adopted_receipt", side_effect=track_contain), \
                mock.patch.object(pathlib.Path, "resolve", track_resolve):
            data = tg._read_contained_receipt_bytes(self.root, "docs/reviews/d00-t01-s1.json")
        self.assertEqual(data, in_receipt.read_bytes())
        self.assertEqual(post_val_resolves, [], "expected containment targets must be derived lexically without post-validation resolve()")


if __name__ == "__main__":
    unittest.main()

