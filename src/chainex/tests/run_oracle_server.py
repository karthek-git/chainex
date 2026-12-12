"""Start the service with the stand-in interpreter, to run the kit's tests without an API key.

    PORT=8000 python chainex/tests/run_oracle_server.py
    python tests/run_tests.py --url http://localhost:8000
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from chainex.server import main  # noqa: E402
from chainex.tests.oracle import OracleInterpreter  # noqa: E402
from chainex.tests.reference_signals import ReferenceAnalyst  # noqa: E402

if __name__ == "__main__":
    main(OracleInterpreter(), ReferenceAnalyst())
