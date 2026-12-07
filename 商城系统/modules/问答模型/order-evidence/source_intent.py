"""Interpret a buyer's explicit instruction about the source of public evidence."""

import re

NAME=re.compile(r"《([^《》]{1,80})》")
QUOTED=re.compile(r'“[^”]*”|「[^」]*」|『[^』]*』|‘[^’]*’|"[^"]*"')
ENDS=re.compile(r"[，,；;。！？!?：:…]+")
AFFIRM=re.compile(r"(?:按(?:照)?|以|照(?:着)?|根据|依据|参照|采用|选(?:择)?|认|用|查|只用|仅用|改用|换用|换成|"
                  r"改成|锁定|照着|切到|切换到|指定(?:的是)?|拿|只凭|凭|引用)\s*$")
NEGATE=re.compile(r"(?:不(?:要|想|愿|准备|必|能|再)?|没(?:有)?|别(?:再)?|勿|拒绝|排除|跳过|先不|暂不|不用|不看|不采用|不接受|去掉|撤掉)"
                  r"(?:\s|按|照|参考|引用|参照|用|查|看|采用|以|为|据|只|仅|再|继续|选择){0,8}$|划掉\s*$")
REJECT_SUFFIX=re.compile(r"^\s*(?:那份|这份)?(?:先不(?:用|看|查)|不(?:要|用|看|查|适合|适用)|别(?:用|看|按)|先排除|排除|跳过|作废|先放一放)")
REPORTED=re.compile(r"(?:客服|售后|服务人员|店员|店家|卖家|厂家|朋友|同事|同学|别人|说明|记录|页面|群里|备注).{0,9}(?:说|建议|写|提|称|要求|让我|标|转述)|"
                    r"(?:听说|听人说|有人说|有人建议|文里写|只是转述)")
IF_OR_DOUBT=re.compile(r"如果|要是|假设|万一|也许|可能|我不确定|不清楚|到底|是不是|究竟|哪个|哪份|待定|先等等")
ALTERNATIVE=re.compile(r"还是\s*(?:按|用|照|以)?\s*《|或者|抑或|二选一|任一份|两份都行|哪个都行|和\s*《|或\s*《")
ALL=re.compile(r"核对全部(?:适用)?来源|不指定来源|不限来源|取消(?:指定)?来源|"
               r"(?:所有|全部|各份|每份)(?:适用|现行|有效)?(?:资料|来源|原件).{0,9}(?:一起|都|核对|比对|对照|查|对一遍)|"
               r"(?:不要|不再|解除|取消|撤销)(?:只看|只按|指定|限定)?(?:某一份|单一)?(?:资料来源|资料限制|来源限制)|"
               r"(?:恢复|改为|改查|改成|重新)(?:核对|查|对照|看)?(?:全量|全部|所有)(?:适用|有效|现行)?(?:资料|来源|原件)")
REVOKE_ALL=re.compile(r"(?:别|先不要|先不|暂时不|暂不|不想|不打算|不要|不用|不需要|不能)\s*$")
AFFIRM_SUFFIX=re.compile(r"^\s*(?:为准|作准|优先|作为(?:唯一)?依据|这份(?:就行|为准))")
SPEAKER_RESET=re.compile(r"(?:我(?:自己)?(?:要|想|决定|还是|改用|改按|改成|选择)|咱们(?:现在)?|我这(?:次|边)|"
                         r"(?:但|不过|其实)?\s*(?:现在|此刻)(?:请|我们|我)?|请(?:改用|按|以)|改(?:用|按|成)|"
                         r"我(?:不知道|不清楚|得先确认|没这个要求))")
RECAP=re.compile(r"(?:此前|之前|以前|当时|上回|昨天|刚才|原来|原先|本来|起初|第一眼).{0,14}(?:按|看|用|查|照)")
TENTATIVE=re.compile(r"刚(?:准备|要|想|打算)|本(?:想|打算)|原本打算|正想|差点|要不考虑")
RELATIVE=re.compile(r"(?:换|改(?:用|看|查|按)|换用)(?:成|到|用)?(?:另|别的|其他)(?:一?份|一?本|一?套)?"
                    r"(?:说明|原件|资料|文档|来源|手册)|(?:另|另外)一份(?:资料|原件|说明).{0,9}(?:更|优先|为准)")
REFER=re.compile(r"(?:请|就|麻烦|还是|你|只)?(?:按|照|依|用|以)\s*(?:它|这(?:一)?[份张本]|那(?:一)?[份张本]|此份|上面这份)")
RESET=re.compile(r"^(?:算了|不对|先等等|等等|先别(?:定|锁定)|撤回(?:刚才)?|当我没选|我(?:改主意|收回))")
UNDO=re.compile(r"(?:收回|撤(?:销|回|掉)|取消|清掉|解除|去掉).{0,19}(?:限制|选的来源|要求|只看一份|指定)|"
                r"(?:不(?:用|再)锁|别锁|不要限定|不圈|不限定).{0,10}(?:来源|资料|一份)|"
                r"(?:解除|撤销)单份查询|(?:解除|取消)(?:当前|资料)?限定|(?:回到|恢复).{0,6}全资料(?:范围|查询)|别当边界|"
                r"单份勾选去掉|调回全选|范围放开到全部|取消.{0,12}(?:点选|选择)|不(?:要|想)把查询固定|"
                r"取消(?:单份|单一)限定|不(?:要|再)保留.{0,8}限定|(?:重置|恢复).{0,5}(?:全部|所有)(?:有效|现行|可用)?(?:文件|原件|资料|来源)|"
                r"锁定取消|全量资料范围(?:确认|恢复)|(?:现在|明确|请)?(?:要)?恢复(?:查询|核对|查|参考)?(?:全部|所有|全量)(?:有效|现行|可用)?(?:文件|原件|资料|来源)")
UNIVERSAL=re.compile(r"(?:所有|全部|各份|每份).{0,5}(?:资料|说明|来源|原件|出处|能用的).{0,15}(?:用|查|看|核|算|参考|一起|对)|"
                     r"(?:现行|可用|有效)资料.{0,9}(?:都|一起|翻一遍|所有).{0,8}(?:用|查|看|核对|说法|翻|参考)|"
                     r"(?:现行|可用|有效)的?资料都(?:可|能|查|用|看|核|翻)|跨现行资料一起|"
                     r"翻遍现行资料|全库(?:可用的)?原件都查|所有现行文件(?:一起)?查")
VERIFY_CHOICE=re.compile(r"(?:不知道|不清楚|还没(?:定|确认)|帮我确定|先(?:确认|比较)|待确认|还在对|还得确认|记不起).{0,15}"
                         r"(?:哪份|哪一本|哪个版本|替代|另一份|版本|批次|用哪|该拿|怎么选)|"
                         r"(?:哪份|哪个版本|哪一本).{0,7}(?:该|为准|适用|合适|拿来)")
UNVERIFIED=re.compile(r"先确定资料|当我没选|还在对|还(?:得|要)先弄清|还不知道.{0,18}(?:版本|哪一版|型号|哪种)|"
                      r"能先帮我(?:认一下|找|确定).{0,10}(?:该用|可用|适用|文件|资料)|可能是另一(?:种|款)|"
                      r"怀疑.{0,12}(?:另一|装法|是翻门)|先别确定(?:来源|资料)|请先确认(?:文件|适用资料|文档|来源)")
WHICH_SOURCE=re.compile(r"(?:按|用|选|采用|对照|核对)(?:的|才|该|可以|适用的)?\s*哪(?:一)?[份张本]")
SOURCE_POINTER=re.compile(r"资料|原件|来源|文件|版本|版号|顺序|先后|后发|前发|画册|那[份张本]|另(?:一)?[份张本]|这[份张本]|相册|这(?:两|几)[份张本]")
HESITATION=re.compile(r"没(?:有)?想好|没(?:有)?(?:写|标)?文件名|记不(?:得|清)|不确定|先别(?:确)?定|还要(?:翻|找|确定|核对)|也可能|拿不定|没(?:定|选|决定|核实)|版本不明|待定")


def clauses(text):
    closed=[]
    for pattern in (NAME,QUOTED):
        closed.extend((m.start(),m.end()) for m in pattern.finditer(text))
    start=0
    parts=[]
    for m in ENDS.finditer(text):
        if any(a<=m.start()<b for a,b in closed):
            continue
        if part:=text[start:m.start()].strip():
            parts.append(part)
        start=m.end()
    if part:=text[start:].strip():
        parts.append(part)
    return parts


def action(text):
    """Return keep, select, all or clarify, plus a name only after affirmative selection."""
    if text.strip(" 。！!")=="请选择资料来源":
        return "clarify",None
    positive=set()
    negative=set()
    all_sources=False
    uncertain=False
    reported=False
    anchors=set()
    has_evidence_reference=bool(NAME.search(text) or SOURCE_POINTER.search(text))
    previous_clause=""
    for clause in clauses(text):
        if re.match(r"^(?:我只是|只是|仅仅|刚才只是)(?:在)?(?:引用|转述|提到|举例)",clause):
            continue
        quotes=[(m.start(),m.end()) for m in QUOTED.finditer(clause)]
        visible=[m for m in NAME.finditer(clause) if not any(a<=m.start()<b for a,b in quotes)]
        report=REPORTED.search(clause)
        if report or reported or RECAP.search(clause):
            switch=SPEAKER_RESET.search(clause,report.end() if report else 0)
            if not switch:
                # A reporting lead-in can end with a comma before the quotation.
                reported=bool(report and not visible and not quotes)
                continue
            reported=False
            clause=clause[switch.start():]
            quotes=[(m.start(),m.end()) for m in QUOTED.finditer(clause)]
            visible=[m for m in NAME.finditer(clause) if not any(a<=m.start()<b for a,b in quotes)]
        public_instruction=NAME.sub("",QUOTED.sub("",clause))
        if has_evidence_reference and (WHICH_SOURCE.search(public_instruction) or (
                HESITATION.search(public_instruction) and (
                    SOURCE_POINTER.search(public_instruction) or SOURCE_POINTER.search(previous_clause)))):
            positive.clear()
            uncertain=True
        previous_clause=public_instruction
        if (RESET.search(clause) or UNVERIFIED.search(clause)) and (positive or anchors or visible):
            positive.clear()
            uncertain=True
        for m in (*UNDO.finditer(clause),*UNIVERSAL.finditer(clause)):
            before=clause[:m.start()]
            if (not any(a<=m.start()<b for a,b in quotes)
                    and not REVOKE_ALL.search(before) and not IF_OR_DOUBT.search(before)):
                all_sources=True
                if UNDO.fullmatch(m[0]):
                    positive.clear()
                    uncertain=False
        if (visible or anchors) and VERIFY_CHOICE.search(clause):
            uncertain=True
        for m in ALL.finditer(clause):
            before=clause[:m.start()]
            if (not any(a<=m.start()<b for a,b in quotes)
                    and not REVOKE_ALL.search(before) and not IF_OR_DOUBT.search(before)):
                all_sources=True
        if not visible and RELATIVE.search(clause):
            uncertain=True
        if visible:
            anchors={m[1] for m in visible}
        elif len(anchors)==1 and REFER.search(clause) and not IF_OR_DOUBT.search(clause):
            positive.update(anchors)
            uncertain=False
        alternatives=bool(visible and (
              re.match(r"^(?:或者|或是|要么|也可以|也能|也可按)",clause)
              or (len(visible)>1 and ALTERNATIVE.search(clause[visible[0].end():])
                  and (AFFIRM.search(clause[:visible[0].start()]) or IF_OR_DOUBT.search(clause)))))
        if alternatives:
            uncertain=True
        pos=0
        for match in visible:
            prefix=clause[pos:match.start()]
            tail=clause[match.end():]
            pos=match.end()
            if NEGATE.search(prefix) or REJECT_SUFFIX.search(tail):
                negative.add(match[1])
            elif AFFIRM.search(prefix) or AFFIRM_SUFFIX.search(tail):
                if IF_OR_DOUBT.search(prefix) or TENTATIVE.search(prefix):
                    uncertain=True
                else:
                    positive.add(match[1])
                    if not alternatives and re.search(r"(?:改用|改按|换成|切到|切换到)",prefix):
                        positive={match[1]}
                        uncertain=False
                        all_sources=False
    if uncertain or len(positive)>1 or positive&negative or (all_sources and (positive or negative)):
        return "clarify",None
    if all_sources:
        return "all",None
    if positive:
        return "select",next(iter(positive))
    if negative:
        return "clarify",None
    return "keep",None
