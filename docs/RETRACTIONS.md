# Retractions and corrections

This file collects statements that `docs/DECISIONS.md` itself withdraws,
corrects or overrules. It is conservative: ambiguous candidates are omitted
rather than treated as retractions. The log remains the source of truth.
Exact wording is checked against the dated entries that withdraw the words and
against every decision entry named as a source; line wrapping is ignored, case
and punctuation are not.

| Withdrawing entry | Said in | Withdrawn or corrected words, verbatim | Replacement or correction |
|---|---|---|---|
| D34 | D33 | `if reply.get("reasoning_content"):`, which drops an empty string | The empty-string mechanism is not established; empty strings passed back have been accepted, and the trigger remains open. |
| D35 | D33 | Predicted before the supplement ran: no verdict changes. | H1 fails on the post-hoc 24-episode pool; the registered 21-episode verdict remains byte-identical. |
| D44 | paper before D44 | matching did not move coverage here | That was true only at seed 4242; coverage differences are linkage bias under signature matching. |
| D44 | paper before D44 | refusal is diagnostic | `strat_bic` also refuses in all replicates of a benign configuration where `ll_bic` is right. |
| D47 | transfer paper/account before D47 | The method transfers | Signature linkage makes T2 and T4 uninformative, and transfer claims must be scoped accordingly. |
| D48 | `docs/TRANSFER.md` before D48 | transient work repeating signatures is enough for a false gap | A false gap needs a W3 blind spot plus in-order pairing on W3-visible operations whose text the signature drops. |
| D50 | earlier burst account | bursts break the estimator | Burst loss is fixable when the logs are otherwise independent; dependence selection combined with dispersion correction remains unsolved. |
| D52 | D51's last-writer recommendation | Withdrawn as a recommendation. | The paper reports plain call id as the auditor-computable result; last-writer linkage produces false gaps and depends on execution order. |
| D64 | bypass paper/account before D64 | The method is for the case where some actions do not reach the gateway | The method is scoped to settings where every action reaches at least one counted log under independent-enough loss. |
| D64 | bypass paper/account before D64 | the setting that needs the method | The bypass study tests the boundary where a channel reaches none; there the estimator cannot bound N. |
| D85 | D84 | the draft that split the restart into `s1` (28 to 45 s, primary) and `s3` (15 to 24 s, set apart) | `s3` is removed; `s1` is both relays down 15 to 45 seconds as one condition. |
| D93 | D92 | The engine had been restarted | Withdrawn as a candidate explanation because the runs set aside began before Docker quit and ended with no established cause. |
| D93 | D92 | The integrity check did what it is for. | The check bounds lateness but says nothing about the runs that passed, bunching in time, or dependence between being set aside and loss. |
| D122 | D121 | H3's signature-linkage `ll_bic` coverage equalled the committed 0.95 in all eight reruns | The committed cell and all eight fixture reruns are 0.93; 0.95 is the oracle-linkage cell. |
| D144 | D143 | this leg fails only if a change moves the headline on that stack | Withdrawn as a gate rule after the third pinned hosted job produced different cells. |
| D144 | D143 | Haswell pinned gives the same cells | Withdrawn as a ground for a gate; the kernel name does not fix arithmetic across machines. |
| D162 | D161 | paper-v2.2 "was never deposited" | paper-v2.2 is deposited as Zenodo record 10.5281/zenodo.24693360 and is the latest deposited paper. |

Rows whose replacement is a correction are included because the log says the
earlier words were wrong. This file does not weaken the historical record: the
dated entries stay unchanged in `docs/DECISIONS.md`.
