"""Install the expanded comparison module on the established local storefront."""

from pathlib import Path
import runpy
import sys

from sim_dimensions import catalogue
from space import execute


HERE = Path(__file__).resolve().parent
WORK = HERE.parent


def main():
    sys.path.insert(0, str(WORK/'v167-runtime'))
    install = runpy.run_path(str(WORK/'v167-runtime/host.py'))['install']
    install.__globals__.update(HERE=HERE, CATALOGUE=catalogue(), execute=execute)
    install()
    runpy.run_path(str(WORK/'v166-runtime/host.py'), run_name='__main__')


if __name__ == '__main__':
    main()
