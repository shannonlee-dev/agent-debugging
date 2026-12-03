from pathlib import Path
from urllib.request import urlopen

from kb_build.common import config_args

if __name__ == '__main__':
    cfg, _ = config_args('configs/kb.yaml')
    raw = Path(cfg['raw'])
    raw.mkdir(parents=True, exist_ok=True)
    sources = cfg['documents'] + cfg['tables']
    fetched = 0
    for source in sources:
        path = raw / source['file']
        if path.exists():
            print(f'[있음] {path}')
            continue
        with urlopen(source['url'], timeout=40) as response:
            path.write_bytes(response.read())
        fetched += 1
        print(f'[받음] {path} ({path.stat().st_size:,} bytes)')
    print(f'받음 {fetched}개, 있어서 건너뜀 {len(sources) - fetched}개')
