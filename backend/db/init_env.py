"""Create independent local credentials without printing or replacing them."""

from pathlib import Path
from secrets import token_hex


def main() -> None:
    try:
        with Path(".env").open("x", encoding="utf-8") as stream:
            stream.writelines(
                f"CUSORT_{role}_PASSWORD={token_hex(32)}\n"
                for role in ("ADMIN", "READER")
            )
    except FileExistsError:
        raise SystemExit(
            "Existing .env preserved. Check .env.example for required names."
        ) from None
    print("Created local credentials in .env. Retain them for this database volume.")


if __name__ == "__main__":
    main()
