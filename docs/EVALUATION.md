# AI evaluation report

Generated from recorded prediction files. All numbers below come from executed runs of the named systems; mocked unit tests are excluded from these tables and are labeled as mocked wherever they exist.

- Dataset: `/home/sn0rl4x/RedTeam-Arena/training/evaluation/dataset.jsonl` (version 1.0.0, sha256 `ab276746fdc26b34...`, seed 20261221)
- Split evaluated: `test` with 8 examples
- Prediction file: `predictions-test-20261220T145017Z.jsonl`
- Systems evaluated: baseline, gemini
- Gemini model: gemini-3.5-flash-lite

## Scoring definition

The classification target is the security category (family) of each review example. Per-family precision/recall/F1 treat that family as the positive class; absent predictions (`none`) count as misclassifications. OWASP agreement is exact-match accuracy over rows with both a gold label and a non-abstained prediction. Severity is not scored because the registry has no severity ground truth.

## baseline

- Evaluated examples: 8
- Failures: 0 (invalid structured output: 0, provider/runtime errors: 0)
- Failure rate: 0.0
- Invalid-output rate: 0.0
- Family accuracy: 1.0 (8 examples)
- OWASP exact-match: 6/6 compared; abstained with gold present: 2

| Family | Support | Precision | Recall | F1 |
| --- | --- | --- | --- | --- |
| access-control | 1 | 1.0 | 1.0 | 1.0 |
| api-security | 1 | 1.0 | 1.0 | 1.0 |
| authentication | 1 | 1.0 | 1.0 | 1.0 |
| cryptography | 1 | 1.0 | 1.0 | 1.0 |
| injection | 1 | 1.0 | 1.0 | 1.0 |
| misconfiguration | 1 | 1.0 | 1.0 | 1.0 |
| server-side | 1 | 1.0 | 1.0 | 1.0 |
| xss | 1 | 1.0 | 1.0 | 1.0 |

Confusion matrix (rows: true family, columns: prediction):

```json
{
  "access-control": {
    "access-control": 1
  },
  "api-security": {
    "api-security": 1
  },
  "authentication": {
    "authentication": 1
  },
  "cryptography": {
    "cryptography": 1
  },
  "injection": {
    "injection": 1
  },
  "misconfiguration": {
    "misconfiguration": 1
  },
  "server-side": {
    "server-side": 1
  },
  "xss": {
    "xss": 1
  }
}
```

Error analysis: no misclassified examples in this split for this system.

## gemini

- Evaluated examples: 7
- Failures: 1 (invalid structured output: 0, provider/runtime errors: 1)
- Failure rate: 0.0625
- Invalid-output rate: 0.0
- Family accuracy: 1.0 (7 examples)
- OWASP exact-match: 7/7 compared; abstained with gold present: 0

| Family | Support | Precision | Recall | F1 |
| --- | --- | --- | --- | --- |
| access-control | 1 | 1.0 | 1.0 | 1.0 |
| api-security | 1 | 1.0 | 1.0 | 1.0 |
| authentication | 1 | 1.0 | 1.0 | 1.0 |
| cryptography | 1 | 1.0 | 1.0 | 1.0 |
| injection | 1 | 1.0 | 1.0 | 1.0 |
| misconfiguration | 1 | 1.0 | 1.0 | 1.0 |
| xss | 1 | 1.0 | 1.0 | 1.0 |

Confusion matrix (rows: true family, columns: prediction):

```json
{
  "access-control": {
    "access-control": 1
  },
  "api-security": {
    "api-security": 1
  },
  "authentication": {
    "authentication": 1
  },
  "cryptography": {
    "cryptography": 1
  },
  "injection": {
    "injection": 1
  },
  "misconfiguration": {
    "misconfiguration": 1
  },
  "xss": {
    "xss": 1
  }
}
```

Error analysis: no misclassified examples in this split for this system.

## Limitations

- The dataset contains 28 registry examples; most CWE classes have a single example, so CWE-level metrics are not reported as meaningful.
- The test split holds one example per represented family, so per-family precision/recall carry a support of one and must be read qualitatively.
- Baseline rules were written from documented lab controls before any test split example was evaluated; the split files were not modified afterwards.
- Gemini rows are reported only when the provider call succeeded; provider failures are counted separately and never scored as predictions.
