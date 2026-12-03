from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from kb_build.common import config_args


def main():
    config, _ = config_args('configs/kb.yaml')
    raw = Path(config['raw'])
    raw.mkdir(parents=True, exist_ok=True)
    for source in config['documents'] + config['tables']:
        path = raw / source['file']
        if path.exists():
            continue
        with urlopen(source['url'], timeout=40) as response:
            content = response.read()
        with NamedTemporaryFile(dir=raw, delete=False) as temp:
            temp.write(content)
        downloaded = Path(temp.name)
        downloaded.chmod(0o640)
        downloaded.replace(path)
        print(path)


if __name__ == '__main__':
    main()
