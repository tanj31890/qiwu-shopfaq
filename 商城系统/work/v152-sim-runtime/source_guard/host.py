"""Start the frozen public host with explicit whole-question source filtering."""
from pathlib import Path
import runpy
import sys

HERE=Path(__file__).resolve().parent
PUBLIC=HERE.parent
WORK=PUBLIC.parent
sys.path[:0]=[str(HERE),str(WORK/'v140-commerce-context')]
# Load the public class only after the legacy host installs its verified catalogue dependencies.
import web_overlay
underlying=web_overlay.enable
def enable(*args,**kwargs):
    from scoped_publication import install
    install()
    return underlying(*args,**kwargs)
web_overlay.enable=enable
runpy.run_path(str(PUBLIC/'host.py'),run_name='__main__')
