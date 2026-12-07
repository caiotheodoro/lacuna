# Hygiene: what is checked, and what the check was seen to refuse

`make validate` ends in two things that are about the tree and not about the estimator:
`make privacy-gate`, a grep, and `tests/test_hygiene.py`, which runs `scripts/hygiene.py`
on the tree and runs both on planted faults. `make hygiene` prints the same report by
hand. Nothing here reads a result or changes one; no number in the paper depends on it.

## The privacy gate

The recipe in the `Makefile` greps every tracked and every untracked, non-ignored file for
the key shapes in `KEY_SHAPES`. `scripts/hygiene.py` holds the same shapes as Python
patterns, and a test holds the two strings equal.

The recipe as it was passed, with a key present, in four cases. Each was reproduced in a
scratch repository before the change, and each is now a test that runs the recipe itself:

| Case | Why it passed | Now |
| --- | --- | --- |
| A tracked file is deleted from the work tree and another file holds a key | grep exits 2 on the missing file, and the recipe read the exit status | the recipe reads grep's output |
| The key is in a file whose name has a space | the list went through `xargs` unquoted, so the name was split | NUL-separated list, `xargs -0` |
| The key is in a file with a NUL byte | GNU grep reports that match on stderr, which the recipe discards | `grep -a` |
| The folder is not a git checkout, or git lists no file | "no files" was a pass | a failure: nothing scanned is never a pass |

Two more changes. The recipe printed the matching line, so a key that reached CI was
copied into a public log; it now prints `file:line` only. And before it scans it greps a
planted string, so a grep that cannot run the pattern fails the gate instead of finding
nothing.

Shapes added to the ones the grep had: `sk-` keys with a vendor infix (the hyphen after
the infix ended the old match short of its length), GitHub fine-grained and GitLab tokens,
temporary AWS ids, Google, Slack, Groq, xAI and npm tokens, JSON web tokens, and private
key blocks.

`scripts/hygiene.py` also refuses a path under a home directory. One sealed file holds
two, with the owner's public handle (`artifacts/study5/confirm.json`, recorded when the
raw runs were deposited); it is listed with that count, and a third is a finding.

`uv run python scripts/hygiene.py --root DIR` runs the key and sidecar scan on a folder
that is not a checkout: a copy of the raw runs before a deposit, or an unpacked archive.

## macOS sidecars

`scripts/clean_sidecars.py` removes `._*` files from a copy of the raw runs. What is added
is prevention, and a refusal where prevention failed:

- the `Makefile` exports `COPYFILE_DISABLE=1`, so `tar` and `cp` under any target do not
  write them;
- `.dockerignore` names `**/._*` after `!src`, so one beside a source file cannot enter
  the rig image and change its id. `rig/` is not touched;
- the tree check refuses a tracked file named `._*`, `.DS_Store`, `__MACOSX` and the like,
  a tracked file that begins with the AppleDouble magic number under any name, and a
  tracked file that `.gitignore` ignores (one added with `git add -f`);
- under `make dist-check`, a build from a copy of the source with three sidecars planted
  beside it is held to a wheel and an sdist that carry none.

## Artifact form

Every committed `.json` and `.jsonl` file must be UTF-8 with no byte-order mark, have LF
line ends, end with a newline, parse (each line, for JSONL), and repeat no key in any
object. A repeated key is the one a reader cannot see: the parser keeps the last and says
nothing. `NaN` and `Infinity` are not JSON; two committed results hold them
(`NONFINITE_KNOWN` in the script) and are left as they are, because they are results. A
new file with one is a finding, and a listed file that no longer has one is a finding too.

This checks form, not reproduction. Whether a rerun gives the same bytes is
`make repro-headline` and `paper/build_manifest.py`, which this does not replace.

## The frozen files

`tests/fixtures/frozen-sha256.json` records the SHA-256 of `docs/PRE-REGISTRATION.md`,
`docs/PREREG-*.md`, every file under `rig/`, `scripts/study5_lib.py`,
`scripts/study5_posthoc3.py` and every file under `artifacts/study5/`. A test fails where
one of them has changed, is missing, or, outside `artifacts/study5/`, where a file was
added. A new post hoc result beside the sealed ones is allowed.

What it does not say: that these are the bytes of the freeze. The hashes were taken at the
commit the manifest names in `recorded_at`, and they hold from there. Rewriting the
manifest (`--write-frozen`) is an edit to a frozen file's record and wants a
`docs/DECISIONS.md` entry.

## The slim release

The repository is the slim release: source, summaries and results, with the raw runs as a
release asset. The tree check refuses a tracked file under `artifacts/rig/runs/`, an
archive, byte-code, a file above `MAX_FILE_BYTES`, a link, a binary file that is not a
paper figure or a README image, and a tracked tree above `MAX_TREE_BYTES`. A test reads
`pyproject.toml` for the two lines that keep the wheel to the package and the sdist to the
package and the guide; `make dist-check` builds both and looks.

## Not checked

- A key of a shape not listed. The gate knows prefixes; a bare high-entropy string passes.
- The raw runs already public outside this tree. `docs/ARCHIVE-GOVERNANCE.md` now fixes
  the derivative, takedown/supersession, mixed-license and verifier rules, and
  `scripts/raw_archive_verify.py` can structurally verify a supplied cleaned archive. No
  cleaned study archive is present in this branch and no scan of the already-public raw
  assets is claimed here.
- macOS. `COPYFILE_DISABLE` and the sidecar tests were run on Linux, with the sidecars
  written by the tests and not by Finder.
- History. The gate reads the work tree, not earlier commits.
