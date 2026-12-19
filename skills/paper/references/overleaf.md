# A paper kept on Overleaf

An Overleaf project is a git repository. The paper folder, `papers/<slug>/`,
becomes a git submodule that tracks it: the project records which Overleaf
commit the paper is at, and the paper's own history stays on Overleaf, where
co-authors edit it.

## Before start

- The user creates the Overleaf project and gives you its git URL, from
  Overleaf's Menu, Integrations, Git: `https://git.overleaf.com/<project id>`.
- Reading may work without credentials; pushing needs the user's Overleaf git
  token. Never ask for the token in the chat and never write it in a file of
  the project. The user sets it in their git credential helper.

## Start

`paper.py start <slug> --experiments <a> --overleaf <url>` runs
`git submodule add <url> papers/<slug>` in the project folder, writes the
paper's files inside, and commits them inside the submodule. It pushes
nothing. Then:

1. Show the user what will be pushed (`git -C papers/<slug> log --oneline
   origin/HEAD..`). Ask before the push: `git -C papers/<slug> push`.
2. Record the submodule in the project:
   `python3 <harness>/shared.py commit -m "Start the paper <slug>" .gitmodules papers/<slug>`.
3. Tell the user to set `paper.tex` as the main document in Overleaf's Menu,
   and that Overleaf's starting `main.tex` can be deleted there.

## Each step

- Before you write, bring in what the co-authors changed:
  `git -C papers/<slug> pull --ff-only`. When it refuses, show the user both
  sides and ask how to merge; never force.
- Commit inside the submodule, then ask before each push.
- After a push, record the new commit in the project with `shared.py commit`
  on `papers/<slug>`, as in Start.

## Files

Overleaf ignores nothing by itself. Keep `build/` out with a `.gitignore`
inside the paper folder (`build/`). Commit `references.bib`: Overleaf builds
the bibliography from it, and has no access to the project's notes.
