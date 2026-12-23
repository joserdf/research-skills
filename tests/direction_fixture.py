"""Known synthetic direction records for tests of OTHER gates, not reviewer judgments.

Direction behavior itself is exercised through the real CLI in test_direction.py.
This fixture deliberately does not repair invalid plans, waves or result hashes:
those are the independent errors that the calling tests are trying to isolate.
"""
import os
import sys

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "harness")
sys.dont_write_bytecode = True
sys.path.insert(0, TOOLS)
import direction
import reviews


def assessment(path, recommendation="proceed"):
    text = direction.read(path)
    headers = text.split("\n## ", 1)[0]
    criterion = dict(reviews.sections_of(reviews.COMMENT.sub("", text))).get("Original criterion", "Synthetic criterion.")
    bodies = {
        "Original criterion": criterion,
        "Contribution": "Synthetic fixture: the result is compared with the original criterion.",
        "Baseline comparability": "Synthetic baseline, same conditions and measure.",
        "Gaps": "\n".join("- {}: None: synthetic fixture.".format(category) for category in
                          ("contrary evidence", "protocol", "implementation", "budget")),
        "Deciding comparison": "None: the synthetic fixture makes no research claim.",
        "Recommendation": recommendation + ": synthetic fixture recommendation, not a real judgment.",
        "Findings": "None.", "Summary": "Synthetic assessment, not a real research review.",
    }
    headers = headers.replace("**Roles:** <!-- the roles the user chose, separated by commas -->", "**Roles:** synthetic fixture")
    direction.write(path, headers.rstrip() + "\n\n" + "\n\n".join(
        "## {}\n\n{}".format(name, bodies[name]) for name in direction.SECTIONS) + "\n")


def checkpoint(folder):
    """Author a known passing record without changing the caller's phase/status."""
    folder = os.path.abspath(folder)
    data = direction.load(folder)
    snapshot = direction.inventory(folder)
    first = next((event for event in data["events"] if event["kind"] == "start"), None)
    criterion = first["criterion"] if first else dict(reviews.sections_of(reviews.COMMENT.sub("", direction.read(
        os.path.join(folder, "PLAN.md"))))).get("Expected result", "Synthetic criterion.")
    path = reviews.new("direction", folder, more="Synthetic fixture renewal", direction_checkpoint=True)
    body = direction.read(path)
    body = body.replace("\n## Findings", "\n" + "\n".join(
        "**Covers:** `{}` sha256:{}".format(name, value) for name, value in snapshot.items()) +
        "\n\n## Original criterion\n\n" + criterion + "\n\n## Findings", 1)
    direction.write(path, body)
    assessment(path)
    rel = direction.review_path(folder, path)
    direction.append(folder, data, "start", review=rel, inventory=direction.digest(snapshot), criterion=criterion,
                     generation=sum(item["kind"] == "reopen" for item in data["events"]))
    digest = reviews.sha256_of(path)
    direction.append(folder, data, "seal", review=rel, sha256=digest)
    direction.append(folder, data, "decision", review=rel, sha256=digest, outcome="proceed",
                     words="Synthetic fixture approval", reason="", route=None, more="")
    return path
