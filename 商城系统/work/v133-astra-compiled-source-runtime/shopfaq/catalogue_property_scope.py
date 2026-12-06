"""Resolve explicit property and object references in buyer-supplied premises."""
from collections import Counter
import re

from catalogue_reviewed_terms import NEG, POS, normalized, expression
from catalogue_scoped_objects import Register
from semantic_measurement import UNIT_BY_NAME, UNITS, canonical


PREVIOUS = re.compile(r"^(?:(?:刚才|刚刚|之前|先前|前面|上面)(?:所)?(?:说|提及|提到|提|确认|核对)(?:过)?的)")
TAG = re.compile(r"([\u4e00-\u9fff]{2,16})[-_ ]?(?:[a-z]|[0-9]{1,3})",re.I)
LOCAL_CORRECTION = re.compile(r"改按|改成|改为|改用|改填|更正|重新确认|最终确定|现已确认")
UNRESOLVED = re.compile(r"撤回|作废|尚未|未定|待定|未确定|不确定|没(?:有)?(?:定|决定|确定|核实)|是否|要不要|拿不准")
HYPOTHETICAL = re.compile(r"假设|假如|如果|举例|仅作示例|据说|听说")
PRIVATE_BASIS = re.compile(r"店内|店里|门店|手写|内部|实测|验收单|维修单|现场")
CONJUNCTION = re.compile(r"(?:而|同时|并且|但(?:是)?|另外)(?=[\u4e00-\u9fff])")
AMBIGUOUS_TITLE = re.compile(r"并非|不是|而非|非(?=[\u4e00-\u9fff])|要不要|是否|假设|如果|举例|所谓|"
                             r"、|以及|或|与|和|另一|这两|两项|各自|分别|相比|差值|上限|下限")
NEGATED_FOCUS = re.compile(r"不(?:看|问|查|按|要|用|再)|别(?:看|查|问|按|用)|撤回|取消|作废|除外")


class ScopedRegister(Register):
    def reference(self,text):
        if len(self.objects)<2:return
        rest=PREVIOUS.sub("",text.strip())
        choices=[]
        for label in self.objects:
            tag=TAG.fullmatch(label)
            if not tag:continue
            for head in (label,tag[1]):
                if not rest.lower().startswith(head.lower()):continue
                tail=rest[len(head):]
                if not tail or not re.match(r"^(?:的|仅|只|原厂|官方|原配|标称|这|那|按)",tail):continue
                choices.append((len(head),label,tail.removeprefix("的")))
        if choices:
            longest=max(width for width,_,_ in choices)
            winners={(label,tail) for width,label,tail in choices if width==longest}
            if len(winners)==1:return winners.pop()

    def referent(self,text):
        original=super().referent(text)
        if original:return original
        explicit=self.reference(text)
        return explicit[0] if explicit else None


class PropertyHistory:
    def __init__(self,contracts,readings,rows):
        self.relations={}
        self.subjects={}
        self.dimensions={}
        self.axes={}
        self.titles={}
        names={r["id"]:normalized(r["label"]) for r in rows}
        frequencies=Counter(names.values())
        for c in contracts:
            key=c["relation"]
            u=UNIT_BY_NAME.get(canonical(c["unit"]))
            if u:self.dimensions.setdefault(UNITS[u][0],set()).add(key)
            reviewed=readings.get(c["fact_id"])
            if not reviewed:continue
            self.relations.setdefault(key,[]).append(reviewed.relation)
            self.subjects.setdefault(c["subject"],[]).append(reviewed.subject)
            title=names[c["fact_id"]]
            subject=normalized(c["reading"]["subject"]["source"])
            relation=normalized(c["reading"]["relation"]["source"])
            if frequencies[title]==1 and subject!=relation and subject in title and relation in title:
                self.titles.setdefault(key,{})[title]=c["subject"]
            for member in reviewed.members:
                self.axes.setdefault(member["axis"],set()).update(member["aliases"])
        self.axes={axis:re.compile(rf"(?:{NEG}|{POS}){expression(terms)}|{expression(terms)}(?:都|均)?(?:{NEG}|{POS})")
                   for axis,terms in self.axes.items()}

    def labels(self,text):
        text=normalized(text)
        return {key for key,patterns in self.relations.items() if any(p.search(text) for p in patterns)}

    def titled_subject(self,text,key,*,focus):
        text=normalized(text)
        matches=[(title,subject) for title,subject in self.titles.get(key,{}).items() if title in text]
        if len(matches)!=1:return
        title,subject=matches[0]
        if re.search(r"(?:非|并非|不是|而非|所谓)$",text.split(title,1)[0]):return
        remaining=text.replace(title,"",1)
        if (AMBIGUOUS_TITLE.search(remaining) or focus and NEGATED_FOCUS.search(remaining) or
                any(p.search(remaining) for p in self.relations[key])):return
        return subject

    def select(self,focus,context,owner=None):
        """Keep unbound history. Discard only premises independently tied to another relation."""
        target=self.labels(focus)
        if not target:
            units={UNITS[u][0] for term,u in UNIT_BY_NAME.items() if len(term)>1 and term in normalized(focus)}
            if len(units)==1:target=self.dimensions.get(next(iter(units)),set())
        if len(target)!=1:return context,False
        retained=[]
        target_key=next(iter(target))
        subjects=lambda t:{key for key,patterns in self.subjects.items() if any(p.search(normalized(t)) for p in patterns)}
        focus_title=self.titled_subject(focus,target_key,focus=True)
        clauses=[]
        for text in context:
            pieces=CONJUNCTION.split(text)
            labels=[self.labels(t) for t in pieces]
            if len(pieces)>1 and all(len(label)==1 for label in labels) and len(set.union(*labels))==len(labels):
                clauses.extend(pieces)
            else:clauses.append(text)
        for clause in clauses:
            fields=self.labels(clause)
            if len(fields)==1 and target_key not in fields:continue
            if fields!={target_key}:
                retained.append((clause,frozenset(),False))
                continue
            if focus_title:
                clause_title=self.titled_subject(clause,target_key,focus=False)
                if clause_title is not None and clause_title!=focus_title:continue
            text=normalized(clause)
            first=min(m.start() for pattern in self.relations[target_key] if (m:=pattern.search(text)))
            head=text[:first]
            if owner and head.startswith(normalized(owner)):head=head[len(normalized(owner)):]
            if head.endswith("的") and head!="的" and not subjects(head):
                # A separately possessed part is not an assembly condition on
                # the product. Only an attested signed condition, object name
                # or source designation may qualify a field in its place.
                if not any(p.search(head) for p in self.axes.values()) and not re.fullmatch(
                        r"(?:原厂|官方|厂商|厂家|资料|规格|标称|额定|产品表|规格表)+的",head):continue
            axes={k for k,p in self.axes.items() if p.search(normalized(clause))}
            if HYPOTHETICAL.search(clause):
                # An explicitly hypothetical premise cannot supply a condition.
                continue
            if LOCAL_CORRECTION.search(clause) and axes and not UNRESOLVED.search(clause):
                # Retire only earlier complete clauses about these same member
                # axes. Preserve compound, private and physical restrictions.
                retained=[(t,a,b) for t,a,b in retained if not (a and a<=axes and not PRIVATE_BASIS.search(t))]
            blocked=bool(UNRESOLVED.search(clause) or PRIVATE_BASIS.search(clause))
            if blocked and not axes and len(self.axes)==1:axes=set(self.axes)
            retained.append((clause,axes,blocked))
        return [t for t,_,_ in retained],any(b for _,_,b in retained)
