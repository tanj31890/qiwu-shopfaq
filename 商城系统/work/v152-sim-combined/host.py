"""Launch the simulated shop with the public and refund workflow updates."""

from pathlib import Path
import re
import runpy
import sys


WORK = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(WORK / name) for name in (
    'v144-state-http', 'v149-refund', 'v149-choice',
    'v133-astra-compiled-source-runtime/shopfaq',
)]
import refund


# The existing guide still controls authorization and never supplies a refund status.
refund.REFUND = re.compile(
    rf'(?:{refund.REFUND.pattern})|'
    r'订单(?:的)?(?:款项?|钱)(?:有没有|是否|还没|已经)?退(?:回)?[到入][账帐]',
    refund.REFUND.flags,
)

if __name__ == '__main__':
    runpy.run_path(
        str(WORK / 'v152-sim-runtime' / 'source_guard' / 'host.py'),
        run_name='__main__',
    )
