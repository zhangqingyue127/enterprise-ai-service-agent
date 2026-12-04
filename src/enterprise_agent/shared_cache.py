"""Share only public manual results across API workers; private document searches bypass this cache."""

import hashlib
import json
from pathlib import Path

from enterprise_agent.rag.index import ROOT


class SharedManualCache:
    def __init__(self, url, model_mode):
        import redis
        self.client = redis.Redis.from_url(url, socket_connect_timeout=1, socket_timeout=2)
        self.client.ping()
        manifest = (ROOT / "data/manifests/m7_git_manuals.json").read_bytes()
        code = Path(__file__).with_name("rag")
        version = hashlib.sha256(manifest + model_mode.encode())
        for name in ("efficient.py", "manual_retrieval.py", "sparse.py", "chunker.py"):
            version.update((code / name).read_bytes())
        self.namespace = "manual:" + version.hexdigest() + ":"

    def search(self, manuals, question, scope):
        from redis.exceptions import LockError, RedisError
        key = self.namespace + hashlib.sha256((scope + "\0" + question).encode()).hexdigest()
        try:
            cached = self.client.get(key)
            if cached:
                return json.loads(cached)["passages"], "shared_hit"
            with self.client.lock(key + ":lock", timeout=30, blocking_timeout=2):
                cached = self.client.get(key)
                if cached:
                    return json.loads(cached)["passages"], "shared_hit"
                result = manuals.search(question, compact=True)
                self.client.setex(key, 300, json.dumps(result))
                return result["passages"], "shared_miss"
        except (RedisError, LockError):
            return manuals.search(question, compact=True)["passages"], "local_fallback"
