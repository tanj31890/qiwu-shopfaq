"""Second-panel input-format erratum for the Unicode mathematical minus (U+2212)."""

import argparse
from pathlib import Path

import fresh_grade
from grade_si import SI_NUMBER
from panel import HERE, digest, encode, output


class SignedQuantity:
    @staticmethod
    def fullmatch(raw):
        return SI_NUMBER.fullmatch('-'+raw[1:] if raw.startswith('−') else raw)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sealed',type=Path,nargs='?')
    parser.add_argument('directory',type=Path,nargs='?')
    args = parser.parse_args()
    assert all(SignedQuantity.fullmatch(v) for v in ('−8 °C','−9.5 °C','-8°C','3 mm'))
    assert not any(SignedQuantity.fullmatch(v) for v in ('−-9 °C','6−3 mm','− 9 °C','−°C','−3 °C 附言'))
    if args.sealed and args.directory:
        fresh_grade.SI_NUMBER = SignedQuantity
        result = fresh_grade.grade(args.sealed,args.directory)
        result['scoring_format_erratum'] = {'path':'grade_minus.py','sha256':digest(HERE/'grade_minus.py'),
                                            'original_grade_aborted_before_metrics':True}
        output(args.directory/'grade.json',encode(result))
        print(encode(result).decode())
    else:
        print('9 signed-quantity controls passed')
