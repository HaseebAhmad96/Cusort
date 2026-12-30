"""Local-only bearer tokens for two fixed synthetic accounts."""

from pathlib import Path
from secrets import compare_digest, token_hex

from dotenv import dotenv_values

ACCOUNTS = {"CUSORT_TOKEN_011": "CUS-011", "CUSORT_TOKEN_012": "CUS-012"}


def demo_tokens() -> dict[str, str]:
    values = dotenv_values(".env", interpolate=False)
    tokens = {}
    for name, customer in ACCOUNTS.items():
        token = values.get(name)
        if token and len(token) == 64 and token.isascii():
            if token in tokens:
                raise ValueError("Demo tokens must be distinct")
            tokens[token] = customer
    return tokens


def identify(tokens: dict[str, str], credential: str) -> str | None:
    if not credential.isascii():
        return None
    return next(
        (owner for token, owner in tokens.items() if compare_digest(token, credential)),
        None,
    )


if __name__ == "__main__":
    path = Path(".env")
    if not path.is_file():
        raise SystemExit("Run python -m backend.db.init_env first.")
    existing = dotenv_values(path)
    with path.open("a", encoding="utf-8") as stream:
        for name in ACCOUNTS:
            if name not in existing:
                stream.write(f"\n{name}={token_hex(32)}\n")
    if len(demo_tokens()) != len(ACCOUNTS):
        raise SystemExit("Check existing blank or invalid token entries in .env.")
    print("Local demo tokens ready in .env. Restart the API to load them.")
