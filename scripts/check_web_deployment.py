#!/usr/bin/env python3
"""Check static launcher headers and asset types before browser validation."""
import argparse
import json
import urllib.error
import urllib.parse
import urllib.request


def check(base):
    base = base.rstrip('/') + '/'
    parsed = urllib.parse.urlsplit(base)
    if parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname in ('127.0.0.1', 'localhost', '::1')):
        raise ValueError('Public deployment requires HTTPS; HTTP preview is limited to localhost')
    result = {'url': base, 'assets': {}}
    for name, mime in [('index.html', 'text/html'), ('ps2web.js', 'javascript'), ('ps2web.wasm', 'application/wasm'), ('ps2web.data', 'application/octet-stream')]:
        request = urllib.request.Request(urllib.parse.urljoin(base, name), method='HEAD')
        with urllib.request.urlopen(request, timeout=20) as response:
            headers = response.headers
            if mime not in headers.get('Content-Type', ''):
                raise ValueError(name + ': wrong Content-Type')
            for key, value in [('Cross-Origin-Opener-Policy', 'same-origin'), ('Cross-Origin-Embedder-Policy', 'require-corp'), ('Cross-Origin-Resource-Policy', 'same-origin')]:
                if headers.get(key) != value:
                    raise ValueError(name + ': missing or wrong ' + key)
            result['assets'][name] = dict(type=headers['Content-Type'], bytes=int(headers.get('Content-Length', 0)))
    if result['assets']['ps2web.data']['bytes'] > 65536:
        raise ValueError('Preload is unexpectedly large for the ISO-only release')
    for name in ['disc.iso', 'game/core.elf', 'room']:
        try:
            with urllib.request.urlopen(urllib.parse.urljoin(base, name), timeout=20):
                raise ValueError(name + ': expected a real 404, not an HTML fallback or hosted game data')
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
    result['passed'] = True
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    args = parser.parse_args()
    try:
        print(json.dumps(check(args.url), indent=2))
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__':
    main()
