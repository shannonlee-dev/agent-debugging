from pathlib import Path
from urllib.request import urlopen

from kb_build.common import config_args

if __name__ == '__main__':
    cfg, _ = config_args('configs/kb.yaml')
    raw = Path(cfg['raw'])
    raw.mkdir(parents=True, exist_ok=True)
    for source in cfg['documents'] + cfg['tables']:
        path = raw / source['file']
        if not path.exists():
            with urlopen(source['url'], timeout=40) as response:
                path.write_bytes(response.read())
            print(path)
