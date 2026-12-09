# Runs of the workflow on GitHub's machines

Written by `scripts/ci_runs.py --report` from the records under `tests/fixtures/ci/runs/`, one file per run; `--check` fails if this page is not what they give. Not edited by hand. Each record was read once from GitHub's API, the jobs' logs and the reports the shares uploaded, and says when. A time is of one run on machines this repository does not control, and is not effort. `tests/fixtures/ci/shares_runs.json` is an older file of the first two runs, made by a script that is not in the tree; `--check` holds it to these records wherever both speak.

Passed and skipped are raw environment-dependent counts, never compared bare. `tests/optional_feature_matrix.json` labels optional-group and other skip causes. Older records measured no package state.

| run | commit | branch | started (UTC) | conclusion | share jobs, wall s | pytest, s | tests, s (sum) | first start to last end, s | passed | skipped | failed | collected |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 46630516146 | `2dfc2ca` | `hillclimb/w6/lacuna-ci-runtime-deep-optimization` | 2026-12-01T10:50:07Z | failure | 672, 1055, 358, 555 | 658.41, 1041.22, 342.05, 541.79 | 2558.7 | 1076 | 1822 | 20 | 4 | 1846 |
| 46635011823 | `963f2ba` | `hillclimb/w6/lacuna-ci-runtime-deep-optimization` | 2026-12-01T11:17:34Z | failure | 387, 291, 435, 156 | 369.46, 280.8, 424.56, 143.93 | 1185.9 | 459 | 1828 | 20 | 5 | 1853 |
| 46640853134 | `613a562` | `hillclimb/w6-integrated-lacuna` | 2026-12-01T11:53:55Z | failure | 295, 387, 324, 470 | 284.1, 374.95, 314.4, 458.41 | 1410.4 | 495 | 1945 | 20 | 3 | 1968 |
| 46647756538 | `5ab91b2` | `hillclimb/w6-integrated-lacuna` | 2026-12-01T12:36:09Z | failure | 384, 395, 447, 316 | 369.67, 379.62, 434.28, 306.14 | 1451.5 | 468 | 1958 | 20 | 2 | 1980 |
| 46649753505 | `7e63ea4` | `hillclimb/w6-integrated-lacuna` | 2026-12-01T12:48:05Z | success | 379, 301, 351, 321 | 367.35, 286.23, 339.9, 306.63 | 1277.4 | 410 | 1960 | 20 | 0 | 1980 |
| 46811868271 | `aeb9860` | `hillclimb/w7/lacuna-kernel-envelope-second-machine` | 2026-12-02T04:43:10Z | failure |  |  | None | 177 | None | None | None | None |
| 46812348174 | `1f2e5e0` | `hillclimb/w7/lacuna-kernel-envelope-second-machine` | 2026-12-02T04:47:10Z | success |  |  | None | 201 | None | None | None | None |
| 46813050769 | `fb3c5d4` | `hillclimb/w7/lacuna-kernel-envelope-second-machine` | 2026-12-02T04:53:06Z | success |  |  | None | 196 | None | None | None | None |
| 46823267696 | `9328b77` | `hillclimb/w7-integrated-lacuna` | 2026-12-02T06:15:43Z | failure | 428, 223, 471, 273 | 413.94, 208.71, 457.06, 262.18 | 1319.6 | 490 | 2116 | 20 | 2 | 2138 |
| 46824139436 | `f00de30` | `hillclimb/w7-integrated-lacuna` | 2026-12-02T06:22:34Z | failure | 423, 156, 480, 241 | 411.93, 136.46, 464.5, 232.55 | 1219.7 | 499 | 2119 | 20 | 2 | 2141 |
| 46851635938 | `2e8523e` | `hillclimb/w8-integrated-lacuna` | 2026-12-02T09:30:14Z | success | 253, 509, 133, 437 | 241.07, 495.43, 122.2, 422.93 | 1255.0 | 530 | 2334 | 20 | 0 | 2354 |
| 46920403750 | `a729ad9` | `hillclimb/w9-integrated-lacuna` | 2026-12-02T15:54:54Z | success | 177, 592, 392, 536 | 163.42, 576.36, 376.53, 522.59 | 1608.5 | 614 | 2503 | 20 | 0 | 2523 |
| 46983970661 | `7675755` | `hillclimb/w10-integrated-lacuna` | 2026-12-02T22:20:33Z | success | 407, 197, 841, 204 | 394.52, 184.31, 828.84, 188.83 | 1570.5 | 862 | 2689 | 20 | 0 | 2709 |
| 47625707075 | `b7008e9` | `hillclimb/w18-integrated-lacuna` | 2026-12-06T08:01:20Z | failure | 593, 636, 225, 420 | 576.66, 624.39, 215.36, 406.51 | 1777.9 | 667 | 3572 | 20 | 7 | 3599 |
| 48047282207 | `03569a1` | `hillclimb/w25-integrated-lacuna` | 2026-12-08T11:11:27Z | failure | 315, 545, 655, 717 | 293.16, 534.23, 642.09, 704.8 | 2127.3 | 751 | 3686 | 20 | 3 | 3709 |
| 48136871932 | `3f09061` | `hillclimb/w27/lacuna-ownerreview-adoption-governance-byteminimal` | 2026-12-08T19:00:14Z | failure | 322, 554, 656, 556 | 307.1, 541.09, 639.84, 539.76 | 1983.4 | 690 | 3694 | 20 | 1 | 3715 |
| 48137265479 | `25115b7` | `hillclimb/w27/lacuna-bytecap-capacitycrisis-ownerrelief-endgame` | 2026-12-08T19:02:11Z | failure | 402, 771, 422, 706 | 388.64, 756.27, 404.97, 692.55 | 2192.4 | 800 | 3692 | 20 | 4 | 3716 |
| 48145663629 | `fc2777c` | `hillclimb/w27/lacuna-HEAVY_ALLOWED-w26integrated-serial-ordinarygate` | 2026-12-08T19:44:45Z | failure | 329, 796, 644, 538 | 315.53, 780.72, 632.44, 524.73 | 2207.2 | 824 | 3690 | 20 | 4 | 3714 |
| 48165257658 | `4a1ffb3` | `hillclimb/w27-integrated-lacuna` | 2026-12-08T21:26:44Z | failure | 412, 521, 405, 533 | 395.45, 503.28, 391.43, 520.83 | 1765.8 | 563 | 3700 | 20 | 2 | 3722 |
| 48178743788 | `da882ee` | `hillclimb/w27-integrated-lacuna` | 2026-12-08T22:39:42Z | failure | 402, 445, 491, 406 | 389.8, 433.24, 480.29, 393.78 | 1660.3 | 518 | 3702 | 20 | 1 | 3723 |

## Run 46630516146

Commit `2dfc2ca11f2ec10d5c7d20817b4834f41a0cd325`, `push` to `hillclimb/w6/lacuna-ci-runtime-deep-optimization`, attempt 1, conclusion failure; read 2026-12-02T04:07:55Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | success | 672 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `457 passed, 5 skipped, 1384 deselected, 4 warnings in 658.41s (0:10:58)` |
| tests (share 1) | failure | 1055 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `2 failed, 455 passed, 5 skipped, 1384 deselected, 4 warnings in 1041.22s (0:17:21)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 294 s` |
| tests (share 2) | failure | 358 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `1 failed, 454 passed, 6 skipped, 1385 deselected, 5 warnings in 342.05s (0:05:42)` |
| tests (share 3) | failure | 555 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `1 failed, 456 passed, 4 skipped, 1385 deselected, 2 warnings in 541.79s (0:09:01)` |
| validate | failure | 18 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `TEST SHARES: FAIL (7 found)` |

Failed:

- `tests/test_ci_shares.py::test_the_check_is_the_publishers_and_starts_no_test`
- `tests/test_decisions_cited.py::test_no_file_cites_a_decision_the_log_does_not_hold`
- `tests/test_release_manifest.py::test_the_committed_manifest_is_the_tips`
- `tests/test_release_manifest.py::test_the_committed_manifest_names_a_commit_of_this_history_and_is_the_file_head_holds`

## Run 46635011823

Commit `963f2ba9a500accdbc97f41898bbec21dc32e602`, `push` to `hillclimb/w6/lacuna-ci-runtime-deep-optimization`, attempt 1, conclusion failure; read 2026-12-02T04:08:04Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | success | 387 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `498 passed, 7 skipped, 1348 deselected, 3 warnings in 369.46s (0:06:09)` |
| tests (share 1) | failure | 291 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `2 failed, 533 passed, 8 skipped, 1310 deselected, 1 warning in 280.80s (0:04:40)` |
| tests (share 2) | failure | 435 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `3 failed, 383 passed, 1 skipped, 1466 deselected, 4 warnings in 424.56s (0:07:04)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 212 s` |
| tests (share 3) | success | 156 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `414 passed, 4 skipped, 1435 deselected in 143.93s (0:02:23)` |
| validate | failure | 21 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `TEST SHARES: FAIL (7 found)` |

Failed:

- `tests/test_study5_dependence2.py::test_the_artifact_and_the_document_are_what_the_script_writes`
- `tests/test_study5_dependence2.py::test_the_decision_entry_quotes_the_artifact`
- `tests/test_decisions_cited.py::test_no_file_cites_a_decision_the_log_does_not_hold`
- `tests/test_release_manifest.py::test_the_committed_manifest_is_the_tips`
- `tests/test_release_manifest.py::test_the_committed_manifest_names_a_commit_of_this_history_and_is_the_file_head_holds`

## Run 46640853134

Commit `613a5626c941450ce6fd33596dfe21a828e71f90`, `push` to `hillclimb/w6-integrated-lacuna`, attempt 1, conclusion failure; read 2026-12-02T04:06:54Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | failure | 295 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `2 failed, 512 passed, 9 skipped, 1445 deselected, 2 warnings in 284.10s (0:04:44)` |
| tests (share 1) | success | 387 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `558 passed, 6 skipped, 1404 deselected, 1 warning in 374.95s (0:06:14)` |
| tests (share 2) | failure | 324 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `1 failed, 412 passed, 2 skipped, 1553 deselected, 2 warnings in 314.40s (0:05:14)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 159 s` |
| tests (share 3) | success | 470 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `463 passed, 3 skipped, 1502 deselected, 4 warnings in 458.41s (0:07:38)` |
| validate | failure | 22 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `TEST SHARES: FAIL (5 found)` |

Failed:

- `tests/test_release_manifest.py::test_the_committed_manifest_is_the_tips`
- `tests/test_release_manifest.py::test_the_committed_manifest_names_a_commit_of_this_history_and_is_the_file_head_holds`
- `tests/test_decisions_cited.py::test_no_file_cites_a_decision_the_log_does_not_hold`

## Run 46647756538

Commit `5ab91b2990745fd8f1fce7ae4f58bd8fe4d8909a`, `push` to `hillclimb/w6-integrated-lacuna`, attempt 1, conclusion failure; read 2026-12-02T04:07:02Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | failure | 384 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `2 failed, 514 passed, 9 skipped, 1455 deselected, 2 warnings in 369.67s (0:06:09)` |
| tests (share 1) | success | 395 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `558 passed, 6 skipped, 1416 deselected, 1 warning in 379.62s (0:06:19)` |
| tests (share 2) | success | 447 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `413 passed, 2 skipped, 1565 deselected, 2 warnings in 434.28s (0:07:14)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 215 s` |
| tests (share 3) | success | 316 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `473 passed, 3 skipped, 1504 deselected, 1 warning in 306.14s (0:05:06)` |
| validate | failure | 18 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `TEST SHARES: FAIL (3 found)` |

Failed:

- `tests/test_release_manifest.py::test_the_committed_manifest_is_the_tips`
- `tests/test_release_manifest.py::test_the_committed_manifest_names_a_commit_of_this_history_and_is_the_file_head_holds`

## Run 46649753505

Commit `7e63ea482df512e4ef76669184e34e2967ad5e83`, `push` to `hillclimb/w6-integrated-lacuna`, attempt 1, conclusion success; read 2026-12-02T04:07:10Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | success | 379 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `516 passed, 9 skipped, 1455 deselected, 2 warnings in 367.35s (0:06:07)` |
| tests (share 1) | success | 301 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `558 passed, 6 skipped, 1416 deselected, 1 warning in 286.23s (0:04:46)` |
| tests (share 2) | success | 351 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `413 passed, 2 skipped, 1565 deselected, 2 warnings in 339.90s (0:05:39)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 178 s` |
| tests (share 3) | success | 321 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `473 passed, 3 skipped, 1504 deselected, 1 warning in 306.63s (0:05:06)` |
| validate | success | 27 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `TEST SHARES: PASS (1960 passed, 20 skipped, all 1980 collected, each run once, in 4 shares)` |

## Run 46811868271

Commit `aeb9860fb9f81eeebd95a2fd2743324e48de9728`, `push` to `hillclimb/w7/lacuna-kernel-envelope-second-machine`, attempt 1, conclusion failure; read 2026-12-02T05:14:46Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| hosted-linux-aarch64-np2.5.4 | success | 157 | ubuntu-24.04-arm 20261122.193.1 |  |  |
| hosted-linux-x86-64-np2.4.6 | success | 113 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-macos-arm64-np1.26.4 | success | 136 | macos-26-arm64 20261123.0526.1 |  |  |
| hosted-macos-arm64-np2.5.4 | success | 70 | macos-26-arm64 20261123.0526.1 |  |  |
| hosted-macos-x86-64-np2.5.4 | success | 176 | macos-15 20260824.0482.1 |  |  |
| hosted-windows-arm64-np2.5.4 | failure | 25 | windows-11-vs2026-arm64 20261123.225.2 |  |  |
| hosted-windows-x86-64-np2.5.4 | failure | 15 | windows-2025-vs2026 20261123.321.1 |  |  |

## Run 46812348174

Commit `1f2e5e09684910f4ea6438f13fa7ccac447a7e4b`, `push` to `hillclimb/w7/lacuna-kernel-envelope-second-machine`, attempt 1, conclusion success; read 2026-12-02T05:14:40Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| hosted-linux-aarch64-conda-openblas | success | 103 | ubuntu-24.04-arm 20261122.193.1 |  |  |
| hosted-linux-aarch64-np2.5.4 | success | 151 | ubuntu-24.04-arm 20261122.193.1 |  |  |
| hosted-linux-x86-64-conda-blis | success | 89 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-linux-x86-64-conda-mkl | success | 100 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-linux-x86-64-conda-netlib | success | 61 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-linux-x86-64-np1.26.4 | success | 144 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-linux-x86-64-np2.0.2 | success | 141 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-linux-x86-64-np2.2.6 | success | 104 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-linux-x86-64-np2.4.6 | success | 167 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-linux-x86-64-np2.5.4 | success | 100 | ubuntu-26.04 20261129.15.1 |  |  |
| hosted-macos-arm64-conda-openblas | success | 128 | macos-26-arm64 20261123.0526.1 |  |  |
| hosted-macos-arm64-np1.26.4 | success | 122 | macos-26-arm64 20261123.0526.1 |  |  |
| hosted-macos-arm64-np2.5.4 | success | 67 | macos-26-arm64 20261123.0526.1 |  |  |
| hosted-macos-x86-64-np2.5.4 | success | 170 | macos-15 20260824.0482.1 |  |  |
| hosted-windows-arm64-np2.5.4 | success | 83 | windows-11-vs2026-arm64 20261123.225.2 |  |  |
| hosted-windows-x86-64-np2.5.4 | success | 201 | windows-2025-vs2026 20261123.321.1 |  |  |

## Run 46813050769

Commit `fb3c5d463baef78cf8190fcfa0b180c68014e0de`, `push` to `hillclimb/w7/lacuna-kernel-envelope-second-machine`, attempt 1, conclusion success; read 2026-12-02T05:14:28Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| hosted-linux-aarch64-conda-openblas | success | 99 | ubuntu-24.04-arm 20261122.193.1 |  |  |
| hosted-linux-aarch64-np2.5.4 | success | 156 | ubuntu-24.04-arm 20261122.193.1 |  |  |
| hosted-linux-x86-64-conda-blis | success | 111 | ubuntu-26.04 20261129.15.1 |  |  |
| hosted-linux-x86-64-conda-mkl | success | 132 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-linux-x86-64-conda-netlib | success | 48 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-linux-x86-64-np1.26.4 | success | 124 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-linux-x86-64-np2.0.2 | success | 137 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-linux-x86-64-np2.2.6 | success | 89 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-linux-x86-64-np2.4.6 | success | 142 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-linux-x86-64-np2.5.4 | success | 119 | ubuntu-26.04 20261122.9.1 |  |  |
| hosted-macos-arm64-conda-openblas | success | 113 | macos-26-arm64 20261123.0526.1 |  |  |
| hosted-macos-arm64-np1.26.4 | success | 131 | macos-26-arm64 20261123.0526.1 |  |  |
| hosted-macos-arm64-np2.5.4 | success | 54 | macos-26-arm64 20261123.0526.1 |  |  |
| hosted-macos-x86-64-np2.5.4 | success | 194 | macos-15 20260824.0482.1 |  |  |
| hosted-windows-arm64-np2.5.4 | success | 94 | windows-11-vs2026-arm64 20261123.225.2 |  |  |
| hosted-windows-x86-64-np2.5.4 | success | 173 | windows-2025-vs2026 20261123.321.1 |  |  |

## Run 46823267696

Commit `9328b77d769b18c852dfe5586ece3a950c36f0eb`, `push` to `hillclimb/w7-integrated-lacuna`, attempt 1, conclusion failure; read 2026-12-02T07:06:05Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | success | 428 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `493 passed, 2 skipped, 1643 deselected, 1 warning in 413.94s (0:06:53)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 188 s` |
| tests (share 1) | success | 223 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `493 passed, 4 skipped, 1641 deselected, 1 warning in 208.71s (0:03:28)` |
| tests (share 2) | success | 471 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `602 passed, 8 skipped, 1528 deselected, 5 warnings in 457.06s (0:07:37)` |
| tests (share 3) | failure | 273 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `2 failed, 528 passed, 6 skipped, 1602 deselected, 4 warnings in 262.18s (0:04:22)` |
| validate | failure | 16 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `TEST SHARES: FAIL (3 found)` |

Failed:

- `tests/test_release_manifest.py::test_the_committed_manifest_is_the_tips`
- `tests/test_release_manifest.py::test_the_committed_manifest_names_a_commit_of_this_history_and_is_the_file_head_holds`

## Run 46824139436

Commit `f00de302f79dc8ea3215ebd4af8dac8f788380b7`, `push` to `hillclimb/w7-integrated-lacuna`, attempt 1, conclusion failure; read 2026-12-02T07:06:13Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | success | 423 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `493 passed, 2 skipped, 1646 deselected, 1 warning in 411.93s (0:06:51)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 185 s` |
| tests (share 1) | success | 156 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `495 passed, 4 skipped, 1642 deselected, 1 warning in 136.46s (0:02:16)` |
| tests (share 2) | success | 480 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `602 passed, 8 skipped, 1531 deselected, 5 warnings in 464.50s (0:07:44)` |
| tests (share 3) | failure | 241 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `2 failed, 529 passed, 6 skipped, 1604 deselected, 4 warnings in 232.55s (0:03:52)` |
| validate | failure | 17 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `TEST SHARES: FAIL (3 found)` |

Failed:

- `tests/test_release_manifest.py::test_the_committed_manifest_is_the_tips`
- `tests/test_release_manifest.py::test_the_committed_manifest_names_a_commit_of_this_history_and_is_the_file_head_holds`

## Run 46851635938

Commit `2e8523e12e0a450f849073f2e2d8e3a4e0ef4a4f`, `push` to `hillclimb/w8-integrated-lacuna`, attempt 1, conclusion success; read 2026-12-02T13:01:23Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | success | 253 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `620 passed, 7 skipped, 1727 deselected, 1 warning in 241.07s (0:04:01)` |
| tests (share 1) | success | 509 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `470 passed, 2 skipped, 1882 deselected, 2 warnings in 495.43s (0:08:15)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 214 s` |
| tests (share 2) | success | 133 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `702 passed, 3 skipped, 1649 deselected in 122.20s (0:02:02)` |
| tests (share 3) | success | 437 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `542 passed, 8 skipped, 1804 deselected, 5 warnings in 422.93s (0:07:02)` |
| validate | success | 18 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `TEST SHARES: PASS (2334 passed, 20 skipped, all 2354 collected, each run once, in 4 shares)` |

## Run 46920403750

Commit `a729ad9349d9169d77cd382ce8c55c48bafd7478`, `push` to `hillclimb/w9-integrated-lacuna`, attempt 1, conclusion success; read 2026-12-02T16:55:11Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | success | 177 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `693 passed, 4 skipped, 1826 deselected, 1 warning in 163.42s (0:02:43)` |
| tests (share 1) | success | 592 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `516 passed, 7 skipped, 2000 deselected, 5 warnings in 576.36s (0:09:36)` |
| tests (share 2) | success | 392 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `751 passed, 8 skipped, 1764 deselected, 1 warning in 376.53s (0:06:16)` |
| tests (share 3) | success | 536 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `543 passed, 1 skipped, 1979 deselected, 3 warnings in 522.59s (0:08:42)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 225 s` |
| validate | success | 17 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `TEST SHARES: PASS (2503 passed, 20 skipped, all 2523 collected, each run once, in 4 shares)` |

## Run 46983970661

Commit `76757550548535b5548c8979eaf46f40a13b1307`, `push` to `hillclimb/w10-integrated-lacuna`, attempt 1, conclusion success; read 2026-12-02T23:19:14Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | success | 407 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `654 passed, 1 skipped, 2054 deselected, 5 warnings in 394.52s (0:06:34)` |
| tests (share 1) | success | 197 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `688 passed, 9 skipped, 2012 deselected, 1 warning in 184.31s (0:03:04)` |
| tests (share 2) | success | 841 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `508 passed, 9 skipped, 2192 deselected, 4 warnings in 828.84s (0:13:48)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 296 s` |
| tests (share 3) | success | 204 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `839 passed, 1 skipped, 1869 deselected, 1 warning in 188.83s (0:03:08)` |
| validate | success | 18 | ubuntu-26.04 20261122.9.1 | 3.11.18 | `TEST SHARES: PASS (2689 passed, 20 skipped, all 2709 collected, each run once, in 4 shares)` |

## Run 47625707075

Commit `b7008e964d5265bfee5d5ed468843b7c0ada1919`, `push` to `hillclimb/w18-integrated-lacuna`, attempt 1, conclusion failure; read 2026-12-06T12:45:43Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | failure | 593 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `1 failed, 948 passed, 7 skipped, 2643 deselected in 576.66s (0:09:36)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 230 s` |
| tests (share 1) | failure | 636 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `1 failed, 973 passed, 7 skipped, 2618 deselected, 5 warnings in 624.39s (0:10:24)` |
| tests (share 2) | success | 225 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `880 passed, 4 skipped, 2715 deselected, 4 warnings in 215.36s (0:03:35)` |
| tests (share 3) | failure | 420 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `5 failed, 771 passed, 2 skipped, 2821 deselected, 1 warning in 406.51s (0:06:46)` |
| validate | failure | 28 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `TEST SHARES: FAIL (10 found)` |

Failed:

- `tests/test_evidence_placement.py::test_the_overlay_reads_this_tree_when_nothing_is_placed`
- `tests/test_study6_whatif.py::test_the_committed_file_is_what_the_committed_inputs_give`
- `tests/test_decisions_cited.py::test_reference_repair_never_writes_immutable_paths`
- `tests/test_owner_decision_packets.py::test_the_record_and_the_page_are_what_this_tree_gives`
- `tests/test_profile_one_share_decision.py::test_the_committed_page_is_what_the_records_and_the_tree_give`
- `tests/test_release_manifest.py::test_the_committed_manifest_is_the_tips`
- `tests/test_release_manifest.py::test_the_committed_manifest_names_a_commit_of_this_history_and_is_the_file_head_holds`

## Run 48047282207

Commit `03569a138926a5bdea03c482fab5155d7c853562`, `push` to `hillclimb/w25-integrated-lacuna`, attempt 1, conclusion failure; read 2026-12-08T11:32:35Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | success | 315 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `846 passed, 2 skipped, 2861 deselected in 293.16s (0:04:53)` |
| tests (share 1) | failure | 545 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `3 failed, 1131 passed, 7 skipped, 2568 deselected, 5 warnings in 534.23s (0:08:54)` |
| tests (share 2) | success | 655 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `877 passed, 4 skipped, 2828 deselected in 642.09s (0:10:42)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 305 s` |
| tests (share 3) | success | 717 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `832 passed, 7 skipped, 2870 deselected, 1 warning in 704.80s (0:11:44)` |
| validate | failure | 30 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `TEST SHARES: FAIL (4 found)` |

Failed:

- `tests/test_release_drift.py::test_a_committed_record_says_what_its_stored_states_give[drift_5ab91b2_at_7e63ea4.json]`
- `tests/test_release_drift.py::test_a_record_whose_findings_or_states_were_edited_is_refused[drift_5ab91b2_at_7e63ea4.json]`
- `tests/test_release_drift.py::test_the_runbook_of_the_committed_records_is_written_at_their_holder_and_nowhere_else`

## Run 48136871932

Commit `3f09061dbd21ec85af3be9476818ab42550cd7b2`, `push` to `hillclimb/w27/lacuna-ownerreview-adoption-governance-byteminimal`, attempt 1, conclusion failure; read 2026-12-09T03:14:29Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | success | 322 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `846 passed, 2 skipped, 2867 deselected in 307.10s (0:05:07)` |
| tests (share 1) | success | 554 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `1135 passed, 7 skipped, 2573 deselected, 5 warnings in 541.09s (0:09:01)` |
| tests (share 2) | success | 656 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `882 passed, 4 skipped, 2829 deselected in 639.84s (0:10:39)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 300 s` |
| tests (share 3) | failure | 556 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `1 failed, 831 passed, 7 skipped, 2876 deselected, 1 warning in 539.76s (0:08:59)` |
| validate | failure | 31 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `TEST SHARES: FAIL (2 found)` |

Failed:

- `tests/test_decisions_cited.py::test_wave16_reference_audit_is_current_and_clean`

## Run 48137265479

Commit `25115b7cad0171fe2eb89eaaf2e749fd9be9f59d`, `push` to `hillclimb/w27/lacuna-bytecap-capacitycrisis-ownerrelief-endgame`, attempt 1, conclusion failure; read 2026-12-08T22:35:39Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | success | 402 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `846 passed, 2 skipped, 2868 deselected in 388.64s (0:06:28)` |
| tests (share 1) | failure | 771 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `2 failed, 1135 passed, 7 skipped, 2572 deselected, 5 warnings in 756.27s (0:12:36)` |
| tests (share 2) | success | 422 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `881 passed, 4 skipped, 2831 deselected, 2 warnings in 404.97s (0:06:44)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 192 s` |
| tests (share 3) | failure | 706 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `2 failed, 830 passed, 7 skipped, 2877 deselected, 1 warning in 692.55s (0:11:32)` |
| validate | failure | 26 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `TEST SHARES: FAIL (6 found)` |

Failed:

- `tests/test_ci_hermetic.py::test_validate_in_shares_stays_offline_and_differs_from_validate_in_the_test_step_alone`
- `tests/test_ci_hermetic.py::test_validate_target_stays_offline`
- `tests/test_decisions_cited.py::test_wave16_reference_audit_is_current_and_clean`
- `tests/test_study6_decisions.py::test_the_committed_matrix_is_what_the_committed_inputs_give`

## Run 48145663629

Commit `fc2777c8bad6b184a8ca1a4b8752853116bec1ec`, `push` to `hillclimb/w27/lacuna-HEAVY_ALLOWED-w26integrated-serial-ordinarygate`, attempt 1, conclusion failure; read 2026-12-09T03:14:38Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | failure | 329 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `1 failed, 845 passed, 2 skipped, 2866 deselected in 315.53s (0:05:15)` |
| tests (share 1) | failure | 796 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `1 failed, 1134 passed, 7 skipped, 2572 deselected, 7 warnings in 780.72s (0:13:00)` |
| tests (share 2) | success | 644 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `881 passed, 4 skipped, 2829 deselected in 632.44s (0:10:32)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 295 s` |
| tests (share 3) | failure | 538 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `2 failed, 830 passed, 7 skipped, 2875 deselected, 1 warning in 524.73s (0:08:44)` |
| validate | failure | 25 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `TEST SHARES: FAIL (7 found)` |

Failed:

- `tests/test_release_movement.py::test_in_this_checkout_the_records_and_the_commit_agree`
- `tests/test_release_holder.py::test_in_this_checkout_the_commit_the_script_names_is_the_one_the_manifest_names`
- `tests/test_release_manifest.py::test_the_committed_manifest_is_reconciled_with_the_tip`
- `tests/test_release_manifest.py::test_the_committed_manifest_names_a_commit_of_this_history_and_is_the_file_head_holds`

## Run 48165257658

Commit `4a1ffb3d3ca1b158bd1463ec60780e858b773e6e`, `push` to `hillclimb/w27-integrated-lacuna`, attempt 1, conclusion failure; read 2026-12-08T22:35:30Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | success | 412 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `849 passed, 2 skipped, 2871 deselected in 395.45s (0:06:35)` |
| tests (share 1) | failure | 521 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `2 failed, 1135 passed, 7 skipped, 2578 deselected, 5 warnings in 503.28s (0:08:23)` |
| tests (share 2) | success | 405 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `884 passed, 4 skipped, 2834 deselected, 2 warnings in 391.43s (0:06:31)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 189 s` |
| tests (share 3) | success | 533 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `832 passed, 7 skipped, 2883 deselected, 1 warning in 520.83s (0:08:40)` |
| validate | failure | 27 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `TEST SHARES: FAIL (3 found)` |

Failed:

- `tests/test_ci_hermetic.py::test_validate_in_shares_stays_offline_and_differs_from_validate_in_the_test_step_alone`
- `tests/test_ci_hermetic.py::test_validate_target_stays_offline`

## Run 48178743788

Commit `da882eed6db244ed0f15e60d36c5203bf1122aee`, `push` to `hillclimb/w27-integrated-lacuna`, attempt 1, conclusion failure; read 2026-12-08T22:49:08Z.

| job | conclusion | wall s | image | Python | line of its log |
|---|---|---|---|---|---|
| tests (share 0) | success | 402 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `849 passed, 2 skipped, 2872 deselected in 389.80s (0:06:29)` |
| tests (share 1) | success | 445 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `1138 passed, 7 skipped, 2578 deselected, 5 warnings in 433.24s (0:07:13)` |
| tests (share 2) | success | 491 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `884 passed, 4 skipped, 2835 deselected, 2 warnings in 480.29s (0:08:00)`<br>`dataset mutation tests, run in shares: 499 passed, 0 skipped, all 499 collected, in 4 shares, 226 s` |
| tests (share 3) | failure | 406 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `1 failed, 831 passed, 7 skipped, 2884 deselected, 1 warning in 393.78s (0:06:33)` |
| validate | failure | 24 | ubuntu-26.04 20261129.15.1 | 3.11.18 | `TEST SHARES: FAIL (2 found)` |

Failed:

- `tests/test_decisions_cited.py::test_wave16_reference_audit_is_current_and_clean`
