"""Small offline bootstrap command. Never overwrites an existing .env file."""

import argparse
import secrets
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(prog="ipgs", description="Local payment sandbox")
    parser.add_argument("command", choices=["init"], help="Generate a private .env with random secrets")
    parser.parse_args()
    target = Path(".env")
    try:
        with target.open("x", encoding="utf-8") as file:
            file.write(
                "APP_ENV=test\nMODE=test\nBASE_URL=http://localhost:8200\n"
                "DATABASE_URL=sqlite+aiosqlite:///./data/ipgs.db\n"
                "MERCHANT_ID=ipgs_merchant_test_01\n"
                f"MERCHANT_API_KEY=ipgs_sk_{secrets.token_urlsafe(32)}\n"
                f"ADMIN_API_KEY=ipgs_admin_{secrets.token_urlsafe(32)}\n"
                'ALLOWED_CALLBACK_PREFIXES=["http://localhost:3000/callback","http://localhost:8100/api/v1/payments/callback/ipgs"]\n'
                "PAYMENT_TTL_SECONDS=900\nCORS_ORIGINS=[]\n"
            )
    except FileExistsError:
        parser.exit(1, ".env already exists; no files were changed. Edit it manually to retain your keys.\n")
    print(
        "Created .env with independent random secrets. Keep it private.\nRun: python -m uvicorn ipgs.main:app --host 127.0.0.1 --port 8200"
    )


if __name__ == "__main__":
    main()
