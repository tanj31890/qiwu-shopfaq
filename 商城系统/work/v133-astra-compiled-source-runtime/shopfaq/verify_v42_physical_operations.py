"""Cross-product contrasts for result predicates and current measured operands."""
from pathlib import Path
import unittest

import verify_v41_operation_requests as previous
from verify_v16_physical import BOTTLE, CART, SLOT, TIMER


FILL = ("泊站分装瓶压泵款，", *BOTTLE)
LOAD = ("叶桥收纳车围栏款，", *CART)
FIT = ("岸禾文件槽立放款，", *SLOT)
TIME = ("米丘厨房钟旋钮款，", *TIMER)
CASES = [
    (FILL, "我把79毫升精华液注入这只瓶，整只瓶收得下吧？", True, "79毫升"),
    (FILL, "我把81毫升精华液注入这只瓶，整只瓶收得下吧？", False, "81毫升"),
    (FILL, "旁人把79毫升水注入别的瓶，那只旧瓶收得下吧？", None, ""),
    (LOAD, "把12公斤箱子和13公斤箱子同时均匀平放在整块托盘上。这台推车承得住这批货吧？", False, "12公斤 + 13公斤"),
    (LOAD, "把12公斤箱子和11公斤箱子同时均匀平放在整块托盘上。这台推车承得住这批货吧？", True, "12公斤 + 11公斤"),
    (LOAD, "23公斤箱子系在侧围栏上，整个托盘没有接触箱底。推车承得住这批货吧？", None, ""),
    (FIT, "卡纸横宽255毫米，封套宽29厘米。我仅往槽里推卡纸，会卡住吗？", True, "255毫米"),
    (FIT, "卡纸宽255毫米，封套横宽29厘米。我仅往槽里推封套，会卡住吗？", False, "29厘米"),
    (FIT, "卡纸与封套一共宽29厘米。我仅往槽里推卡纸，会卡住吗？", None, ""),
    (TIME, "一场比赛持续58分钟，中间不重新计。这个钟能走到最后吗？", True, "58分钟"),
    (TIME, "第一阶段活动20分钟，第二阶段活动39分钟，计时不中断。这个钟能维持到最后吗？", True, "20分钟 + 39分钟"),
    (TIME, "第一阶段活动20分钟，第二阶段活动41分钟，计时不中断。这个钟能维持到最后吗？", False, "20分钟 + 41分钟"),
    (TIME, "第一阶段活动20分钟，第三阶段活动39分钟，计时不中断。这个钟能维持到最后吗？", None, ""),
    (TIME, "第一阶段活动20分钟，第二阶段活动39分钟，两个阶段分别计时。这个钟能维持到最后吗？", None, ""),
    (TIME, "培训视频35分钟。这次活动时长尚未确定，拟用这个钟计时，能走到最后吗？", None, ""),
    (TIME, "第一段20分钟，第二段35分钟，全程有三个环节，计时不中断。这个钟能走到最后吗？", None, ""),
    (TIME, "第一段20分钟，第二段35分钟，另外还要留一个讨论环节，计时不中断。这个钟能走到最后吗？", None, ""),
    (TIME, "第一段20分钟，第二段35分钟，全程有两个环节，计时不中断。这个钟能走到最后吗？", True, "20分钟 + 35分钟"),
    (TIME, "全程有三段，只知道最后一段25分钟，计时不中断。这个钟能走到最后吗？", None, ""),
    (TIME, "只测了第三阶段25分钟，计时不中断。这个钟能走到最后吗？", None, ""),
    (TIME, "第一段20分钟，第二段30分钟，都已结束。现在只给最后一段计时，最后一段18分钟，这个钟能走到最后吗？", True, "18分钟"),
    (TIME, "第一段20分钟，第二段30分钟，都已结束。现在只给最后一段计时，最后一段61分钟，这个钟能走到最后吗？", False, "61分钟"),
    (TIME, "第一段20分钟，第二段30分钟，都已结束。现在只给最后一段计时，最后一段时长还没确定，这个钟能走到最后吗？", None, ""),
]


class PhysicalOperations(unittest.TestCase):
    setUpClass = previous.OperationRequests.__dict__["setUpClass"]
    request = previous.OperationRequests.request
    play = previous.OperationRequests.play
    assert_fact = previous.OperationRequests.assert_fact
    assert_non_answer = previous.OperationRequests.assert_non_answer
    check = previous.OperationRequests.check
    model = None

    def test_physical_contracts(self):
        for route in (previous.http.CHAT, previous.http.KNOWLEDGE):
            for i, row in enumerate(CASES):
                with self.subTest(route=route, i=i):
                    self.check(route, *row)


class ModelPhysicalOperations(PhysicalOperations):
    model = Path(__file__).parent / "v5_models/field-router.json"


if __name__ == "__main__":
    unittest.main()
