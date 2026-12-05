"""Single-instance staff workspace: migrate, supervise worker and ASGI server."""
import os
import signal
import subprocess
import sys
import time


def main():
    env = os.environ.copy()
    if not env.get('DATABASE_URL'):
        raise SystemExit('Set DATABASE_URL to the existing PostgreSQL instance.')
    if not env.get('RENDER_EXTERNAL_URL', '').startswith('https://'):
        raise SystemExit('Set RENDER_EXTERNAL_URL to the HTTPS demo origin.')
    env.update(APP_ENV='development', COOKIE_SECURE='true', STAFF_APPROVAL_REQUIRED='true',
               FOLLOW_UP_ENABLED='false', WHATSAPP_AUTO_PREPARE='false', WHATSAPP_PROVIDER='disabled',
               WHATSAPP_WEBHOOK_ENABLED='false', VOICE_PROVIDER='disabled',
               IVORY_BROWSER_ORIGIN=env.get(
                   'HOLLO_PUBLIC_ORIGIN',
                   env['RENDER_EXTERNAL_URL']
                ).rstrip('/'),
                INTEGRATION_ENABLED='true')
    subprocess.run([sys.executable, '-m', 'scripts.setup_database', '--hosted'], env=env, check=True)
    subprocess.run([sys.executable, '-m', 'scripts.bootstrap_demo_admin'], env=env, check=True)
    env.pop('HOLLO_DEMO_PASSWORD', None)
    env.pop('HOLLO_LEGACY_TEST_ROUTES', None)
    env.pop('STAFF_ADMIN_PASSWORD', None)
    env.pop('STAFF_ADMIN_EMAIL', None)
    env.pop('DEMO_ADMIN_PASSWORD', None)
    env.pop('DEMO_ADMIN_EMAIL', None)
    children = []
    def stop(*_):
        for child in children:
            if child.poll() is None:
                child.terminate()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        children.append(subprocess.Popen([sys.executable, '-m', 'app.automation.worker'], env=env))
        children.append(subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '0.0.0.0', '--port', env.get('PORT','10000'), '--workers','1'], env=env))
        while all(child.poll() is None for child in children):
            time.sleep(1)
    finally:
        stop()
        for child in children:
            try: child.wait(timeout=10)
            except subprocess.TimeoutExpired: child.kill(); child.wait()
    return 1

if __name__ == '__main__':
    sys.exit(main())
