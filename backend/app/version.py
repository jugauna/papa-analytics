"""Versión de Papa Analytics. Se sube en cada cambio que llega a server1 (ver docs/REGISTRO.md).

El commit y la fecha del armado los pone Docker (GIT_COMMIT, BUILD_DATE, desde scripts/server-up.sh
o scripts/local-up.ps1). Papa Field (la desktop) importa __version__ y toma el commit por su lado.
"""

import os

__version__ = "1.0.0"


def build_info() -> dict:
    return {
        "version": __version__,
        "commit": os.environ.get("GIT_COMMIT", "").strip(),
        "built": os.environ.get("BUILD_DATE", "").strip(),
    }
