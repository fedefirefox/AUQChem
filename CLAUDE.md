# Claude Code in the AUQChem repository

The rules for every agent are in AGENTS.md, imported here:

@AGENTS.md

Claude Code specifics:
- Edits in this checkout do not change an installed copy of the `auqchem` plugin; that copy changes only with a
  release (README, "Install").
- A refused tool call, or a blocked post to GitHub, is the human's decision. Keep the draft locally and say so; never
  route around it (docs/AGENT_BOARD.md).
