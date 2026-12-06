"""Loopback-only client for the offline evidence-applicability classifier."""
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
import json
import math
from urllib.parse import urlsplit


LABELS={"support","conflict","unknown","no_evidence"}
LIMIT=131072


def compact(data):
    return json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False)


def fingerprint(turns):
    return sha256(compact(turns).encode("utf-8")).hexdigest()


def unique_object(pairs):
    data=dict(pairs)
    if len(data)!=len(pairs):
        raise ValueError("Duplicate JSON member")
    return data


def checked_scores(data,ids):
    if type(data) is not dict or set(data)!={"scores"} or type(data["scores"]) is not list or len(data["scores"])!=len(ids):
        raise ValueError("Unexpected rank response")
    result={}
    for row in data["scores"]:
        if type(row) is not dict or set(row)!={"id","label","score"}:
            raise ValueError("Invalid score record")
        ref,label,score=row["id"],row["label"],row["score"]
        if (type(ref) is not str or ref not in ids or ref in result or type(label) is not str or label not in LABELS
                or type(score) not in (float,int) or not math.isfinite(score) or not 0<=score<=1):
            raise ValueError("Invalid score")
        result[ref]=dict(id=ref,label=label,score=score)
    if result.keys()!=set(ids):
        raise ValueError("Missing candidate")
    return [result[ref] for ref in ids]


class RankClient:
    def __init__(self,url,timeout=3.0):
        u=urlsplit(url)
        if (u.scheme!="http" or u.hostname!="127.0.0.1" or u.port is None or not 1<=u.port<=65535
                or u.username is not None or u.password is not None or u.path!="/rank" or u.query or u.fragment
                or not 0.05<=timeout<=30):
            raise ValueError("Expected http://127.0.0.1:PORT/rank and a bounded timeout")
        self.port=u.port
        self.timeout=timeout

    def rank(self,request):
        rows=request["candidates"]
        if not 1<=len(rows)<=64:
            return "input_limit",[]
        data=compact(request).encode("utf-8")
        if len(data)>LIMIT:
            return "input_limit",[]
        conn=HTTPConnection("127.0.0.1",self.port,timeout=self.timeout)
        try:
            conn.request("POST","/rank",body=data,headers={"Content-Type":"application/json","Accept":"application/json"})
            response=conn.getresponse()
            if response.status!=200:
                return "http_"+str(response.status),[]
            if response.getheader("Content-Type","").split(";")[0].strip().lower()!="application/json":
                return "content_type",[]
            raw=response.read(LIMIT+1)
            if len(raw)>LIMIT:
                return "output_limit",[]
            decoded=json.loads(raw.decode("utf-8"),object_pairs_hook=unique_object)
            return "ok",checked_scores(decoded,[r["id"] for r in rows])
        except TimeoutError:
            return "timeout",[]
        except (HTTPException,OSError):
            return "unavailable",[]
        except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
            return "invalid_output",[]
        finally:
            conn.close()
