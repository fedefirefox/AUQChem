# qc-workflow scripts

Scripts in `skills/qc-workflow/scripts/`. Each has a self-test that runs without a cluster in seconds
(`tests/run_all.sh --only qcw_`). Test Python: any Python 3.8+; numpy/Pillow where noted.

| Script | Purpose | Usage | Self-test | Needs |
|---|---|---|---|---|
| `ai_session_cost.py` | tokens, $, agent-active hours, human-prompt proxy and cache re-writes of AI coding-agent sessions, from the local transcripts | `ai_session_cost.py report [--since ISO --until ISO --session ID --project SUBSTR --group session\|project\|day\|model --json out.json]` | `ai_session_cost.py selftest` | stdlib |
| `ai_prices.example.json` | dated, user-editable price table read by `ai_session_cost.py` | copy to `ai_prices.json` and edit, or pass `--prices FILE` | checked by the cost selftest (dated, carries the verification note) | — |
| `digitize_curve.py` | digitize a published curve (frame/tick finder + colour tracer with least-squares tick calibration) | `digitize_curve.py frame fig.png --region y0,y1,x0,x1`; `digitize_curve.py trace fig.png --box ... --xticks ... --xvals ... --yticks ... --yvals ... --color blue --out c.csv [--check c.png]` | `digitize_curve.py selftest` | numpy, Pillow (matplotlib for `--check`) |
| `ued_iam.py` | UED forward model (IAM): I_at, I_mol, sM, dsM, dI/I with optional processing, dPDF, IRF convolution, per-time ensemble average from XYZ trajectories; IAM-XED-compatible mode | `ued_iam.py static --xyz ens.xyz --amps DIR\|wentzel`; `ued_iam.py traj --trajs 'runs/*/output.xyz' --ref ens.xyz --amps DIR [--preset nominal --usable usable.json --fig maps.png]`; `... traj --iamxed` | `ued_iam.py test` | numpy (scipy for `--iamxed`, matplotlib for `--fig`) |

## ai_session_cost.py: how to read the numbers

- **Source.** `~/.claude/projects/<project>/<session>.jsonl` plus `<session>/subagents/*.jsonl` (`--root` for
  another location). These are the client's records, not the provider's invoice: use them for relative accounting
  (which task, which pattern, which day), and reconcile with the invoice or the provider's usage report when money
  matters.
- **De-duplication.** One API reply is written as several transcript lines with the same message id. Each id is
  counted once, also across the main and subagent files. Without this, tokens are over-counted by a factor of 2–4.
- **Prices live in a file, never in the code.** `ai_prices.example.json` carries an `as_of` date, its source page and
  the note "verify against the provider's current price page". Every report prints the price file and date; a file
  older than 90 days triggers a warning. A model id is priced by the longest `match` substring it contains
  (`opus-5-5` wins over `opus-5`). Unknown models are listed as **price unknown** and left out of the dollar totals
  (their tokens are still counted). Optional per-entry `fast` (fast-mode input/output prices, with cache multipliers
  on top), `long_prompt` (a higher tier above a prompt length) and a global `geo_multipliers` (US-only inference).
- **Check the prices before quoting a cost.** When the example file was refreshed (23 Nov 2026), one model family
  that an earlier ad-hoc script had priced "at the tier price of its predecessor" turned out to be cheaper per token
  and to have a lower cache-read multiplier (0.05× instead of 0.1×). The same transcripts came out about 40 % cheaper.
  A guessed price is a wrong number with a confident look.
- **Agent-active hours.** The union of user/assistant timestamps of a session (main + subagents), with every gap over
  `--active-gap` (600 s) dropped. This is the time an agent was working, not wall time and not core-hours.
- **Human prompts and hours are proxies.** A prompt is a user entry with `origin.kind == "human"`. In older
  transcripts without that field, it is a plain-text user message that is not a tool result, a meta entry, a
  compaction summary, local command output or an interrupt marker (slash commands count). `hum_h` = 5 min per prompt
  + the gaps between prompts that are shorter than 30 min. Label it as a proxy wherever you report it.
- **Cache re-writes after idle gaps (the polling-cost lesson).** The prompt cache expires one TTL (5 min by default)
  after the last request that used it. A call that starts after a longer idle gap re-writes the whole context at the
  cache-write price (1.25× input for the 5-min TTL), instead of reading it at the cache-read price (0.1× or less). The
  idle gap is measured from the end of the previous API call to the start of this one (the last user or tool-result
  entry before it), so long generations do not count. Long tool calls, waits for background agents, and
  sleep-and-poll loops do count.
  - An agent that "checks the queue every 10 minutes" in a 500 k-token context pays a full write on every wake-up.
    In one real transcript tree, about half of all dollars were such re-writes.
  - Remedies:
    - poll more often than the TTL (a cheap read keeps the cache warm), or much less often;
    - hand long waits to a file-based status check that the user runs;
    - end the turn and resume in a fresh, small context;
    - or use the 1-h TTL where the client offers it (writes at 2×; `--cache-ttl 3600` shows what it would have saved).
- **Privacy.** Prompt and reply text is never printed or written to the JSON. Session titles (AI-generated summaries
  of the prompts) appear only with `--titles`. Project directory names are encoded working-directory paths: strip
  them before sharing a report.

## ued_iam.py: notes

- **No amplitude tables are shipped.** Use free sources: IAM-XED (MIT) tables, eScatter (Apache-2.0) run by you for
  the beam energy, or your own partial-wave calculation. Do not redistribute ELSEPA or tables derived from it
  (non-free / non-commercial licences). `--amps wentzel` is a screened-Coulomb first-Born amplitude, for tests and
  quick looks only: it is real, has no Mott phase, and is wrong at large s for heavy atoms.
- **Presets are generic examples** (`nominal`, `rfactor`, `dI_I_example`). For the primary comparison with a
  measurement, take E, the s window, the damping, the IRF and the dI/I processing (excited fraction, normalisation
  window, polynomial background) from the experimentalists' description and reproduce them exactly
  (`--preset-json`).
- **Per-time averages.** At each delay the mean is over the trajectories that reach it. Cut each trajectory at its
  usable time (`--usable`, e.g. the energy guard's T_use) and report N(t) (`n_traj` in the output).
- **Comparisons with IAM-XED.** `--iamxed` uses its q grid (0–5.292 1/bohr, 500 points), the t = 0 ensemble mean as
  the reference, r·dPDF and IAM-XED-style time smoothing. The tool this script was generalised from reproduced
  IAM-XED 1.1.0 to 2e-5 (relative) on the same trajectories and amplitudes. The core routines (intensities, PDF, IRF)
  are bit-identical to that tool on a real 200-geometry ensemble.

## pdf_vector_curve.py: notes
- **Use:** published curves that are vector graphics in the PDF (check: `pymupdf` `page.get_images()` is empty for
  the figure and `get_drawings()` has the curve). Raster figures: `digitize_curve.py`.
- **Usage:** `pdf_vector_curve.py PDF --page N --xticks a,b,... --yticks a,b,... [--region x0,y0,x1,y1] [--color r,g,b]
  [--kind stairs|polyline] --out CSV [--json META]`.
  - The frame is the largest drawing in the region.
  - Ticks are the short segments on the bottom/left frame edges with the most common length, so longer marker lines
    are dropped. Their number must equal the values given.
  - Segments as long as the frame are dropped from the curve (some plots draw frame and data in one path).
- **Outputs:** stairs `x_lo,x_hi,y` per bin or polyline `x,y`; the calibration with tick residuals.
- **Tested:** selftest on a synthetic PDF (frame, ticks, two marker lines, a stairs curve: recovered to 1e-6).
  On Cryan et al. 2012 Fig. 5 (Example F): 129 bins, tick residual 0.002 eV, identical to the project extraction.

