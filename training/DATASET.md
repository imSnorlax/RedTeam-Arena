# Evaluation dataset documentation

## Source and usage conditions

- **Source.** The dataset is generated from this repository's own fictional training
  laboratory: `training/vulnarena/shop/scenarios.json`, the VulnArena scenario
  registry (28 entries, version 1.0.0 of the lab). Ground truth comes from the
  lab's protected implementations and its automated lab tests, which assert the
  documented behavior of every scenario (`training/vulnarena/tests/test_lab.py`).
- **Usage conditions.** All data is fictional laboratory content authored for this
  project. No third-party dataset is used, no license beyond this repository's
  terms applies, and no scan of any external target contributed to it. The two
  live specimen entries (`VA-CONF-01`, `VA-API-03`) reference real responses of
  the local lab service only.
- **No fabrication.** Every label is copied from the registry. Fields the registry
  does not provide — severity in particular — are recorded as `null` and are not
  scored anywhere in the evaluation.

## Task definition

Security-review classification: given an endpoint and its review request text,
predict the security category family and, where derivable, the OWASP class.
This measures the platform's AI security-analysis capability at the triage
level; it does not train a model.

## Schema (JSONL, one record per line)

| Field | Type | Meaning |
| --- | --- | --- |
| `example_id` | string | Unique registry scenario ID (e.g. `VA-INJ-01`) |
| `scenario_name` | string | Registry title; label-side, excluded from input text |
| `category` | string | Gold family label: injection, xss, access-control, authentication, server-side, misconfiguration, cryptography, api-security |
| `cwe` | string/null | Registry CWE mapping; `null` where the registry has none (`VA-CONF-01`) |
| `owasp` | string | Registry OWASP Top 10 / API class token |
| `endpoint` | string | Documented method and path |
| `input_text` | string | Model input: endpoint, review request, reported concern |
| `expected_observation` | string | Registry impact statement |
| `expected_remediation` | string | Registry remediation guidance; label-side |
| `ground_truth_explanation` | string | Registry validation criterion |
| `severity` | null | Always null; no severity ground truth exists |
| `kind` | string | `defensive_review` or `live_specimen` |
| `source` | string | Always `vulnarena-registry` |
| `dataset_version` | string | Dataset format version |
| `split` | string | `train`, `dev` or `test` |

Label-leakage controls: `input_text` is assembled only from the endpoint, review
request and impact fields. The scenario title, remediation, CWE and OWASP fields
never enter the input text (asserted by
`training/evaluation/test_evaluation.py::test_input_text_excludes_label_fields`).
Registry review sentences intentionally name the security concern being
reviewed; that phrasing is the classification signal, which is why the baseline's
perfect family accuracy must be read as rule-phrase matching, not deep
understanding.

## Partition method

- Records are grouped by category family and sorted by scenario ID.
- A seeded shuffle (`random.Random(20261221)`) orders each family.
- Positional assignment inside each family: positions 0 and 3 → train,
  position 1 → dev, position 2 → test.
- Result: 12 train, 8 dev, 8 test; every family appears exactly once in dev and
  test. The procedure is deterministic given the seed recorded in
  `training/evaluation/dataset.py`.
- The **test split was not used** for prompt, rule or threshold tuning. Baseline
  rules were written from documented lab controls before the first test-split
  evaluation.

## Preparation and validation commands

```bash
python3 training/evaluation/build_dataset.py          # rebuild, validate, print statistics
python3 training/evaluation/build_dataset.py --check # validate the existing file only
python3 training/evaluation/test_evaluation.py        # dataset + baseline unit checks
```

Any validation failure exits non-zero; the build refuses to write a dataset that
fails its own checks.

## Statistics

28 records total: 12 train / 8 dev / 8 test, one test and one dev example in
each of the eight families. CWE coverage: 27 of 28 records carry a CWE mapping
(16 distinct CWE identifiers); `VA-CONF-01` has none. Kind coverage: 26 defensive
reviews and 2 live specimens.

## Limitations

- 28 examples is small; family-level metrics on the test split carry a support of
  one per family and must be read qualitatively.
- Most CWE identifiers appear once, so CWE-level precision/recall are not
  reported as meaningful.
- Severity labels do not exist in the source registry and are therefore neither
  imputed nor scored.
- The dataset evaluates classification of documented review requests, not
  exploitation or active testing.
