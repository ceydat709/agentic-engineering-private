from pathlib import Path
import sys

frontend = Path(sys.argv[1])
source = Path(__file__).parent
(frontend / 'src/App.tsx').write_text((source / 'PublicDemo.tsx').read_text())
(frontend / 'src/benchmark-results.html').write_text((source / 'benchmark-results.html').read_text())
for name in ("BenchmarkCases.tsx", "benchmark-cases.json"):
    (frontend / "src" / name).write_text((source / name).read_text())
index = frontend / 'index.html'
value = index.read_text()
start = value.index('<title>')
end = value.index('</title>', start)
index.write_text(value[:start] + '<title>Rumour Mill' + value[end:])
with (frontend / 'src/styles.css').open('a') as css:
    css.write('\n' + (source / 'demo.css').read_text())

api_client = frontend / 'src/api.ts'
value = api_client.read_text()
value = value.replace('const EVENT_TYPES:', 'const investigationOrigin = import.meta.env.VITE_INVESTIGATION_API_ORIGIN ?? "";\n\nconst EVENT_TYPES:')
value = value.replace('fetch("/api/investigations", {', 'fetch(`${investigationOrigin}/api/investigations`, {', 1)
value = value.replace('new EventSource(`/api/investigations/', 'new EventSource(`${investigationOrigin}/api/investigations/')
api_client.write_text(value)
