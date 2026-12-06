"""Start the standalone local ShopFAQ coursework release."""
import argparse
import csv
from hashlib import sha256
from importlib.util import find_spec
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from tempfile import NamedTemporaryFile


def operator_key_path(state):
    local_profile = os.environ.get("LOCALAPPDATA") if os.name == "nt" else None
    profile = Path(local_profile) if local_profile else Path.home() / ".config"
    state_id = sha256(os.path.normcase(str(state.resolve())).encode("utf-8")).hexdigest()[:20]
    return profile / "ShopFAQ" / "operators" / (state_id + ".key")


def limit_operator_key_access(path):
    if os.name != "nt":
        path.chmod(0o600)
        return
    account = subprocess.check_output(
        ["whoami.exe", "/user", "/fo", "csv", "/nh"], text=True, errors="replace")
    sid = next(csv.reader(account.splitlines()))[-1]
    if not re.fullmatch(r"S-1(?:-\d+)+", sid):
        raise ValueError("无法识别本机管理员密钥的文件所有者。")
    subprocess.run(["icacls.exe", str(path), "/grant:r", f"*{sid}:(F)", "/inheritance:r"],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def load_operator_key(path):
    if not path.exists():
        path.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
        with NamedTemporaryFile(dir=path.parent, delete=False) as pending:
            temporary = Path(pending.name)
        try:
            limit_operator_key_access(temporary)
            temporary.write_text(secrets.token_urlsafe(32) + "\n", encoding="ascii")
            os.link(temporary, path)
        except FileExistsError:
            pass
        finally:
            temporary.unlink()
    limit_operator_key_access(path)
    key = path.read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", key):
        raise ValueError("本机管理员密钥文件格式无效。")
    return key


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8761)
    parser.add_argument('--state-dir',type=Path)
    parser.add_argument('--verified-state',choices=('off','verified'),default='verified')
    model_mode=parser.add_mutually_exclusive_group()
    model_mode.add_argument('--model-base',type=Path)
    model_mode.add_argument('--catalogue-only',action='store_true',help='Use catalogue evidence without loading model weights')
    model_mode.add_argument('--ablate-adapter',action='store_true',
                            help='Evaluate the original bundled field ranker with the same relevance check')
    parser.add_argument('--trained-adapter',type=Path)
    parser.add_argument('--operator-ui',action='store_true')
    parser.add_argument('--operator-key-path',action='store_true',
                        help='Show the location of the local administrator key for the selected state')
    parser.add_argument('--demo-login',action='store_true',help='Enable public demo accounts in an isolated local state folder')
    args=parser.parse_args()
    project=Path(__file__).resolve().parent
    if not (project/'work').is_dir():
        project=project.parents[1]
    work=project/'work'
    state=(args.state_dir or project/'local-run').resolve()
    if args.demo_login:
        state=state/'public-demo-store'
    key_path=operator_key_path(state)
    if args.operator_key_path:
        print(key_path)
        return 0
    base=args.model_base
    packaged_base=project/'models'/'bge-reranker-v2-m3'
    if base is None and not args.catalogue_only and packaged_base.is_dir():
        base=packaged_base
    if args.ablate_adapter and (not base or not (work/'v169-targeted-panel/selected.pt').is_file()):
        parser.error('适配器对照需要包内基座和对应的校准权重。')
    if args.trained_adapter and not base:
        parser.error('--trained-adapter 需要配套基座或 --model-base')
    if base:
        if not (base/'model.safetensors').is_file():
            parser.error(f'未找到模型权重，请核对解压目录：{base}')
        missing=[name for name in ('torch','transformers','peft') if find_spec(name) is None]
        if missing:
            message='模型依赖缺少 '+', '.join(missing)+'；运行 python -m pip install -r requirements-model.txt 可启用训练模型。'
            if args.model_base or args.trained_adapter or args.ablate_adapter:
                parser.error(message)
            print('本次使用商品资料目录。'+message,flush=True)
            base=None
    site=work/'v133-astra-compiled-source-runtime/shopfaq'
    host=work/'v169-runtime/host.py'
    state.mkdir(exist_ok=True,parents=True)
    cmd=[sys.executable,'-B','-X','utf8',str(host),str(state/'evidence-events.jsonl'),'--port',str(args.port),
         '--commerce-api','--catalogue-profile','native-catalogue-profile.json','--public-scope-certificates',
         '--state-mode',args.verified_state,'--results',str(state/'results'),'--support-db',str(state/'support.sqlite3'),
         '--commerce-db',str(state/'commerce.sqlite3'),'--commerce-access-db',str(state/'access.sqlite3')]
    env=dict(os.environ,HF_HUB_OFFLINE='1',CUDA_VISIBLE_DEVICES='-1')
    env.pop('SHOPFAQ_ABLATE_FIELD_ADAPTER',None)
    if args.ablate_adapter:
        env['SHOPFAQ_ABLATE_FIELD_ADAPTER']='1'
    env.pop('SHOPFAQ_DEMO_ACCESS_DB', None)
    if args.demo_login:
        env['SHOPFAQ_DEMO_ACCESS_DB']=str(state/'access.sqlite3')
    if args.operator_ui or args.demo_login:
        if not env.get('SHOPFAQ_OPERATOR_KEY'):
            try:
                env['SHOPFAQ_OPERATOR_KEY']=load_operator_key(key_path)
            except (OSError, ValueError, subprocess.CalledProcessError) as exc:
                parser.error(f'无法读取本机管理员密钥文件 {key_path}（{type(exc).__name__}）。')
            print(f'管理员密钥文件位于 {key_path}', flush=True)
        cmd.append('--operator-ui')
    if args.catalogue_only or (not base and packaged_base.is_dir()):
        for name in ('SHOPFAQ_FIELD_BGE_BASE','SHOPFAQ_FIELD_MANIFEST','SHOPFAQ_FIELD_MANIFEST_SHA256'):
            env.pop(name,None)
    if base:
        env['SHOPFAQ_FIELD_BGE_BASE']=str(base.resolve())
        packaged=work/'v169-targeted-panel/selected.pt'
        if args.trained_adapter is None and packaged.is_file():
            args.trained_adapter=packaged
    if args.trained_adapter:
        sys.path.insert(0,str(work/'v169-recovery'))
        from bind_checkpoint import binding
        try:
            env.update(binding(work,state,base,args.trained_adapter))
        except (OSError,ValueError) as err:
            parser.error(str(err))
    return subprocess.call(cmd,cwd=site,env=env)

if __name__=='__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)



