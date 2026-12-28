"""Build the harbor approach wall beside the Hunding statue."""
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "town"), str(SOURCE)]

from remodel import run
from wall import FAMILY

if __name__ == "__main__":
    run(FAMILY, __doc__)
