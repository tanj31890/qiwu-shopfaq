"""Run the v154 shop with explicit corrections scoped to the stock enquiry."""

from pathlib import Path
import runpy
import sys

WORK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORK / 'v133-astra-compiled-source-runtime/shopfaq'))
from commerce_api import CommerceAPI
from stock_correction import active_stock_question


def main():
    stock_chat = CommerceAPI.stock_chat

    def answer_stock(self, question, context):
        return stock_chat(self, active_stock_question(question), context)

    CommerceAPI.stock_chat = answer_stock
    runpy.run_path(str(WORK / 'v153-sim-flow/host.py'), run_name='__main__')


if __name__ == '__main__':
    main()
