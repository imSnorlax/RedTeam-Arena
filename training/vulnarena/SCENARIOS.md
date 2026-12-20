# VulnArena scenario guide

The [machine-readable registry](shop/scenarios.json) distinguishes live specimens from defensive reviews. Live specimens expose fixed, harmless teaching data. Defensive reviews identify a protected code path and a test of its control. A review has no vulnerable code location. Each scenario can be configured independently with the operator CLI. See the [lab guide](README.md).

## VA-INJ-01 · SQL injection

Defensive review. OWASP A03:2021. [CWE-89](https://cwe.mitre.org/data/definitions/89.html).

- **Endpoint** — `GET /api/products`
- **Protected implementation** — [shop/store.py](shop/store.py), `catalogue`
- **Potential impact** — Untrusted filter text could change which database rows are returned.
- **Remediation** — Pass the search term as a bound SQL value.
- **Validation** — Search for a product name containing punctuation and compare results to literal substring matching. [Automated test](tests/test_lab.py), `test_search`.

## VA-INJ-02 · NoSQL injection

Defensive review. OWASP A03:2021. [CWE-943](https://cwe.mitre.org/data/definitions/943.html).

- **Endpoint** — `GET /api/products`
- **Protected implementation** — [shop/store.py](shop/store.py), `catalogue`
- **Potential impact** — Structured filters could change a search predicate.
- **Remediation** — Accept one scalar search field and reject structured filter keys. The shop uses SQLite.
- **Validation** — Submit a nested filter key and verify a validation error. [Automated test](tests/test_lab.py), `test_search`.

## VA-INJ-03 · Command injection

Defensive review. OWASP A03:2021. [CWE-78](https://cwe.mitre.org/data/definitions/78.html).

- **Endpoint** — `PUT /api/profile/avatar`
- **Protected implementation** — [shop/account.py](shop/account.py), `avatar`
- **Potential impact** — A command-based converter could run unintended OS operations.
- **Remediation** — Use the image decoder in-process with fixed formats and size limits.
- **Validation** — Upload a small image during a test that disallows child process creation. [Automated test](tests/test_lab.py), `test_avatar`.

## VA-XSS-01 · Reflected XSS

Defensive review. OWASP A03:2021. [CWE-79](https://cwe.mitre.org/data/definitions/79.html).

- **Endpoint** — `GET /`
- **Protected implementation** — [shop/store.py](shop/store.py), `home`
- **Potential impact** — Search text interpreted as markup could alter a page.
- **Remediation** — Keep the search term in Jinja autoescaped HTML contexts.
- **Validation** — Search for benign angle-bracket text and verify HTML escaping. [Automated test](tests/test_lab.py), `test_rendering`.

## VA-XSS-02 · Stored XSS

Defensive review. OWASP A03:2021. [CWE-79](https://cwe.mitre.org/data/definitions/79.html).

- **Endpoint** — `PATCH /api/profile`
- **Protected implementation** — [shop/static/shop.js](shop/static/shop.js), `showProfile`
- **Potential impact** — A saved display name interpreted as HTML could alter another view.
- **Remediation** — Render saved names using textContent or form values.
- **Validation** — Store an angle-bracket display name and verify it is returned as text and displayed using a text sink. [Automated test](tests/test_lab.py), `test_rendering`.

## VA-XSS-03 · DOM-based XSS

Defensive review. OWASP A03:2021. [CWE-79](https://cwe.mitre.org/data/definitions/79.html).

- **Endpoint** — `GET /`
- **Protected implementation** — [shop/static/shop.js](shop/static/shop.js), `el`
- **Potential impact** — Inserting dynamic text as markup could alter the storefront DOM.
- **Remediation** — Construct elements with textContent and typed properties.
- **Validation** — Check the UI module for text-node rendering and absence of HTML injection sinks. [Automated test](tests/test_lab.py), `test_rendering`.

## VA-AC-01 · Insecure direct object reference

Defensive review. OWASP A01:2021. [CWE-639](https://cwe.mitre.org/data/definitions/639.html).

- **Endpoint** — `GET /api/orders/<id>`
- **Protected implementation** — [shop/store.py](shop/store.py), `order_record`
- **Potential impact** — A customer could read another customer's receipt.
- **Remediation** — Scope receipt lookups by both order ID and signed-in user ID.
- **Validation** — Verify a second customer receives 404 for another customer's order ID. [Automated test](tests/test_lab.py), `test_ownership`.

## VA-AC-02 · Broken object-level authorization

Defensive review. OWASP A01:2021. [CWE-862](https://cwe.mitre.org/data/definitions/862.html).

- **Endpoint** — `GET /api/cart`
- **Protected implementation** — [shop/store.py](shop/store.py), `cart_lines`
- **Potential impact** — A cart could be disclosed across accounts.
- **Remediation** — Derive cart ownership from the current session.
- **Validation** — Compare independent carts for two signed-in shoppers. [Automated test](tests/test_lab.py), `test_ownership`.

## VA-AC-03 · Privilege escalation

Defensive review. OWASP A01:2021. [CWE-269](https://cwe.mitre.org/data/definitions/269.html).

- **Endpoint** — `PATCH /api/profile`
- **Protected implementation** — [shop/account.py](shop/account.py), `profile`
- **Potential impact** — An account update could grant administrator privileges.
- **Remediation** — Allowlist the display name and keep role assignment in the operator CLI.
- **Validation** — Verify profile updates reject a role field. [Automated test](tests/test_lab.py), `test_access`.

## VA-AC-04 · Missing authorization checks

Defensive review. OWASP A01:2021. [CWE-862](https://cwe.mitre.org/data/definitions/862.html).

- **Endpoint** — `GET /api/admin`
- **Protected implementation** — [shop/account.py](shop/account.py), `dashboard`
- **Potential impact** — Administrative information could be disclosed.
- **Remediation** — Check the active session and administrator role for every administrative route.
- **Validation** — Verify guests and shoppers cannot read the dashboard. [Automated test](tests/test_lab.py), `test_access`.

## VA-AUTH-01 · Weak authentication

Defensive review. OWASP A07:2021. [CWE-521](https://cwe.mitre.org/data/definitions/521.html).

- **Endpoint** — `POST /api/register`
- **Protected implementation** — [shop/account.py](shop/account.py), `password`
- **Potential impact** — Short passwords increase the risk of account compromise.
- **Remediation** — Enforce the minimum password length during registration and recovery.
- **Validation** — Verify a short registration password is rejected. [Automated test](tests/test_lab.py), `test_credentials`.

## VA-AUTH-02 · Insecure password recovery

Defensive review. OWASP A07:2021. [CWE-640](https://cwe.mitre.org/data/definitions/640.html).

- **Endpoint** — `POST /api/recovery`
- **Protected implementation** — [shop/account.py](shop/account.py), `recover`
- **Potential impact** — A predictable or reusable recovery factor could enable account takeover.
- **Remediation** — Use a randomly generated recovery code, store its digest and rotate on use.
- **Validation** — Complete one recovery and verify the previous code stops working. [Automated test](tests/test_lab.py), `test_credentials`.

## VA-AUTH-03 · Session management weaknesses

Defensive review. OWASP A07:2021. [CWE-613](https://cwe.mitre.org/data/definitions/613.html).

- **Endpoint** — `POST /api/logout`
- **Protected implementation** — [shop/account.py](shop/account.py), `logout`
- **Potential impact** — A signed-out session could remain usable.
- **Remediation** — Store a session digest and revoke it at logout or recovery.
- **Validation** — Verify a previously valid session loses access after logout. [Automated test](tests/test_lab.py), `test_credentials`.

## VA-SRV-01 · Server-side request forgery

Defensive review. OWASP A10:2021. [CWE-918](https://cwe.mitre.org/data/definitions/918.html).

- **Endpoint** — `PUT /api/profile/avatar`
- **Protected implementation** — [shop/account.py](shop/account.py), `avatar`
- **Potential impact** — Fetching a submitted image URL could expose internal services.
- **Remediation** — Accept local image bytes through a fixed schema.
- **Validation** — Verify a URL-only submission is rejected before image handling. [Automated test](tests/test_lab.py), `test_avatar`.

## VA-SRV-02 · Path traversal

Defensive review. OWASP A01:2021. [CWE-22](https://cwe.mitre.org/data/definitions/22.html).

- **Endpoint** — `GET /api/profile/avatar`
- **Protected implementation** — [shop/account.py](shop/account.py), `avatar`
- **Potential impact** — A client-selected path could access files outside the upload area.
- **Remediation** — Serve the authenticated user's database blob without a filename parameter.
- **Validation** — Verify that extra URL path components do not resolve to an upload. [Automated test](tests/test_lab.py), `test_avatar`.

## VA-SRV-03 · Local file inclusion

Defensive review. OWASP A03:2021. [CWE-73](https://cwe.mitre.org/data/definitions/73.html).

- **Endpoint** — `GET /`
- **Protected implementation** — [shop/store.py](shop/store.py), `home`
- **Potential impact** — A user-selected template could disclose local content.
- **Remediation** — Render a fixed template and accept only the declared search parameter.
- **Validation** — Verify an unrecognized template selector is rejected. [Automated test](tests/test_lab.py), `test_search`.

## VA-SRV-04 · Unsafe file handling

Defensive review. OWASP A04:2021. [CWE-434](https://cwe.mitre.org/data/definitions/434.html).

- **Endpoint** — `PUT /api/profile/avatar`
- **Protected implementation** — [shop/account.py](shop/account.py), `avatar`
- **Potential impact** — Unvalidated uploads could consume resources or serve active content.
- **Remediation** — Validate the format and dimensions, resize and re-encode the image as PNG.
- **Validation** — Verify nonimages are rejected and a valid upload returns a normalized PNG. [Automated test](tests/test_lab.py), `test_avatar`.

## VA-CONF-01 · Insecure HTTP headers

Live specimen. OWASP A05:2021. No specific CWE assigned.

- **Endpoint** — `GET /training/specimens/headers`
- **Vulnerable specimen** — [shop/training.py](shop/training.py), `headers`
- **Potential impact** — The specimen lacks an explicit referrer policy; browser defaults determine what may be sent on navigation.
- **Remediation** — Enable the remediated mode to apply the no-referrer policy.
- **Validation** — Compare Referrer-Policy in baseline and remediated responses. Verify it stays present on the storefront. [Automated test](tests/test_lab.py), `test_specimens`.

## VA-CONF-02 · Debug configuration

Defensive review. OWASP A05:2021. [CWE-489](https://cwe.mitre.org/data/definitions/489.html).

- **Endpoint** — `GET /api/products`
- **Protected implementation** — [shop/__init__.py](shop/__init__.py), `create_app`
- **Potential impact** — Debug pages could expose implementation details.
- **Remediation** — Serve with Gunicorn, disable the debugger and return bounded client errors.
- **Validation** — Check the application debug setting and an invalid request's error response. [Automated test](tests/test_lab.py), `test_configuration`.

## VA-CONF-03 · Exposed sensitive files

Defensive review. OWASP A05:2021. [CWE-552](https://cwe.mitre.org/data/definitions/552.html).

- **Endpoint** — `GET /static/<path>`
- **Protected implementation** — [shop/__init__.py](shop/__init__.py), `create_app`
- **Potential impact** — Configuration or database files under a static root could become downloadable.
- **Remediation** — Keep the database on its own volume and limit static serving to the asset directory.
- **Validation** — Verify the database and environment file have no public route. [Automated test](tests/test_lab.py), `test_configuration`.

## VA-CONF-04 · Insecure default configuration

Defensive review. OWASP A05:2021. [CWE-1188](https://cwe.mitre.org/data/definitions/1188.html).

- **Endpoint** — `GET /api/admin`
- **Protected implementation** — [shop/cli.py](shop/cli.py), `main`
- **Potential impact** — A preconfigured privileged account could allow unauthorized administration.
- **Remediation** — Begin with no accounts and promote a registered user from the local operator CLI.
- **Validation** — Verify a fresh database has zero administrators. [Automated test](tests/test_lab.py), `test_configuration`.

## VA-CRYPT-01 · Weak password storage

Defensive review. OWASP A02:2021. [CWE-916](https://cwe.mitre.org/data/definitions/916.html).

- **Endpoint** — `POST /api/register`
- **Protected implementation** — [shop/account.py](shop/account.py), `register`
- **Potential impact** — Exposed password verifiers could enable efficient password guessing.
- **Remediation** — Use salted scrypt password hashing.
- **Validation** — Register two accounts with the same password and compare their stored verifiers. [Automated test](tests/test_lab.py), `test_storage`.

## VA-CRYPT-02 · Insecure handling of sensitive information

Defensive review. OWASP A02:2021. [CWE-312](https://cwe.mitre.org/data/definitions/312.html).

- **Endpoint** — `POST /api/recovery`
- **Protected implementation** — [shop/account.py](shop/account.py), `recover`
- **Potential impact** — Recovery or session secrets stored directly could be reused after disclosure.
- **Remediation** — Store only digests of high-entropy bearer secrets.
- **Validation** — Compare stored digests with newly issued recovery and session tokens. [Automated test](tests/test_lab.py), `test_storage`.

## VA-CRYPT-03 · Weak cryptographic configuration

Defensive review. OWASP A02:2021. [CWE-330](https://cwe.mitre.org/data/definitions/330.html).

- **Endpoint** — `POST /api/login`
- **Protected implementation** — [shop/account.py](shop/account.py), `login`
- **Potential impact** — Predictable session identifiers could compromise accounts.
- **Remediation** — Generate session identifiers with the operating system random source.
- **Validation** — Check issuance uses secrets.token_urlsafe and distinct sign-ins create distinct tokens. [Automated test](tests/test_lab.py), `test_storage`.

## VA-API-01 · API broken object-level authorization

Defensive review. OWASP API1:2023. [CWE-639](https://cwe.mitre.org/data/definitions/639.html).

- **Endpoint** — `GET /api/orders`
- **Protected implementation** — [shop/store.py](shop/store.py), `orders`
- **Potential impact** — Order lists could reveal another customer's purchases.
- **Remediation** — Filter the list using the authenticated user ID.
- **Validation** — Verify the second shopper's receipts list omits the first shopper's purchase. [Automated test](tests/test_lab.py), `test_ownership`.

## VA-API-02 · API broken authentication

Defensive review. OWASP API2:2023. [CWE-287](https://cwe.mitre.org/data/definitions/287.html).

- **Endpoint** — `GET /integration/v1/info`
- **Protected implementation** — [shop/training.py](shop/training.py), `integration`
- **Potential impact** — An unauthenticated client could enumerate lab metadata.
- **Remediation** — Require a revocable lab-only bearer credential on every integration route.
- **Validation** — Verify absent and rotated credentials are rejected. [Automated test](tests/test_lab.py), `test_integration`.

## VA-API-03 · Excessive data exposure

Live specimen. OWASP API3:2023. [CWE-201](https://cwe.mitre.org/data/definitions/201.html).

- **Endpoint** — `GET /training/specimens/catalogue`
- **Vulnerable specimen** — [shop/training.py](shop/training.py), `catalogue_fields`
- **Potential impact** — The teaching response includes a synthetic internal note outside its public contract.
- **Remediation** — Switch the specimen to its public field allowlist.
- **Validation** — Compare JSON keys across modes and verify only the specimen contains the extra field. [Automated test](tests/test_lab.py), `test_specimens`.

## VA-API-04 · Missing rate limiting

Defensive review. OWASP API4:2023. [CWE-770](https://cwe.mitre.org/data/definitions/770.html).

- **Endpoint** — `POST /api/login`
- **Protected implementation** — [shop/account.py](shop/account.py), `limit_attempts`
- **Potential impact** — Unbounded login requests could consume the local lab's resources.
- **Remediation** — Limit authentication attempts per minute and count failures.
- **Validation** — Verify the configured attempt budget returns 429 and resets after the window. [Automated test](tests/test_lab.py), `test_rate`.
