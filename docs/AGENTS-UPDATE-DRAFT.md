# Draft factual updates for `AGENTS.md`

This is a preparatory draft only; it is not yet integrated because the final
README/verification surface depends on branches for issues #10–#12, #15 and
#16.

Proposed replacements when integration occurs:

1. Replace the stale first-rule wording with: "`docs/PRE-REGISTRATION.md` and
   every `docs/PREREG-*.md` are frozen; a change is a dated
   `docs/DECISIONS.md` entry."
2. Extend the floor list with `seq_gap_tail`, the width-matched placebo,
   `rule_add` and `rule_ratio` where those surfaces exist.
3. Add "Make targets an agent may run" listing offline targets (`make
   validate`, `make lint`, `make hygiene`, `make paper-check`, deterministic
   `*-check` targets) and marking verify targets as network-dependent.
4. Add "Frozen and hashed files" by reference to `scripts/hygiene.py` and
   every `artifacts/*/registered.json`, without copying hashes into prose.
