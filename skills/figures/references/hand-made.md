# Kind: hand-made

A figure drawn by hand in a program with no recorded build: BioRender,
ChemDraw, PowerPoint, an Inkscape or Illustrator session, a photo edited in
a GUI.

## Files

- `figures/<name>.<ext>`: the export, made by the user (or by you only when
  the user does the drawing and asks you to save it).
- `figures/<name>.plan.md`: Kind `hand-made`, Build `none`, Source the
  editable file (in the repository when it can be) or the link to it, and
  Signed off.

## Rules

- The plan is approved before the drawing, as for every figure.
- The user exports the file, checks it against the plan, and sets
  `**Signed off:**` to the date themselves. You never set it.
- It still gets critic rounds; a finding is fixed in the source program by
  the user, exported again, and signed off again.
- A hand-made figure has no reproducible build: prefer any other kind when
  one can show the same thing. A licence that limits reuse (BioRender's
  publication licence, a figure from a paper) goes in the caption.
- A figure taken from another publication is not a figure of this kind
  until the user has the right to reuse it; its Source is the publication,
  and the caption credits it.
