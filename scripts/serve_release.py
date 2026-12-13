#!/usr/bin/env python3
"""Preview a packaged public folder on localhost, with the required headers."""
import argparse
import errno
import functools
import hashlib
import json
import sys
import threading
import webbrowser
import http.server
from pathlib import Path


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.wasm': 'application/wasm', '.data': 'application/octet-stream', '.js': 'text/javascript'}

    def end_headers(self):
        for name, value in [('Cross-Origin-Opener-Policy', 'same-origin'), ('Cross-Origin-Embedder-Policy', 'require-corp'), ('Cross-Origin-Resource-Policy', 'same-origin'), ('X-Content-Type-Options', 'nosniff'), ('Cache-Control', 'no-cache')]:
            self.send_header(name, value)
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)
        return None

    def send_head(self):
        path = Path(self.translate_path(self.path)).resolve()
        if not path.is_relative_to(Path(self.directory).resolve()):
            self.send_error(404)
            return None
        return super().send_head()


def verify_release(root):
    """Catch incomplete extraction and mixed versions before opening a tab."""
    root = root.resolve()
    try:
        files = json.loads((root / 'release.json').read_text(encoding='utf-8'))['files']
        if not isinstance(files, dict) or not {'index.html', 'ps2web.wasm', 'ps2web.js', 'ps2web.data'} <= files.keys():
            raise ValueError('missing game files')
        for name, info in files.items():
            path = (root / name).resolve()
            if path.parent != root or not path.is_file() or path.stat().st_size != info['bytes']:
                raise ValueError(name)
            digest = hashlib.sha256()
            with path.open('rb') as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(block)
            if digest.hexdigest() != info['sha256']:
                raise ValueError(name)
    except (KeyError, OSError, TypeError, ValueError) as error:
        raise ValueError(f'Could not verify the player ({error}). Extract the complete ZIP into a new folder.') from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', nargs='?', type=Path, default=Path(__file__).resolve().parent / 'public')
    parser.add_argument('--port', type=int, default=8622)
    parser.add_argument('--open', action='store_true', help='Verify the player and open the local page in your browser')
    args = parser.parse_args()
    if sys.version_info < (3, 9):
        parser.error('Install Python 3.9 or later to run the player.')
    if not 0 <= args.port <= 65535:
        parser.error('Expected a port from 0 to 65535.')
    root = args.directory.resolve()
    if not (root / 'index.html').is_file() or not (root / 'release.json').is_file():
        parser.error('Expected a packaged public directory')
    if args.open:
        try:
            verify_release(root)
        except ValueError as error:
            parser.error(str(error))
    try:
        server = http.server.ThreadingHTTPServer(('127.0.0.1', args.port), functools.partial(Handler, directory=str(root)))
    except OSError as error:
        if error.errno == errno.EADDRINUSE:
            parser.error(f'Port {args.port} is busy. Close the previous player window in Terminal and try again. '
                         'Using a different port would hide your browser saves.')
        parser.error(str(error))
    with server:
        url = f'http://127.0.0.1:{server.server_port}/'
        print(f'Open {url} in a WebGPU browser. Keep this window open while playing.', flush=True)
        if args.open:
            # Some browser handlers block until the tab is closed.
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print('Player stopped.')


if __name__ == '__main__':
    main()
