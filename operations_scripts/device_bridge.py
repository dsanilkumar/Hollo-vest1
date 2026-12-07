import argparse
import csv
import getpass
import os
from pathlib import Path
from uuid import UUID
from urllib.parse import urlparse
import httpx

def main():
    parser = argparse.ArgumentParser(description='Send normalized employee attendance CSV events to Hollovest')
    parser.add_argument('--url', default='http://127.0.0.1:8000')
    parser.add_argument('--device-id', type=UUID, required=True)
    parser.add_argument('--file', type=Path, required=True)
    args = parser.parse_args()
    url = urlparse(args.url)
    if url.scheme != 'https' and (not (url.scheme == 'http' and url.hostname in {'localhost', '127.0.0.1', '::1'})):
        parser.error('Use HTTPS outside local development')
    token = os.getenv('IVORY_DEVICE_TOKEN') or getpass.getpass('Device token: ')
    endpoint = args.url.rstrip('/') + '/api/v1/business/devices/' + str(args.device_id) + '/events'
    failures = 0
    with args.file.open(encoding='utf-8-sig', newline='') as source, httpx.Client(timeout=20, follow_redirects=False) as client:
        reader = csv.DictReader(source)
        if not {'external_id', 'event_id', 'direction', 'occurred_at'}.issubset(reader.fieldnames or []):
            parser.error('CSV requires external_id,event_id,direction,occurred_at')
        for index, row in enumerate(reader, 2):
            try:
                result = client.post(endpoint, headers={'X-Device-Token': token}, json={k: row[k] for k in ['external_id', 'event_id', 'direction', 'occurred_at']})
                if result.status_code in (200, 201):
                    print(f'Row {index}: ' + ('duplicate acknowledged' if result.json().get('duplicate') else 'accepted'))
                else:
                    failures += 1
                    print(f'Row {index}: rejected (HTTP {result.status_code})')
            except httpx.HTTPError:
                failures += 1
                print(f'Row {index}: network failure; safe to retry same event ID')
    return 1 if failures else 0
if __name__ == '__main__':
    raise SystemExit(main())
