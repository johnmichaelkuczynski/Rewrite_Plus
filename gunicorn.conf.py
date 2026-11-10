import os

bind = f"0.0.0.0:{int(os.environ.get('PORT', '5000'))}"
# Preload initializes the schema once before forking workers.
preload_app = True
workers = 2
worker_class = "gthread"
threads = 4
timeout = 300
graceful_timeout = 30
accesslog = "-"
errorlog = "-"
# ProxyFix handles exactly one trusted reverse proxy. Do not expose this
# container directly to the Internet; Traefik must overwrite forwarded headers.
forwarded_allow_ips = ""


def post_fork(server, worker):
    # Never share the connection opened by schema initialization across forks.
    from app import app, db
    with app.app_context():
        db.engine.dispose(close=False)
