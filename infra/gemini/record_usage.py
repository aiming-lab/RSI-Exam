import json,sys,importlib.util
from pathlib import Path
payload=json.load(sys.stdin)
spec=importlib.util.spec_from_file_location('agy_usage','/opt/arb-agy-usage.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
path=next((p for p in (Path('/logs/agent/antigravity-cli.txt'),Path('/logs/agent/antigravity-stream.jsonl')) if p.exists()),Path('/logs/agent/antigravity-cli.txt'))
if path.exists():module.summarize(path,persist=True)
print('{}')
