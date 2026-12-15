# The Plane backend

The setting has three keys:

    {"backend": "plane", "workspace": "<slug>", "project": "<project id>", "root": "<work item id>"}

- `workspace` and `project` name the Plane project;
- `root` is the id of the Roadmap work item.

Each question is a work item, a child of the Roadmap work item, with the
question's text as its description. Use the Plane tools of the agent (the
`plane` MCP server: `workitem`, `workitem_relation`, `state`, `workitem_comment`).
In Claude Code they are deferred, so load their schemas with ToolSearch and
read them before the first call. Run no write without the user's approval.
Add no labels, no custom properties and no estimates.

| Step | What to call |
|---|---|
| Make the Roadmap work item | `workitem` create in the project, named "Roadmap". Its description is one paragraph: what the project wants to find out, and that each child is one research question. Then run `roadmap.py use plane workspace=<slug> project=<id> root=<id>`. |
| Show | `workitem` list in the project with a filter on the parent: the PQL `childOf("<identifier of the Roadmap item>")`. Read each item's description for its status line. |
| Check a description | Write the description as the template's Markdown in the scratchpad, then run `roadmap.py check --body <file>` on it before you create or change the item. |
| Add | `workitem` create with the question's title as its name, the Roadmap item as its parent, and the text as its description. When the tool takes HTML, write the same text with `<h1>`, `<h2>` and `<p>`. |
| Block | `workitem_relation` with the relation type `blocked_by`, from the blocked item to the blocking one. |
| Change | `workitem` update of the description. For `answered` and `dropped`, move the item to a state of the Completed or Cancelled group. Read the project's states with `state` list; never make a new state. |

To move away from Plane, add a `workitem_comment` "Moved to <link>" on each
item. Close nothing.
