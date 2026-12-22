import sys, uuid
sys.path.insert(0,"tests/local")
import test_api

def sample():
    return dict(name="Spring",art_direction="Dawn",negative_constraints=["No logos"],
                palette=["#eebbaa"],geometry_style="soft",material_style="flat",
                character_heads=None,camera=dict(pitch_degrees=45,yaw_degrees=0,projection="orthographic"),
                unit="m",target="godot4",reference_images=[],
                budgets=[dict(category="prop",max_triangles=1200,max_texture_edge=512,lod_required=False)])

class Styles(test_api.unittest.TestCase):
    connect=test_api.Local.connect
    create=test_api.Local.create
    def setUp(self):
        test_api.Local.setUp(self)
        self.pid=self.create().json()["project_id"]
        self.url=f"/api/v1/projects/{self.pid}/styles"

    def read(self):
        r=self.c.get(self.url)
        self.assertEqual(r.status_code,200,r.text)
        return r.json()

    def post(self,path,cmd,p,status=200,confirm="",key=None):
        r=self.c.post(self.url+"/"+path,json=dict(command=cmd,payload=p),
                      headers={"Idempotency-Key":key or uuid.uuid4().hex,"X-Confirm":confirm})
        self.assertEqual(r.status_code,status,r.text)
        return r.json()

    def save(self,v,ref=None,status=200,**changes):
        self.post("records","new_revision",dict(kind="style_profile",entity_id=ref and ref["entity_id"],
                  base_ref=ref,input_refs=[],expected_row_version=v,payload={**sample(),**changes}),status)

    def review(self,t,v,d="approve",status=200):
        self.post("reviews","submit_review",dict(target_ref=t,decision=d,gate="style",reason="checked",
                  evidence_refs=[],waived_advisory_codes=[],expected_row_version=v),status,"budget-production-"+t["content_sha256"])

    def test_lifecycle(self):
        self.save(0)
        t=self.read()["history"][0]["ref"]
        def select(v,status=200):
            self.post("select","select_style",dict(target_ref=t,expected_row_version=v),status)
        select(1,409)
        self.review(t,1)
        select(2)
        self.save(3)
        self.connect()
        self.assertEqual(self.read()["current"],t)
        self.review(t,4,"revoke")
        self.assertIsNone(self.read()["current"])
        self.review(t,5)
        select(6)
        self.save(7,t,name="New")
        self.review(t,8,status=409)
        self.assertIsNone(self.read()["current"])
        self.assertEqual(len(self.read()["heads"]),2)
        self.assertEqual(self.read()["history"][0]["record"]["payload"],sample())

    def test_validation(self):
        for change in [dict(palette=["red"]),dict(extra=True),dict(budgets=sample()["budgets"]*2),dict(reference_images=[{}])]:
            self.save(0,status=422,**change)
        self.save(1,status=409)

    def test_isolation(self):
        self.save(0)
        t=self.read()["history"][0]["ref"]
        self.url=self.url.replace(self.pid,self.create(key="other").json()["project_id"])
        self.review(t,0,status=409)
