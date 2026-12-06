"""Serve a frozen v2-m3 model and its learned residual via the local /rank contract."""
import argparse
from http.server import BaseHTTPRequestHandler,HTTPServer
import json
from pathlib import Path

import torch

from features import digest,encoder,model_files,pair
from fit import Ranker


def scorer(base,checkpoint,device,threshold):
    payload=torch.load(checkpoint,map_location='cpu',weights_only=True)
    config=payload['config']['model']
    if config['model']!=model_files(base):
        raise ValueError('Base weight manifest differs')
    rank=Ranker(payload['head']['residual.weight'].shape[-1]).eval()
    rank.load_state_dict(payload['head'])
    encode=encoder(base,device,config['length'])

    def rank_request(request):
        turns, candidates=request['turns'],request['candidates']
        if not 1<=len(turns)<=12 or any(not isinstance(t,str) or not 0<len(t)<=1200 for t in turns):
            raise ValueError('Invalid buyer turns')
        if not 1<=len(candidates)<=64 or len({c['id'] for c in candidates})!=len(candidates):
            raise ValueError('Invalid candidate list')
        for c in candidates:
            if not c['id'].startswith('PUBLIC/') or not 0<len(c['text'])<=1800:
                raise ValueError('Invalid public candidate')
        focus=request.get('focus')
        if focus is not None:
            t,a,b=focus
            if any(type(x) is not int for x in focus) or not 0<=t<len(turns) or not 0<=a<b<=len(turns[t]):
                raise ValueError('Invalid scope')
        items=[pair(turns,focus,c) for c in candidates]
        results=[]
        for start in range(0,len(items),8):
            measured=encode(items[start:start+8])
            raw=torch.tensor([s for s,_ in measured])
            features=torch.stack([f for _,f in measured])
            with torch.inference_mode():
                scores,probability,_=rank(raw,features)
            for c,p in zip(candidates[start:start+8],probability.tolist(),strict=True):
                results.append(dict(id=c['id'],label='support' if threshold is not None and p>=threshold else 'unknown',score=p))
        return {'scores':results}

    return rank_request


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',type=Path,required=True)
    p.add_argument('--checkpoint',type=Path,required=True)
    p.add_argument('--port',type=int,default=0)
    p.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    p.add_argument('--calibration',type=Path)
    p.add_argument('--threads',type=int,default=4)
    args=p.parse_args()
    torch.set_num_threads(args.threads)
    cutoff=None
    if args.calibration:
        receipt=json.loads(args.calibration.read_bytes())
        if receipt['checkpoint']!=digest(args.checkpoint) or receipt['accepted_negative'] or receipt['launch_mode']!='shadow':
            raise ValueError('Calibration did not qualify for shadow trial')
        cutoff=float(receipt['cutoff'])
        if not .8<=cutoff<=1.000001:
            raise ValueError('Invalid frozen confidence cutoff')
    rank=scorer(args.base,args.checkpoint,torch.device(args.device),cutoff)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path!='/rank':
                self.send_error(404)
                return
            try:
                size=int(self.headers.get('Content-Length',0))
                if not 0<size<=128*1024:
                    raise ValueError('Payload outside budget')
                payload=json.loads(self.rfile.read(size))
                answer=json.dumps(rank(payload),allow_nan=False).encode()
            except (IndexError,KeyError,TypeError,ValueError,AttributeError):
                self.send_error(400,'Invalid ranking request')
                return
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(answer)))
            self.end_headers()
            self.wfile.write(answer)

    with HTTPServer(('127.0.0.1',args.port),Handler) as listener:
        print(f'Local ranker http://127.0.0.1:{listener.server_port}/rank',flush=True)
        listener.serve_forever()

if __name__=='__main__':
    main()

