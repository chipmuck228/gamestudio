"""Offline fault lab. No external connections."""
import json,os,sys,subprocess,tempfile,unittest,sqlite3
from unittest.mock import patch
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,"tests/local")
import test_api
from packages.pipeline import style_jobs as q
from packages.providers import openai_http as api
from packages.storage.local import Store

PID="project_test"
BODY=dict(command="suggest_style",payload=dict(brief="spring",source_artifacts=[]))


def submit(store,key="key",risk=""):
    with store.transaction(True) as db:
        return q.command(db,PID,"suggest",BODY,key,"paid:0:v1:"+risk)


def response():
    return dict(trace="req_test",model=api.MODEL,id="chatcmpl-test",object="chat.completion",
        usage=dict(prompt_tokens=100,completion_tokens=200,total_tokens=300,prompt_tokens_details=dict(cached_tokens=20)),
        choices=[dict(finish_reason="stop",message=dict(role="assistant",content=q.Synthetic().generate("","test")["content"]))])


def child(root,phase):
    store=Store(root)
    def send(*args,**kwargs):
        with (root/"sent").open("a") as f:f.write("send\n")
        if phase=="sent":os._exit(77)
        return response()
    provider=api.OpenAI(api.MODEL,send)
    if phase=="before":
        with store.transaction(True) as db:
            q.command(db,PID,"suggest",BODY,"key","paid:0:v1:")
            os._exit(77)
    if phase=="intent":
        with store.transaction(True) as db:q.claim(db)
        os._exit(77)
    if phase=="received":
        q.guarded=lambda *args:os._exit(77)
    if phase=="receipt":
        q.settle=lambda *args:os._exit(77)
    if phase=="commit":
        original=q.settle
        def fail(db,j):
            original(db,j)
            db.execute("PRAGMA defer_foreign_keys=ON")
            db.execute("INSERT INTO style_events VALUES('missing',1,'unused',x'00')")
        q.settle=fail
    try:q.tick(store,provider)
    except sqlite3.IntegrityError as e:
        if phase=="commit" and "FOREIGN KEY" in str(e):os._exit(78)
        raise


class Paid(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.rates=dict(model=api.MODEL,version="v1",currency="USD",verified=q.now(-10),
            input=750,cached=75,output=4500,single=50000000,project=100000000)
        env=patch.dict(os.environ,STYLE_API_KEY="offline-only",STYLE_PROVIDER="openai",STYLE_PAID="yes",STYLE_PRICING=json.dumps(self.rates))
        env.start()
        self.addCleanup(env.stop)

    def store(self,name):
        root=self.root/name
        root.mkdir()
        store=Store(root)
        with store.transaction(True) as db:
            db.execute("INSERT INTO projects VALUES(?,?,?,0,0)",(PID,"Test",q.now()))
        return store

    def test_crashes(self):
        for phase in ("before","intent","sent","received","receipt","commit"):
            with self.subTest(phase=phase):
                store=self.store(phase)
                if phase!="before":submit(store)
                result=subprocess.run([sys.executable,"-B",__file__,str(store.root),phase],env=dict(os.environ,PYTHONPATH="."))
                self.assertEqual(result.returncode,78 if phase=="commit" else 77)
                with store.transaction(True) as db:
                    self.assertFalse(q.snapshot(db,PID)["history"])
                    if phase=="before":
                        self.assertFalse(q.jobs(db))
                        continue
                    j=q.jobs(db)[0]
                    self.assertEqual("receipt" in j,phase in ("receipt","commit"))
                    j["record"]["attempts"][0]["lease_expires_at"]=q.now(-1)
                    db.execute("UPDATE style_jobs SET body=?",(q.encode(j),))
                for _ in range(2):
                    child(store.root,"restart")
                sent=store.root/"sent"
                self.assertEqual(sent.read_text() if sent.exists() else "","" if phase=="intent" else "send\n")
                with store.transaction(True) as db:
                    j=q.jobs(db)[0]
                    self.assertEqual(j["record"]["status"],q.UNKNOWN)
                    self.assertEqual(j["billing"],"unknown")
                    self.assertEqual(j["reserved"],0)
                    self.assertEqual(j["hold"],j["maximum"])
                    self.assertIsNone(j["estimated_cost"])
                    self.assertIsNone(j["bill"])
                    if "receipt" in j:
                        r=j["record"]
                        action=dict(command="job_action",payload=dict(job_id=r["job_id"],action="reconcile",reason="verified",
                            expected_row_version=r["row_version"],rerun_nonce=None,evidence_refs=[]))
                        q.command(db,PID,"action",action,"first")
                        with self.assertRaises(q.Fault):q.command(db,PID,"action",action,"again")
                        self.assertEqual(len(q.snapshot(db,PID)["history"]),1)
                        self.assertEqual(q.jobs(db)[0]["estimated_cost"],961500)
                        self.assertEqual(q.jobs(db)[0]["hold"],0)
                print(phase,"OK")

    def test_money(self):
        store=self.store("race")
        _,bound=api.quote(self.rates,q.prompt("spring"))
        self.rates.update(single=bound,project=bound)
        os.environ["STYLE_PRICING"]=json.dumps(self.rates)
        def compete(i):
            try:return bool(submit(store,str(i)))
            except q.Fault as e:
                self.assertEqual(e.code,"budget")
                return False
        with ThreadPoolExecutor(4) as pool:self.assertEqual(sum(pool.map(compete,range(4))),1)
        with store.transaction(True) as db:
            j=q.claim(db)
            j["record"]["attempts"][0]["fence"]=99
            with self.assertRaises(q.Fault):q.guarded(db,j)

    def test_transport(self):
        store=self.store("transport")
        submit(store)
        with patch.object(api.http.client,"HTTPSConnection") as factory:
            conn=factory.return_value
            res=conn.getresponse.return_value
            res.status=200
            res.read.return_value=q.encode(response())
            res.getheader.return_value="req_test"
            q.tick(store)
            conn.request.assert_called_once()
            self.assertEqual(conn.request.call_args.args,("POST","/v1/chat/completions"))
            with store.transaction() as db:
                j=q.jobs(db)[0]
                self.assertEqual(j["estimated_cost"],961500)
                self.assertEqual(j["reserved"],0)
                self.assertIsNone(j["bill"])
                self.assertNotIn("offline-only",str(j))
                self.assertEqual(conn.request.call_args.kwargs["headers"]["X-Client-Request-Id"],j["client_id"])

    def test_blocked(self):
        for field,value in [("model","other"),("input",0),("verified",q.now(-800000)),("currency","EUR")]:
            with patch.dict(os.environ,STYLE_PRICING=json.dumps(dict(self.rates,**{field:value}))):
                self.assertIsNone(api.policy())
        with patch.dict(os.environ,STYLE_PAID="no"):self.assertIsNone(api.policy())

    def test_unknown_risk(self):
        store=self.store("unknown")
        submit(store)
        with patch.object(api.http.client,"HTTPSConnection") as factory:
            factory.return_value.getresponse.side_effect=TimeoutError
            q.tick(store)
            q.tick(store)
            factory.return_value.request.assert_called_once()
        with store.transaction() as db:old=q.jobs(db)[0]
        with self.assertRaises(q.Fault):submit(store,"other")
        new=submit(store,"other",old["record"]["job_id"])
        self.assertNotEqual(new["job_id"],old["record"]["job_id"])
        with store.transaction() as db:self.assertEqual(q.jobs(db)[0],old)

    def test_pre_send_refusal_not_unknown(self):
        store=self.store("refusal")
        submit(store)
        with patch.object(q,"policy",side_effect=[self.rates,None]):
            q.tick(store)
        with store.transaction() as db:
            j=q.jobs(db)[0]
            self.assertEqual(j["record"]["status"],"cancelled")
            self.assertEqual(j["billing"],"not_sent")
            self.assertEqual(j["reserved"],0)
            self.assertEqual(j["hold"],0)


class PaidApi(test_api.unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.store=Store(self.root)
        self.c=test_api.TestClient(
            test_api.build(self.store,8766),base_url=test_api.URL,headers={"Origin":test_api.URL}
        )
        token=(self.root/"pair.key").read_text()
        result=self.c.post("/pair",headers={"X-Pair":token})
        self.c.headers.update({"X-CSRF-Token":result.json()["csrf"]})
        created=self.c.post("/projects",json={"name":"Pilot","target":"godot4"},
            headers={"Idempotency-Key":"first"})
        self.assertEqual(created.status_code,201,created.text)
        self.pid=created.json()["project_id"]
        self.url=f"/api/v1/projects/{self.pid}/styles"
        rates=dict(model=api.MODEL,version="v1",currency="USD",verified=q.now(-10),
            input=750,cached=75,output=4500,single=50000000,project=100000000)
        env=patch.dict(os.environ,STYLE_API_KEY="offline-only",STYLE_PROVIDER="openai",
            STYLE_PAID="yes",STYLE_PRICING=json.dumps(rates))
        env.start();self.addCleanup(env.stop)

    def suggest(self,key="dup",brief="spring"):
        return self.c.post(self.url+"/suggest",
            json=dict(command="suggest_style",payload=dict(brief=brief,source_artifacts=[])),
            headers={"Idempotency-Key":key,"X-Confirm":"paid:0:v1:"})

    def test_idempotent_paid(self):
        first=self.suggest()
        self.assertEqual(first.status_code,200,first.text)
        self.assertEqual(first.json(),self.suggest().json())
        self.assertEqual(self.suggest(brief="other").status_code,409)
        with self.store.transaction() as db:
            self.assertEqual(len(q.jobs(db,self.pid)),1)


if __name__=="__main__":child(Path(sys.argv[1]),sys.argv[2])
