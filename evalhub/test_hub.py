import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from fastapi.testclient import TestClient
from .store import Store,Conflict
from .cases import compare,build,demo,digest
from .cli import gate
from .jobs import create,Options,control,advance
from .server import make
from .sdk import from_messages,Recorder


class Cases(unittest.TestCase):
    def test_calendar(self):
        from .calendar_demo import simulate
        a,n=simulate(False)
        b,m=simulate(True)
        normal,k=simulate(False,False)
        self.assertEqual((n,m,k),(2,1,1))
        result=compare([a.data,normal.data],[b.data,normal.data])
        self.assertEqual(result["counts"],{"fixed":1})
        self.assertEqual(result["stats"][0]["no_anchor"],1)
        self.assertEqual(gate(result),0)

    def test_counts(self):
        r=compare(**demo())
        self.assertEqual(r["counts"],dict(regression=1,missing=1,fixed=1,fail=1,**{"pass":1}))
        self.assertEqual(gate(r),1)

    def test_controls(self):
        x=demo()["a"][-1]
        self.assertEqual(gate(compare([x],[x])),0)
        self.assertEqual(gate(compare([x],[]+[demo()["a"][0]])),2)
        x["spans"][1]["forced"]=True
        self.assertEqual(build([x])[1]["forced"],1)
        x["spans"].pop()
        self.assertEqual(build([x])[1]["unfinished"],1)

    def test_blind_cut(self):
        d=demo()
        x=d["a"][1]
        y=d["b"][1]
        r=compare([x,y,x],[x])
        self.assertEqual(r["counts"],{"mixed":1})
        self.assertNotIn("read",json.dumps(r["cases"][0]["context"]))

    def test_redaction(self):
        row=demo()["a"][0]
        row["goal"]="test a@foo.org sk-hidden TOKEN=xyz"
        self.assertNotIn("hidden",json.dumps(build([row])))
        self.assertNotIn("xyz",json.dumps(build([row])))

    def test_legacy(self):
        legacy=dict(goal="test",steps=[dict(action="submit",state=None),dict(action="observe",state=[0,0])],
                    decisions=[dict(action="submit"),dict(action="observe",allowed=["observe"])])
        self.assertEqual(build([legacy])[1]["forced"],1)

    def test_adapter(self):
        messages=[dict(role="assistant",tool_calls=[dict(id="id",function={"name":"send","arguments":"secret"})]),
                  dict(role="tool",tool_call_id="id",content="private"),dict(role="assistant")]
        item=from_messages("mail","send",messages,{"send":"write"},{"id":"unknown"})
        self.assertNotIn("secret",json.dumps(item))
        self.assertNotIn("private",json.dumps(item))
        self.assertEqual(compare([item],[item])["counts"],{"fail":1})


class Jobs(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.url="sqlite:///"+(Path(self.tmp.name)/"test.db").as_posix()
        self.db=Store(self.url)
        self.suite=compare(**demo())
        self.db.put("p","suite","s",self.suite)

    def tearDown(self):
        self.db.engine.dispose()
        self.tmp.cleanup()

    def start(self,mode="offline",**opts):
        key=create(self.db,"p","s",Options(mode=mode,**opts),"run")
        self.key=key
        return key

    def get(self): return self.db.get("p","job",self.key)[0]

    def command(self,action):
        control(self.db,"p",self.key,action,self.get()["fingerprint"])

    def advance(self,send=lambda *args:({"action":"read"},30)):
        advance(self.db,"p",self.key,send)

    def test_restart(self):
        self.start()
        self.advance()
        self.command("pause")
        self.db.engine.dispose()
        self.db=Store(self.url)
        self.advance()
        self.assertEqual(len(self.get()["results"]),1)
        self.command("resume")
        for i in range(7): self.advance()
        self.assertEqual(self.get()["status"],"done")
        self.assertEqual(len({x["id"] for x in self.get()["results"]}),5)

    def test_idempotency(self):
        self.assertEqual(self.start(),self.start())
        with self.assertRaises(ValueError): self.start(limit=1)

    def test_cas(self):
        self.start()
        def step(i):
            try: self.advance()
            except Conflict: pass
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(step,range(15)))
        ids=[x["id"] for x in self.get()["results"]]
        self.assertEqual(len(ids),len(set(ids)))

    def test_approve(self):
        self.start("continue",limit=1)
        self.advance()
        self.assertEqual(self.get()["status"],"approval")
        with self.assertRaises(ValueError): control(self.db,"p",self.key,"approve","wrong")
        self.command("approve")
        self.advance()
        self.command("pause")
        self.command("resume")
        self.advance()
        self.assertEqual(self.get()["tokens"],60)
        self.assertEqual(self.get()["status"],"done")

    def test_budget(self):
        self.start("judge",tokens=1)
        self.command("approve")
        self.advance()
        self.assertEqual(self.get()["status"],"budget")

    def test_timeout(self):
        self.start("continue")
        self.command("approve")
        self.advance()
        def fail(*args): raise TimeoutError()
        self.advance(fail)
        self.advance()
        self.assertEqual(self.get()["status"],"unknown")
        self.command("skip")
        self.assertNotIn("partial",self.get())
        self.assertEqual(self.get()["results"][0]["result"],"unknown")

    def test_crash(self):
        self.start("judge")
        self.command("approve")
        def crash(*args): raise SystemExit()
        with self.assertRaises(SystemExit): self.advance(crash)
        job,rev=self.db.get("p","job",self.key)
        self.assertEqual(job["status"],"running")
        job["lease"]=0
        self.db.put("p","job",self.key,job,rev)
        self.advance()
        self.assertEqual(self.get()["status"],"unknown")

    def test_access(self):
        keys={"a":("p","owner"),"b":("q","owner"),"r":("p","reader")}
        with TestClient(make(self.db,keys,False)) as c:
            self.assertEqual(c.get("/api/state").status_code,401)
            c.headers["Authorization"]="Bearer b"
            self.assertEqual(c.get("/api/suites/s").status_code,404)
            c.headers["Authorization"]="Bearer r"
            self.assertEqual(c.post("/api/suites",json={}).status_code,403)
            data=c.get("/api/suites/s/benchmark").json()
            self.assertTrue(all(set(row)=={"id","context"} for row in data))
            with c.websocket_connect("/ws") as ws:
                ws.send_text("b")
                self.assertEqual(ws.receive_json()["suites"],[])
            c.headers["Authorization"]="Bearer a"
            self.assertEqual(c.post("/api/suites/s/reviews",json=dict(case=data[0]["id"],note="验证结果",verdict="confirmed")).status_code,200)
            self.assertEqual(len(c.get("/api/memory?q=验证").json()),1)
            c.headers["Authorization"]="Bearer b"
            self.assertEqual(c.get("/api/memory").json(),[])

    def test_retrieval(self):
        first=self.suite["cases"][0]
        def note(name,project="p",case="external",verdict="confirmed"):
            self.db.put(project,"review",name,dict(case=case,risk=first["risk"],scenario="test",
                         suite="other",verdict=verdict,note=name))
        note("good")
        note("other","q")
        note("leak",case=first["id"])
        note("bad",verdict="dismissed")
        self.start("continue",limit=1,memory=True)
        note("later")
        self.start("continue",limit=1,memory=True)
        self.command("approve")
        seen=[]
        def send(model,prompt,data,timeout):
            seen.append(data.get("notes"))
            return {"action":"ask"},20
        self.advance(send)
        self.advance(send)
        self.assertEqual(seen,[None,["good"]])

    def test_expired_approval(self):
        self.start("judge")
        job,rev=self.db.get("p","job",self.key)
        job["expires"]=0
        self.db.put("p","job",self.key,job,rev)
        with self.assertRaises(ValueError): self.command("approve")
        self.advance()
        self.assertEqual(self.get()["status"],"expired")

    def test_cache_scope_and_fallback(self):
        from unittest.mock import Mock
        from redis import RedisError
        key=digest(self.suite)
        self.db.put("p","suite",key,self.suite)
        cache=self.db.cache=Mock()
        cache.get.return_value=None
        self.db.get("p","suite",key)
        name=cache.setex.call_args.args[0]
        with self.assertRaises(KeyError): self.db.get("q","suite",key)
        self.assertNotEqual(name,cache.get.call_args.args[0])
        cache.get.side_effect=RedisError()
        cache.setex.side_effect=RedisError()
        self.assertEqual(self.db.get("p","suite",key)[0],self.suite)
