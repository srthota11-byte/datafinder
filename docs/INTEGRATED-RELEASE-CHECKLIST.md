# Integrated local release candidate

This review covers three explicit publication items together: **148 metadata records**, **five reviewed UCI and HydroShare profile summaries and their loader attestations**, and **deployment of the integrated commit to the existing Vercel project**. The expected published catalog is 223 searchable records and 11 completed profiles if production still matches the 75-record, six-profile baseline.

The metadata manifest and profile manifest stay under `.local/release-candidate/`. The metadata file includes all 150 decisions and the 75 expected baseline identities and revision hashes. Two Harvard Dataverse records are held for manual link review. The profile file includes the five exact file IDs, source versions, SHA-256 values, summary projections, and loader verification. Review the contents and fingerprints together with the fresh rollback log.

## Local verification

- [x] Combine the first-visit and study commits with the broad-source and cross-repository commits. Verify current `main` before creating the release branch.
- [x] Compare the same public profile projection in search, details and comparison. Exercise a verified named-file grant with unknown record-level access, then test absent, mismatched and superseded grants.
- [x] Check source counts, record types, OpenML URL recovery and profile badges on both disposable catalogs.
- [x] Check that the Zenodo example remains available on both catalogs. Check that cross-repository examples appear only when both selected profiles are available.
- [x] Download each available featured comparison at desktop width and 390 px. Compare its records, selected files, scan scopes and visible file names with the JSON. Compare the original Zenodo export to its captured baseline bytes.
- [x] Rehearse metadata apply, profile apply, both repeat applies, profiles-first rollback, and reapply. Preserve the six baseline profiles through each step.
- [x] Verify the frozen evaluation packet. Preserve pending human evidence at **0 of 5 usability sessions** and **0 of 184 held-out judgments**. See the [study protocol](study/FIRST-VISIT-PROTOCOL.md) and [case study](study/CASE-STUDY.md).

## After publication approval

- [ ] Reconfirm the existing Supabase and Vercel projects, exact production revision roster, existing profile summaries, and read-only application grants. Refresh the source-link check before staging the approved batch.
- [ ] Run hosted fixture and Compose checks on the exact release revision. Record the checks and deployed commit rather than using results from a parent branch.
- [ ] Apply the approved metadata and profiles as separate operations with the existing scoped writer workflow. Deploy the reviewed commit to the existing Vercel project.
- [ ] Verify signed-out production health, all six new source filters, the three featured comparisons and their downloads, and the original export against its baseline.
- [ ] If a production check fails and rollback is needed, remove the approved profiles first, then remove the matching metadata batch, and restore the prior Vercel deployment. Verify both record and profile counts after rollback.

[Profile and release operator commands](CROSS-REPOSITORY-COMPARISONS.md)
