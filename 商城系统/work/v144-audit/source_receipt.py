"""Check all nine referenced values in the original archived manufacturer documents."""
from html import unescape
import json
import re
from pypdf import PdfReader
from freeze144 import HERE,SITE,digest


def verify():
    manifest=json.loads((HERE/'manifest.json').read_bytes())
    facts=manifest['facts']
    folder=SITE/'catalogue-installed'
    source=folder/'v118-manufacturer-reviewed/raw/canon-eos-r50-specifications.pdf'
    pdf=PdfReader(source)
    pages={n:' '.join(pdf.pages[n-1].extract_text().split()) for n in [1,15]}
    receipts={}
    for ref,f in facts.items():
        if f['source_record']=='canon-eos-r50':
            path=source
            if 'pixels' in ref:
                label='Effective Pixels' if 'effective' in ref else 'Total Pixels'
                verified=(label+' '+f['value']) in pages[1]
                locator='PDF p.1 / '+label
            else:
                weight=pages[15].split('Weight',1)[-1]
                sections=weight.split('Body only',1)
                section=sections[1] if '-body-only-' in ref else sections[0].split('battery and card)',1)[1]
                colour='Black' if '-black' in ref else 'White'
                verified=bool(re.search(colour+r' Approx\. [\d.]+ lbs\.? Approx\. '+re.escape(f['value'].split()[-2])+r' g',section))
                locator='PDF p.15 / '+('Body only' if '-body-only-' in ref else 'battery and card')+' / '+colour
        else:
            path=folder/'raw'/(f['source_record']+'.html')
            rows=re.findall(r'<tr\b[^>]*>(.*?)</tr>',path.read_text(encoding='utf8'),re.S)
            cells=[[unescape(re.sub(r'<[^>]+>','',t)).strip() for t in re.findall(r'<td\b[^>]*>(.*?)</td>',r,re.S)] for r in rows]
            field={'print_speed':'Black Print Speed','paper_input_capacity':'Standard Paper Input Capacity','output_capacity':'Output Paper Capacity'}[f['field']]
            verified=any(len(c)==2 and field in c[0] and c[1]==f['value'] for c in cells)
            locator='HTML product specification table / '+field
        actual=digest(path.read_bytes())
        assert actual==f['source_sha256'] and verified,(ref,locator)
        receipts[ref]=dict(file=path.relative_to(SITE).as_posix(),sha256=actual,verified=True,locator=locator,value=f['value'],unit=f['unit'])
    return receipts


if __name__=='__main__':
    print(json.dumps(verify(),ensure_ascii=False,indent=2))
