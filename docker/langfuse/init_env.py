"""Write the local Langfuse secrets and API keys to rag-lab/.env (git-ignored), once.

  python docker/langfuse/init_env.py

Adds only the LANGFUSE_* variables that are missing and never prints a value, so it is safe to
re-run and never overwrites existing keys. docker-compose.yml reads them to configure the
containers; the Python SDK reads LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY / LANGFUSE_BASE_URL.
The UI login is admin@rag-lab.local with LANGFUSE_ADMIN_PASSWORD from .env.
"""

import secrets
from pathlib import Path

ENV = Path(__file__).resolve().parents[2] / ".env"

VALUES = {
    "LANGFUSE_BASE_URL": lambda: "http://localhost:3100",
    "LANGFUSE_PUBLIC_KEY": lambda: "pk-lf-" + secrets.token_hex(16),
    "LANGFUSE_SECRET_KEY": lambda: "sk-lf-" + secrets.token_hex(16),
    "LANGFUSE_NEXTAUTH_SECRET": lambda: secrets.token_hex(32),
    "LANGFUSE_SALT": lambda: secrets.token_hex(32),
    "LANGFUSE_ENCRYPTION_KEY": lambda: secrets.token_hex(32),  # 64 hex chars, as Langfuse requires
    "LANGFUSE_DB_PASSWORD": lambda: secrets.token_hex(16),
    "LANGFUSE_CLICKHOUSE_PASSWORD": lambda: secrets.token_hex(16),
    "LANGFUSE_REDIS_PASSWORD": lambda: secrets.token_hex(16),
    "LANGFUSE_MINIO_PASSWORD": lambda: secrets.token_hex(16),
    "LANGFUSE_ADMIN_PASSWORD": lambda: secrets.token_urlsafe(16),
}


def main() -> None:
    text = ENV.read_text() if ENV.exists() else ""
    present = {line.split("=", 1)[0].strip() for line in text.splitlines() if "=" in line}
    missing = [k for k in VALUES if k not in present]
    if not missing:
        print(f"{ENV}: all {len(VALUES)} LANGFUSE_* variables already set; nothing written")
        return
    block = "\n# --- local Langfuse (docker/langfuse/init_env.py) ---\n" + "".join(f"{k}={VALUES[k]()}\n" for k in missing)
    with open(ENV, "a") as f:
        f.write(("" if text.endswith("\n") or not text else "\n") + block)
    print(f"{ENV}: added {len(missing)} variables ({', '.join(missing)}); values not shown")


if __name__ == "__main__":
    main()
