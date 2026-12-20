# AI evaluation report

Generated from recorded prediction files. All numbers below come from executed runs of the named systems; mocked unit tests are excluded from these tables and are labeled as mocked wherever they exist.

- Dataset: `/home/sn0rl4x/RedTeam-Arena/training/evaluation/dataset.jsonl` (version 1.0.0, sha256 `ab276746fdc26b34...`, seed 20261221)
- Split evaluated: `test` with 8 total examples
- Prediction file: `predictions-test-20261220T145017Z.jsonl`
- Systems evaluated: baseline, gemini
- Gemini model: gemini-3.5-flash-lite

## Counting model

Every rate names its denominator. Total examples counts the split's dataset records. Attempted requests counts the rows recorded for one system. Successful predictions are that system's `ok` rows. Failed requests are execution failures — provider errors such as HTTP 503 or invalid structured output — and are never treated as classification errors. Accuracy among successful predictions divides correct families by successful predictions. Coverage divides successful predictions by total split examples, so missing and failed examples reduce coverage and are listed explicitly rather than silently excluded.

- Identical successful-example sets across systems: no — differences are listed per system

| System | Total examples | Attempted | Successful | Failed (errors / invalid) | Coverage | Request failure rate | Accuracy among successful |
| --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | 8 | 8 | 8 | 0 (0 / 0) | 1.0 | 0.0 | 1.0 |
| gemini | 8 | 8 | 7 | 1 (1 / 0) | 0.875 | 0.125 | 1.0 |

## Scoring definition

The classification target is the security category (family) of each review example. Per-family precision/recall/F1 treat that family as the positive class over successful predictions; absent predictions (`none`) count as misclassifications. OWASP agreement is exact-match accuracy over successful rows where the dataset gold token exists and the system did not abstain; rows with a null gold OWASP are reported as unscored unmapped-taxonomy results and no ground truth is invented for them. Severity is not scored because the registry has no severity ground truth.

## baseline

- Total split examples: 8
- Attempted requests: 8
- Successful predictions: 8
- Failed requests: 0 (provider/runtime errors: 0, invalid structured output: 0)
- Request failure rate: 0.0 (0 of 8 attempted)
- Invalid-output rate: 0.0
- Coverage: 1.0 (8 of 8 split examples)
- Family accuracy among successful predictions: 1.0 (8 examples)
- OWASP exact-match: 6/6 compared; abstained with gold present: 2; unscored rows with null gold OWASP: 0
- Unavailable outputs: none — every split example has a recorded row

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

Error analysis: no misclassified examples among this system's successful predictions in this split.

## gemini

- Total split examples: 8
- Attempted requests: 8
- Successful predictions: 7
- Failed requests: 1 (provider/runtime errors: 1, invalid structured output: 0)
- Request failure rate: 0.125 (1 of 8 attempted)
- Invalid-output rate: 0.0
- Coverage: 0.875 (7 of 8 split examples)
- Family accuracy among successful predictions: 1.0 (7 examples)
- OWASP exact-match: 7/7 compared; abstained with gold present: 0; unscored rows with null gold OWASP: 0
- Unavailable outputs: none — every split example has a recorded row
- Examples without a successful prediction (counted in coverage, excluded from classification scoring): VA-SRV-04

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

Execution failures (excluded from classification scoring):

- `VA-SRV-04` — provider_or_runtime_error: ServerError: 503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.', 'status': 'UNAVAILABLE'}}

Error analysis: no misclassified examples among this system's successful predictions in this split.

## Interpretation limits

- No superiority claim between systems is made from this evaluation: the test split holds eight examples (one per family), so differences in accuracy or coverage are not statistically meaningful.
- The single Gemini HTTP 503 row is an API execution failure. It is reported as a failed request and as reduced coverage; it is not counted as an incorrect classification and it was not retried in place.
- The dataset's gold OWASP tokens come from the VulnArena registry (documented in `training/DATASET.md`). `VA-API-01` carries gold `API1:2023`, so Gemini's `API1:2023` response is a scored exact match, not a null-gold case; rows with a genuinely null gold OWASP would be reported as unscored unmapped-taxonomy results instead.
- Baseline rules were written from documented lab controls before any test split example was evaluated; the split files were not modified afterwards.
- The dataset contains 28 registry examples; most CWE classes have a single example, so CWE-level metrics are not reported as meaningful.
- Severity labels do not exist in the source registry and are therefore neither imputed nor scored.
