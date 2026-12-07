# Owner review gates

Files in a repository cannot enforce branch protection. Enabling required review is an
owner/admin action. Until that action is visible in the repository host settings, owner
review remains a governance requirement rather than an enforced control.

## Required signed checklist artifact

Before a registration freeze, release, yank, deposit, dataset publication or EV-1 start,
the owner writes or signs a checklist artifact that names the exact diff/commit hash and
answers all of these affirmatively:

1. I read the registration/release diff, not only a summary.
2. I approve the predictions, denominators, exclusions, comparator inputs, cost cap and
   stop rules.
3. I understand which results are post hoc and which parts were AI-written or AI-run.
4. I approve publication, yank, deposit and data release as separate actions.
5. I understand that approval is not independent scientific review.

The artifact records UTC time, diff hash, owner key fingerprint and verification command.
For signed tags the verification endpoint is `git tag -v <tag>` under a pinned owner key
fingerprint. A valid signature by an unknown key is not owner approval. For EV-1,
`artifacts/ev1/owner-key-pins.json` is the separate pinning surface: gate evidence cannot
pin its own trusted key, and an empty/malformed pin artifact yields no trusted owner keys.
For owner-signed EV-1 evidence the Ed25519 claim is canonical JSON with exactly the gate,
the approval bit and `evidence_body_sha256`, where the body is the evidence object without
`owner_approval`. A signature over a bare approval sentence does not bind the diff, caps,
tag or power artifact and is invalid. Host/operator schema validation checks distinct
typed identities and their linkage; it is not proof that a human exists. No offline schema
can prove that. The structural rule is narrower and enforceable: unpinned, unsigned,
nonexistent, digest-mismatched or malformed evidence cannot make the ledger READY.

## Scope

Owner review is mandatory for:

- frozen registrations and amendments;
- `docs/DECISIONS.md` entries that alter interpretation or governance;
- estimator/public numerical boundary changes;
- claim-bearing generated documents and artifacts;
- release archives, PyPI upload/yank, Zenodo deposit and dataset publication;
- EV-1 cost, host, operator, transcript-licensing and stop-rule gates.

AI assistants must not fabricate owner approval, owner identity, key fingerprints,
independent operators, independent hosts, reviews or sign-off artifacts. Absent evidence
is a failed gate.
