"""Stage the official 4B model on disk before the GPU allocation starts."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import shutil
import sys
from urllib.request import Request, urlopen

from protocol import digest

REPO = 'Qwen/Qwen3-4B-Base'
REVISION = '906bfd4b4dc7f14ee4320094d8b41684abff8539'


def ranged(url, temp, size):
    chunk = 64 * 1024 * 1024
    segments = list(range(0, size, chunk))
    partial = temp.with_suffix('.ranges')
    partial.mkdir(exist_ok=True)

    def fetch(start):
        end = min(start + chunk, size) - 1
        name = partial / str(start)
        if name.is_file() and name.stat().st_size == end - start + 1:
            return name
        staging = name.with_suffix('.tmp')
        request = Request(f'{url}&chunk={start}', headers={'Range': f'bytes={start}-{end}'})
        for attempt in range(3):
            try:
                with urlopen(request, timeout=60) as response:
                    if response.status != 206 or response.headers.get('Content-Range') != f'bytes {start}-{end}/{size}':
                        raise ValueError('Incorrect HTTP range')
                    with staging.open('wb') as stream:
                        shutil.copyfileobj(response, stream, length=1048576)
                if staging.stat().st_size != end - start + 1:
                    raise ValueError('Incomplete HTTP range')
                os.replace(staging, name)
                return name
            except (OSError, ValueError):
                if attempt == 2:
                    raise

    with ThreadPoolExecutor(max_workers=6) as workers:
        paths = list(workers.map(fetch, segments))
    with temp.open('wb') as output:
        for path in paths:
            with path.open('rb') as source:
                shutil.copyfileobj(source, output, length=1048576)
    return partial


def main(target):
    target = Path(target).resolve()
    target.mkdir(parents=True, exist_ok=True)
    with urlopen(f'https://huggingface.co/api/models/{REPO}/revision/{REVISION}?blobs=true', timeout=45) as response:
        upstream = json.load(response)
    if upstream['sha'] != REVISION:
        raise ValueError('Unexpected upstream revision')
    files = [f for f in upstream['siblings'] if Path(f['rfilename']).suffix in {'.json', '.txt', '.safetensors'}
             or f['rfilename'] == 'LICENSE']

    def stage(record):
        name = record['rfilename']
        if Path(name).name != name:
            raise ValueError('Unexpected nested file')
        expected = record.get('lfs', {}).get('sha256')
        path = target / name
        if not path.is_file() or path.stat().st_size != record['size'] or expected and digest(path) != expected:
            temp = path.with_suffix(path.suffix + '.stage')
            url = f'https://huggingface.co/{REPO}/resolve/{REVISION}/{name}?download=true'
            partial = None
            if record['size'] >= 512 * 1024 * 1024:
                partial = ranged(url, temp, record['size'])
            else:
                with urlopen(url, timeout=90) as response:
                    with temp.open('wb') as stream:
                        shutil.copyfileobj(response, stream, length=1048576)
            if temp.stat().st_size != record['size'] or expected and digest(temp) != expected:
                raise ValueError(f'Checksum mismatch for {name}')
            os.replace(temp, path)
            if partial:
                for segment in partial.iterdir():
                    segment.unlink()
                partial.rmdir()
        print(name, path.stat().st_size, flush=True)
        return name, {'bytes': path.stat().st_size, 'sha256': digest(path)}

    with ThreadPoolExecutor(max_workers=5) as workers:
        result = dict(workers.map(stage, files))
    (target / 'official-manifest.json').write_text(json.dumps({'model': REPO, 'revision': REVISION, 'files': result},
                                                       indent=2, sort_keys=True) + '\n', encoding='utf8')


if __name__ == '__main__':
    main(sys.argv[1])

