---
license: other
license_name: upstream-terms-preserved
license_link: LICENSE.md
task_categories:
- tabular-classification
configs:
- config_name: default
  data_files:
  - split: train
    path: extract/public/train.csv
  - split: validation
    path: extract/public/eval.csv
  - split: test
    path: extract/private/holdout.csv
---

<!-- dataset-factory:links -->
**Dataset Factory · v-dddf1f435981e3dc**

[Dataset website](https://earino.github.io/factory-calwatrs-water-right-application-failure/versions/v-dddf1f435981e3dc/) · [GitHub release](https://github.com/earino/factory-calwatrs-water-right-application-failure/releases/tag/v-dddf1f435981e3dc) · [Hugging Face](https://huggingface.co/datasets/earino/factory-calwatrs-water-right-application-failure/tree/v-dddf1f435981e3dc) · [Catalogue](https://earino.github.io/dataset-factory-site/)

Artifact: c2f74e77ec6ca29b6bca09da604273dbaeba02f535db6974906792ffc100a114
<!-- /dataset-factory:links -->

# Will a new California water-right application be cancelled or rejected rather than approved?

Will a new California water-right application be cancelled or rejected rather than approved?

Derived from California State Water Resources Control Board. This is not its official product.

Prediction time: At the application filing date APP_APPLIED_DATE, before acceptance or any decision; features are application-side or mapped location attributes from a current snapshot, with historical availability assumed. Claim flags and POLY_SOURCE are not used because prior review found outcome-aligned missingness without evidence of intake-time population.

Evaluation scope: `retrospective_research`. Public validation is development data. The downloadable labeled holdout is public; it is not cryptographically sealed. No final holdout benchmark score is claimed.

## Measured baseline

The existing runner was used unchanged on public validation. See `evaluation.json` for rows, controls, per-year results and limitations.

```json
{
  "full_model": {
    "auc": 0.9309982174688057,
    "brier": 0.0955100413068153
  },
  "majority_prior": {
    "auc": 0.5,
    "brier": 0.2429710331853098
  },
  "calendar_identity": {
    "auc": 0.49077837195484253,
    "brier": 0.23364858610097575
  }
}
```

## Limitations

- Only applications with at least one mapped geospatial relationship are included; applications without a mapped feature are excluded, so the population is not all CalWATRS applications.
- The dataset is a current snapshot (2026-12-14); APP_STATUS may reflect later administrative actions, and application attributes may have been updated after filing.
- Cancelled combines applicant withdrawal and administrative cancellation; the dataset does not distinguish them.
- Beneficial-use fields (WR_APP_CLAIM_BENEFICIALPURPOSESOFUSE, GR_PURPOSE_OF_USE) were excluded because the dictionary describes them as 'Authorized, requested, or claimed' and they may reflect post-decision authorized uses for approved applications.
- WR_APP_FACEVALUE and POLY_MAXFLOWRATE were excluded because they can reflect approved or authorized amounts rather than filing-time requests.
- The geospatial dataset contains no participant names; the separate Participants dataset, which includes personal names and addresses, was not used.
- Water-right outcomes depend on unobserved factors such as protests, water availability, and policy changes.
- The portal labels the dataset 'No restrictions on public use' while also designating it Creative Commons Attribution; CC BY attribution is provided and treated as controlling.
- Retrospective snapshot; it does not establish historical operational availability.
- Current-snapshot retrospective extract; historical filing-time availability of features and labels is not ledgered.
- Cohort requires a terminal status by the snapshot, so Active and Submitted - Pending Acceptance applications are excluded; this is outcome-dependent selection.
- Only applications with at least one mapped geospatial relationship row are present; applications without a mapped feature are excluded.
- Cancelled combines applicant withdrawal and administrative cancellation.
- DIVERSION_IN_FASS, DIVERSION_IN_WILDANDSCENIC, and POLY_SOURCE were removed from the shipped feature set after prior review found outcome-aligned missingness and no publisher evidence of intake-time population; this does not change the population, target, or fixed splits.
- Multi-valued geospatial fields are sorted pipe-joined; latitude and longitude use the first nonempty nonzero source-order value; no imputation.
- Numeric zero latitude or longitude is treated as the publisher missing sentinel; applications with only 0,0 coordinate rows have empty coordinates.
- The beneficial-use fields WR_APP_CLAIM_BENEFICIALPURPOSESOFUSE and GR_PURPOSE_OF_USE are excluded as post-hoc or authorized-use fields; no INSTREAMFLOW feature is shipped.
- POLY_DELTA_ACP is documented as a Delta ACP OpenET flag, so DIVERSION_IN_DELTA is a loose proxy for Delta location.
- Missing values are left empty, not zero.
- No persistence score column is available for a reference model.
- Water-right outcomes depend on unobserved protests, water availability, and policy changes.
- The geospatial extract contains no participant names; the separate Participants dataset was not used.
- No uncertainty interval; observed differences do not establish universal headroom

## Loading and reproduction

Verify all downloaded files with `verify_dataset.py`. CSV splits live under `extract/`; `meta.json` declares the target and identifiers. `MANIFEST.json` binds data, source snapshot, code and measured evidence.

To reconstruct without network source drift, extract `source-snapshot.tar.gz` into a new cache directory, install `reproduction/requirements.txt` in an isolated Python environment, then run `python reproduction/dataset_run.py --output NEW_EMPTY_DIRECTORY --source-cache CACHE_DIRECTORY`. Compare the qualification artifact digest with this manifest. This performs full validation and baseline evaluation and may need worker resources.

See `LICENSE.md` for source terms and preserved attribution.
