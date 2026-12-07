"""Track buyer-owned axes of a published camera-body mass matrix."""
import re
from catalogue_pdf_specs import ASSEMBLED,BARE_BODY,COLOR,COLORS
from ground_state import CLAUSE

MASS=re.compile(r'机身重|机身.{0,8}多重|裸机重|称重|计重|称量|重量|多少克|几克|多重|多沉|\bweight\b|\bgrams?\b',re.I)
BARE=re.compile(r'(?:空|净|裸)机身|(?:取出|去掉|取下|移除|卸下|不装|不含|不带)(?:了|原装|原厂)?电池(?:以及|和|与|及|、|还有)(?:存储|储存|记忆|内存|sd)?卡',re.I)
WITH=re.compile(r'(?:包含|包括|连同|带上|含|装上|装入|装有|带)(?:着|原装|原厂)?电池(?:以及|和|与|及|、)(?:存储|储存|记忆|内存|sd)?卡',re.I)
PICK=re.compile(r'确认|确定|选定|选择|选|定下|最终|已(?:经)?定|就按|改为|改成|按|以.{0,6}为准')
UNSET=re.compile(r'收回|作废|撤回|撤销|取消|不再沿用|别再按|先不按|没(?:有)?(?:选|定|确认)|未(?:选|定|确认)|待定|拿不准|不确定|尚未确定|先别定')
HYP=re.compile(r'如果|假设|假如|要是|比如|举例|听说|别人|同事说|据说|可能|或者|二选一')
OTHER=re.compile(r'实称|称出来|实测|实际|手上|手里|眼前|到货|私改|第三方|改装|含镜头|装上镜头|电池手柄|滤镜')
NOT_BODY_MASS=re.compile(r'外箱|包装|整套|整箱|整包|运输|邮寄|装箱|镜头盖|镜头(?:自身|本身|重量|有多重)|镜片|电池本身|单块电池|电池的重量|(?:相差|轻|重|差)多少克|加起来|总计')
COLOR_AXIS=re.compile(r'颜色|配色|色款|色号|外观色')
CONFIG_AXIS=re.compile(r'配置|计重口径|称重口径|称量口径|计入的配件|称重方式')
NEG=re.compile(r'不是|并非|不选|免选|不要|别算|并不')
UNPUBLISHED_COLOR=re.compile(r'(?:红|蓝|粉|绿|紫|银|金|棕|灰|黄|橙|彩|其他|其它)色')
DECLARATION=re.compile(r'我|的|这个|这项|这个|称重|称量|计重|之前|原来|刚才|已经|还|尚|但|暂时|目前|现在|最终|只|按|称|选了?|确认|过|是|了|[。\s]')


def axis_declaration(text):
    """Allow uncertainty on a named matrix axis only inside complete buyer declarations."""
    for m in CLAUSE.finditer(text):
        phrase=m[0]
        tokens=(COLOR_AXIS,CONFIG_AXIS,BARE,WITH,BARE_BODY,ASSEMBLED,COLOR,UNPUBLISHED_COLOR)
        if not any(rx.search(phrase) for rx in tokens):return False
        for rx in (*tokens,UNSET,PICK):phrase=rx.sub('',phrase)
        if DECLARATION.sub('',phrase):return False
    return True


def read(turns):
    state={}
    for turn in turns:
        tentative=bool(HYP.search(turn))
        for m in CLAUSE.finditer(turn):
            s=m[0]
            colors={k for v in COLOR.finditer(s) for k,cn in COLORS.items()
                    if v[0].casefold()==k or v[0].startswith(cn[0])}
            bare=[x.span() for rx in (BARE,BARE_BODY) for x in rx.finditer(s)]
            supplied=[x.span() for rx in (WITH,ASSEMBLED) for x in rx.finditer(s)]
            body=bool(bare)
            assembled=any(not any(a<=l and r<=b for a,b in bare) for l,r in supplied)
            values={'exterior_color':colors,'configuration':{k for k,v in
                    (('body_only',body),('including_battery_and_card',assembled)) if v}}
            if UNPUBLISHED_COLOR.search(s):
                state.pop('exterior_color',None)
                values['exterior_color']=set()
            if UNSET.search(s):
                axes={k for k,v in values.items() if v}
                if COLOR_AXIS.search(s):axes.add('exterior_color')
                if CONFIG_AXIS.search(s):axes.add('configuration')
                for k in axes or {'exterior_color','configuration'}:state.pop(k,None)
                continue
            for k,v in values.items():
                if not v:continue
                if len(v)>1 or tentative or NEG.search(s):
                    state.pop(k,None)
                elif k=='configuration' or PICK.search(s) or COLOR.fullmatch(s.strip()):
                    state[k]=next(iter(v))
                elif state.get(k) not in v:
                    state.pop(k,None)
    return state


def natural_reply(text):
    if HYP.search(text) or UNSET.search(text) or NEG.search(text) or OTHER.search(text) or '?' in text or '？' in text:return False
    # Do not turn a later unrelated question or a change of product into a continuation.
    if not (PICK.search(text) or COLOR.fullmatch(text.strip('。 ')) or BARE.fullmatch(text.strip('。 ')) or WITH.fullmatch(text.strip('。 '))):return False
    residue=BARE.sub('',BARE_BODY.sub('',WITH.sub('',ASSEMBLED.sub('',COLOR.sub('',text)))))
    return not re.sub(r'最终|最后|现在|本次|这次|已经|仍然|继续|仍|只|我|就|已|用|按|计重|称重|口径|配置|机身|颜色|配色|这一项|那一项|的|是|为|以|确认|确定|选择|选定|选|算|及|和|与|[，,。:：\s]','',residue)
