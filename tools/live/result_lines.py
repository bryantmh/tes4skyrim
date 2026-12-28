"""Reads the test runner's results file while the game still writes it.

See: docs/commentary/headless_testing.md#results-of-any-length
"""

import json


class ResultReader:
    """Reads a growing JSON-lines file on from where the last read ended, however long it gets."""

    def __init__(self, path: str, encoding: str):
        """Nothing of `path` is read yet."""
        self.path, self.encoding, self.offset = path, encoding, 0

    def new_lines(self) -> list:
        """The parsed lines completed since the last call; a line still being written waits for the next."""
        try:
            with open(self.path, 'rb') as f:
                f.seek(self.offset)
                block = f.read()
        except OSError:
            return []
        done = block[:block.rfind(b'\n') + 1]
        self.offset += len(done)
        return [json.loads(line) for line in done.decode(self.encoding, 'replace').splitlines() if line.strip()]
