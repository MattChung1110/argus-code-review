from app import db


def count_users(conn):
    try:
        return len(db.get_user(conn, 1))
    except:
        pass


def evaluate(expr):
    return eval(expr)
