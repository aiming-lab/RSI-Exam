"""Read native agy stream usage once per conversation/step, retaining revisions."""
import json,os,fcntl
from pathlib import Path

FIELDS=('input_tokens','output_tokens','thinking_tokens','cache_read_tokens','total_tokens')

def summarize(path, native_root=None, persist=False):
    steps={}; results=[]; models=set(); tools={}; sessions=set()
    for line in Path(path).read_text(errors='replace').splitlines():
        try: d=json.loads(line)
        except (ValueError,TypeError): continue
        if d.get('event')=='init':
            models.add(d.get('init',{}).get('model'))
            if d.get('conversation_id'):sessions.add(d['conversation_id'])
        st=d.get('step_update') or {}
        if st.get('usage') is not None:
            key=(st.get('conversation_id') or d.get('conversation_id'),st.get('step_index'))
            steps[key]=st['usage']
        if st.get('step_type')=='tool' and st.get('state')=='DONE':
            tools[(st.get('conversation_id'),st.get('step_index'))]=st.get('tool_name')
        if d.get('event')=='result': results.append(d)
    stream_usage={k:sum(v.get(k,0) or 0 for v in steps.values()) for k in FIELDS}
    native_dirs=[Path(native_root)] if native_root else ([Path.home()/'.gemini/antigravity-cli/brain'] if str(path).startswith('/logs/agent/') else [Path(path).parent/'native/brain'])
    native_steps={};native_sessions=set()
    for root in native_dirs:
        if not root.exists(): continue
        for f in root.glob('*/.system_generated/logs/transcript_full.jsonl'):
            cid=f.relative_to(root).parts[0];native_sessions.add(cid)
            for line in f.read_text(errors='replace').splitlines():
                try: d=json.loads(line)
                except ValueError:continue
                if not any(k in d for k in ('input_tokens','output_tokens','cache_read_tokens')):continue
                key=(cid,d.get('step_index'))
                native_steps[key]={k:d[k] for k in FIELDS if isinstance(d.get(k),(int,float))}
    ledger=Path(path).parent/'usage-ledger.jsonl'
    combined={}
    if ledger.exists():
        for line in ledger.read_text(errors='replace').splitlines():
            try:
                d=json.loads(line);combined[(d['conversation_id'],d['step_index'])]=d['usage']
            except (ValueError,KeyError):continue
    prior=dict(combined)
    for k,v in native_steps.items():combined[k]={**combined.get(k,{}),**v}
    # Stream supplies thinking/cache details absent from some native transcripts.
    for k,v in steps.items():combined[k]={**combined.get(k,{}),**v}
    if persist:
        fd=os.open(str(ledger),os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o644)
        fcntl.flock(fd,fcntl.LOCK_EX)
        for (cid,idx),v in combined.items():
            if prior.get((cid,idx))!=v:os.write(fd,(json.dumps({'conversation_id':cid,'step_index':idx,'usage':v})+'\n').encode())
        os.close(fd)
    usage={k:sum(v.get(k,0) or 0 for v in combined.values()) for k in FIELDS}
    usage['total_tokens']=usage['input_tokens']+usage['output_tokens']
    # output_tokens already includes thinking_tokens; never sum the two.
    complete={k:bool(combined) and all(k in v for v in combined.values()) for k in ('input_tokens','output_tokens','cache_read_tokens')}
    return {'step_usage':usage,'stream_usage':stream_usage,'usage_steps':len(combined),'native_usage_steps':len(native_steps),'native_sessions':sorted(native_sessions),'actual_models':sorted(x for x in models if x),'sessions':sorted(sessions),'completed_tools':len(tools),'tool_names':sorted(set(v for v in tools.values() if v)),'results':results,'recorded_fields_complete':complete,'thinking_complete':all('thinking_tokens' in v for v in combined.values()),'input_semantics':'uncached input; cache_read separate; output includes thinking','scope':'Native reported usage including recorded child/checkpoint calls. Failed provider attempts without returned usage are unknown, not zero; this is not a billing invoice.'}
