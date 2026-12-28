"""Pictures of a whole exterior as built, without a game: cellview's world page drawn in a hidden browser.

    python tools/cellview/world_pic.py --plugins Redguard.esm "Redguard Visual Overhaul.esp" --world RGISLAND
        --out temp/<task> --view "moat:8622,16179,1000:8622,18841,700" [--extra placements.json]

A `--view` is name:eye:target in world units; the world is loaded once for all of them. Writes <out>/<name>.png.
See: docs/reference/python_tools.md
"""
import argparse
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core.subprocess_flags import POPEN_FLAGS
from tools.cellview.server import Handler, query_params

EDGE = Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe')
#: Seconds a first load may take, when every model is still to be read.
PATIENCE = 600


class Pictures(Handler):
    """The page's server, which also takes the pictures the page posts."""

    folder, finished, said = Path('.'), threading.Event(), ''

    def do_POST(self):
        """Save one picture; one without a name ends the run, and its body says how it went."""
        path, _, query = self.path.partition('?')
        body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        name = query_params(query).get('name', '')
        if path == '/world_picture' and name:
            (Pictures.folder / f'{Path(name).name}.png').write_bytes(body)
        elif path == '/world_picture':
            Pictures.said = body.decode('utf-8', 'replace')
            Pictures.finished.set()
        self._send({'ok': True})


def parsed_view(text: str) -> dict:
    """{name, eye, target} of a `name:x,y,z:x,y,z`."""
    name, eye, target = text.split(':')
    return {'name': name, 'eye': [float(v) for v in eye.split(',')], 'target': [float(v) for v in target.split(',')]}


def main() -> int:
    """Draw every view; 0 when the page finished."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--plugins', nargs='+', required=True)
    parser.add_argument('--world', required=True, help="the worldspace's EditorID")
    parser.add_argument('--view', action='append', required=True, type=parsed_view)
    parser.add_argument('--extra', default='', help='a JSON file of placements to draw as well')
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    Pictures.folder = args.out
    server = ThreadingHTTPServer(('127.0.0.1', 0), Pictures)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    query = urlencode({'plugins': ','.join(args.plugins), 'world': args.world, 'views': json.dumps(args.view),
                       'extra': str(Path(args.extra).resolve()) if args.extra else ''})
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        browser = subprocess.Popen([str(EDGE), '--headless=new', '--no-first-run', f'--user-data-dir={profile}', '--window-size=1280,720',
                                    f'http://127.0.0.1:{server.server_address[1]}/world.html?{query}'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **POPEN_FLAGS)
        done = Pictures.finished.wait(PATIENCE)
        browser.terminate()
        browser.wait(20)
    print(Pictures.said if done else f'the page did not finish in {PATIENCE} s')
    return 0 if done and not Pictures.said.startswith('failed') else 1


if __name__ == '__main__':
    sys.exit(main())
