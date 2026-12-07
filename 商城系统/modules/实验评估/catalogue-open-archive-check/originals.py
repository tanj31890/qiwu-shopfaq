"""Reread only the five pinned manufacturer originals at the nominated physical cells."""
from collections import defaultdict
from fractions import Fraction
from html import unescape
from pathlib import Path
import re

def require(ok, why):
    if not ok:
        raise ValueError(why)

def one(matches, why):
    require(len(matches)==1, why)
    return matches[0]

def clean(s):return " ".join(s.split())
def cut(page,box):
    return page.crop(box).extract_text(x_tolerance=1) or ""

def check_original(path, rows):
    if path.suffix==".html":
        raw=path.read_text(encoding="utf8")
        output={}
        for r in rows:
            axes=r["axes"]
            if r["publisher"]=="sony":
                heading=axes["quantity_basis"].title()+" pixel number of camera"
                matches=re.findall(r"<dt\b[^>]*>\s*<b>\s*"+re.escape(heading)+r"\s*</b>\s*</dt>\s*<dd\b[^>]*>([^<]+)</dd>",raw,re.I)
                frag=one(matches,"Sony label/value adjacency")
                require(clean(frag)==r["printed_value"]=="Approx. "+r["normalized_value"]+" pixels","Sony value mismatch")
            else:
                table=one(re.findall(r"<h3>Chair</h3>(?:(?!<h3>).)*?(<table>.*?</table>)",raw,re.S),"APAC chair table")
                cell=one(re.findall(r"<tr>\s*<td>\s*Width Between Arms\s*</td>\s*<td>([^<]+)</td>",table,re.S),"Width Between Arms row")
                pieces=re.fullmatch(r"(\d+)mm to (\d+)mm \((\d+)mm to (\d+)mm including pivot\)",cell)
                require(pieces is not None,"Missing split ranges or pivot condition")
                start=3 if axes["config"]=="including_pivot" else 1
                require(r["normalized_value"]==f"{pieces[start]} to {pieces[start+1]}" and r["unit"]=="mm","APAC range")
                frag=cell.partition(" (")[2].removesuffix(")") if start==3 else cell.partition(" (")[0]
            output[r["ref"]]=dict(text=frag,locator=r["locator"])
        return output
    if rows[0]["publisher"]=="cisco":
        from pypdf import PdfReader
        page=clean(PdfReader(path).pages[7].extract_text(extraction_mode="layout"))
        before,storage=page.split("Nonoperating (storage and transportation)",1)
        operating=before.split("Environmental Operating",1)[1]
        blocks={"operating":operating,"storage_transport":storage.split("System",1)[0]}
        output={}
        for r in rows:
            axes=r["axes"];m=r["measure"];unit=r["unit"]
            if m in {"mass","dimensions"}:
                if m=="mass":
                    pattern=r"Weight ● Access point without mounting bracket or any other accessories:.*?\((\d+) g\)"
                    values=[r["normalized_value"]];require(unit=="g","weight unit")
                else:
                    pattern=r"Dimensions \(W x L x H\) ● Access point \(without mounting bracket\):.*?\(([\d.]+) x ([\d.]+) x ([\d.]+) mm\)"
                    values=r["normalized_value"].split(" × ");require(unit=="mm","dimension unit")
                cell=re.search(pattern,page);require(cell is not None and list(cell.groups())==values,"Cisco physical cell")
                frag=cell[0]
            else:
                block=blocks[axes["power_state"]]
                if m=="humidity":
                    pattern=r"Humidity: (\d+)% to (\d+)% \(noncondensing\)"
                    vals=r["normalized_value"].split(" to ");require(axes["noncondensing"] is True and unit=="%","humidity basis")
                elif m=="temperature":
                    pattern=r"Temperature: [^()]+\(([-\d]+)° to ([-\d]+)°C\)"
                    vals=r["normalized_value"].split(" to ");require(unit=="°C","temperature unit")
                else:
                    pattern=r"Maximum altitude: [\d,]+ ft \((\d+) m\) at (\d+)°C"
                    vals=[r["normalized_value"],axes["ambient_c"]];require(unit=="m" and axes["bound"]=="max","altitude basis")
                cell=re.search(pattern,block)
                require(cell is not None and list(cell.groups())==vals,"Cisco environmental cell/heading")
                frag=cell[0]
            output[r["ref"]]=dict(page=8,text=frag,locator=r["locator"])
        return output
    import pdfplumber
    year=rows[0]["axes"]["year"]; pnum=113 if year=="2022" else 195
    out={}
    with pdfplumber.open(path,pages=[pnum-1,pnum]) as doc:
        left,right=doc.pages
        require(left.page_number==pnum-1 and right.page_number==pnum,"PDF page numbering")
        footer=cut(right,(280,752,348,776))
        require(("April 2022" if year=="2022" else "October 2026") in clean(footer),"Printed edition footer")
        for r in rows:
            a=r["axes"];stool=r["product"].endswith("-stool")
            if a.get("location")=="diagram":
                box=(129,418,229,444); text=clean(cut(left,box))
                require(text=='Width between Arms 16"W to 20"W: Adjustable' and r["normalized_value"]=="16 to 20","Diagram bracket")
                out[r["ref"]]=dict(page=pnum-1,box=list(box),text=text,locator=r["locator"]);continue
            by=250 if stool else 165
            label=cut(left,(45,by,118,by+44))
            require(("Stool\nArms" if stool else "Chair\nArms") in label,"Wrong left-page row")
            if r["measure"]=="separation": x1,x2=55,110;words=["Width","Between","Adjustable","Arms"]
            elif a["relative_to"]=="floor":x1,x2=171,213;words=["Arm","to","Floor"]
            else:x1,x2=214,255;words=["Arm","Height","from","Seat"]
            heading=cut(right,(x1,104,x2,151))
            require(all(w in heading for w in words),"Wrong right-page column")
            box=(x1,267 if stool else 187,x2,297 if stool else 213)
            original=cut(right,box)
            text=re.sub(r"\(cid:(4|188)\)","/",original)
            ranges=re.search(r'(\d+(?:/\d+)?)"\s*to\s*(\d+(?:/\d+)?)"',text)
            require(ranges is not None,"No pair of printed inch endpoints")
            def inches(token):
                if "/" not in token:return Fraction(token)
                # The PDF uses a smaller raised numerator and a custom slash glyph.
                m=re.fullmatch(r"(\d+)([13])/([24])",token);require(m is not None,"Unknown mixed fraction")
                return Fraction(m[1])+Fraction(int(m[2]),int(m[3]))
            require([inches(i) for i in ranges.groups()]==list(map(Fraction,r["normalized_value"].split(" to ")))
                    and r["unit"]=="in","Wrong chair/stool dimension cell")
            def rendered(token):
                if "/" not in token:return token+'"'
                m=re.fullmatch(r"(\d+)([13])/([24])",token)
                return m[1]+{"1/2":"½","1/4":"¼","3/4":"¾"}[m[2]+"/"+m[3]]+'"'
            frag=" to ".join(rendered(t) for t in ranges.groups())
            out[r["ref"]]=dict(page=pnum,box=list(box),row_label="Stool—Arms" if stool else "Chair—Arms",
                                 row_page=pnum-1,column=" ".join(words),text=frag,locator=r["locator"])
    return out
