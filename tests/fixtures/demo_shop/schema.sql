CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    name TEXT
);

CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    total NUMERIC NOT NULL,
    created_at TEXT
);

CREATE TABLE audit_log (
    message TEXT,
    created_at TEXT
);

CREATE INDEX idx_users_name ON users (name);
