# Cross-repository comparison release rehearsal

The examples pair two files for each student question.

- **Which file should I use to study rainfall and wildfire?** UCI Forest Fires has burned area and weather fields. The HydroShare gauge file includes rainfall, dates and quality flags. The observations come from different locations and answer different questions. HydroShare's hourly file can be selected to compare a prefix with a full scan.
- **How much of each sensor time series was inspected?** The UCI appliance-energy file shows a 1,000-row prefix with power and indoor sensor fields. The HydroShare GALI file shows the full 146-row daily table with sap-flow and weather fields.

## File review

The two UCI approvals bind the provider DOI, catalog revision SHA-256, official CSV mapping, and last-updated stamp. UCI supplied no checksum for these direct CSVs. Acquisition computed SHA-256 and the verified loader requires the exact reviewed bytes. The HydroShare resources expose immutable, published versions. The three named CSVs have provider sizes and checksum evidence. The HydroShare download adapter permits the exact file on the repository and the same object within its published storage bucket. The isolated verifier matched loader shape to the completed report on all five files. [UCI Forest Fires](https://archive.ics.uci.edu/dataset/162/forest+fires) · [UCI Appliances Energy Prediction](https://archive.ics.uci.edu/dataset/374/appliances+energy+prediction) · [HydroShare Kenya field data](https://www.hydroshare.org/resource/99080b48206e4b2c82e716516d463a61/) · [HydroShare tree-water data](https://www.hydroshare.org/resource/46ebebdc958b4ce897feec97dc26d4c4/)

The metadata batch keeps record-level file license and file access unknown. The named-file loader displays the separate CC BY 4.0 grant with attribution and a checksum. It becomes unavailable if the underlying record revision changes. The staged summary retains field names, types, missingness, observed rows, scan scope and limits. It removes numeric value distributions, cardinality, group counts and transfer timing.

Use `datafinder_cross_profile` for reviewed acquisition through the existing CLI. The private acquisition manifest includes review notes for the individual files. Example:

```sh
.venv/bin/python -m datafinder.profile_cli file \
  --manifest .local/cross-release/file-acquisition-review.json \
  --approved-file hydro-timau-hourly --verify-loader --strategy prefix --rows 1000 \
  --output .local/cross-release/hydro-timau-hourly-profile.json
```

## Link checks and release rehearsal

Run the browser check from the repository root against a reviewed list under `.local/`. It checks the signed-out page title and identity at the exact URL, flags browser challenges and unavailable records for manual follow-up, and leaves catalog rows alone. Provider blocks, temporary errors and absent pages require review before a withdrawal decision.

```sh
node frontend/scripts/check-source-links.mjs \
  .local/cross-release/metadata-release-manifest.json \
  .local/cross-release/link-followup.json
```

Use a disposable local PostgreSQL copy named `datafinder_cross_release` with the verified production roster. Import metadata first and profiles second. Roll back profiles first. The metadata operation checks the starting identities, known DOIs and candidate hashes. Rollback stops if an imported record acquired another revision or a file profile outside the manifest. The profile operation uses exact record, revision, file, checksum and configuration identities.

```sh
PYTHONPATH=. .venv/bin/python scripts/rehearse_cross_release.py metadata apply .local/cross-release/metadata-release-manifest.json
PYTHONPATH=. .venv/bin/python scripts/rehearse_cross_release.py profiles apply .local/cross-release/profile-release-manifest.json
PYTHONPATH=. .venv/bin/python scripts/rehearse_cross_release.py profiles rollback .local/cross-release/profile-release-manifest.json
PYTHONPATH=. .venv/bin/python scripts/rehearse_cross_release.py metadata rollback .local/cross-release/metadata-release-manifest.json
```

Publication requires separate approval for the exact metadata and profile manifests. The planned production sequence uses the existing writer and deploy workflow while the application remains read-only. After approval, refresh the production roster and failed links, run hosted CI on the release commit, apply the reviewed scope with its rollback prepared, and run signed-out health, source filter, comparison and export checks against the deployed commit.
