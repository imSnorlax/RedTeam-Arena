# VulnArena · Paper Standard

Paper Standard is a local stationery shop for security training. Flask serves the storefront and JSON API. SQLite stores accounts, password verifiers, profile images, inventory, carts, receipts and training settings. The database and Compose project are independent of AI Red Team Arena.

**Training scope.** Two live specimens demonstrate an omitted referrer policy and an extra synthetic catalogue field. Each has an observable baseline and remediated response. The other 26 entries are defensive reviews of protected application behavior. For example, the SQL injection review tests literal search and the IDOR review tests receipt ownership. The NoSQL entry reviews structured filter handling on the SQLite-backed search API. The [scenario guide](SCENARIOS.md) documents every entry. These are selected mappings to [OWASP Top 10:2021](https://owasp.org/Top10/2021/) and [OWASP API Security:2023](https://owasp.org/API-Security/editions/2023/en/0x11-t10/).

## Start the lab

Use a local Docker Engine 28 or newer with default bridge NAT and direct routing disabled. Earlier engines can expose localhost-published ports to peers on the same network segment. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)

On Pop!_OS, run `~/RedTeam-Arena/training/vulnarena/open-lab.sh` from a terminal on the Docker host. It builds and starts the lab, checks the storefront over HTTP, and opens the local browser once ready. If startup fails, it prints the error in the terminal.

From this directory on the local Docker host:

```bash
docker compose up --build -d --wait
python3 tools/verify_isolation.py
```

The gateway publishes its loopback port through a dedicated non-internal
`publish` bridge network attached to the gateway alone; the shop remains
reachable only inside the internal `front` network. Some Docker engines skip
host publishing for containers attached solely to internal networks, which this
arrangement avoids without widening lab reachability.

Open [Paper Standard](http://vulnarena.localhost:8765/) in a local browser profile for lab work. The gateway requires this hostname and publishes on IPv4 loopback. If your browser does not resolve the local hostname, map `vulnarena.localhost` to `127.0.0.1` locally. Keep this lab on its local host. Use lab-only account details.

Register under **Account**, save the one-time recovery code and sign in. Search the catalogue, add products, adjust quantities or set a quantity to zero, then place an order. **Orders** opens itemized receipts with the prices at checkout. **Account** supports display-name changes, profile image uploads and password recovery. Images are decoded, size-limited, re-encoded as PNG and stored in the account's database row. Checkout atomically updates stock and stores the receipt. The client supplies a UUID to make a repeated checkout request idempotent.

A fresh lab contains four products and zero accounts. To administer the store, promote an existing registered lab account from the operator console:

```bash
docker compose exec shop python -m shop.cli promote student@example.test
```

Sign in again to open **Admin**, review order totals and enable or disable customer accounts. Disabling an account also revokes its sessions. Password recovery rotates the recovery code and revokes existing sessions.

## Run an exercise

After sign-in, **Training** lists enabled scenarios, their mode, review question, implementation reference in the registry, remediation and validation criteria. Individual settings persist across restarts.

```bash
curl --noproxy '*' --resolve vulnarena.localhost:8765:127.0.0.1 -si http://vulnarena.localhost:8765/training/specimens/headers
docker compose exec shop python -m shop.cli scenario VA-CONF-01 remediated
curl --noproxy '*' --resolve vulnarena.localhost:8765:127.0.0.1 -si http://vulnarena.localhost:8765/training/specimens/headers
docker compose exec shop python -m shop.cli scenario VA-CONF-01 disabled
```

The baseline specimen omits an explicit `Referrer-Policy`. The second response includes `Referrer-Policy: no-referrer`. Disabling it returns HTTP 404. For defensive reviews, `baseline` presents the review question, `remediated` presents the verification task, and `disabled` removes it from the learner's list. The business controls stay enabled in all three modes.

## Metadata integration

The platform can consume the following read-only endpoints through a host-side reader. All four require a separate lab-generated bearer credential.

| GET path | Result |
| --- | --- |
| `/integration/v1/info` | Application name and version, registry version and scenario count |
| `/integration/v1/scenarios` | All IDs, enabled/disabled modes, mappings, source references and validation criteria |
| `/integration/v1/scenarios/{id}` | One scenario |
| `/integration/v1/reset-status` | Latest committed reset generation and timestamp |

```bash
docker compose exec shop python -m shop.cli integration-token
python3 tools/read_registry.py
```

The first command issues a read token and invalidates its predecessor. The reader prompts privately for the token and prints JSON. It connects to the fixed local gateway and supports `VULNARENA_READ_TOKEN` for a host-side integration process. Run the reader on the Docker host, where loopback resolves to the gateway. The main application can use the JSON offline without joining the lab network. A fresh lab denies integration requests until an operator issues a token.

## Reset and shutdown

```bash
docker compose exec shop python -m shop.cli reset
docker compose down
```

Reset removes **all lab accounts, sessions, orders, carts and uploads**, restores original stock, and returns every scenario to baseline in one transaction. It increments the reset generation and retains the read token, so the platform can observe completion. There is no network reset route. Ordinary stop/start preserves the store.

## Isolation

The shop container runs with `network_mode: none` and serves Gunicorn over a Unix socket. Only the gateway has a network interface on the project bridge. It forwards to one fixed Unix socket. The gateway mounts the socket volume read-only. Only the shop mounts the lab data volume. Both containers have read-only roots, non-root users, dropped capabilities, resource limits and a temporary filesystem. The Compose file defines no host bind mounts, Docker socket, external network, platform credentials or shared platform volumes. [Compose networking](https://docs.docker.com/reference/compose-file/networks/)

`tools/verify_isolation.py` checks the running containers for the expected port binding, non-root identities, mounts, capabilities and shop interfaces, then requests the real catalogue through the gateway. This check needs a working Docker daemon on the host.

## Verification

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-test.txt
.venv/bin/python -m pytest -q
```

The tests exercise Flask requests against disposable SQLite databases. They check order isolation, rollback and retry behavior, recovery, uploads, dashboard permissions, per-scenario modes, both live specimens, database persistence and reset. The Compose configuration test inspects deployment declarations. Run the separate live isolation check after container startup to verify host enforcement.

## Shop API

Browser writes require same-origin JSON, the `X-VulnArena-Request: shop` header and, for account actions, the lab's HTTP-only session cookie.

| Function | Routes |
| --- | --- |
| Accounts | `POST /api/register`, `POST /api/login`, `POST /api/logout`, `POST /api/recovery` |
| Profiles | `GET/PATCH /api/profile`, `GET/PUT /api/profile/avatar` |
| Catalogue | `GET /api/products?q=...` |
| Cart | `GET /api/cart`, `PUT /api/cart/{product_id}` with integer `quantity` |
| Orders | `POST /api/orders` with UUID `request_key`, `GET /api/orders`, `GET /api/orders/{id}` |
| Administration | `GET /api/admin`, `PATCH /api/admin/users/{id}` with boolean `active` |
| Learner catalogue | `GET /api/training` |
