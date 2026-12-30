"""Shared JSON model transport. No application-specific tools."""
import json
import os
import urllib.request


def configured_key():
    key=os.getenv("DEEPSEEK_API_KEY")
    if key or os.name!="nt":
        return key
    # An already-open Windows desktop session can have an older environment.
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,"Environment") as env:
            value,_=winreg.QueryValueEx(env,"DEEPSEEK_API_KEY")
            return value if isinstance(value,str) else None
    except OSError:
        return None


def ask(prompt,data):
    key=configured_key()
    if not key: raise ValueError("需要 DEEPSEEK_API_KEY")
    payload=dict(model=os.getenv("DEEPSEEK_MODEL","deepseek-flash"),temperature=0,max_tokens=360,
        thinking={"type":"disabled"},response_format={"type":"json_object"},
        messages=[dict(role="system",content=prompt),dict(role="user",content=json.dumps(data,ensure_ascii=False))])
    req=urllib.request.Request("https://api.deepseek.com/chat/completions",json.dumps(payload).encode(),
          {"Content-Type":"application/json","Authorization":"Bearer "+key})
    with urllib.request.urlopen(req,timeout=25) as r:
        obj=json.load(r)
    return json.loads(obj["choices"][0]["message"]["content"]),obj["usage"]["total_tokens"]
