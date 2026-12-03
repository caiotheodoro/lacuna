# The arXiv record, the citation files and the day on the draft: what the files say, and the owner's choices

Written by `scripts/availability_owner_decision.py` from `tests/fixtures/repro/availability_owner_decision.json`; not edited by hand (`tests/test_availability_owner_decision.py` builds it again). Post hoc (D218). Read from committed files only, with no network: the registries' answers are those of the lookup of 2026-12-02T19:50:25Z in `artifacts/availability.json`. **No option is adopted**: `adopted` is `null`, the default is `leave`, and no edit below is made in the tree. Nothing was submitted, replaced or withdrawn at arXiv or Zenodo.

## 1. Three texts and what names each

| text | label | where it is | day it carries |
| --- | --- | --- | --- |
| the record on arXiv | `paper-v2.2` (its comment's) | `arXiv:2611.41784`, `10.48550/arxiv.2611.41784` registered 2026-12-01T10:59:23Z | submitted: `v1` 2026-11-30T18:16:16Z |
| the latest deposited version | `paper-v2.2` (DataCite's) | `10.5281/zenodo.24693360`; tag `paper-v2.2` at `18aa2ac` | issued 2026-11-30; registered 2026-11-30T21:14:06.000Z |
| this tree | `paper-v2.3-draft` | `paper/lacuna-v1.tex`; no tag, no DOI | stated 2026-11-30; last source change 2026-12-02T14:30:38Z |

Of the 11 files the build of the paper reads, the tree and the tag `paper-v2.2` differ in 10: `figures/fig_study5_results.pdf`, `lacuna-v1.tex`, `refs.bib`, `tables/study5_conditions.tex`, `tables/study5_host.tex`, `tables/study5_pools.tex`, `tables/study5_predictions.tex`, `tables/study5_s1.tex`, `tables/study5_set_aside.tex`, `tables/v1_earlier.tex`. The comparison is of git's blob ids in `artifacts/paper_versions.json` with the bytes in the tree. That the file arXiv holds is the PDF of the tag was not read: the label is the comment's.

## 2. Findings

Each is a question the script answers from the files. None is a judgement.

| finding | question | answer | values | read from |
| --- | --- | --- | --- | --- |
| `arxiv_record_is_of_the_tree_s_text` | Does a comment of an arXiv record name the tree's label? | no | `{"arxiv_comment_names": {"2611.41784": ["paper-v2.2"]}, "tree": "paper-v2.3-draft"}` | artifacts/availability.json arxiv.confirmed.*.comments; .zenodo.json |
| `arxiv_record_is_of_the_latest_deposited_version` | Does every arXiv record's comment name the latest deposited version? | yes | `{"arxiv_comment_names": {"2611.41784": ["paper-v2.2"]}, "latest_deposited": "paper-v2.2"}` | artifacts/availability.json arxiv.confirmed, zenodo.*.datacite.version |
| `tree_is_the_text_of_the_latest_deposited_tag` | Are the tree's paper sources the bytes of the latest deposited tag? | no | `{"differ": ["figures/fig_study5_results.pdf", "lacuna-v1.tex", "refs.bib", "tables/study5_conditions.tex", "tables/study5_host.tex", "tables/study5_pools.tex", "tables/study5_predictions.tex", "tables/study5_s1.tex", "tables/study5_set_aside.tex", "tables/v1_earlier.tex"]}` | artifacts/paper_versions.json; the files under paper/ |
| `citation_files_name_the_arxiv_record` | Do CITATION.cff, .zenodo.json and the paper each name the record? | no | `{".zenodo.json": [], "CITATION.cff": [], "paper/lacuna-v1.tex": []}` | CITATION.cff; .zenodo.json; paper/lacuna-v1.tex; paper/refs.bib |
| `readme_and_llms_name_the_arxiv_record` | Do README.md and llms.txt each name the record? | yes | `{"README.md": ["2611.41784"], "llms.txt": ["2611.41784"]}` | README.md; llms.txt |
| `one_label_on_every_surface` | Do the four places that label this text give one label? | yes | `{"label": "paper-v2.3-draft", "label_in_citation_cff": "paper-v2.3-draft", "label_in_paper_date_line": "paper-v2.3-draft", "label_in_zenodo_notes": "paper-v2.3-draft"}` | .zenodo.json version, notes; CITATION.cff version; the paper's \date |
| `one_day_on_every_surface` | Do the four places that date this text give one day? | yes | `{"citation_cff_date_released": "2026-11-30", "paper_date_line_this_version": "2026-11-30", "zenodo_notes_this_version": "2026-11-30", "zenodo_publication_date": "2026-11-30"}` | the paper's \date; CITATION.cff date-released; .zenodo.json publication_date, notes |
| `stated_day_is_the_day_of_the_last_source_change` | Is that day the UTC day of the commit that last changed a source? | no | `{"last_source_change_day_utc": "2026-12-02", "stated": ["2026-11-30"]}` | paper/lacuna-v1.build.json source_date_epoch (D162) |
| `draft_carries_the_day_of_the_latest_deposited_version` | Is the day on the draft the day DataCite gives the latest deposit? | yes | `{"issued": ["2026-11-30"], "stated": ["2026-11-30"]}` | artifacts/availability.json zenodo.*.datacite.issued |
| `arxiv_s_own_title_search_answered` | Did arXiv's own title search answer the lookup the file holds? | yes | `{"error": null, "records": ["2611.41784"]}` | artifacts/availability.json arxiv.search_complete, searches.arxiv_api |
| `arxiv_s_own_search_gave_the_records_and_no_other` | Are the records arXiv's search gave exactly the records the file reads? | yes | `{"records": ["2611.41784"]}` | artifacts/availability.json arxiv.records, searches.arxiv_api.records |

Read together:

- **The record on arXiv is not of this text.** Its comment names `paper-v2.2`; the tree is `paper-v2.3-draft`. A reader who follows the arXiv identifier reads an earlier text than the one in this tree. `CITATION.cff`, `.zenodo.json` and the paper each name the record: no. `README.md` and `llms.txt` each name it: yes.
- **The day.** The four surfaces agree with each other: yes. The day they give is the day of the last change to a source of the paper: no (stated 2026-11-30, last change 2026-12-02 UTC). It is the day DataCite gives the latest deposited version: yes. Where the first is yes and the second no, the files are consistent and say something that is not so of this text.
- **The search.** arXiv's own title search answered the lookup: yes; roads that answered: `arxiv_api`, `datacite`. Its records are the file's and no other: yes.

## 3. What a lookup by title does not say

- A search by title finds a record whose title begins with the phrase asked. A record of this paper under another title is found by none of the three roads, and none was looked for.
- The answer is of the lookup's moment. A record submitted after it is not in the file; `make availability-drift` asks again and writes nothing.
- DataCite holds a record only after arXiv registers its DOI, so DataCite alone never shows that there is none. `none found` is read from arXiv's own search only (D210).
- No file of a record was read: the label a record carries is its comment's, and that the PDF arXiv holds is the PDF of the tag was not checked.
- Who submitted a record is not in what was read.

## 4. The choices, as commands

Two questions, each the owner's: whether the citation files name the arXiv record, and which day a draft carries. An option with edits can be seen with `--diff` and made with `--apply`; `tests/test_availability_owner_decision.py` makes each on a copy and holds the copy to the checks named.

| option | question | what it does | edits | needs outside the tree |
| --- | --- | --- | --- | --- |
| `leave` | both | Change nothing. The citation files do not name the arXiv record and the draft keeps the day it has. | none | nothing |
| `cite_arxiv` | arxiv | Name arXiv:2611.41784 in CITATION.cff and .zenodo.json as a record of paper-v2.2, an earlier text. The paper's source is not edited, so no build. | `CITATION.cff`, `.zenodo.json` | nothing |
| `replace_on_arxiv` | arxiv | Replace arXiv:2611.41784 with the tree's text once it is tagged and deposited, so that arXiv, Zenodo and the tree name one text. | none | A replacement at arXiv by the owner. Not done by any script of this tree, and not done here. |
| `day_of_source` | day | Give the draft the day 2026-12-02 on the four surfaces. By default it is the UTC day of the commit that last changed a source of the paper; `--day` gives another. | `paper/lacuna-v1.tex`, `CITATION.cff`, `.zenodo.json` | nothing |
| `day_at_the_tag` | day | Keep the day until the text is tagged; at the tag, run `day_of_source` with `--day` set to the day of the tagged commit, in that commit. Until then the draft's day is the latest deposited version's and not its own. | none | The tag and the deposit, which are the owner's. |

### `cite_arxiv`

```
uv run python scripts/availability_owner_decision.py --option cite_arxiv --diff
uv run python scripts/availability_owner_decision.py --option cite_arxiv --apply
```

After it:

- tests/test_availability.py and tests/test_zenodo_and_bib.py
- the comment of CITATION.cff's head, which says what each identifier is

### `replace_on_arxiv`

After it:

- `make availability`: the record then has a second version
- the README's row `Paper on arXiv` names each version, or tests/test_availability.py fails
- this record made again

### `day_of_source`

```
uv run python scripts/availability_owner_decision.py --option day_of_source --diff
uv run python scripts/availability_owner_decision.py --option day_of_source --apply
```

After it:

- `make paper` and the build record it writes: the date line is a source, so the PDF and `paper/lacuna-v1.build.json` change
- the epoch of that build is the time of the commit that makes this edit (D162): the day typed is the day of the last source change only if that commit is made on the day typed
- `make paper-check`; this record made again; the release holder made again

### `day_at_the_tag`

After it:

- at the tag: `--option day_of_source --day <the day of the tag> --apply`

## 5. What is settled and what is not

- Settled by this record: which text each identifier names, by the labels the registries give; that the four dated surfaces agree; whether their day is the source's; which roads answered the lookup.
- Not settled, and the owner's: whether `CITATION.cff` and `.zenodo.json` name the arXiv record; whether the record is replaced; the day on the draft. The label `paper-v2.3-draft` is not in question here (D134).
- Not read: any file a registry holds; who submitted the arXiv record; a record under another title.
- Each option with edits as a plan, with its patch, the hash of every file before and after, how it is taken back and which commands reach which service: `docs/AVAILABILITY-OWNER-EXECUTION.md` (D227).
