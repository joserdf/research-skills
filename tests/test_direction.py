"""Direction checkpoint: CLI, closed inventories, transition gates and privacy."""
import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from direction_fixture import TOOLS, assessment, direction, reviews

SCRIPT = os.path.join(TOOLS, "direction.py")
PLAN = "# Plan: Toy\n\n## Expected result\n\nBeat the visible baseline under equal conditions.\n\n## Amendments\n\nNone.\n"
STATE = ("# State: Toy\n\n**Phase:** `verifying`\n\n## Next step\n\nDirection checkpoint.\n\n"
         "## Waves\n\n### W1: toy\n- toy: dropped\n**Accepted:** 2026-12-19 by user: enough.\n\n"
         "## Blockers\n\nNone.\n\n## Pending decisions\n\nNone.\n\n## History\n\nStarted.\n")


class DirectionTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.project = os.path.join(os.path.realpath(self.temp.name), "project")
        self.folder = os.path.join(self.project, "experiments", "toy")
        os.makedirs(self.folder)
        self.put("PLAN.md", PLAN)
        self.put("README.md", "# Toy\n\n**Status:** `active`\n")
        self.put("STATE.md", STATE)

    def tearDown(self):
        self.temp.cleanup()

    def put(self, path, text):
        full = os.path.join(self.folder, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        direction.write(full, text)
        return full

    def run_cli(self, *args, **options):
        return subprocess.run([sys.executable, "-I", "-B", SCRIPT] + list(args), cwd=self.folder,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                              env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), **options)

    def success(self, *args):
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def refused(self, fragment, *args):
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(fragment, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def review(self, recommendation="proceed", *args):
        path = self.success("start", *args)
        assessment(path, recommendation)
        self.success("seal", path)
        return path

    def approved(self):
        path = self.review()
        self.success("decide", path, "proceed", "--words", "Proceed with these results.")
        return path

    def record(self, name="a", outputs=None):
        return self.put("runs/" + name + "/run.json", json.dumps({"status": "completed", "outputs": outputs or {}}))

    def test_requires_complete_assessment_then_seal_and_explicit_decision(self):
        self.refused("fresh direction checkpoint", "check")
        path = self.success("start")
        self.refused("Incomplete direction review", "seal", path)
        assessment(path)
        self.refused("Seal the completed assessment", "decide", path, "proceed", "--words", "yes")
        self.success("seal", path)
        self.refused("user's words", "decide", path, "proceed", "--words", "  ")
        self.success("decide", path, "proceed", "--words", "Proceed.")
        self.success("check")
        self.refused("frozen", "seal", path)
        self.refused("already has a decision", "decide", path, "proceed", "--words", "Again")

    def test_all_evidence_changes_invalidate_including_new_results(self):
        self.record()
        self.put("runs/a/score.csv", "a,b\n1,2\n")
        self.approved()
        for path in ("PLAN.md", "runs/a/run.json", "runs/a/score.csv"):
            full = os.path.join(self.folder, path)
            original = direction.read(full)
            direction.write(full, original + "\n")
            self.refused("evidence changed", "check")
            direction.write(full, original)
        self.put("runs/a/new.csv", "new result\n")
        self.refused("evidence changed", "check")
        os.unlink(os.path.join(self.folder, "runs/a/new.csv"))
        self.record("new")
        self.refused("evidence changed", "check")

    def test_changed_evidence_during_panel_cannot_be_resealed(self):
        self.record()
        path = self.review()
        self.put("runs/a/new.txt", "New evidence.")
        self.refused("evidence changed", "seal", path)
        self.refused("evidence changed", "decide", path, "proceed", "--words", "yes")

    def test_additional_visible_evidence_is_pinned_but_report_prose_is_not(self):
        baseline = self.put("../../literature/notes/baseline.md", "Visible baseline.")
        path = self.review("proceed", "--evidence", baseline)
        self.success("decide", path, "proceed", "--words", "yes")
        self.put("report/report.tex", "New report prose.")
        self.put("figures/curve.csv", "Rendering inputs not judged by this panel.")
        self.success("check")
        direction.write(baseline, "Changed baseline.")
        self.refused("evidence changed", "check")

    def test_editing_inventory_and_decided_assessment_is_refused(self):
        path = self.review()
        original = direction.read(path)
        direction.write(path, original.replace("sha256:", "sha256:" + "0", 1))
        self.refused("Incomplete direction review", "seal", path)
        direction.write(path, original)
        self.success("decide", path, "proceed", "--words", "yes")
        direction.write(path, original.replace("Synthetic assessment", "Edited assessment"))
        self.refused("decided direction review was edited", "check")

    def test_user_can_disagree_only_with_a_reason_and_stop_needs_route(self):
        path = self.review("stop")
        self.refused("--reason", "decide", path, "proceed", "--words", "yes")
        self.refused("--route", "decide", path, "stop", "--words", "stop")
        self.success("decide", path, "proceed", "--words", "Proceed anyway", "--reason", "The gap is acceptable.")
        self.success("check")

    def test_stop_report_and_abandon_routes(self):
        path = self.review("stop")
        self.success("decide", path, "stop", "--words", "Report the negative result.", "--route", "report")
        self.success("check")
        path = self.review("stop")
        self.success("decide", path, "stop", "--words", "Abandon it.", "--route", "abandon")
        self.refused("abandonment route", "check")
        self.assertTrue(direction.problems(self.folder, "executing"))
        self.assertEqual(direction.problems(self.folder, "closed", abandoned=True), [])

    def test_reopening_invalidates_even_without_any_evidence_change(self):
        self.approved()
        direction.reopen(self.folder, "V1")
        self.refused("fresh direction checkpoint", "check")
        self.approved()
        self.success("check")
        journal = direction.read(os.path.join(self.folder, direction.JOURNAL))
        self.assertNotIn("validator output", journal)

    def test_review_started_before_reopening_cannot_approve_afterwards(self):
        path = self.review()
        direction.reopen(self.folder, "V1")
        self.refused("reopened", "decide", path, "proceed", "--words", "yes")

    def test_accepted_waves_are_required_before_review(self):
        self.put("STATE.md", STATE.replace("**Accepted:** 2026-12-19 by user: enough.", ""))
        self.refused("All waves must be accepted", "start")
        self.assertFalse(os.path.exists(os.path.join(self.folder, "reviews")))

    def test_standard_output_symlink_is_hashed_and_unavailable_outputs_refuse(self):
        output = self.put("../../outputs/toy/a/score.csv", "1,2\n")
        self.record(outputs={"outputs/score.csv": {"sha256": reviews.sha256_of(output)}})
        link = os.path.join(self.folder, "runs/a/outputs")
        os.symlink(os.path.dirname(output), link)
        self.approved()
        direction.write(output, "3,4\n")
        self.refused("evidence changed", "check")
        os.unlink(output)
        self.refused("Recorded result unavailable", "check")

    def test_standard_outputs_work_from_a_separate_git_worktree(self):
        def git(folder, *args):
            result = subprocess.run(["git", "-C", folder] + list(args), stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        git(self.project, "init", "-q")
        git(self.project, "add", ".")
        git(self.project, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "-qm", "Synthetic project")
        worktree = os.path.join(self.project, ".worktrees", "toy")
        git(self.project, "worktree", "add", "-qb", "toy", worktree)
        folder = os.path.join(worktree, "experiments", "toy")
        output = self.put("../../outputs/toy/a/result.txt", "Shared result.\n")
        os.makedirs(os.path.join(folder, "runs", "a"))
        direction.write(os.path.join(folder, "runs", "a", "run.json"),
                        json.dumps({"status": "completed", "outputs": {"outputs/result.txt": {}}}))
        os.symlink(os.path.dirname(output), os.path.join(folder, "runs", "a", "outputs"))
        self.assertEqual(direction.roots(folder), (worktree, self.project))
        self.assertEqual(direction.inventory(folder)["runs/a/outputs/result.txt"], reviews.sha256_of(output))

    def test_unfinished_and_unreadable_run_inventories_refuse(self):
        self.put("runs/a/run.json", '{"status":"running","outputs":{}}')
        self.refused("unfinished", "start")
        self.record()
        def unreadable_walk(top, onerror=None):
            onerror(PermissionError("Synthetic unreadable directory"))
            return iter(())
        with mock.patch.object(direction.os, "walk", side_effect=unreadable_walk):
            with self.assertRaisesRegex(direction.Refusal, "Cannot inventory all run evidence"):
                direction.inventory(self.folder)

    def test_failed_and_dead_runs_remain_evidence_after_waves_are_settled(self):
        self.record("failed")
        self.record("dead")
        for run in ("failed", "dead"):
            self.put("runs/" + run + "/run.json", json.dumps({"status": run, "outputs": {}}))
            self.put("runs/" + run + "/partial.txt", "Partial evidence remains available.\n")
        self.approved()
        self.success("check")
        self.put("runs/dead/partial.txt", "Changed partial evidence.\n")
        self.refused("evidence changed", "check")

    def test_new_pending_review_supersedes_prior_decision(self):
        self.approved()
        self.review()
        self.refused("fresh direction checkpoint", "check")

    def test_hidden_source_validator_results_and_private_config_are_never_evidence(self):
        self.put("AMBIGUITY.md", "**Paper:** `literature/notes/source.md`\n")
        self.put("../../literature/notes/source.md", "Hidden note.")
        self.put("../../literature/sources/source.pdf", "Hidden paper.")
        for path in ("../../literature/notes/source.md", "../../literature/sources/source.pdf",
                     "VALIDATION.md", "../../.agents/research.json"):
            self.refused("not direction evidence", "start", "--evidence", path)
        self.record()
        os.symlink(os.path.join(self.project, "literature/notes/source.md"), os.path.join(self.folder, "runs/a/leak.md"))
        self.refused("not direction evidence", "start")
        self.assertFalse(os.path.isdir(os.path.join(self.folder, "reviews")))

    def test_arbitrary_output_symlinks_are_refused(self):
        self.record()
        outside = os.path.join(self.temp.name, "outside")
        os.makedirs(outside)
        os.symlink(outside, os.path.join(self.folder, "runs/a/outputs"))
        self.refused("standard shared output", "start")

    def test_approach_change_needs_new_plan_review_and_one_change_then_more(self):
        old_plan_review = reviews.new("plan", self.folder)
        direction.write(old_plan_review, "# Review: plan\n\n**Date:** 2026-12-19\n**Roles:** fixture\n\n## Findings\n\nNone.\n\n## Summary\n\nReviewed.\n")
        path = self.review("change-approach")
        self.success("decide", path, "change-approach", "--words", "Try the bounded alternative.")
        self.assertEqual(direction.status_phase(self.folder), ("planned", "planning"))
        self.assertTrue(direction.problems(self.folder, "executing"))
        self.refused("dated", "resume", "--amendment", "missing", "--adr", "decisions/0001.md", "--plan-review", old_plan_review)
        self.put("PLAN.md", PLAN.replace("None.", "### 2026-12-20 Alternative\n\nApproved alternative: [ADR](decisions/0001.md)."))
        self.put("decisions/0001.md", "# ADR 0001\n\nApproved bounded alternative.\n")
        reviews.seal(old_plan_review, ["PLAN.md"])
        args = ("--amendment", "2026-12-20 Alternative", "--adr", "decisions/0001.md", "--plan-review")
        self.refused("new plan review", "resume", *args, old_plan_review)
        new_plan_review = reviews.new("plan", self.folder)
        direction.write(new_plan_review, direction.read(old_plan_review))
        self.success("resume", *args, new_plan_review)
        self.assertEqual(direction.status_phase(self.folder), ("active", "executing"))
        self.assertEqual(direction.problems(self.folder, "executing"), [])
        original = direction.read(os.path.join(self.folder, "PLAN.md"))
        self.put("PLAN.md", original + "\nChanged after plan review.\n")
        self.assertIn("amended plan changed", direction.problems(self.folder, "executing")[0])
        self.put("PLAN.md", original)
        self.put("decisions/0001.md", "Edited after approval.")
        self.assertIn("adr changed", direction.problems(self.folder, "executing")[0])
        self.put("decisions/0001.md", "# ADR 0001\n\nApproved bounded alternative.\n")
        self.put("STATE.md", STATE)
        next_review = self.review("change-approach")
        criterion = dict(reviews.sections_of(direction.read(next_review)))["Original criterion"]
        self.assertEqual(criterion, "Beat the visible baseline under equal conditions.")
        self.refused("One approach change", "decide", next_review, "change-approach", "--words", "try again")
        self.success("decide", next_review, "change-approach", "--words", "try again", "--more", "I approve a second change.")
        self.assertEqual(sum(event["kind"] == "decision" for event in direction.load(self.folder)["events"]), 2)

    def test_resume_uses_exact_amendment_heading_and_adr_link(self):
        path = self.review("change-approach")
        self.success("decide", path, "change-approach", "--words", "Try the alternative.")
        adr = "decisions/0001.md"
        self.put(adr, "# ADR 0001\n\nApproved alternative.\n")
        prefix = ("### 2026-12-20 Alternative rejected\n\n[Old link](decisions/0001.md).\n\n"
                  "### 2026-12-20 Alternative\n\nThis mentions decisions/0001.md but does not link it.\n\n"
                  "### 2026-12-21 Later\n\n[Later link](decisions/0001.md).\n")
        self.put("PLAN.md", PLAN.replace("None.", prefix))
        plan_review = reviews.new("plan", self.folder)
        direction.write(plan_review, "# Review: plan\n\n**Date:** 2026-12-20\n**Roles:** fixture\n\n"
                        "## Findings\n\nNone.\n\n## Summary\n\nReviewed.\n")
        reviews.seal(plan_review, ["PLAN.md"])
        args = ("--amendment", "2026-12-20 Alternative", "--adr", adr, "--plan-review", plan_review)
        self.refused("must link a nonempty ADR", "resume", *args)
        self.put("PLAN.md", PLAN.replace("None.", prefix.replace(
            "This mentions decisions/0001.md but does not link it.", '[ADR](<decisions/0001.md> "Approved alternative").')))
        reviews.seal(plan_review, ["PLAN.md"])
        self.success("resume", *args)

    def test_resumed_plan_changes_block_execution_and_plan_only_gate(self):
        path = self.review("change-approach")
        self.success("decide", path, "change-approach", "--words", "Try another approach.")
        self.put("STATE.md", STATE.replace("`verifying`", "`executing`"))
        found = direction.problems(self.folder, "executing")
        self.assertIn("Resume the approach change", found[0])
        result = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "check_experiment.py"), "--plan"], cwd=self.folder,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertIn("Resume the approach change", result.stderr)

    def test_legacy_exemption_is_explicit_closed_only_and_invalidated(self):
        self.refused("closed, unmarked", "grandfather", "--words", "Legacy")
        self.put("README.md", "# Toy\n\n**Status:** `finished`\n")
        self.put("STATE.md", STATE.replace("`verifying`", "`closed`"))
        self.success("grandfather", "--words", "This experiment was closed before the upgrade.")
        self.success("check")
        self.refused("closed, unmarked", "grandfather", "--words", "Again")
        self.record()
        self.refused("legacy exemption ended", "check")
        direction.reopen(self.folder, "V1")
        os.unlink(os.path.join(self.folder, "runs/a/run.json"))
        os.rmdir(os.path.join(self.folder, "runs/a"))
        self.refused("fresh direction checkpoint", "check")

    def test_legacy_expiry_does_not_revive_when_observed_changes_are_restored(self):
        self.put("README.md", "**Status:** `finished`\n")
        self.put("STATE.md", "**Phase:** `closed`\n")
        self.success("grandfather", "--words", "Previously closed.")
        self.put("PLAN.md", PLAN + "\nChanged.\n")
        self.refused("legacy exemption ended", "check")
        self.put("PLAN.md", PLAN)
        self.refused("legacy exemption ended", "check")
        self.assertEqual(direction.load(self.folder)["events"][-1]["kind"], "legacy-ended")

    def test_observed_legacy_reopening_expires_during_execution_checks(self):
        self.put("README.md", "**Status:** `finished`\n")
        self.put("STATE.md", "**Phase:** `closed`\n")
        self.success("grandfather", "--words", "Previously closed.")
        self.put("README.md", "**Status:** `active`\n")
        self.put("STATE.md", STATE.replace("`verifying`", "`executing`"))
        self.assertEqual(direction.problems(self.folder, "executing"), [])
        self.put("README.md", "**Status:** `finished`\n")
        self.put("STATE.md", "**Phase:** `closed`\n")
        self.refused("legacy exemption ended", "check")

    def test_superseded_panel_cannot_be_sealed_or_decided(self):
        old = self.review()
        self.review()
        self.refused("superseded", "seal", old)
        self.refused("superseded", "decide", old, "proceed", "--words", "yes")

    def test_frozen_historical_review_is_checked_before_execution_or_new_panel(self):
        path = self.approved()
        direction.write(path, direction.read(path) + "\nEdited history.\n")
        self.assertIn("decided direction review was edited", direction.problems(self.folder, "executing")[0])
        self.refused("decided direction review was edited", "start")

    def test_accepted_critical_direction_findings_need_settled_patch_logs(self):
        path = self.review()
        finding = ("### 1. Evidence gap\n\n- **Severity:** critical\n"
                   "- **Role:** methods\n- **Where:** PLAN.md\n"
                   "- **Finding:** Missing evidence.\n- **Fix:** Restore evidence.\n"
                   "- **Decision:** accepted: restore it.\n")
        direction.write(path, direction.read(path).replace("## Findings\n\nNone.", "## Findings\n\n" + finding))
        self.refused("Settle direction review fixes", "seal", path)

    def test_journal_rejects_broken_event_links_without_tracebacks(self):
        self.approved()
        path = os.path.join(self.folder, direction.JOURNAL)
        original = json.loads(direction.read(path))
        variants = []
        missing_start = json.loads(json.dumps(original))
        missing_start["events"][0]["review"] = "reviews/missing.md"
        variants.append(missing_start)
        unmatched_seal = json.loads(json.dumps(original))
        unmatched_seal["events"][1]["sha256"] = "0" * 64
        variants.append(unmatched_seal)
        bad_resume = json.loads(json.dumps(original))
        bad_resume["events"].append(dict(id=4, kind="resume", date="2026-12-20", decision=1,
                                          plan="0" * 64, adr="decisions/1.md", adr_hash="0" * 64,
                                          plan_review="reviews/plan.md", review_hash="0" * 64,
                                          amendment="2026-12-20 Alternate"))
        variants.append(bad_resume)
        bad_generation = json.loads(json.dumps(original))
        bad_generation["events"][0]["generation"] = 99
        variants.append(bad_generation)
        for value in variants:
            direction.write(path, json.dumps(value))
            self.refused("DIRECTION.json", "check")
        direction.write(path, json.dumps(original))
        self.success("check")

    def test_interrupted_change_keeps_decision_and_execution_blocked(self):
        path = self.review("change-approach")
        real_transition = direction.transition

        def interrupted(folder, phase, next_step, apply=True):
            if apply:
                raise OSError("Injected phase write failure")
            return real_transition(folder, phase, next_step, apply=False)

        with mock.patch.object(direction, "transition", side_effect=interrupted):
            with self.assertRaisesRegex(OSError, "Injected"):
                direction.decide(self.folder, path, "change-approach", "Try another approach.")
        data = direction.load(self.folder)
        self.assertEqual(data["events"][-1]["outcome"], "change-approach")
        self.assertIn("Resume the approach change", direction.problems(self.folder, "executing")[0])

    def test_required_marker_cannot_be_grandfathered_and_malformed_journal_refuses(self):
        self.put("README.md", "**Status:** `finished`\n")
        self.put("STATE.md", "**Phase:** `closed`\n")
        self.put(direction.JOURNAL, '{"version":1,"required":true,"events":[]}')
        self.refused("closed, unmarked", "grandfather", "--words", "Legacy")
        for data in ("[]", "{", '{"version":1,"required":true,"events":[{}]}'):
            self.put(direction.JOURNAL, data)
            self.refused("DIRECTION.json", "check")

    def test_journal_symlink_is_refused_before_opening_its_target(self):
        target = os.path.join(self.temp.name, "synthetic-private.json")
        direction.write(target, '{"synthetic":"not workflow data"}')
        os.symlink(target, os.path.join(self.folder, direction.JOURNAL))
        with mock.patch.object(direction, "read") as reading:
            with self.assertRaisesRegex(direction.Refusal, "must not be a symlink"):
                direction.load(self.folder)
            reading.assert_not_called()
        self.refused("must not be a symlink", "check")
        os.unlink(target)
        self.refused("must not be a symlink", "check")

    def test_direction_review_cap_is_separate_from_pivot_cap(self):
        for index in range(3):
            path = self.review()
            self.success("decide", path, "proceed", "--words", "Proceed")
        self.refused("already holds 3", "start")
        path = self.review("proceed", "--more", "I want a fourth review.")
        self.assertIn("**More:** I want a fourth review.", direction.read(path))
        with self.assertRaisesRegex(ValueError, "direction.py start"):
            reviews.new("direction", self.folder)
        with self.assertRaisesRegex(ValueError, "direction.py seal"):
            reviews.seal(path, ["PLAN.md"])

    def test_append_keeps_the_journal_mode_and_leaves_data_alone_on_failure(self):
        data = {"events": []}
        mask = os.umask(0o022)
        try:
            direction.append(self.folder, data, "note")
        finally:
            os.umask(mask)
        journal = os.path.join(self.folder, direction.JOURNAL)
        self.assertEqual(os.stat(journal).st_mode & 0o777, 0o644)
        os.chmod(journal, 0o664)
        direction.append(self.folder, data, "note")
        self.assertEqual(os.stat(journal).st_mode & 0o777, 0o664)
        self.assertEqual([event["id"] for event in data["events"]], [1, 2])
        with mock.patch.object(direction.os, "replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                direction.append(self.folder, data, "note")
        self.assertEqual(len(data["events"]), 2)
        self.assertEqual(len(json.loads(direction.read(journal))["events"]), 2)
        self.assertEqual([name for name in os.listdir(self.folder) if name.startswith(".direction-")], [])

    def test_python_36_and_no_bytecode(self):
        ast.parse(direction.read(SCRIPT), feature_version=(3, 6))
        self.approved()
        self.assertFalse(os.path.exists(os.path.join(TOOLS, "__pycache__")))


if __name__ == "__main__":
    unittest.main()
