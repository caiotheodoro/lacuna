# D218's options as plans that can be run and taken back

Written by `scripts/availability_owner_execution.py` from `tests/fixtures/repro/availability_owner_execution.json`; not edited by hand (`tests/test_availability_owner_execution.py` builds it again). Post hoc (D227, on D218's options in `docs/AVAILABILITY-OWNER-DECISION.md`). Read from committed files only, with no network. **No plan is applied**: `tests/fixtures/repro/availability_owner_adoption.json` is empty, and the edits below are made in no file. Nothing was submitted, replaced or withdrawn at arXiv or Zenodo, and no plan has a step that does.

## 1. The plans

| plan | options of D218 | files | lines | patch | SHA-256 of the patch | taken back, the bytes before |
| --- | --- | --- | --- | --- | --- | --- |
| `cite_arxiv` | `cite_arxiv` | `.zenodo.json`, `CITATION.cff` | +9 -0 | `tests/fixtures/repro/availability_owner_patches/cite_arxiv.patch` | `aa07f6720d5ab7e3f4fba078cb767de0ab637a42655d4359b6c98d5c2b77421f` | yes |
| `day_of_source` | `day_of_source` | `.zenodo.json`, `CITATION.cff`, `paper/lacuna-v1.tex` | +4 -4 | `tests/fixtures/repro/availability_owner_patches/day_of_source.patch` | `97308d3141fe17c5bf7b57f7fde3a6cf6f551a19dfe74a18db8f586882ab67a4` | yes |
| `cite_arxiv_and_day_of_source` | `cite_arxiv`, `day_of_source` | `.zenodo.json`, `CITATION.cff`, `paper/lacuna-v1.tex` | +13 -4 | `tests/fixtures/repro/availability_owner_patches/cite_arxiv_and_day_of_source.patch` | `29f6356ec655bd3949a5c8ddb67623f57d4a4778dacd6a9e399a12d06ba1b84d` | yes |

The two options edit apart, so the third plan is the same bytes in either order: yes. `day_of_source` here takes the day D218's record gives, the UTC day of the commit that last changed a source of the paper; `--day YYYY-MM-DD` on the command gives another, and section 5 says why the owner will want it.

| plan | file | SHA-256 before | SHA-256 after | git blob before | git blob after |
| --- | --- | --- | --- | --- | --- |
| `cite_arxiv` | `.zenodo.json` | `c8e94bd05ef2f76c31687b22f7500cb6ad2d3974375fa58d7cc3fae8c370496a` | `e973916956964a67fcbc6b7f94780f3a22c446ef3d95b91ef989f6aa1e451a91` | `3ec58883f9def225ab72c50204646b0f9add5bd6` | `c84fef9904a7c0b27d3038ca38ed294969223d4b` |
| `cite_arxiv` | `CITATION.cff` | `66d7e6d4050bcfb3d64d3cbb9af10b738bff61398f56974398fc58e69032664a` | `cd7ecf66be02395dd7ef57e61f02b1b262d41efc825d23a77eca32cc185434a6` | `a1d785401ed51fce8633ede52087479282d54a0d` | `c4c6d590b678ffebddbcbf42eed13edbbc66d3e2` |
| `day_of_source` | `.zenodo.json` | `c8e94bd05ef2f76c31687b22f7500cb6ad2d3974375fa58d7cc3fae8c370496a` | `570eba5fb99675dc7392c2427005d9b7267293e317c2255839f224ea04d8ff85` | `3ec58883f9def225ab72c50204646b0f9add5bd6` | `fcb011722528d89a8c881a5b938b3ba4062d846a` |
| `day_of_source` | `CITATION.cff` | `66d7e6d4050bcfb3d64d3cbb9af10b738bff61398f56974398fc58e69032664a` | `253e4cbc5f400a2643bbe27fe42f4f0820eea369c21ead2e8e3e75e4ef61e9d2` | `a1d785401ed51fce8633ede52087479282d54a0d` | `72ab183925b6ea5309563f0f204f40d0d835acf8` |
| `day_of_source` | `paper/lacuna-v1.tex` | `4cf7d94636a2c863e89c3a0f969d9ee23d95baf97ca1c4a5cb02925eeecda311` | `41eeb3b064f3b70911ccf11370950f89e5ab69f6db08a8a73f277ca4fb3c2153` | `fc06be781c08ee48a545c997fd9021d72a00cf05` | `087a8ba71040473d026dd5dc1da6fa71279d643a` |
| `cite_arxiv_and_day_of_source` | `.zenodo.json` | `c8e94bd05ef2f76c31687b22f7500cb6ad2d3974375fa58d7cc3fae8c370496a` | `851165c639d3cd682bb9f44d8126b1705f7a3cca39542cf3f096e27e285c6366` | `3ec58883f9def225ab72c50204646b0f9add5bd6` | `65f96e19dba31becef6a8108441f1f33fd61baeb` |
| `cite_arxiv_and_day_of_source` | `CITATION.cff` | `66d7e6d4050bcfb3d64d3cbb9af10b738bff61398f56974398fc58e69032664a` | `0690b538f1820dc125f7b6fe405a11da2ea9c2f41df697cd9384f38339edbf05` | `a1d785401ed51fce8633ede52087479282d54a0d` | `3e956cc474609e463dfd4b5db802deeb2c6a7856` |
| `cite_arxiv_and_day_of_source` | `paper/lacuna-v1.tex` | `4cf7d94636a2c863e89c3a0f969d9ee23d95baf97ca1c4a5cb02925eeecda311` | `41eeb3b064f3b70911ccf11370950f89e5ab69f6db08a8a73f277ca4fb3c2153` | `fc06be781c08ee48a545c997fd9021d72a00cf05` | `087a8ba71040473d026dd5dc1da6fa71279d643a` |

`--apply` refuses unless each file has the hash under `before`; `--revert` refuses unless each has the hash the adoption file holds as `after`, and writes only if every byte returns to `before`.

```
uv run python scripts/availability_owner_execution.py --status
uv run python scripts/availability_owner_execution.py --plan cite_arxiv --diff
git apply --check tests/fixtures/repro/availability_owner_patches/cite_arxiv.patch
uv run python scripts/availability_owner_execution.py --plan cite_arxiv --apply --decided-by <name> --decision <D000>
uv run python scripts/availability_owner_execution.py --revert
```

## 2. Version and checksum consistency, now and after each plan

Each is a question answered from the files. A required one may not turn to no under a plan; the two that are not required say what a plan moves.

| check | required | now | after `cite_arxiv` | after `day_of_source` | after `cite_arxiv_and_day_of_source` |
| --- | --- | --- | --- | --- | --- |
| `citation_files_parse` | yes | yes | yes | yes | yes |
| `one_label_on_every_surface` | yes | yes | yes | yes | yes |
| `one_day_on_every_surface` | yes | yes | yes | yes | yes |
| `tree_label_is_the_draft_after_the_latest_deposited_version` | yes | yes | yes | yes | yes |
| `stated_day_is_not_before_the_latest_deposited_version_s` | yes | yes | yes | yes | yes |
| `every_doi_of_citation_cff_is_in_the_lookup_under_the_label_given` | yes | yes | yes | yes | yes |
| `arxiv_records_named_are_the_lookup_s_with_its_version_and_label` | yes | yes | yes | yes | yes |
| `citation_cff_and_zenodo_json_name_the_same_arxiv_records` | yes | yes | yes | yes | yes |
| `build_record_holds_the_hash_of_every_source_of_the_paper` | no | yes | yes | no | no |
| `stated_day_is_the_day_of_the_last_source_change` | no | no | no | yes | yes |

- `citation_files_parse`: Is .zenodo.json a JSON object with its identifiers, and has CITATION.cff its keys? Read from: .zenodo.json; CITATION.cff.
- `one_label_on_every_surface`: Do the four places that label this text give one label? Read from: .zenodo.json version, notes; CITATION.cff version; the paper's \date.
- `one_day_on_every_surface`: Do the four places that date this text give one day? Read from: the paper's \date; CITATION.cff date-released; .zenodo.json publication_date, notes.
- `tree_label_is_the_draft_after_the_latest_deposited_version`: Is the tree's label the latest deposited label's next minor version, as a draft? Read from: .zenodo.json version; artifacts/availability.json zenodo.*.datacite.version.
- `stated_day_is_not_before_the_latest_deposited_version_s`: Is every day the draft is given on or after the day DataCite gives the latest deposit? Read from: the four dated surfaces; artifacts/availability.json zenodo.*.datacite.issued.
- `every_doi_of_citation_cff_is_in_the_lookup_under_the_label_given`: Is each DOI in CITATION.cff one the lookup resolved, a version's under DataCite's label? Read from: CITATION.cff doi, identifiers; artifacts/availability.json zenodo.
- `arxiv_records_named_are_the_lookup_s_with_its_version_and_label`: Is each arXiv record the citation files give as the paper's a record of the lookup, in CITATION.cff with the lookup's last version and the label of its comment? Read from: CITATION.cff identifiers; .zenodo.json related_identifiers; artifacts/availability.json arxiv.confirmed.
- `citation_cff_and_zenodo_json_name_the_same_arxiv_records`: Do CITATION.cff and .zenodo.json give the same arXiv records as the paper's? Read from: CITATION.cff identifiers; .zenodo.json related_identifiers.
- `build_record_holds_the_hash_of_every_source_of_the_paper`: Has each source of the paper the SHA-256 the record of the last build holds? Read from: paper/lacuna-v1.build.json sources; the files under paper/.
- `stated_day_is_the_day_of_the_last_source_change`: Is that day the UTC day of the commit that last changed a source? Read from: paper/lacuna-v1.build.json source_date_epoch (D162).

## 3. What a plan moves

Found by reading the tree, not typed: the JSON records under `artifacts`, `paper`, `tests/fixtures` that hold the SHA-256 or the git blob id of an edited file; the tests and scripts that name it; `COMMON` of `scripts/release_bundle.py`; the listing of the dataset in `artifacts/release/manifest.json`; D218's findings before and after.

### `cite_arxiv`

- Sources of the paper edited: none. No build.
- Records that carry a hash of an edited file: none.
- Edited files that every release archive packs: `CITATION.cff`. A commit of any kind is a new release commit and needs its holder made again (D148).
- Edited files in the dataset's listing: none. Dataset scripts that carry a text a plan's edit removes or adds: none; that name an edited file: none.
- Findings and checks that move: none.
- Every required check holds after: yes.
- Tests that name an edited file: `.zenodo.json`: 5 (`tests/test_availability.py`, `tests/test_availability_owner_decision.py`, `tests/test_availability_owner_execution.py`, `tests/test_paper_versions.py`, `tests/test_zenodo_and_bib.py`); `CITATION.cff`: 6 (`tests/test_availability.py`, `tests/test_availability_owner_decision.py`, `tests/test_availability_owner_execution.py`, `tests/test_paper_versions.py`, `tests/test_release_bundle.py`, `tests/test_zenodo_and_bib.py`).
- Scripts that name an edited file: `.zenodo.json`: 5 (`scripts/availability_owner_decision.py`, `scripts/availability_owner_execution.py`, `scripts/check_availability.py`, `scripts/owner_decision_packets.py`, `scripts/paper_versions.py`); `CITATION.cff`: 6 (`scripts/availability_owner_decision.py`, `scripts/availability_owner_execution.py`, `scripts/check_availability.py`, `scripts/owner_decision_packets.py`, `scripts/paper_versions.py`, `scripts/release_bundle.py`).
- Made again after it: `tests/fixtures/repro/availability_owner_decision.json`, `docs/AVAILABILITY-OWNER-DECISION.md`, `tests/fixtures/repro/availability_owner_execution.json`, `docs/AVAILABILITY-OWNER-EXECUTION.md`, the patches.

### `day_of_source`

- Sources of the paper edited: `lacuna-v1.tex`. A build follows, after the commit (D162).
- Records that carry a hash of an edited file: `paper/lacuna-v1.tex` in `paper/lacuna-v1.build.json`, `tests/fixtures/repro/statistical_claim_audit.json`.
- Edited files that every release archive packs: `CITATION.cff`. A commit of any kind is a new release commit and needs its holder made again (D148).
- Edited files in the dataset's listing: none. Dataset scripts that carry a text a plan's edit removes or adds: none; that name an edited file: `scripts/build_dataset.py`, which names it and was not seen to read it.
- Findings and checks that move: `build_record_holds_the_hash_of_every_source_of_the_paper` yes to no; `draft_carries_the_day_of_the_latest_deposited_version` yes to no; `stated_day_is_the_day_of_the_last_source_change` no to yes.
- Every required check holds after: yes.
- Tests that name an edited file: `.zenodo.json`: 5 (`tests/test_availability.py`, `tests/test_availability_owner_decision.py`, `tests/test_availability_owner_execution.py`, `tests/test_paper_versions.py`, `tests/test_zenodo_and_bib.py`); `CITATION.cff`: 6 (`tests/test_availability.py`, `tests/test_availability_owner_decision.py`, `tests/test_availability_owner_execution.py`, `tests/test_paper_versions.py`, `tests/test_release_bundle.py`, `tests/test_zenodo_and_bib.py`); `paper/lacuna-v1.tex`: 13 (listed in the record).
- Scripts that name an edited file: `.zenodo.json`: 5 (`scripts/availability_owner_decision.py`, `scripts/availability_owner_execution.py`, `scripts/check_availability.py`, `scripts/owner_decision_packets.py`, `scripts/paper_versions.py`); `CITATION.cff`: 6 (`scripts/availability_owner_decision.py`, `scripts/availability_owner_execution.py`, `scripts/check_availability.py`, `scripts/owner_decision_packets.py`, `scripts/paper_versions.py`, `scripts/release_bundle.py`); `paper/lacuna-v1.tex`: 12 (listed in the record).
- Made again after it: `tests/fixtures/repro/availability_owner_decision.json`, `docs/AVAILABILITY-OWNER-DECISION.md`, `tests/fixtures/repro/availability_owner_execution.json`, `docs/AVAILABILITY-OWNER-EXECUTION.md`, the patches.

### `cite_arxiv_and_day_of_source`

- Sources of the paper edited: `lacuna-v1.tex`. A build follows, after the commit (D162).
- Records that carry a hash of an edited file: `paper/lacuna-v1.tex` in `paper/lacuna-v1.build.json`, `tests/fixtures/repro/statistical_claim_audit.json`.
- Edited files that every release archive packs: `CITATION.cff`. A commit of any kind is a new release commit and needs its holder made again (D148).
- Edited files in the dataset's listing: none. Dataset scripts that carry a text a plan's edit removes or adds: none; that name an edited file: `scripts/build_dataset.py`, which names it and was not seen to read it.
- Findings and checks that move: `build_record_holds_the_hash_of_every_source_of_the_paper` yes to no; `draft_carries_the_day_of_the_latest_deposited_version` yes to no; `stated_day_is_the_day_of_the_last_source_change` no to yes.
- Every required check holds after: yes.
- Tests that name an edited file: `.zenodo.json`: 5 (`tests/test_availability.py`, `tests/test_availability_owner_decision.py`, `tests/test_availability_owner_execution.py`, `tests/test_paper_versions.py`, `tests/test_zenodo_and_bib.py`); `CITATION.cff`: 6 (`tests/test_availability.py`, `tests/test_availability_owner_decision.py`, `tests/test_availability_owner_execution.py`, `tests/test_paper_versions.py`, `tests/test_release_bundle.py`, `tests/test_zenodo_and_bib.py`); `paper/lacuna-v1.tex`: 13 (listed in the record).
- Scripts that name an edited file: `.zenodo.json`: 5 (`scripts/availability_owner_decision.py`, `scripts/availability_owner_execution.py`, `scripts/check_availability.py`, `scripts/owner_decision_packets.py`, `scripts/paper_versions.py`); `CITATION.cff`: 6 (`scripts/availability_owner_decision.py`, `scripts/availability_owner_execution.py`, `scripts/check_availability.py`, `scripts/owner_decision_packets.py`, `scripts/paper_versions.py`, `scripts/release_bundle.py`); `paper/lacuna-v1.tex`: 12 (listed in the record).
- Made again after it: `tests/fixtures/repro/availability_owner_decision.json`, `docs/AVAILABILITY-OWNER-DECISION.md`, `tests/fixtures/repro/availability_owner_execution.json`, `docs/AVAILABILITY-OWNER-EXECUTION.md`, the patches.

## 4. Taking a plan back, by how far it went

| stage | how | what comes back | what does not |
| --- | --- | --- | --- |
| applied, nothing committed | `uv run python scripts/availability_owner_execution.py --revert` | Every edited file, to the hash recorded before, and the adoption file, to empty. Nothing else was written. | Nothing. |
| applied and `make paper` run, nothing committed | `uv run python scripts/availability_owner_execution.py --revert`, then `git checkout -- paper/lacuna-v1.build.json` and `make paper` | The sources and the record of the build. The sources are then the ones the record lists, so the build takes the record's epoch (D162) and gives the recorded PDF. | The PDF on disk until it is built again; it is not committed. |
| committed, not pushed | `git reset --hard <the commit before the plan>` on the branch of the plan | The tree and its history, as if the plan had not been made. | Nothing, if no other work was committed on top. |
| committed and pushed, or with work on top | `git revert <the plan's commits>`, then the two records made again | The bytes of every file the plan and its records changed. | The history: both commits stay, on GitHub too. For a plan that edited a source of the paper, the commit that last changed a source is now the revert, so the time git gives for the last source change is no longer the epoch the record of the build holds, although the bytes are the ones it lists. |
| merged to the default branch, released, deposited or sent to arXiv | Not by this script, and not rehearsed. | Not read here. | Whatever a service keeps of what it was sent. No plan sends anything to a service. |

## 5. The commands, by the service each reaches

A plan needs no service. The commands listed reach the tree, or the tree and GitHub; none reaches Hugging Face, Zenodo or arXiv, and `tests/test_availability_owner_execution.py` holds the list to that. This script ran none of them: none.

| action | reaches | writes | commands | what |
| --- | --- | --- | --- | --- |
| `see` | tree | no | `uv run python scripts/availability_owner_execution.py --status`<br>`uv run python scripts/availability_owner_execution.py --plan <plan> --diff`<br>`git apply --check tests/fixtures/repro/availability_owner_patches/<plan>.patch` | The state of the tree against the record, and a plan's patch. Reads files. |
| `apply` | tree | yes | `uv run python scripts/availability_owner_execution.py --plan <plan> --apply --decided-by <name> --decision <D000>` | Makes the plan's edits and writes the adoption file. Refuses if a file is not the one this record was made from. The decision entry is the owner's to write; without one a test fails. |
| `take_back` | tree | yes | `uv run python scripts/availability_owner_execution.py --revert` | Takes the edits back from the adoption file and empties it. Refuses unless every byte returns to the hash recorded before. |
| `records_again` | tree | yes | `make availability-owner-decision`<br>`make availability-owner-execution` | The two records and their pages made again from the edited files. No network. |
| `paper_again` | tree | yes | `git commit -m <message> -- paper/lacuna-v1.tex CITATION.cff .zenodo.json tests/fixtures/repro/availability_owner_adoption.json`<br>`make paper`<br>`make paper-check` | Only for a plan that edits a source of the paper. The commit comes first: the build takes its epoch from the commit that last changed a source (D162), and a build before the commit records the epoch of the commit before. `make paper` reads the TeX bundle from the machine's cache, or fetches it. |
| `focused_tests` | tree | no | `uv run pytest -q tests/test_availability.py tests/test_zenodo_and_bib.py tests/test_paper_versions.py tests/test_availability_owner_decision.py tests/test_availability_owner_execution.py` | The tests that hold the citation files, short of `make validate`. |
| `push_a_branch` | tree, github | yes | `git switch -c <branch>`<br>`git commit -m <message> -- <the files the plan and the records changed>`<br>`git push origin <branch>` | A branch other than `main`, the default branch at the last rehearsal. GitHub stores the commits and runs the workflows that start on a push (validate.yml). No tag, no release, nothing merged. |

Not listed, and why:

| action | reaches | why it is not a step of a plan |
| --- | --- | --- |
| `merge_to_the_default_branch` | github | `main` is what a reader of the repository is shown. A plan on it is the plan published. The owner's, after the decision entry. |
| `tag_or_release_on_github` | github, zenodo: not known | A release on GitHub is what an archive linked to the repository deposits, with .zenodo.json as its metadata. Whether such a link is on for this repository is in no file read here, so a release is not shown to reach GitHub alone. The commands of a release are in artifacts/release/rehearsal.json and are the owner's (D148). |
| `upload_the_dataset` | huggingface | No plan needs it: no edited file is in the dataset's listing and no script that builds or checks the dataset carries a text an edit removes or adds (section 3). The upload is the owner's (artifacts/release/rehearsal.json). |
| `ask_the_registries_again` | datacite, doi.org, pypi, huggingface, github, arxiv | `make availability` and `make availability-drift` ask with GET to arXiv among others and submit nothing. They are a lookup and no step of a plan; a plan is made from the lookup the tree holds. |
| `deposit_at_zenodo` | zenodo | No script of this tree deposits. .zenodo.json is read by Zenodo at a deposit and not before, so a plan changes nothing there. |
| `replace_or_withdraw_at_arxiv` | arxiv | No script of this tree sends anything to arXiv, and no plan has such a step. D218's option `replace_on_arxiv` has no edit and is not a plan. |

The default branch, `main`, is the one `artifacts/release/rehearsal.json` read from GitHub. When it was read is in that file (`github.checked_utc`) and is not copied here: a release holder writes the file again, and this page is the same at every holder of one tree (D239). The day: the build's epoch is the time of the commit that last changed a source, so a plan that edits the paper's date line is itself the last source change. The day that will be true of the text is the UTC day of the commit that makes the plan: `--plan day_of_source --day $(date -u +%F)`, committed the same UTC day.

## 6. The rehearsal

`tests/fixtures/repro/availability_owner_rehearsal.json`, written by `scripts/availability_owner_rehearsal.py`: each plan run in a clone of the commit `0ffacfee9903`, on one machine, once. The record is of these plans. Nothing left the clone: no push, no upload, no request. A stage's tests are `tests/test_availability.py`, `tests/test_zenodo_and_bib.py`, `tests/test_paper_versions.py`, `tests/test_availability_owner_decision.py`, `tests/test_availability_owner_execution.py`, with `tests/test_paper.py` for a plan that edits a source of the paper.

Failing before any plan: none.

A test that pins the tree as it is with no option made fails once one is made; those are the owner's to change with the decision entry, and the table is the list of them. `tests/test_availability_owner_execution.py` skips its tests of the plans once one is applied, and says so.

| plan | stage | tests that failed |
| --- | --- | --- |
| `cite_arxiv` | applied; no record made again | `test_availability.py::test_a_line_that_says_the_search_refused_after_it_answered_is_reported`<br>`test_availability.py::test_none_found_by_datacite_alone_is_not_written_as_none_on_arxiv`<br>`test_availability.py::test_the_documents_are_held_to_the_arxiv_answer_whichever_road_gave_it`<br>`test_availability_owner_decision.py::test_check_and_diff_write_nothing`<br>`test_availability_owner_decision.py::test_citing_the_arxiv_record_on_a_copy_passes_the_checks_the_tree_is_held_to`<br>`test_availability_owner_decision.py::test_no_option_is_adopted_and_none_is_made_in_the_tree`<br>`test_availability_owner_decision.py::test_the_record_and_the_page_are_what_the_committed_files_give`<br>`test_availability_owner_execution.py::test_no_plan_is_applied_in_the_tree`<br>`test_availability_owner_execution.py::test_the_record_the_page_and_the_patches_are_what_the_committed_files_give` |
| `cite_arxiv` | the two records made again | `test_availability.py::test_a_line_that_says_the_search_refused_after_it_answered_is_reported`<br>`test_availability.py::test_none_found_by_datacite_alone_is_not_written_as_none_on_arxiv`<br>`test_availability.py::test_the_documents_are_held_to_the_arxiv_answer_whichever_road_gave_it`<br>`test_availability_owner_decision.py::test_check_and_diff_write_nothing`<br>`test_availability_owner_decision.py::test_citing_the_arxiv_record_on_a_copy_passes_the_checks_the_tree_is_held_to`<br>`test_availability_owner_decision.py::test_no_option_is_adopted_and_none_is_made_in_the_tree`<br>`test_availability_owner_execution.py::test_no_plan_is_applied_in_the_tree` |
| `cite_arxiv` | committed | `test_availability.py::test_a_line_that_says_the_search_refused_after_it_answered_is_reported`<br>`test_availability.py::test_none_found_by_datacite_alone_is_not_written_as_none_on_arxiv`<br>`test_availability.py::test_the_documents_are_held_to_the_arxiv_answer_whichever_road_gave_it`<br>`test_availability_owner_decision.py::test_check_and_diff_write_nothing`<br>`test_availability_owner_decision.py::test_citing_the_arxiv_record_on_a_copy_passes_the_checks_the_tree_is_held_to`<br>`test_availability_owner_decision.py::test_no_option_is_adopted_and_none_is_made_in_the_tree`<br>`test_availability_owner_execution.py::test_no_plan_is_applied_in_the_tree` |
| `cite_arxiv` | taken back with `git revert` | none |
| `cite_arxiv_and_day_of_source` | applied; no record made again | `test_availability.py::test_a_line_that_says_the_search_refused_after_it_answered_is_reported`<br>`test_availability.py::test_none_found_by_datacite_alone_is_not_written_as_none_on_arxiv`<br>`test_availability.py::test_the_documents_are_held_to_the_arxiv_answer_whichever_road_gave_it`<br>`test_availability_owner_decision.py::test_an_edit_whose_text_is_not_there_once_stops`<br>`test_availability_owner_decision.py::test_check_and_diff_write_nothing`<br>`test_availability_owner_decision.py::test_citing_the_arxiv_record_on_a_copy_passes_the_checks_the_tree_is_held_to`<br>`test_availability_owner_decision.py::test_no_option_is_adopted_and_none_is_made_in_the_tree`<br>`test_availability_owner_decision.py::test_the_epoch_read_is_the_epoch_of_the_sources_in_the_tree`<br>`test_availability_owner_decision.py::test_the_record_and_the_page_are_what_the_committed_files_give`<br>`test_availability_owner_execution.py::test_no_plan_is_applied_in_the_tree`<br>`test_availability_owner_execution.py::test_the_record_the_page_and_the_patches_are_what_the_committed_files_give`<br>`test_paper.py::test_the_build_manifest_names_the_sources_as_they_are` |
| `cite_arxiv_and_day_of_source` | the two records made again | `test_availability.py::test_a_line_that_says_the_search_refused_after_it_answered_is_reported`<br>`test_availability.py::test_none_found_by_datacite_alone_is_not_written_as_none_on_arxiv`<br>`test_availability.py::test_the_documents_are_held_to_the_arxiv_answer_whichever_road_gave_it`<br>`test_availability_owner_decision.py::test_an_edit_whose_text_is_not_there_once_stops`<br>`test_availability_owner_decision.py::test_check_and_diff_write_nothing`<br>`test_availability_owner_decision.py::test_citing_the_arxiv_record_on_a_copy_passes_the_checks_the_tree_is_held_to`<br>`test_availability_owner_decision.py::test_no_option_is_adopted_and_none_is_made_in_the_tree`<br>`test_availability_owner_decision.py::test_the_epoch_read_is_the_epoch_of_the_sources_in_the_tree`<br>`test_availability_owner_execution.py::test_no_plan_is_applied_in_the_tree`<br>`test_paper.py::test_the_build_manifest_names_the_sources_as_they_are` |
| `cite_arxiv_and_day_of_source` | committed, the paper built, the records made again, committed | `test_availability.py::test_a_line_that_says_the_search_refused_after_it_answered_is_reported`<br>`test_availability.py::test_none_found_by_datacite_alone_is_not_written_as_none_on_arxiv`<br>`test_availability.py::test_the_documents_are_held_to_the_arxiv_answer_whichever_road_gave_it`<br>`test_availability_owner_decision.py::test_check_and_diff_write_nothing`<br>`test_availability_owner_decision.py::test_citing_the_arxiv_record_on_a_copy_passes_the_checks_the_tree_is_held_to`<br>`test_availability_owner_decision.py::test_no_option_is_adopted_and_none_is_made_in_the_tree`<br>`test_availability_owner_execution.py::test_no_plan_is_applied_in_the_tree` |
| `cite_arxiv_and_day_of_source` | taken back with `git revert`, the paper built again | `test_availability_owner_decision.py::test_the_epoch_read_is_the_epoch_of_the_sources_in_the_tree` |
| `day_of_source` | applied; no record made again | `test_availability_owner_decision.py::test_an_edit_whose_text_is_not_there_once_stops`<br>`test_availability_owner_decision.py::test_check_and_diff_write_nothing`<br>`test_availability_owner_decision.py::test_no_option_is_adopted_and_none_is_made_in_the_tree`<br>`test_availability_owner_decision.py::test_the_epoch_read_is_the_epoch_of_the_sources_in_the_tree`<br>`test_availability_owner_decision.py::test_the_record_and_the_page_are_what_the_committed_files_give`<br>`test_availability_owner_execution.py::test_no_plan_is_applied_in_the_tree`<br>`test_availability_owner_execution.py::test_the_record_the_page_and_the_patches_are_what_the_committed_files_give`<br>`test_paper.py::test_the_build_manifest_names_the_sources_as_they_are` |
| `day_of_source` | the two records made again | `test_availability_owner_decision.py::test_an_edit_whose_text_is_not_there_once_stops`<br>`test_availability_owner_decision.py::test_no_option_is_adopted_and_none_is_made_in_the_tree`<br>`test_availability_owner_decision.py::test_the_epoch_read_is_the_epoch_of_the_sources_in_the_tree`<br>`test_availability_owner_execution.py::test_no_plan_is_applied_in_the_tree`<br>`test_paper.py::test_the_build_manifest_names_the_sources_as_they_are` |
| `day_of_source` | committed, the paper built, the records made again, committed | `test_availability_owner_decision.py::test_no_option_is_adopted_and_none_is_made_in_the_tree`<br>`test_availability_owner_execution.py::test_no_plan_is_applied_in_the_tree` |
| `day_of_source` | taken back with `git revert`, the paper built again | `test_availability_owner_decision.py::test_the_epoch_read_is_the_epoch_of_the_sources_in_the_tree` |
| `day_of_source_on_the_day_of_the_commit` | applied; no record made again | `test_availability_owner_decision.py::test_check_and_diff_write_nothing`<br>`test_availability_owner_decision.py::test_no_option_is_adopted_and_none_is_made_in_the_tree`<br>`test_availability_owner_decision.py::test_the_epoch_read_is_the_epoch_of_the_sources_in_the_tree`<br>`test_availability_owner_decision.py::test_the_record_and_the_page_are_what_the_committed_files_give`<br>`test_availability_owner_execution.py::test_no_plan_is_applied_in_the_tree`<br>`test_availability_owner_execution.py::test_the_record_the_page_and_the_patches_are_what_the_committed_files_give`<br>`test_paper.py::test_the_build_manifest_names_the_sources_as_they_are` |
| `day_of_source_on_the_day_of_the_commit` | the two records made again | `test_availability_owner_decision.py::test_no_option_is_adopted_and_none_is_made_in_the_tree`<br>`test_availability_owner_decision.py::test_the_epoch_read_is_the_epoch_of_the_sources_in_the_tree`<br>`test_availability_owner_execution.py::test_no_plan_is_applied_in_the_tree`<br>`test_paper.py::test_the_build_manifest_names_the_sources_as_they_are` |
| `day_of_source_on_the_day_of_the_commit` | committed, the paper built, the records made again, committed | `test_availability_owner_decision.py::test_an_edit_whose_text_is_not_there_once_stops`<br>`test_availability_owner_decision.py::test_no_option_is_adopted_and_none_is_made_in_the_tree`<br>`test_availability_owner_execution.py::test_no_plan_is_applied_in_the_tree` |
| `day_of_source_on_the_day_of_the_commit` | taken back with `git revert`, the paper built again | `test_availability_owner_decision.py::test_the_epoch_read_is_the_epoch_of_the_sources_in_the_tree` |

What each run was held to, beside the tests:

- `cite_arxiv`: apply exits 0: yes; git revert gives the tree of the start: yes; status says applied: yes; the files have the hashes the plan gives: yes; the tree is clean after the commits: yes; the two records are made again: yes.
- `cite_arxiv_and_day_of_source`: after the build the stated day is the day of the last source change: no; after the revert git s last source change is the build record s epoch: no; apply exits 0: yes; git revert gives the tree of the start: yes; status says applied: yes; that build leaves the tree clean: yes; the build s epoch is the plan s commit s: yes; the files have the hashes the plan gives: yes; the paper builds after the commit: yes; the paper builds again after the revert: yes; the tree is clean after the commits: yes; the two records are made again: yes.
- `day_of_source`: after the build the stated day is the day of the last source change: no; after the revert git s last source change is the build record s epoch: no; apply exits 0: yes; git revert gives the tree of the start: yes; status says applied: yes; that build leaves the tree clean: yes; the build s epoch is the plan s commit s: yes; the files have the hashes the plan gives: yes; the paper builds after the commit: yes; the paper builds again after the revert: yes; the tree is clean after the commits: yes; the two records are made again: yes.
- `day_of_source_on_the_day_of_the_commit`: after the build the stated day is the day of the last source change: yes; after the revert git s last source change is the build record s epoch: no; apply exits 0: yes; git revert gives the tree of the start: yes; status says applied: yes; that build leaves the tree clean: yes; the build s epoch is the plan s commit s: yes; the paper builds after the commit: yes; the paper builds again after the revert: yes; the tree is clean after the commits: yes; the two records are made again: yes.

- Not run: `make validate`, the release holder, the dataset build, a second machine, a second attempt.
- Not done: a push, a tag, a release, an upload, a deposit, any request to a service. The clone has the tree it was cloned from as its only remote.
- The day of the plan `day_of_source_on_the_day_of_the_commit` is the UTC day the rehearsal ran, which is the day its commits were made; it is in no patch.

## 7. What is not here

- No plan is the owner's decision. `adopted` is what `--apply` wrote, and the decision entry it names is the owner's to write.
- No command was run against Hugging Face, Zenodo or arXiv, and none against GitHub by this script.
- Whether a release on GitHub deposits at Zenodo for this repository was not read.
- `--day` with a day of the owner's choosing has no recorded hash: the record's `day_of_source` is the default day's.
