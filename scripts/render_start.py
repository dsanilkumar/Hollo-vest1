"""Single-instance protected demo: migrate, supervise worker and ASGI server."""
import os
import signal
import subprocess
import sys
import time


def main():
    env = os.environ.copy()
    if not env.get('DATABASE_URL') or len(env.get('HOLLO_DEMO_PASSWORD', '')) < 20:
        raise SystemExit('Set DATABASE_URL and a strong HOLLO_DEMO_PASSWORD (20+ characters).')
    if not env.get('RENDER_EXTERNAL_URL', '').startswith('https://'):
        raise SystemExit('Set RENDER_EXTERNAL_URL to the HTTPS demo origin.')
    env.update(APP_ENV='development', COOKIE_SECURE='true', WHATSAPP_PROVIDER='simulation',
               WHATSAPP_WEBHOOK_ENABLED='false', VOICE_PROVIDER='simulation',
               IVORY_BROWSER_ORIGIN=env.get(
                   'HOLLO_PUBLIC_ORIGIN',
                   env['RENDER_EXTERNAL_URL']
                ).rstrip('/'),
                INTEGRATION_ENABLED='true')
    subprocess.run([sys.executable, '-m', 'scripts.setup_database', '--hosted-demo'], env=env, check=True)
    subprocess.run([sys.executable, '-m', 'scripts.bootstrap_demo_admin'], env=env, check=True)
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
