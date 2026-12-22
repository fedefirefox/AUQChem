# Bugs found in the open-source codes AUQChem uses

One folder per program, one file per bug, and an index (`<program>/README.md`) with the status of each. The aim is
to report them upstream and track them until a release fixes them. Added at the author's request (Dec 2026).

| Program | Index | Bugs |
|---|---|---|
| OpenMolcas (incl. Tools/AugerOca, RHODYN, the XCHEM fork) | [openmolcas/README.md](openmolcas/README.md) | 5 (3 confirmed, 2 suspected) |
| SHARC 4.1 | [sharc/README.md](sharc/README.md) | 12 |
| XCHEM 2.0.0 (pyxchem, srcScat) | [xchem/README.md](xchem/README.md) | 2 (confirmed) |

## Rules
- **Evidence first:** version or commit, the input or test that shows it, the observed vs expected numbers. A
  suspicion without a reproduction is tagged **suspected** and is not reported upstream until it is confirmed.
- **No private material:** no unpublished systems, paths, hosts or names (maintainer guide §4). Reproductions use
  public test inputs or published cases.
- **Fixes live in `patches/<program>/`** (patch files under the upstream licence) or in a documented workaround. This
  folder only records and links them.
- **Upstream status is one of:**
  - `not reported`;
  - `reported <date> <link>`;
  - `fixed upstream in <version/commit>`;
  - `won't fix (<reason>)`.
  Reporting is the author's decision: it publishes the finding.
- **After an upstream fix:** keep the entry, record the fixed version, and retire the local patch in the same commit.

## Template (`<program>/<ID>-<slug>.md`)
```markdown
# <ID>: <one-line title>
- **Program / version:** <name> <version>, commit <sha>; component <file or module>
- **Found:** <date>, <generic context or public test>
- **Status:** confirmed | suspected;  upstream: not reported | reported <date> <link> | fixed in <version>
- **Symptom:** what a user sees
- **Cause:** file:line or data entry, with the evidence (numbers)
- **Effect:** what breaks, how large
- **Workaround / patch:** <link into patches/ or a skill reference>
- **Check:** the command or test that shows the bug and the fix
```
