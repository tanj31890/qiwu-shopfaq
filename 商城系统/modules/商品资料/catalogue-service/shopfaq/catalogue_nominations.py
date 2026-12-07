"""Read local nominations for an immutable catalogue and exact buyer spans."""
import re
from pathlib import Path
from catalogue_field_contracts import read
from public_scope_shadow import compact, fingerprint


class NominationReplay:
    def __init__(self,path,catalogue):
        path=Path(path)
        if path.stat().st_size>16*1024*1024:raise ValueError("Public nomination replay too large")
        data=read(path.read_bytes())
        if (not isinstance(data,dict) or set(data)!={"schema_version","catalog_version","entries"} or
                type(data["schema_version"]) is not int or data["schema_version"]!=1 or
                data["catalog_version"]!=catalogue.version or not isinstance(data["entries"],list)):
            raise ValueError("Public nomination snapshot mismatch")
        self.index={}
        self.by_turn={}
        for entry in data["entries"]:
            if not isinstance(entry,dict) or set(entry)!={"turns_sha256","start","end","refs"}:
                raise ValueError("Invalid public nomination entry")
            digest,a,b,refs=(entry[k] for k in ("turns_sha256","start","end","refs"))
            if (not isinstance(digest,str) or not re.fullmatch("[0-9a-f]{64}",digest) or
                    type(a) is not int or type(b) is not int or not 0<=a<b<=1200 or
                    not isinstance(refs,list) or len(refs)>8 or
                    any(not isinstance(r,str) or not r.startswith("PUBLIC/") or r[7:] not in catalogue.docs for r in refs) or
                    len(set(refs))!=len(refs) or (digest,a,b) in self.index):
                raise ValueError("Invalid public nomination bounds or references")
            self.index[digest,a,b]=tuple(refs)
            self.by_turn.setdefault(digest,[]).append((a,b))

    def intervals(self,turns):
        return self.by_turn.get(fingerprint(compact(turns)),())

    def lookup(self,turns,start,end):
        return self.index.get((fingerprint(compact(turns)),start,end))
