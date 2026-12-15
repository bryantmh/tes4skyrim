"""
TES4-to-TES5 Conversion Pipeline

Pipeline steps (each runnable via --<step>-only):
  export          Parse TES4 binary -> key/value text cache
  import          Build TES5 binary ESM/ESP from text cache
  extract         Pull assets from BSA archives into export/<name>/
  meshes          Convert NIFs and copy textures
  speedtrees      Convert SPT files
  sounds          Convert sound files to XWM
  scripts         Convert TES4 scripts to Papyrus .psc and compile to .pex
  lod             Generate object & terrain LOD meshes
  modify-body-meshes  Write the body-slot patch over a Skyrim load order
  pack            Pack assets into Skyrim SE BSA archives (textures nothing
                  references are left out of the archive, never deleted)
  pack-zip        Zip converted plugin/BSA files for distribution

Usage:
  python convert.py                               # full pipeline (export+import+extract+assets)
  python convert.py -f Oblivion.esm               # single file, full pipeline
  python convert.py -f Oblivion.esm --export-only
  python convert.py -f Oblivion.esm --import-only
  python convert.py -f Oblivion.esm --meshes-only
  python convert.py -f Oblivion.esm --speedtrees-only
  python convert.py -f Oblivion.esm --sounds-only
  python convert.py -f Oblivion.esm --scripts-only
  python convert.py -f Oblivion.esm --lod-only
  python convert.py -f Oblivion.esm --pack-only
  python convert.py -f Oblivion.esm --pack-zip-only
  python convert.py --modify-body-meshes
  python convert.py --modify-body-meshes --patch-plugins Skyrim.esm Dawnguard.esm Dragonborn.esm
  python convert.py --output-dir /path/to/output -f Oblivion.esm

This file is only the entry point. On Windows every pool worker re-runs it as
`__mp_main__`, so at module scope it does only the process setup each worker
also needs; `main()` loads the pipeline (`convert_pipeline`).
See: docs/commentary/performance.md#thin-entry
"""

import importlib
import sys

from core.no_wmi import skip_wmi

skip_wmi()

from core.process_job import create_pool_job
from core.subprocess_flags import configure_multiprocessing

configure_multiprocessing()
create_pool_job()


def main() -> int:
    """Run the conversion pipeline: `convert_pipeline.main()`."""
    return importlib.import_module("convert_pipeline").main()


if __name__ == "__main__":
    sys.exit(main())
