"""Counts each role's tool calls in its first start's transcript, with cut-off outputs and shell reads.

Usage: python3 tools.py <runs folder> <first> <last> > tools.json
"""
import json, glob, os, re, sys, collections
runs, first, last = sys.argv[1:4]
READ_CMD = re.compile(r"(^|[;&|]\s*|\s)(cat|head|tail|sed -n|less|nl|awk)\s")
def scan(path):
    t = collections.Counter(); persisted = 0; persisted_reads = 0; shell_reads = []; mentions = collections.Counter()
    raw = open(path).read()
    for k in ("TaskCreate", "ToolSearch", "deferred", "TodoWrite", "persisted-output"):
        mentions[k] = raw.count(k)
    for l in raw.splitlines():
        e = json.loads(l)
        if e.get("type") == "assistant":
            for b in e["message"].get("content", []):
                if b.get("type") != "tool_use": continue
                t[b["name"]] += 1
                inp = b.get("input", {})
                cmd = inp.get("command", "")
                if b["name"] == "Bash" and READ_CMD.search(cmd) and "check" not in cmd:
                    shell_reads.append(cmd[:110])
                if "tool-results" in (inp.get("file_path", "") + cmd): persisted_reads += 1
        if e.get("type") == "user":
            c = e["message"].get("content")
            if isinstance(c, list):
                for b in c:
                    if isinstance(b, dict) and b.get("type") == "tool_result":
                        s = json.dumps(b.get("content"))
                        if "persisted-output" in s or "Output too large" in s: persisted += 1
    return t, persisted, persisted_reads, shell_reads, mentions
out = {}
for folder in sorted(glob.glob(f"{runs}/*")):
    name = os.path.basename(folder)
    if not first <= name < last or "pytest" in name or "python" in name: continue
    for l in open(f"{folder}/agents.jsonl"):
        e = json.loads(l)
        if e.get("resumed"): continue
        f = glob.glob(f"{folder}/transcripts/**/{e['session_id']}.jsonl", recursive=True)
        if not f: continue
        t, p, pr, sr, m = scan(f[0])
        sub = glob.glob(f"{folder}/transcripts/**/{e['session_id']}/subagents/*.jsonl", recursive=True) + glob.glob(f"{folder}/transcripts/**/{e['session_id']}/**/agent-*.jsonl", recursive=True)
        out.setdefault(e["agent"], []).append(dict(run=name, tools=dict(t), persisted=p, persisted_reads=pr, shell_reads=sr, mentions=dict(m), subagent_files=len(set(sub))))
json.dump(out, sys.stdout, indent=1)
