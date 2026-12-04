"""Start an isolated Linux PostgreSQL cluster and Redis instance on private Unix sockets."""

import os
from pathlib import Path

import subprocess
import sys
import tempfile
from time import monotonic, sleep


def main():
    with tempfile.TemporaryDirectory(prefix="service-smoke-") as directory:
        root = Path(directory)
        cluster = root / "pg"
        subprocess.run(["initdb", "-D", cluster, "-A", "trust", "-U", "smoke", "--no-locale", "-E", "UTF8"], check=True)
        options = f"-k {root} -c listen_addresses='' -c unix_socket_permissions=0700"
        subprocess.run(["pg_ctl", "-D", cluster, "-l", root / "pg.log", "-o", options, "-w", "start"], check=True)
        try:
            with subprocess.Popen(["redis-server", "--port", "0", "--unixsocket", root / "redis.sock",
                                   "--unixsocketperm", "700", "--save", "", "--appendonly", "no"],
                                  stdout=subprocess.DEVNULL, cwd=root) as redis:
                try:
                    limit = monotonic() + 8
                    while not (root / "redis.sock").exists() and redis.poll() is None and monotonic() < limit:
                        sleep(.05)
                    env = dict(os.environ, SERVICE_POSTGRES_DSN=f"host={root} user=smoke dbname=postgres",
                               SERVICE_REDIS_URL=f"unix://{root}/redis.sock", SERVICE_SMOKE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
                    subprocess.run([sys.executable, "-m", "pytest", "-q", "-m", "network", "tests/test_service_api.py"], env=env, check=True)
                    # Recover the entire database into a new database on the same isolated cluster.
                    import psycopg
                    pg_env = dict(os.environ, PGHOST=str(root), PGUSER="smoke")
                    archive = root / "snapshot.dump"
                    subprocess.run(["pg_dump", "-Fc", "-f", archive, "postgres"], env=pg_env, check=True)
                    subprocess.run(["createdb", "recovery"], env=pg_env, check=True)
                    subprocess.run(["pg_restore", "--exit-on-error", "-d", "recovery", archive], env=pg_env, check=True)
                    from enterprise_agent.db.postgres import PostgresTickets
                    from psycopg import sql
                    schema = PostgresTickets.for_owner(None, "ops", "alice").schema
                    query = sql.SQL("SELECT ticket_id FROM {}.approvals WHERE state='committed'").format(sql.Identifier(schema))
                    rows = []
                    for name in ("postgres", "recovery"):
                        with psycopg.connect(host=str(root), user="smoke", dbname=name) as db:
                            rows.append(db.execute(query).fetchall())
                    assert len(rows[0]) == 1 and rows[0] == rows[1], "Restored approval differs"
                    print("Verified PostgreSQL backup and restore, including the committed ticket ID.")
                finally:
                    redis.terminate()
        finally:
            subprocess.run(["pg_ctl", "-D", cluster, "-m", "fast", "-w", "stop"], check=True)


if __name__ == "__main__":
    main()
