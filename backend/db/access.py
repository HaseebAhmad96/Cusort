"""One-time local setup. Never rotate or print existing credentials."""

from pathlib import Path
from secrets import token_hex

from dotenv import dotenv_values
from psycopg import sql

from .connection import engine


def provision():
    path = Path(".env")
    if not path.is_file():
        raise SystemExit("Run backend.db.init_env first.")
    roles = ("writer", "reviewer")
    values = dotenv_values(path, interpolate=False)
    with engine("admin").begin() as conn:
        driver = conn.connection.driver_connection
        for role in roles:
            name = f"cusort_{role}"
            key = f"CUSORT_{role.upper()}_PASSWORD"
            row = driver.execute(
                "SELECT rolsuper,rolbypassrls,rolcreaterole,rolcreatedb FROM pg_roles WHERE rolname=%s",
                (name,),
            ).fetchone()
            if row:
                if any(row) or not values.get(key):
                    raise RuntimeError(
                        "Unexpected existing role or missing local credential."
                    )
                continue
            if not values.get(key):
                values[key] = token_hex(32)
                with path.open("a", encoding="utf8") as f:
                    f.write(f"\n{key}={values[key]}\n")
            driver.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD {}"
                ).format(sql.Identifier(name), sql.Literal(values[key]))
            )
    for role in roles:
        with engine(role).connect() as conn:
            conn.exec_driver_sql("SELECT 1")
    if not values.get("CUSORT_STAFF_TOKEN"):
        with path.open("a", encoding="utf8") as f:
            f.write(f"\nCUSORT_STAFF_TOKEN={token_hex(32)}\n")
    print("Local application roles verified. Credentials remain in .env.")


if __name__ == "__main__":
    provision()
