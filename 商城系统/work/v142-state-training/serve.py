"""Serve learned product state proposals on loopback; the ShopFAQ bridge verifies them."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path

import torch

from fit import hash_file
from state_net import batch,initialize,pointer


def build_rank(base,checkpoint,device,minimum,margin):
    device=torch.device(device)
    saved=torch.load(checkpoint,map_location='cpu',weights_only=True)
    if saved['task']!='evidence':
        raise ValueError('The state service needs a product-evidence checkpoint')
    expected=json.loads((base/'model-manifest.json').read_bytes())
    if saved['base']!=expected or any(Path(name).name!=name or hash_file(base/name)!=digest for name,digest in expected['files'].items()):
        raise ValueError('Base model differs')
    model,tokenizer=initialize(base,0,device)
    model.load_state_dict(saved['model'])
    model.eval()

    def state(payload):
        turns,focus,candidates=(payload[k] for k in ('turns','focus','candidates'))
        if not 1<=len(turns)<=12 or any(not isinstance(t,str) or not 0<len(t)<=1200 for t in turns):
            raise ValueError('Invalid turns')
        t,a,b=focus
        if not all(type(x) is int for x in focus) or not 0<=t<len(turns) or not 0<=a<b<=len(turns[t]):
            raise ValueError('Invalid focus')
        if not 1<=len(candidates)<=64 or len({c['id'] for c in candidates})!=len(candidates):
            raise ValueError('Invalid candidates')
        if any(not c['id'].startswith('PUBLIC/') or not c['sku'] or not 0<len(c['text'])<=1800 for c in candidates):
            raise ValueError('Invalid card')
        results=[]
        with torch.inference_mode():
            for start in range(0,len(candidates),8):
                rows=[dict(turns=turns,focus=focus,card=c['text'],history=True) for c in candidates[start:start+8]]
                features,legal,mapping=batch(tokenizer,rows,saved['length'],device)
                logits,spans=model(features,legal,'evidence')
                scores=logits.float().softmax(-1).cpu()
                for i,details in enumerate(scores.tolist()):
                    results.append((details,i+start,{k:v[i].float().cpu() for k,v in spans.items()},mapping[i]))
        results.sort(key=lambda r:r[0][0],reverse=True)
        decision,index,spans,positions=results[0]
        if decision[0]<minimum or decision[0]<max(decision[1:]) or (len(results)>1 and decision[0]-results[1][0][0]<margin):
            return None
        card=candidates[index]
        owner=pointer(spans['owner'],positions)
        field=pointer(spans['field'],positions)
        if not owner or not field:
            return None
        conditions=[]
        raw=next((line[3:] for line in card['text'].splitlines() if line.startswith('条件 ')),None)
        if raw is None:
            return None
        if raw!='无':
            anchor=pointer(spans['condition'],positions)
            if not anchor or ' | ' in raw or '=' not in raw:
                return None
            axis,value=raw.split('=',1)
            conditions.append(dict(axis=axis,value=value,span=anchor))
        return dict(scope='public',sku=card['sku'],candidate_id=card['id'],owner=owner,field=field,conditions=conditions)
    return state


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',type=Path,required=True)
    p.add_argument('--checkpoint',type=Path,required=True)
    p.add_argument('--port',type=int,default=0)
    p.add_argument('--device',choices=['cpu','cuda'],default='cpu')
    p.add_argument('--minimum',type=float,default=.75)
    p.add_argument('--margin',type=float,default=.10)
    args=p.parse_args()
    if not .5<=args.minimum<=1 or not 0<=args.margin<=1:
        p.error('Invalid proposal thresholds')
    state=build_rank(args.base,args.checkpoint,args.device,args.minimum,args.margin)
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path!='/state':
                self.send_error(404)
                return
            try:
                size=int(self.headers.get('Content-Length',0))
                if not 0<size<=128*1024:
                    raise ValueError('Invalid content length')
                content=json.loads(self.rfile.read(size))
                result=json.dumps({'state':state(content)},allow_nan=False).encode()
            except (ValueError,KeyError,TypeError,IndexError,AttributeError):
                self.send_error(400,'Invalid state request')
                return
            self.send_response(200)
            self.send_header('Content-type','application/json')
            self.send_header('Content-Length',str(len(result)))
            self.end_headers()
            self.wfile.write(result)
    with HTTPServer(('127.0.0.1',args.port),Handler) as server:
        print(f'Local state http://127.0.0.1:{server.server_port}/state',flush=True)
        server.serve_forever()

if __name__=='__main__':
    main()

