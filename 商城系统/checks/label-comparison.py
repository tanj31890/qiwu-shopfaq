"""Check label arithmetic and keep unrelated customer questions in their normal lanes."""
import sys
from fractions import Fraction
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"work/v169-recovery"))
from receipt_observation import specification_explanation

cases = {
    "500毫升和四分之三升哪个大？": "250 毫升",
    "四分之三升和0.75公升相等吗？": "容量相同",
    "三分之一升和半升差多少？": "500/3 毫升",
    "500ml和½升相等吗？": "容量相同",
    "一又四分之一升和1250毫升相等吗？": "容量相同",
    "一升半和1.5公升相等吗？": "容量相同",
    "450毫升增加到0.8升，多了多少毫升？": "350 毫升",
    "20液量盎司跟20克的空瓶自重是同一规格吗？": "自重",
    "500毫升和半公斤一样吗？": "密度",
    "20液量盎司和20克重是一种规格吗？": "表示容量",
    "590mL和0.59升放得下的水一样多吗？": "容量相同",
    "一只装0.45升，另一只600毫升，到底哪一个能多装水？": "150 毫升",
    "商品页上是90厘米，安装单上写0.9米，是一个长度吗？": "长度相同",
    "两款写750毫升和0.5升，差多少？": "250 毫升",
    "净重一点五千克和850克哪个重？": "650 克",
    "一百零五毫米和10.5厘米是同一长度吗？": "长度相同",
    "0.25厘米和1毫米一样厚吗？": "1.5 毫米",
    "先问两个净重：半公斤和500克一样吗？": "重量相同",
}
for text, expected in cases.items():
    actual = specification_explanation(text)
    assert actual and expected in actual, (text,actual)
for text in [
    "一升和零分之三升一样吗？", "一升和1 1/2升一样吗？",
    "每100克和0.1千克含糖量一样吗？", "两瓶0.5升和1升价格一样吗？",
    "这只600毫升的壶比0.5升的壶宽，放得下吗？", "0.5m²和500mm²是一样大吗？",
    "我订1升，收到的是500毫升，是不是发错了？", "一百五克与105克一样吗？",
    "护理液0.5升和500毫升用量是否一样？",
]:
    assert specification_explanation(text) is None, text
print("27 scalar comparison and routing checks passed.")

# Vary numerator, denominator and units independently of the natural-language panels.
count = 0
for major, minor, factor in (("升","毫升",1000), ("千克","克",1000), ("米","毫米",1000)):
    for top in (1, 2, 3, 7, 11):
        for bottom in (2, 4, 5, 8, 10):
            expected = Fraction(top * factor, bottom)
            if expected.denominator != 1:
                continue
            base = expected.numerator
            for amount, token in ((base, "相同"), (base+7, "7 " + minor)):
                answer = specification_explanation(f"{top}/{bottom}{major}和{amount}{minor}差多少？")
                assert answer and token in answer, (top, bottom, major, amount, answer)
                count += 1
print(f"{count} generated unit arithmetic checks passed.")
