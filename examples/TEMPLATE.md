# Paper examples: template and rules

Each `examples/<case>/` folder is one challenge of the AUQChem paper ("Agentic ultrafast quantum chemistry on
high-performance computing clusters"), packaged as a **worked example of the assistant at work**. Further examples
of published benchmarks (the pyrazine example, at the author's request of 15 Dec 2026) follow the same rules. A user says
"replicate the N2O example" or "replicate part P2 of the ferricyanide example". The assistant reads the folder and
does it. The aim is a simple, reliable demonstration, not a bit-exact replica: a new run lands close to the shipped
numbers and plots.

## Files of a case (keep it small and simple)
| File | Content |
|---|---|
| `README.md` | About one page. See the list below. |
| `PROMPTS.md` | One section per part, P1, P2, …, each self-contained, so that a user can ask for one part. See the list below. |
| `results/` | The final plots (PNG, at most 4, each at most 1.5 MB) and the few CSVs the checks use. |
| `results/key_numbers.csv` | At most 12 headline numbers: `name,value,unit,tol_abs,tol_rel,level_of_theory,figure,prompt`. |
| `expected.json` | At most 4 curve checks (or none): `{"case": …, "curves": [{"file", "x", "y", "metric", "tol", "prompt"}]}`. |

**`README.md` covers:**
- what the example shows, in two sentences;
- a parts table: part | what it reproduces (the paper figure) | cost (minutes, core-h) | the plot to compare with;
- the published references, as citations only;
- one line on the codes (OpenMolcas, SHARC, …) and the AUQChem skills used;
- one line on how close a rerun gets.

**Each part of `PROMPTS.md` has:**
- a title with its cost;
- the prompt text in a fenced block. It holds clear instructions that name the skills and the validated settings,
  with the original project's lessons folded in as plain instructions, not as history;
- "Done when", with the gate or gates;
- "You should see", with two or three headline numbers and the plot.

## Rules
- **Only established, final results.** Leave out anything uncertain: values marked interim, rules that were inferred,
  open discrepancies, questions for the author, and parts whose outcome is not settled. If in doubt, leave it out.
- **Simple over complete.** Prefer three solid parts to ten detailed ones. No historical narrative, no "what went wrong"
  lists. Inputs the assistant can build itself (a geometry, a basis choice) are built in the prompt, not shipped.
- **Tolerances** are generous enough for an independent run and its seeds, but tight enough that a wrong method fails.
- **Privacy (maintainer guide §4).** Never write:
  - paths, users, accounts, hosts, partitions or job ids;
  - names of people, collaborators' data or private communications;
  - beamtime or detector details;
  - values from others' unpublished work.

  `tests/integration/privacy_grep.sh` must pass with the author's private patterns.
- **Licence.** Everything here is Apache-2.0. Do not ship measured data from publications, digitised curves or
  publisher figures; cite them. A published number may appear in the text or as a labelled reference line, with its
  citation.
- **CSV headers.** Every CSV starts with `#` lines that say what it is, "computed with AUQChem (<tools>, <level of
  theory>)", the date and the figure it feeds.
- **Placeholders.** Write `<project-root>` and `<account>@<partition>` instead of site facts. Measured data for a
  comparison come from the user (`<measured-data>`); the assistant asks for paywalled papers.
