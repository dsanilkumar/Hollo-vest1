
"""Single-instance staff workspace: migrate, supervise worker and ASGI server."""

import os
import signal
import subprocess
import sys
import time


def main():
    env = os.environ.copy()

    if not env.get("DATABASE_URL"):
        raise SystemExit(
            "Set DATABASE_URL to the existing PostgreSQL instance."
        )

    if not env.get("RENDER_EXTERNAL_URL", "").startswith("https://"):
        raise SystemExit(
            "Set RENDER_EXTERNAL_URL to the HTTPS application origin."
        )

    env.update(
        APP_ENV="development",
        COOKIE_SECURE="true",
        STAFF_APPROVAL_REQUIRED="true",
        FOLLOW_UP_ENABLED="false",
        WHATSAPP_AUTO_PREPARE="false",
        WHATSAPP_PROVIDER="disabled",
        WHATSAPP_WEBHOOK_ENABLED="false",
        VOICE_PROVIDER="disabled",
        IVORY_BROWSER_ORIGIN=env.get(
            "HOLLO_PUBLIC_ORIGIN",
            env["RENDER_EXTERNAL_URL"]
        ).rstrip("/"),
        INTEGRATION_ENABLED="true"
    )

    # Prepare the existing database.
    subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.setup_database",
            "--hosted"
        ],
        env=env,
        check=True
    )

    # Ensure the administrator account exists.
    subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.bootstrap_demo_admin"
        ],
        env=env,
        check=True
    )

    # Correct the existing administrator display name.
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import os
from sqlalchemy import create_engine, text

url = os.environ["DATABASE_URL"]

if url.startswith("postgres://"):
    url = url.replace(
        "postgres://",
        "postgresql+psycopg://",
        1
    )

elif url.startswith("postgresql://"):
    url = url.replace(
        "postgresql://",
        "postgresql+psycopg://",
        1
    )

engine = create_engine(url)

try:
    with engine.begin() as connection:
        result = connection.execute(
            text(
                "UPDATE operations.users "
                "SET full_name = :new_name "
                "WHERE full_name = :old_name "
                "AND role IN ('company_admin', 'super_admin')"
            ),
            {
                "new_name": "Hollovest Administrator",
                "old_name": "HolloEnterprise Administrator"
            }
        )

        print(
            "Administrator names updated:",
            result.rowcount
        )

finally:
    engine.dispose()
"""
        ],
        env=env,
        check=True
    )

    # Remove obsolete demo and bootstrap credentials
    # from the running application environment.
    env.pop("HOLLO_DEMO_PASSWORD", None)
    env.pop("HOLLO_LEGACY_TEST_ROUTES", None)
    env.pop("STAFF_ADMIN_PASSWORD", None)
    env.pop("STAFF_ADMIN_EMAIL", None)
    env.pop("DEMO_ADMIN_PASSWORD", None)
    env.pop("DEMO_ADMIN_EMAIL", None)

    children = []

    def stop(*_):
        for child in children:
            if child.poll() is None:
                child.terminate()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    try:
        # Start the background automation worker.
        children.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "app.automation.worker"
                ],
                env=env
            )
        )

        # Start the FastAPI application.
        children.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "0.0.0.0",
                    "--port",
                    env.get("PORT", "10000"),
                    "--workers",
                    "1"
                ],
                env=env
            )
        )

        while all(
            child.poll() is None
            for child in children
        ):
            time.sleep(1)

    finally:
        stop()

        for child in children:
            try:
                child.wait(timeout=10)

            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()

    return 1


if __name__ == "__main__":
    sys.exit(main())
