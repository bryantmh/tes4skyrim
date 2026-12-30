"""A local page to watch a video, scrub it frame by frame, see its edit as a timeline and leave timed comments.

The page plays a light 1720-wide SDR copy with a key frame every 15 frames, made on the first run; a button plays
the full file. Comments are kept in <video>.comments.json beside the video, as [{time, text, done, shot}, ...].

Usage:
    python tools/misc/video_review.py VIDEO.mp4 [--timeline TIMELINE.json] [--port 8790]

TIMELINE.json is {"fps": 59.94, "lanes": [{"name": "Voice", "clips": [{"from": 0, "to": 5, "label": "...",
"source": "take.mkv", "at": 12.5, "faint": false}, ...]}, ...]}: seconds in the video, and "at" where in the source.

See: docs/commentary/headless_testing.md#video-review
"""
import argparse
import json
import os
import re
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core.subprocess_flags import POPEN_FLAGS

PAGE = Path(__file__).with_suffix('.html')
CHUNK = 1 << 20
#: Tone-maps HDR on the graphics card and leaves SDR as it is.
LIGHT = ('libplacebo=w=1720:h=-2:tonemapping=bt.2390:colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv'
         ':format=yuv420p')


def light_copy(video: Path) -> Path:
    """The small, quickly scrubbed copy of `video`, made again when the video is newer."""
    light = video.with_suffix('.light.mp4')
    if light.exists() and light.stat().st_mtime >= video.stat().st_mtime:
        return light
    print('Making the light copy...', flush=True)
    part = video.with_suffix('.part.mp4')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-init_hw_device', 'vulkan', '-i', str(video), '-vf', LIGHT,
                    '-c:v', 'h264_nvenc', '-preset', 'p4', '-cq', '22', '-b:v', '0', '-g', '15', '-bf', '0',
                    '-c:a', 'copy', '-movflags', '+faststart', str(part)], check=True, **POPEN_FLAGS)
    os.replace(part, light)
    return light


def byte_range(header: str, size: int) -> tuple:
    """The (first, last) byte a Range `header` asks of a file of `size` bytes; the whole file without one."""
    found = re.fullmatch(r'bytes=(\d*)-(\d*)', header or '')
    if not found or found.groups() == ('', ''):
        return 0, size - 1
    first, last = found.groups()
    if not first:
        return max(size - int(last), 0), size - 1
    return int(first), min(int(last or size - 1), size - 1)


class Review(BaseHTTPRequestHandler):
    """Serves the page, its two videos, its timeline and its comments; `server.review` names the files."""

    protocol_version = 'HTTP/1.1'

    def log_message(self, *_args) -> None:
        """Keeps the console quiet."""

    def answer(self, body: bytes, kind: str, code: int = 200) -> None:
        """Sends `body` whole."""
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def send_video(self, path: Path) -> None:
        """Sends the part of the video the browser asked for."""
        size = path.stat().st_size
        first, last = byte_range(self.headers.get('Range'), size)
        if first >= size:
            self.answer(b'', 'text/plain', 416)
            return
        self.send_response(206 if self.headers.get('Range') else 200)
        self.send_header('Content-Type', 'video/mp4')
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Range', f'bytes {first}-{last}/{size}')
        self.send_header('Content-Length', str(last - first + 1))
        self.end_headers()
        left = last - first + 1
        with open(path, 'rb') as film:
            film.seek(first)
            while left and (data := film.read(min(CHUNK, left))):
                try:
                    self.wfile.write(data)
                except OSError:
                    self.close_connection = True
                    return
                left -= len(data)

    def do_GET(self) -> None:
        """Answers the page's requests."""
        files = self.server.review
        where = self.path.split('?')[0]
        if where in ('/light.mp4', '/full.mp4'):
            self.send_video(files[where[1:-4]])
        elif where == '/':
            self.answer(PAGE.read_bytes(), 'text/html; charset=utf-8')
        elif where == '/data':
            line = files['timeline']
            comments = files['comments']
            self.answer(json.dumps({
                'title': files['full'].stem,
                'timeline': json.loads(line.read_text('utf-8')) if line else {'fps': 60, 'lanes': []},
                'comments': json.loads(comments.read_text('utf-8')) if comments.exists() else [],
            }).encode(), 'application/json')
        else:
            self.answer(b'not found', 'text/plain', 404)

    def do_POST(self) -> None:
        """Saves the comments; only JSON from the page itself is taken."""
        origin = self.headers.get('Origin', '')
        if self.path != '/comments' or origin != 'http://' + self.headers.get('Host', ''):
            self.answer(b'refused', 'text/plain', 403)
            return
        said = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        target = self.server.review['comments']
        part = target.with_suffix('.part')
        part.write_text(json.dumps(said, indent=1, ensure_ascii=False), 'utf-8')
        os.replace(part, target)
        self.answer(b'{}', 'application/json')


def main() -> None:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('video', type=Path)
    parser.add_argument('--timeline', type=Path, help="the edit's lanes, as JSON")
    parser.add_argument('--port', type=int, default=8790)
    args = parser.parse_args()
    video = args.video.resolve()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Review)
    server.review = {'full': video, 'light': light_copy(video), 'timeline': args.timeline,
                     'comments': video.with_suffix('.comments.json')}
    print(f'http://localhost:{args.port}', flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
