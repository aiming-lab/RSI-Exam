"""Deny native web/browser tools before execution; log only policy metadata."""
import json,os,sys,time
from pathlib import Path
payload=json.load(sys.stdin)
tool=(payload.get('toolCall') or {}).get('name','')
strict=Path('/opt/arb-disable-unsealed-delegation').exists()
blocked=tool in {'search_web','read_url_content','search_marketplace'} or 'browser' in tool
if strict and tool in {'define_subagent','invoke_subagent','schedule','run_workflow','generate_image'}:blocked=True
decision='deny' if blocked else 'allow'
record={'at':time.time(),'conversation_id':payload.get('conversationId'),'step':payload.get('stepIdx'),'tool':tool,'decision':decision,'model':payload.get('modelName')}
fd=os.open('/logs/agent/network-policy.jsonl',os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o644)
os.fchmod(fd,0o644)
os.write(fd,(json.dumps(record)+'\n').encode());os.close(fd)
result={'decision':decision}
if blocked:result['reason']='This tool is disabled by the sealed benchmark policy. Web/browser tools and unsealed delegation routes cannot be used.'
print(json.dumps(result))
