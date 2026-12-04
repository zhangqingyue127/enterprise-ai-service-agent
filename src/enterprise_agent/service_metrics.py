"""Process-local counters in Prometheus exposition format."""

from collections import Counter
from threading import Lock


class HttpMetrics:
    def __init__(self):
        self.lock = Lock()
        self.count = Counter()
        self.seconds = Counter()
        self.cache = Counter()

    def observe(self, route, status, elapsed, cache):
        with self.lock:
            self.count[route, status] += 1
            self.seconds[route] += elapsed
            if cache:
                self.cache[cache] += 1

    def render(self):
        with self.lock:
            lines = ["# TYPE service_requests_total counter"]
            for (route, status), count in sorted(self.count.items()):
                lines.append(f'service_requests_total{{route="{route}",status="{status}"}} {count}')
            lines.append("# TYPE service_request_seconds_total counter")
            for route, seconds in sorted(self.seconds.items()):
                lines.append(f'service_request_seconds_total{{route="{route}"}} {seconds:.6f}')
            lines.append("# TYPE service_manual_cache_total counter")
            for outcome, count in sorted(self.cache.items()):
                lines.append(f'service_manual_cache_total{{outcome="{outcome}"}} {count}')
        return "\n".join(lines) + "\n"
