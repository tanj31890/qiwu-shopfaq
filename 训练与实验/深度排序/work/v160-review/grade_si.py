"""Scorer input-format erratum: allow one SI separator between a magnitude and a unit."""

from pathlib import Path
import re
import sys

import grade_menu
from panel import HERE, digest, encode, output

SI_NUMBER = re.compile(r'[-+]?\d+(?:\.\d+)?[ \u00a0\u202f]?(?:[\u4e00-\u9fff]+|[A-Za-zμµ%°/]+)')


if __name__=='__main__':
    for value in ('28 mm','28mm','28毫米','-4.25 cm','2\u202fmm'):
        if not SI_NUMBER.fullmatch(value):
            raise AssertionError(value)
    for value in ('2 8 mm','28 mm blah','28 mm。其他','28mm 6cm',' 28 mm','28  mm','28 '):
        if SI_NUMBER.fullmatch(value):
            raise AssertionError(value)
    if len(sys.argv)==1:
        print('12 numeric format controls passed')
    else:
        directory = Path(sys.argv[1])
        grade_menu.NUMBER = SI_NUMBER
        result = grade_menu.grade(directory)
        result['scoring_format_erratum'] = {'path':'grade_si.py','sha256':digest(HERE/'grade_si.py'),
                                            'original_grade_aborted_before_metrics':True}
        output(directory/'grade.json',encode(result))
        print(encode(result).decode())
