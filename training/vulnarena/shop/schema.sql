CREATE TABLE IF NOT EXISTS state(
    id INTEGER PRIMARY KEY CHECK(id=1), generation INTEGER NOT NULL,
    reset_at TEXT NOT NULL, integration_hash TEXT
);
CREATE TABLE IF NOT EXISTS scenarios(id TEXT PRIMARY KEY, mode TEXT NOT NULL
    CHECK(mode IN ('baseline','remediated','disabled')));
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
    password_hash TEXT NOT NULL, recovery_hash TEXT UNIQUE NOT NULL,
    admin INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, avatar BLOB
);
CREATE TABLE IF NOT EXISTS sessions(
    digest TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS products(
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
    description TEXT NOT NULL, cents INTEGER NOT NULL CHECK(cents>=0),
    stock INTEGER NOT NULL CHECK(stock>=0), colour TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cart(
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    product_id INTEGER REFERENCES products(id), quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 99),
    PRIMARY KEY(user_id,product_id)
);
CREATE TABLE IF NOT EXISTS orders(
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
    placed_at TEXT NOT NULL, total INTEGER NOT NULL, request_key TEXT NOT NULL,
    UNIQUE(user_id, request_key)
);
CREATE TABLE IF NOT EXISTS lines(
    order_id INTEGER REFERENCES orders(id) ON DELETE CASCADE, product_id INTEGER REFERENCES products(id),
    name TEXT NOT NULL, quantity INTEGER NOT NULL, cents INTEGER NOT NULL, PRIMARY KEY(order_id,product_id)
);
CREATE TABLE IF NOT EXISTS limits(bucket TEXT PRIMARY KEY, window INTEGER NOT NULL, attempts INTEGER NOT NULL);
