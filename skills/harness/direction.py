#!/usr/bin/env python3
"""The direction checkpoint, before validators and reporting.

From an experiment folder:
    direction.py start [--evidence PATH]... [--more "user words"]
    direction.py seal REVIEW
    direction.py decide REVIEW proceed|change-approach|stop --words WORDS
                        [--reason REASON] [--route report|abandon] [--more WORDS]
    direction.py resume --amendment HEADING --adr PATH --plan-review REVIEW
    direction.py check
    direction.py grandfather --words WORDS

Reviews hold the assessment and closed evidence inventory. DIRECTION.json is
an append-only workflow journal, not a tamper-proof security audit. It never
contains validator output. New experiments carry a required marker; only
closed, unmarked legacy experiments can be grandfathered explicitly.

Pattern inspired by ARIS PR #532 (MIT); independently implemented here.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import stat
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reviews  # noqa: E402
import waves  # noqa: E402
import worktrees  # noqa: E402

JOURNAL = "DIRECTION.json"
SECTIONS = ["Original criterion", "Contribution", "Baseline comparability", "Gaps",
            "Deciding comparison", "Recommendation", "Findings", "Summary"]
OUTCOMES = ("proceed", "change-approach", "stop")
KINDS = ("start", "seal", "decision", "resume", "reopen", "legacy", "legacy-ended")
DIGEST = re.compile(r"^[0-9a-f]{64}$")


class Refusal(ValueError):
    pass


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def packed(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(packed(value).encode("utf-8")).hexdigest()


def words(value):
    if not isinstance(value, str) or not value.strip():
        raise Refusal("Record the user's words, not an empty approval or a bare flag.")
    return " ".join(value.split())


def inside(path, root):
    return path == root or path.startswith(root + os.sep)


def roots(folder):
    checkout = os.path.dirname(os.path.dirname(os.path.abspath(folder)))
    try:
        project = worktrees.project_folder(folder)
    except worktrees.Refusal:
        project = checkout
    return checkout, project


def status_phase(folder):
    def field(file, name):
        text = read(os.path.join(folder, file))
        found = re.search(r"(?m)^\*\*{}:\*\* `(\w+)`".format(name), text)
        return found.group(1) if found else None
    return field("README.md", "Status"), field("STATE.md", "Phase")


def load(folder):
    path = os.path.join(folder, JOURNAL)
    if os.path.islink(path):
        raise Refusal("DIRECTION.json must not be a symlink.")
    if not os.path.exists(path):
        return {"version": 1, "required": True, "events": []}
    try:
        data = json.loads(read(path))
    except (OSError, ValueError):
        raise Refusal("DIRECTION.json cannot be read as JSON.")
    if (not isinstance(data, dict) or data.get("version") != 1 or data.get("required") is not True
            or not isinstance(data.get("events"), list)):
        raise Refusal("DIRECTION.json needs version 1, required: true and an events list.")
    for index, event in enumerate(data["events"], 1):
        if (not isinstance(event, dict) or event.get("id") != index or event.get("kind") not in KINDS
                or not re.match(r"^\d{4}-\d{2}-\d{2}$", str(event.get("date", "")))):
            raise Refusal("DIRECTION.json has a malformed or out-of-order event.")
        kind = event["kind"]
        needed = {"start": ("review", "inventory", "criterion"), "seal": ("review", "sha256"),
                  "decision": ("review", "sha256", "outcome", "words"),
                  "resume": ("decision", "plan", "adr", "adr_hash", "plan_review", "review_hash", "amendment"),
                  "reopen": (), "legacy": ("words", "inventory"),
                  "legacy-ended": ("reason",)}[kind]
        if any(not event.get(key) for key in needed):
            raise Refusal("DIRECTION.json: {} event lacks required fields.".format(kind))
        if any(not isinstance(event[key], str) for key in needed if key != "decision"):
            raise Refusal("DIRECTION.json: {} event has a non-text field.".format(kind))
        if kind == "reopen" and not any(isinstance(event.get(key), str) and event[key].strip()
                                        for key in ("validator", "reason")):
            raise Refusal("DIRECTION.json: reopen event needs its validator or reason.")
        if kind == "start" and (type(event.get("generation")) is not int or event["generation"] < 0):
            raise Refusal("DIRECTION.json: start event needs a reopening generation.")
        if kind == "resume" and (type(event["decision"]) is not int or not 0 < event["decision"] < index):
            raise Refusal("DIRECTION.json: resume event must refer to an earlier decision.")
        if kind == "decision" and event["outcome"] == "change-approach":
            prior = data["events"][:index - 1]
            if any(item.get("kind") == "decision" and item.get("outcome") == "change-approach" for item in prior):
                words(event.get("more"))
            old = event.get("plan_reviews")
            if not isinstance(old, list):
                raise Refusal("DIRECTION.json: approach-change decision needs its prior plan-review list.")
            for path in old:
                review_path(folder, path)
        if kind == "decision":
            if event["outcome"] not in OUTCOMES or (event["outcome"] == "stop" and event.get("route") not in ("report", "abandon")):
                raise Refusal("DIRECTION.json has an invalid decision outcome/route.")
            if event["outcome"] != "stop" and event.get("route"):
                raise Refusal("Only stop has a report/abandon route.")
        if kind in ("start", "seal", "decision"):
            review_path(folder, event["review"])
        for key in ("sha256", "inventory", "adr_hash", "review_hash", "plan"):
            if key in event and (not isinstance(event[key], str) or not DIGEST.match(event[key])):
                raise Refusal("DIRECTION.json has an invalid {} hash.".format(key))
    # Validate links, not just shapes: malformed journals must fail closed.
    starts, seals, decided = {}, {}, set()
    generation, criterion, latest = 0, None, None
    for event in data["events"]:
        kind = event["kind"]
        rel = event.get("review")
        if kind == "start":
            if rel in starts or event["generation"] != generation:
                raise Refusal("DIRECTION.json has a duplicate start or invalid reopening generation.")
            if criterion is not None and event["criterion"] != criterion:
                raise Refusal("DIRECTION.json must preserve the original criterion.")
            criterion = event["criterion"]
            starts[rel] = event
            latest = event
        elif kind in ("seal", "decision"):
            if rel not in starts or rel in decided or latest is not starts[rel]:
                raise Refusal("DIRECTION.json links a seal/decision to an obsolete or missing start.")
            if starts[rel]["generation"] != generation:
                raise Refusal("DIRECTION.json links a seal/decision across reopening.")
            if kind == "seal":
                seals[rel] = event["sha256"]
            else:
                words(event["words"])
                if seals.get(rel) != event["sha256"]:
                    raise Refusal("DIRECTION.json decision does not match its sealed assessment.")
                decided.add(rel)
                latest = event
        elif kind == "resume":
            linked = data["events"][event["decision"] - 1]
            if linked is not latest or linked["kind"] != "decision" or linked["outcome"] != "change-approach":
                raise Refusal("DIRECTION.json resume must link the current approach-change decision.")
            review_path(folder, event["plan_review"])
        elif kind == "reopen":
            generation += 1
            latest = event
        elif kind == "legacy":
            if event["id"] != 1:
                raise Refusal("DIRECTION.json legacy exemption must be the first event.")
            words(event["words"])
            latest = event
        elif kind == "legacy-ended":
            if latest is None or latest["kind"] != "legacy":
                raise Refusal("DIRECTION.json legacy-ended event has no current exemption.")
            latest = event
    frozen_check(folder, data)
    return data


def frozen_check(folder, data):
    for event in data["events"]:
        if event["kind"] == "decision" and reviews.sha256_of(os.path.join(folder, event["review"])) != event["sha256"]:
            raise Refusal("A decided direction review was edited; restore its recorded version and start a new review.")


def file_mode(path):
    """The mode a rewrite of path keeps: the file's own, else what a plain open() would give."""
    try:
        return os.stat(path).st_mode & 0o777
    except OSError:
        mask = os.umask(0)
        os.umask(mask)
        return 0o666 & ~mask


def append(folder, data, kind, **fields):
    """Write the journal with one more event, atomically; data gains the event only once it is written."""
    event = dict(fields, id=len(data["events"]) + 1, kind=kind, date=datetime.date.today().isoformat())
    journal = os.path.join(folder, JOURNAL)
    fd, temporary = tempfile.mkstemp(prefix=".direction-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(dict(data, events=data["events"] + [event]), indent=2, sort_keys=True) + "\n")
        os.chmod(temporary, file_mode(journal))
        os.replace(temporary, journal)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    data["events"].append(event)
    return event


def review_path(folder, path):
    if not isinstance(path, str):
        raise Refusal("A review must name a file in this experiment's reviews/ folder.")
    full = os.path.abspath(os.path.join(folder, path))
    if (os.path.dirname(full) != os.path.join(os.path.abspath(folder), "reviews")
            or not full.endswith(".md") or os.path.islink(full)
            or os.path.realpath(os.path.dirname(full)) != os.path.dirname(full)):
        raise Refusal("A review must name a regular file in this experiment's reviews/ folder.")
    return os.path.relpath(full, folder).replace(os.sep, "/")


def permitted(folder, path, output_root=None):
    """Validate a path before opening it, including its resolved symlink target."""
    import vault
    import reproduction
    checkout, project = roots(folder)
    full = os.path.abspath(os.path.join(folder, path))
    real = os.path.realpath(full)
    allowed = [os.path.realpath(checkout), os.path.realpath(project)]
    if output_root:
        allowed.append(os.path.realpath(output_root))
    if not any(inside(real, root) for root in allowed):
        raise Refusal("Evidence must stay in the project or its standard shared run outputs.")
    forbidden = {".git", ".agents", ".claude", ".config", ".ssh", "reviews"}
    for candidate in (full, real):
        if any(part in forbidden for part in candidate.split(os.sep)):
            raise Refusal("Private configuration and review files are not direction evidence.")
        if os.path.basename(candidate) in ("VALIDATION.md", "opencode.json", JOURNAL):
            raise Refusal("Validator results and workflow bookkeeping are not direction evidence.")
    for root in set([checkout, project]):
        private = vault.vault_of(root)
        if private and inside(real, private):
            raise Refusal("The validator vault is not direction evidence.")
        hidden = vault.settings(root).get("hidden", {}).get(os.path.basename(folder), {})
        name = hidden.get("paper") or reproduction.paper_of(folder)
        if name:
            for candidate in (full, real):
                sources = os.path.join(root, "literature", "sources", name)
                note = os.path.join(root, "literature", "notes", name + ".md")
                if candidate.startswith(sources) or candidate == note:
                    raise Refusal("The reproduction's source paper and note are not direction evidence.")
    if not stat.S_ISREG(os.stat(full).st_mode):
        raise Refusal("Evidence must be a readable regular file: {}".format(path))
    return full


def unreadable(error):
    raise Refusal("Cannot inventory all run evidence: {}".format(error))


def inventory(folder, extra=()):
    """Hash a closed run inventory, refusing unavailable recorded outputs."""
    folder = os.path.abspath(folder)
    found = {"PLAN.md": reviews.sha256_of(permitted(folder, "PLAN.md"))}
    checkout, project = roots(folder)
    run_top = os.path.join(folder, "runs")
    if os.path.islink(run_top):
        raise Refusal("runs/ must not be a symlink.")
    if os.path.isdir(run_top):
        for run in sorted(os.listdir(run_top)):
            directory = os.path.join(run_top, run)
            if os.path.islink(directory):
                raise Refusal("Run directories must not be symlinks.")
            if not os.path.isdir(directory):
                raise Refusal("Unexpected file in runs/: {}".format(run))
            record = os.path.join(directory, "run.json")
            if not os.path.isfile(record):
                raise Refusal("runs/{}/run.json is missing; finish or remove the incomplete run first.".format(run))
            permitted(folder, os.path.relpath(record, folder))
            try:
                meta = json.loads(read(record))
            except ValueError:
                raise Refusal("runs/{}/run.json is not valid JSON.".format(run))
            if not isinstance(meta, dict) or meta.get("status") not in ("completed", "failed", "dead"):
                raise Refusal("runs/{} is unfinished; settle it before the checkpoint.".format(run))
            outputs = meta.get("outputs", {})
            if not isinstance(outputs, dict):
                raise Refusal("run.json outputs must be an object.")
            for path in outputs:
                full = os.path.abspath(os.path.join(directory, path))
                if not inside(full, directory) or not os.path.isfile(full):
                    raise Refusal("Recorded result unavailable: runs/{}/{}. Restore it before review.".format(run, path))
            output_link = os.path.join(directory, "outputs")
            expected = os.path.join(project, "outputs", os.path.basename(folder), run)
            if os.path.islink(output_link) and os.path.realpath(output_link) != os.path.realpath(expected):
                raise Refusal("runs/{}/outputs must link to its standard shared output directory.".format(run))
            tops = [directory] + ([output_link] if os.path.islink(output_link) else [])
            for top in tops:
                for parent, dirs, files in os.walk(top, onerror=unreadable):
                    for name in dirs:
                        path = os.path.join(parent, name)
                        if os.path.islink(path) and path != output_link:
                            raise Refusal("Nested result-directory symlinks are not supported; restore the files locally.")
                    for name in sorted(files):
                        full = os.path.join(parent, name)
                        rel = os.path.relpath(full, folder).replace(os.sep, "/")
                        safe = permitted(folder, rel, expected if inside(full, output_link) else None)
                        found[rel] = reviews.sha256_of(safe)
    for path in extra:
        full = permitted(folder, path)
        rel = os.path.relpath(full, folder).replace(os.sep, "/")
        found[rel] = reviews.sha256_of(full)
    return dict(sorted(found.items()))


def assessment_problems(text):
    clean = reviews.COMMENT.sub("", text)
    sections = dict(reviews.sections_of(clean))
    problems = ["direction: {} is empty.".format(name) for name in SECTIONS if not sections.get(name)]
    recommendation = sections.get("Recommendation", "")
    outcome, _, reason = recommendation.partition(":")
    if outcome.strip() not in OUTCOMES or not reason.strip():
        problems.append("direction: Recommendation must read proceed|change-approach|stop: <why>.")
    for category in ("contrary evidence", "protocol", "implementation", "budget"):
        if not re.search(r"(?im)^- {}: *\S".format(category), sections.get("Gaps", "")):
            problems.append("direction: Gaps needs '- {}: <evidence or None: why>'.".format(category))
    return problems


def accepted_waves(folder):
    # waves.py reads run records relative to cwd, as check_experiment.py does.
    previous = os.getcwd()
    try:
        os.chdir(folder)
        state = read("STATE.md")
        problems = waves.problems(state, "reporting", lambda path, kind:
                                  reviews.parse(path)[0] == kind and not reviews.parse(path)[2])
    finally:
        os.chdir(previous)
    if problems:
        raise Refusal("All waves must be accepted first: " + "; ".join(problems))


def start(folder, extra=(), more=None):
    folder = os.path.abspath(folder)
    status, phase = status_phase(folder)
    if status != "active" or phase != "verifying":
        raise Refusal("Start direction review at the active experiment's verifying phase, before validators.")
    accepted_waves(folder)
    data = load(folder)
    legacy_current(folder, data)
    snapshot = inventory(folder, extra)
    first = next((event for event in data["events"] if event["kind"] == "start"), None)
    criterion = first["criterion"] if first else dict(reviews.sections_of(
        reviews.COMMENT.sub("", read(os.path.join(folder, "PLAN.md"))))).get("Expected result", "").strip()
    if not criterion:
        raise Refusal("PLAN.md Expected result must state the original success criterion.")
    pending = problems(folder, "verifying")
    if pending:
        raise Refusal("; ".join(pending))
    path = reviews.new("direction", folder, more, direction_checkpoint=True)
    body = read(path)
    headers = "\n".join("**Covers:** `{}` sha256:{}".format(name, value) for name, value in snapshot.items())
    body = body.replace("\n## Findings", "\n{}\n\n## Original criterion\n\n{}\n\n"
                        "## Contribution\n\n<!-- Compare with the original criterion; name any revised goal separately. -->\n\n"
                        "## Baseline comparability\n\n<!-- Strongest credible visible baseline; comparable conditions or explicit gaps. -->\n\n"
                        "## Gaps\n\n- contrary evidence: <!-- evidence, or None: why -->\n"
                        "- protocol: <!-- evidence, or None: why -->\n"
                        "- implementation: <!-- evidence, or None: why -->\n"
                        "- budget: <!-- evidence, or None: why -->\n\n"
                        "## Deciding comparison\n\n<!-- One comparison most likely to change the decision, or None: why. -->\n\n"
                        "## Recommendation\n\n<!-- proceed|change-approach|stop: why -->\n\n## Findings".format(headers, criterion), 1)
    write(path, body)
    rel = review_path(folder, path)
    append(folder, data, "start", review=rel, inventory=digest(snapshot), criterion=criterion,
           generation=sum(event["kind"] == "reopen" for event in data["events"]))
    return path


def snapshot_check(folder, review, data):
    rel = review_path(folder, review)
    event = next((event for event in data["events"] if event["kind"] == "start" and event["review"] == rel), None)
    if event is None:
        raise Refusal("Start this direction review with direction.py start, not reviews.py new.")
    latest = latest_decision(data)
    if latest is None or latest.get("review") != rel:
        raise Refusal("This panel was superseded or validators reopened; start a fresh direction checkpoint.")
    text = read(os.path.join(folder, rel))
    kind, covers, problems = reviews.parse(os.path.join(folder, rel))
    if kind != "direction" or problems:
        raise Refusal("Incomplete direction review: " + "; ".join(problems))
    patches = reviews.patch_problems(os.path.join(folder, rel))
    if patches:
        raise Refusal("Settle direction review fixes first: " + "; ".join(patches))
    snapshot = dict(covers)
    if len(covers) != len(snapshot) or digest(snapshot) != event["inventory"]:
        raise Refusal("The initial evidence inventory was edited; start a new checkpoint.")
    if snapshot != inventory(folder, [name for name in snapshot if name != "PLAN.md" and not name.startswith("runs/")]):
        raise Refusal("Direction evidence changed or new results appeared; start a new checkpoint.")
    if dict(reviews.sections_of(reviews.COMMENT.sub("", text)))["Original criterion"] != event["criterion"]:
        raise Refusal("Keep the original success criterion unchanged.")
    if event.get("generation") != sum(item["kind"] == "reopen" for item in data["events"]):
        raise Refusal("Validators reopened after this checkpoint started; start a new checkpoint.")
    return rel


def seal(folder, review):
    data = load(folder)
    rel = review_path(folder, review)
    if any(event["kind"] == "decision" and event["review"] == rel for event in data["events"]):
        raise Refusal("A decided direction review is frozen; start a new checkpoint.")
    snapshot_check(folder, rel, data)
    append(folder, data, "seal", review=rel, sha256=reviews.sha256_of(os.path.join(folder, rel)))
    return rel


def transition(folder, phase, next_step, apply=True):
    path = os.path.join(folder, "STATE.md")
    text = read(path)
    text, count = re.subn(r"(?m)^\*\*Phase:\*\* `\w+`", "**Phase:** `{}`".format(phase), text, count=1)
    if count != 1 or "## Next step" not in text or "## History" not in text:
        raise Refusal("STATE.md needs Phase, Next step and History before changing phase.")
    text = re.sub(r"(?ms)(^## Next step\s*\n).*?(?=^## |\Z)",
                  lambda match: match.group(1) + "\n" + next_step + "\n\n", text, count=1)
    text = text.rstrip() + "\n- {} direction: {}\n".format(datetime.date.today().isoformat(), next_step)
    readme = os.path.join(folder, "README.md")
    status = "planned" if phase == "planning" else "active"
    original = read(readme)
    updated, count = re.subn(r"(?m)^\*\*Status:\*\* `\w+`", "**Status:** `{}`".format(status), original, count=1)
    if count != 1:
        raise Refusal("README.md needs its Status line before changing phase.")
    if apply:
        write(path, text)
        write(readme, updated)


def decide(folder, review, outcome, user_words, reason=None, route=None, more=None):
    data = load(folder)
    rel = snapshot_check(folder, review, data)
    if status_phase(folder) != ("active", "verifying"):
        raise Refusal("Record the direction decision at verifying, before validators.")
    accepted_waves(folder)
    if any(event["kind"] == "decision" and event["review"] == rel for event in data["events"]):
        raise Refusal("This review already has a decision; start a new checkpoint.")
    sealed = next((event for event in reversed(data["events"]) if event["kind"] == "seal" and event["review"] == rel), None)
    current = reviews.sha256_of(os.path.join(folder, rel))
    if sealed is None or sealed["sha256"] != current:
        raise Refusal("Seal the completed assessment with direction.py seal before recording its decision.")
    if outcome not in OUTCOMES or (outcome == "stop" and route not in ("report", "abandon")) or (outcome != "stop" and route):
        raise Refusal("Choose proceed, change-approach, or stop with --route report|abandon.")
    recommendation = dict(reviews.sections_of(read(os.path.join(folder, rel))))["Recommendation"].split(":", 1)[0].strip()
    if recommendation != outcome and not (reason or "").strip():
        raise Refusal("Disagreeing with the reviewer requires --reason in the user's words.")
    user_words = words(user_words)
    changes = sum(event["kind"] == "decision" and event["outcome"] == "change-approach" for event in data["events"])
    if outcome == "change-approach" and changes >= 1 and not (more or "").strip():
        raise Refusal("One approach change is already used. Recommend a new experiment; another needs --more with the user's words.")
    more_words = words(more) if more is not None else ""
    old_reviews = [review_path(folder, path) for path in reviews.review_files(folder)
                   if reviews.kind_of(path) == "plan"]
    next_step = "Approve a dated amendment and ADR, obtain a fresh sealed plan review, then direction.py resume."
    if outcome == "change-approach":
        transition(folder, "planning", next_step, apply=False)
    # Journal first: an interrupted phase edit must not lose an approved change.
    append(folder, data, "decision", review=rel, sha256=current, outcome=outcome, words=user_words,
           reason=reason or "", route=route, more=more_words, plan_reviews=old_reviews)
    if outcome == "change-approach":
        transition(folder, "planning", next_step)
    return outcome


def latest_decision(data):
    return next((event for event in reversed(data["events"]) if event["kind"] in
                 ("start", "decision", "reopen", "legacy", "legacy-ended")), None)


def resume_check(folder, event):
    for key, hash_key in (("adr", "adr_hash"), ("plan_review", "review_hash")):
        full = permitted(folder, event[key]) if key == "adr" else os.path.join(folder, review_path(folder, event[key]))
        if reviews.sha256_of(full) != event[hash_key]:
            raise Refusal("The approach-change {} changed; approve and review the amended plan again.".format(key))
    if reviews.sha256_of(os.path.join(folder, "PLAN.md")) != event["plan"]:
        raise Refusal("The amended plan changed after resume; obtain a fresh plan review.")


def resume(folder, amendment, adr, plan_review):
    data = load(folder)
    decision = latest_decision(data)
    if decision is None or decision["kind"] != "decision" or decision["outcome"] != "change-approach":
        raise Refusal("No change-approach decision is waiting for an amended plan.")
    if status_phase(folder) != ("planned", "planning"):
        raise Refusal("Resume an approach change from planned/planning.")
    sections = dict(reviews.sections_of(read(os.path.join(folder, "PLAN.md"))))
    amendments = sections.get("Amendments", "")
    heading = amendment.strip().lstrip("# ")
    matching = re.search(r"(?m)^### +{}[ \t]*\n([\s\S]*?)(?=^### |\Z)".format(re.escape(heading)), amendments + "\n")
    if not re.match(r"^\d{4}-\d{2}-\d{2}(?:\s|$)", heading) or matching is None:
        raise Refusal("--amendment must name an existing dated ### heading under PLAN.md Amendments.")
    adr_full = permitted(folder, adr)
    adr_rel = os.path.relpath(adr_full, folder).replace(os.sep, "/")
    links = re.findall(r'\]\((<[^<>]+>|[^()\s]+)(?:[ \t]+"[^"]*")?\)', matching.group(1))
    if not any(os.path.abspath(os.path.join(folder, link.strip("<>"))) == adr_full for link in links) or not read(adr_full).strip():
        raise Refusal("The dated amendment must link a nonempty ADR.")
    review = review_path(folder, plan_review)
    full = os.path.join(folder, review)
    kind, covers, problems = reviews.parse(full)
    plan_hash = reviews.sha256_of(os.path.join(folder, "PLAN.md"))
    if kind != "plan" or problems or dict(covers).get("PLAN.md") != plan_hash:
        raise Refusal("Resume needs a complete plan review sealed against the amended PLAN.md.")
    old_reviews = decision.get("plan_reviews", [])
    # Pin the list at decision time; mtimes cannot establish review chronology.
    if review in old_reviews:
        raise Refusal("Obtain a new plan review for this approach change.")
    original = dict(reviews.COVERS.findall(read(os.path.join(folder, decision["review"]))))
    if original.get("PLAN.md") == plan_hash:
        raise Refusal("An approach change needs a dated amendment, not the unchanged original plan.")
    if reviews.patch_problems(full):
        raise Refusal("Settle the amended plan review's patch logs first.")
    next_step = "Execute the amended plan; accept all waves, then obtain a new direction checkpoint before validators."
    transition(folder, "executing", next_step, apply=False)
    event = append(folder, data, "resume", decision=decision["id"], amendment=heading, adr=adr_rel,
                   adr_hash=reviews.sha256_of(adr_full), plan=plan_hash, plan_review=review,
                   review_hash=reviews.sha256_of(full))
    transition(folder, "executing", next_step)
    return event["plan_review"]


def reopen(folder, validator=None, reason=None):
    """A reopening: a failed validator sent back, or a closed experiment reopened in the user's words."""
    data = load(folder)
    if validator:
        append(folder, data, "reopen", validator=validator)
    else:
        append(folder, data, "reopen", reason=words(reason))


def grandfather(folder, user_words):
    if os.path.lexists(os.path.join(folder, JOURNAL)) or status_phase(folder) != ("finished", "closed"):
        raise Refusal("Only an already closed, unmarked legacy experiment can be grandfathered.")
    snapshot = inventory(folder)
    data = load(folder)
    append(folder, data, "legacy", words=words(user_words), inventory=digest(snapshot))
    return "Explicit legacy closure exemption recorded; reopening or changed evidence ends it."


def legacy_current(folder, data):
    """Persist observed expiry so restoring old bytes cannot revive an exemption."""
    decision = latest_decision(data)
    if decision is None or decision["kind"] != "legacy":
        return False
    try:
        current = (status_phase(folder) == ("finished", "closed")
                   and decision["inventory"] == digest(inventory(folder)))
    except (OSError, ValueError, worktrees.Refusal):
        append(folder, data, "legacy-ended", reason="Legacy evidence became unavailable or invalid.")
        raise
    if current:
        return True
    append(folder, data, "legacy-ended", reason="Legacy closure status or evidence changed.")
    return False


def require(folder, check_waves=True):
    """A current proceed or stop/report decision, or a still-closed legacy exemption."""
    data = load(folder)
    if legacy_current(folder, data):
        return
    decision = latest_decision(data)
    if decision and decision["kind"] == "legacy-ended":
        raise Refusal("The legacy exemption ended; obtain a fresh direction checkpoint.")
    if decision is None or decision["kind"] in ("start", "reopen"):
        raise Refusal("A fresh direction checkpoint and user decision are required before validators/reporting.")
    if decision["outcome"] not in ("proceed", "stop") or (decision["outcome"] == "stop" and decision.get("route") != "report"):
        raise Refusal("The direction decision does not authorize validators/reporting; follow its change or abandonment route.")
    if check_waves:
        accepted_waves(folder)
    snapshot_check(folder, decision["review"], data)


def problems(folder, phase, abandoned=False):
    if abandoned:
        return []
    try:
        data = load(folder)
        legacy_current(folder, data)
        if phase in ("reporting", "closed"):
            require(folder, check_waves=False)  # check_experiment checks waves separately
        decision = next((event for event in reversed(data["events"]) if event["kind"] == "decision"), None)
        if phase in ("executing", "verifying") and decision and decision["outcome"] == "stop" and decision.get("route") == "abandon":
            raise Refusal("Follow the user-approved abandonment route; do not execute more runs.")
        if phase in ("executing", "verifying") and decision and decision["outcome"] == "change-approach":
            event = next((item for item in reversed(data["events"]) if item["kind"] == "resume" and item["decision"] == decision["id"]), None)
            if event is None:
                raise Refusal("Resume the approach change with its amendment, ADR and fresh sealed plan review before executing.")
            resume_check(folder, event)
    except (OSError, ValueError, worktrees.Refusal) as error:
        return ["direction: " + str(error)]
    return []


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action")
    starting = sub.add_parser("start")
    starting.add_argument("--evidence", action="append", default=[])
    starting.add_argument("--more")
    for action in ("seal", "decide"):
        command = sub.add_parser(action)
        command.add_argument("review")
        if action == "decide":
            command.add_argument("outcome", choices=OUTCOMES)
            command.add_argument("--words", required=True)
            command.add_argument("--reason")
            command.add_argument("--route", choices=("report", "abandon"))
            command.add_argument("--more")
    command = sub.add_parser("resume")
    for name in ("amendment", "adr", "plan-review"):
        command.add_argument("--" + name, required=True)
    sub.add_parser("check")
    command = sub.add_parser("grandfather")
    command.add_argument("--words", required=True)
    args = parser.parse_args()
    folder = os.path.abspath(os.getcwd())
    try:
        if os.path.basename(os.path.dirname(folder)) != "experiments":
            raise Refusal("Call from inside experiments/<name>/.")
        if args.action == "start":
            print(start(folder, args.evidence, args.more))
        elif args.action == "seal":
            print(seal(folder, args.review))
        elif args.action == "decide":
            print(decide(folder, args.review, args.outcome, args.words, args.reason, args.route, args.more))
        elif args.action == "resume":
            print(resume(folder, args.amendment, args.adr, args.plan_review))
        elif args.action == "grandfather":
            print(grandfather(folder, args.words))
        elif args.action == "check":
            require(folder)
            print("Direction checkpoint is current.")
        else:
            parser.print_help()
            return 2
    except (OSError, ValueError, worktrees.Refusal) as error:
        print("direction: " + str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
