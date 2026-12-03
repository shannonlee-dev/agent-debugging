"""모든 모델 호출이 거치는 모듈. 요청의 SHA-256으로 응답을 캐시하고 replay는 캐시만 읽는다."""
import hashlib
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen


class CacheMiss(Exception):
    pass


class ModelClient:
    """Ollama /api/chat 클라이언트. 호스트는 설정값이며 OLLAMA_HOST 환경 변수가 우선한다."""

    def __init__(self, cfg, cache_dir, replay):
        self.name, self.params = cfg['name'], cfg['params']
        self.host = os.environ.get('OLLAMA_HOST', cfg['host'])
        self.cache, self.replay = Path(cache_dir), replay
        self.version = None

    def http(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        with urlopen(Request(self.host + path, data, {'Content-Type': 'application/json'}), timeout=600) as response:
            return json.loads(response.read())

    def model_version(self):
        if self.version is None:
            digest = next(m['digest'] for m in self.http('/api/tags')['models'] if m['name'] == self.name)
            self.version = f'{self.name}@{digest[:12]}'
        return self.version

    def chat(self, messages, tools):
        """(응답 메시지, model_call 스팬 필드)"""
        request = dict(model=self.name, messages=messages, options=self.params, stream=False,
                       **({'tools': tools} if tools else {}))
        key = hashlib.sha256(json.dumps(request, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        path = self.cache / f'{key}.json'
        hit = path.exists()
        if hit:
            record = json.loads(path.read_text())
        elif self.replay:
            raise CacheMiss(key)
        else:
            record = dict(model=self.model_version(), request=request, response=self.http('/api/chat', request))
            self.cache.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record, ensure_ascii=False, indent=1) + '\n')
        message = record['response']['message']
        return message, dict(prompt_sha256=key, model=record['model'], params=self.params, cache_hit=hit,
                             response_text=json.dumps(message, ensure_ascii=False))
