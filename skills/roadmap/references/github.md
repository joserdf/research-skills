# The GitHub backend

The setting is `{"backend": "github", "repo": "<owner>/<name>", "root": <number>}`:
- `repo` is the repository;
- `root` is the number of the Roadmap issue.

Each question is an issue, a sub-issue of the Roadmap issue, with the
question's text as its body. Use the `gh` CLI, logged in with `gh auth status`.
Run no write without the user's approval, and add no labels.

Sub-issue and dependency calls take the issue's `id`, a large number, not its
`#number`. Get it with:

    gh api repos/<repo>/issues/<number> --jq .id

| Step | Command |
|---|---|
| Make the Roadmap issue | `gh issue create --repo <repo> --title "Roadmap" --body-file <file>`, with a body of one paragraph: what the project wants to find out, and that each sub-issue is one research question. Then `roadmap.py use github repo=<repo> root=<number>`. |
| Show | `gh api repos/<repo>/issues/<root>/sub_issues --paginate --jq '.[] \| [.number, .state, .title] \| @tsv'`. Then read each open one's status line with `gh issue view <number> --repo <repo> --json body --jq .body`. |
| Blockers of one | `gh api repos/<repo>/issues/<number>/dependencies/blocked_by --jq '.[].number'` |
| Check a body | `gh issue view <number> --repo <repo> --json body --jq .body \| python3 .agents/skills/harness/roadmap.py check --body -`, or `check --body <file>` before creating. |
| Add | Write the body to a file in the scratchpad, check it, then `gh issue create --repo <repo> --title "<title>" --body-file <file>`. Attach it with `gh api -X POST repos/<repo>/issues/<root>/sub_issues -F sub_issue_id=<id>`. |
| Block | `gh api -X POST repos/<repo>/issues/<number>/dependencies/blocked_by -F issue_id=<id of the blocking issue>` |
| Unblock | `gh api -X DELETE repos/<repo>/issues/<number>/dependencies/blocked_by/<id of the blocking issue>` |
| Change | `gh issue edit <number> --repo <repo> --body-file <file>`. For `answered` use `gh issue close <number> --repo <repo> --reason completed`; for `dropped`, `--reason "not planned"`. Going back to `open` needs `gh issue reopen`. |

The body keeps the `# Question: <title>` line, the same title as the issue, so
that every backend holds the same text. Blockers are native relations only.
The body has no `**Blocked by:**` line.

To move away from GitHub, comment `Moved to <link>` on each issue with
`gh issue comment`. Close nothing.
