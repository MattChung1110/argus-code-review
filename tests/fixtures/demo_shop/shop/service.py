import sqlite3

from shop import api, repo


def connect():
    return sqlite3.connect(repo.database_url())


def checkout(conn, user_id, items):
    try:
        total = 0
        for item in items:
            if item["qty"] > 0:
                total += item["price"] * item["qty"]
        repo.log(conn, "checkout %s" % user_id)
        return total
    except Exception:
        pass


def routes():
    return api.app.url_map
