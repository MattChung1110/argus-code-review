import os
import subprocess

from flask import Flask, request

from shop import repo, service

app = Flask(__name__)


@app.route("/orders")
def list_orders():
    status = request.args.get("status")
    conn = service.connect()
    cur = conn.cursor()
    cur.execute("SELECT id, total FROM orders WHERE status = '%s'" % status)
    return {"orders": cur.fetchall()}


@app.route("/export/<name>")
def export(name):
    path = os.path.join("/var/exports", name)
    with open(path) as handle:
        return handle.read()


@app.route("/ping")
def ping():
    host = request.args.get("host")
    return subprocess.check_output("ping -c 1 " + host, shell=True)


@app.route("/users/<user_id>")
def show_user(user_id):
    user_id = int(user_id)
    conn = service.connect()
    cur = conn.cursor()
    cur.execute("SELECT id, email FROM users WHERE id = %d" % user_id)
    repo.log(conn, "viewed user")
    return {"user": cur.fetchone()}
