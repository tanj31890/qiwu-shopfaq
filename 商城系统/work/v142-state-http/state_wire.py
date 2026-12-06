"""Strict, local-only transport for an evidence-backed dialogue state proposal."""
from http.client import HTTPConnection, HTTPException
import json
from urllib.parse import urlsplit


def span(value,turns):
    return (isinstance(value,list) and len(value)==3 and all(type(i) is int for i in value)
            and 0<=value[0]<len(turns) and 0<=value[1]<value[2]<=len(turns[value[0]]))


def unique(pairs):
    value=dict(pairs)
    if len(value)!=len(pairs):raise ValueError("Repeated member")
    return value


def validated(response,request):
    if not isinstance(response,dict) or set(response)!={"state"}:raise ValueError("Unexpected response")
    state=response["state"]
    if state is None:return None
    if (not isinstance(state,dict) or set(state)!={"scope","sku","candidate_id","owner","field","conditions"}
            or state["scope"]!="public" or (state["candidate_id"],state["sku"]) not in
            {(c["id"],c["sku"]) for c in request["candidates"]}):raise ValueError("Invalid public state")
    turns=request["turns"]
    if not span(state["owner"],turns) or not span(state["field"],turns):raise ValueError("Invalid user span")
    cond=state["conditions"]
    if (not isinstance(cond,list) or len(cond)>8 or any(not isinstance(c,dict) or set(c)!={"axis","value","span"}
           or any(not isinstance(c[k],str) or not 1<=len(c[k])<=120 for k in ("axis","value"))
           or not span(c["span"],turns) for c in cond) or len({c["axis"] for c in cond})!=len(cond)):
        raise ValueError("Invalid conditions")
    return state


class StateClient:
    def __init__(self,url,timeout):
        u=urlsplit(url)
        if (u.scheme!="http" or u.hostname!="127.0.0.1" or not u.port or u.username is not None or u.password is not None
                or u.path!="/state" or u.query or u.fragment or not 0.05<=timeout<=30):raise ValueError("Expected loopback /state")
        self.port,self.timeout=u.port,timeout

    def __call__(self,request):
        blob=json.dumps(request,ensure_ascii=False).encode()
        if len(blob)>131072:return "limit",None
        conn=HTTPConnection("127.0.0.1",self.port,timeout=self.timeout)
        try:
            conn.request("POST","/state",body=blob,headers={"Content-Type":"application/json"})
            r=conn.getresponse()
            if r.status!=200 or r.getheader("Content-Type","").split(";")[0].strip()!="application/json":return "http_error",None
            raw=r.read(16385)
            if len(raw)>16384:return "limit",None
            state=validated(json.loads(raw.decode(),object_pairs_hook=unique),request)
            return ("proposed" if state else "abstain"),state
        except (HTTPException,OSError,ValueError,UnicodeError,TypeError,RecursionError):return "invalid_or_unavailable",None
        finally:conn.close()
