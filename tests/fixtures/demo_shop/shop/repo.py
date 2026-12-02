from shop import config


def find_user(conn, email):
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE email = ?", (email,))
    return cur.fetchone()


def order_totals(conn, user_ids):
    totals = {}
    for user_id in user_ids:
        cur = conn.cursor()
        cur.execute("SELECT total FROM orders WHERE user_id = ?", (user_id,))
        totals[user_id] = sum(row[0] for row in cur.fetchall())
    return totals


def apply_coupon(conn, code):
    cur = conn.cursor()
    cur.execute("SELECT discount FROM coupons WHERE code = ?", (code,))
    return cur.fetchone()


def log(conn, message):
    conn.execute("INSERT INTO audit_log (message) VALUES (?)", (message,))
    conn.commit()


def database_url():
    return config.DATABASE_URL
