"""Interactive local setup. Keep credentials in this process only."""

import os
import subprocess
import sys
from getpass import getpass

import pymysql
from dotenv import load_dotenv


def main():
    load_dotenv()
    env = os.environ
    env.setdefault("GEMINI_MODEL", "gemini-flash-lite-latest")
    for key in ("GEMINI_API_KEY", "FOURSQUARE_API_KEY"):
        if not env.get(key):
            env[key] = getpass(f"{key} (hidden, Enter to skip): ").strip()

    if input("Use local MySQL? [Y/n] ").strip().lower() in ("n", "no"):
        env["LOCAL_SQLITE"] = "1"
    else:
        env["LOCAL_SQLITE"] = "0"
        user = (
            env.get("MYSQL_USER")
            or input("Local MySQL user [root]: ").strip()
            or "root"
        )
        password = env.get("MYSQL_PASSWORD") or getpass("MySQL password (hidden): ")
        env.update(
            MYSQL_HOST="127.0.0.1",
            MYSQL_USER=user,
            MYSQL_PASSWORD=password,
            MYSQL_DATABASE="concierge",
        )
        with pymysql.connect(
            host=env["MYSQL_HOST"],
            user=user,
            password=password,
            port=int(env.get("MYSQL_PORT", "3306")),
        ) as connection:
            connection.cursor().execute(
                "CREATE DATABASE IF NOT EXISTS concierge CHARACTER SET utf8mb4"
            )

    def run(*args):
        return subprocess.run([sys.executable, "-m", *args], check=False).returncode

    if run("database.store"):
        return 1
    if run("rag.index"):
        print("Model indexing failed. Trying offline guide search.")
        env["EMBEDDING_MODEL"] = "offline"
        if run("rag.index"):
            return 1
    return run(
        "streamlit",
        "run",
        "app.py",
        "--server.address=127.0.0.1",
        "--server.port=8501",
        "--server.headless=false",
    )


if __name__ == "__main__":
    sys.exit(main())
