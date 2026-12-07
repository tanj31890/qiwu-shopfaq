"""Create a novel paired direct-question and long-follow-up grading panel."""

import json
from hashlib import sha256
from pathlib import Path
from build_unseen import build, wire


PRODUCTS=(
    ("枣萤糙米小圆饼","芝香试装","标签配料:糙米和芝麻,可能含有提示:可能含乳,每包净重:42g","我抄配料表，原材料那栏印着什么？",0),
    ("客雁灯塔拼搭包","灯座盒装","电池规格:一节五号电池,标签适用年龄:六岁以上,单包塔片数:17片","为它备电源要几节几号？",0),
    ("丛稷扣式腕饰","编带扣合","标示主体材质:皮革与合金,腕围上限:210mm,吊坠厚度:4mm","手腕粗，拉到头还能围多大？",1),
    ("绒汀画页防尘袋","横向插入","内腔可用长:320mm,袋壳外长:354mm,标示主体材质:聚酯膜","稿纸能塞多深，封边不计入。",0),
    ("钩屿凉台折杆","收起挂放","折起总厚:48mm,底扣孔中心距:36mm,伸展宽度:64cm","折起来以后整件多厚？",0),
    ("苇藻茶点分装筒","外盒包装","每盒袋数:8袋,每袋净重:18g,每袋小点数:5个","只拆一小袋，标的净重是多少克？",1),
    ("巴屿推拉散热片","贴墙平置","外罩突出量:65mm,挂钩孔距:71mm,槽道工作宽:12mm","装好后从墙面到正前边伸出去多少？",0),
    ("萍午室内铲土托","手柄锁紧","托盘内高:28mm,底脚前宽:90mm,托杆净长:17cm","从盘底往上，内部高度多高？",0),
    ("疏泉小窗滤片","竖直扣合","适配框规格:四角凸扣,滤窗净宽:22mm,框体外宽:29mm","中间过滤窗口的净宽是多少？",1),
    ("晴鞍脚踏车掌罩","松紧套入","佩戴方式:拉绳绕跟,主体最大宽:92mm,单只重量:70g","厂家标签的佩戴方式怎么写？",0),
    ("坪鹭涂层洁布套","平展开扣","标签面料:锦纶和棉,外宽:17cm,收起总厚:25mm","横向从左到右整个有多宽？",1),
    ("沄页压盘搁垫","低位靠背","每套垫圈:3枚,外深:38cm,外高:23cm","靠背往前一直到前沿，前后要多少空间？",1),
)


def main(out):
    seed=build(PRODUCTS,{},sku_base=970)
    original=json.loads(seed["public.json"])
    labels=json.loads(seed["labels.json"])
    rows=list(original)
    for case in original:
        id=case["id"]+"-memory"
        prelude=case["turns"][:-1]
        query=case["turns"][-1]
        turns=[*prelude,"刚才问的是："+query,"颜色晚点再看。","运费我之后再看。",
               "好。","我记一下。","谢谢。","刚才那项能确认吗？"]
        rows.append(dict(case,id=id,turns=turns))
        labels[id]=labels[case["id"]]
    files={"public.json":wire(rows),"labels.json":wire(labels)}
    out.mkdir(parents=True,exist_ok=False)
    for name,data in files.items(): (out/name).write_bytes(data)
    (out/"seal.json").write_bytes(wire({name:sha256(data).hexdigest() for name,data in files.items()}))


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    main(p.parse_args().output)
