# The files backend

Each question is `roadmap/<slug>.md` in the project folder. The folder itself
is the Roadmap item. The files are shared: write them in the project folder,
also when this session works in the worktree of an experiment, and commit them
there at once with `shared.py` (see Parallel work in the research-skills rules).

| Step | Command |
|---|---|
| Show | `python3 .agents/skills/harness/roadmap.py list` prints one line per question: slug, status, title, and the blockers not yet answered or dropped. |
| Add | `python3 .agents/skills/harness/roadmap.py new <slug>` prints the path. Fill in the title and every section. |
| Block | Under the status line, write `**Blocked by:** <slug>, <slug>`. |
| Check | `python3 .agents/skills/harness/roadmap.py check` checks every question; name files to check only those. It also finds unknown blockers, cycles, and experiments on a question whose blockers are still open. |
| Commit | `python3 .agents/skills/harness/shared.py commit -m "Roadmap: <what changed>" roadmap/<slug>.md ...` |

To move away from files, add the line `**Moved to:** <link>` under the status
line of each file, and commit. Leave the files in place.
