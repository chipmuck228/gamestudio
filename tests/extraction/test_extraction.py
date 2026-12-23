import sys
import uuid

sys.path.insert(0, "tests/local")
import test_api
from packages.domain import extraction
from packages.providers import scene as scene_provider


def style_payload():
    return dict(
        name="S", art_direction="D", negative_constraints=["N"], palette=["#112233"],
        geometry_style="g", material_style="m", character_heads=None,
        camera=dict(pitch_degrees=45, yaw_degrees=0, projection="orthographic"),
        unit="m", target="godot4", reference_images=[],
        budgets=[dict(category="prop", max_triangles=100, max_texture_edge=512, lod_required=False)],
    )


class Extraction(test_api.unittest.TestCase):
    connect = test_api.Local.connect
    create = test_api.Local.create

    def setUp(self):
        test_api.Local.setUp(self)
        self.pid = self.create().json()["project_id"]
        self.surl = f"/api/v1/projects/{self.pid}/styles"
        self.scurl = f"/api/v1/projects/{self.pid}/scenes"
        self.url = f"/api/v1/projects/{self.pid}/extraction"

    def post(self, url, path, cmd, p, status=200, confirm="", key=None):
        r = self.c.post(
            url + "/" + path,
            json=dict(command=cmd, payload=p),
            headers={"Idempotency-Key": key or uuid.uuid4().hex, "X-Confirm": confirm},
        )
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def prepare_scene(self):
        v = self.c.get(self.surl).json()["version"]
        self.post(self.surl, "records", "new_revision", dict(kind="style_profile", entity_id=None, base_ref=None, input_refs=[], expected_row_version=v, payload=style_payload()))
        style = self.c.get(self.surl).json()["history"][-1]["ref"]
        self.post(self.surl, "reviews", "submit_review", dict(target_ref=style, decision="approve", gate="style", reason="ok", evidence_refs=[], waived_advisory_codes=[], expected_row_version=v + 1), confirm="budget-production-" + style["content_sha256"])
        self.post(self.surl, "select", "select_style", dict(target_ref=style, expected_row_version=v + 2))
        data = scene_provider.png(320, 180)
        r = self.c.post(self.scurl + "/upload", content=data, headers={"Idempotency-Key": "up", "X-Artifact-Mime": "image/png", "Content-Type": "application/octet-stream"})
        art = r.json()
        pure = {k: art[k] for k in ("role", "relative_path", "sha256", "bytes", "mime")}
        sv = self.c.get(self.scurl).json()["version"]
        self.post(self.scurl, "records", "new_revision", dict(kind="scene_reference", entity_id=None, base_ref=None, input_refs=[], expected_row_version=sv, payload=dict(style=style, title="T", prompt="p", negative_prompt="", image=pure, width_px=320, height_px=180, provenance=dict(source_type="user", source_label="t", rights="owned", evidence=[], provider=None, model=None, prompt_sha256=None))))
        scene = self.c.get(self.scurl).json()["history"][-1]["ref"]
        self.post(self.scurl, "reviews", "submit_review", dict(target_ref=scene, decision="approve", gate="scene", reason="ok", evidence_refs=[], waived_advisory_codes=[], expected_row_version=sv + 1), confirm="scene-production-" + scene["content_sha256"])
        self.post(self.scurl, "select", "select_scene", dict(target_ref=scene, expected_row_version=sv + 2))
        return style, scene

    def spec_payload(self, style, scene, name="Prop"):
        return dict(
            asset_id="a_" + uuid.uuid4().hex[:8], name=name, category="prop", style=style, scene=scene,
            regions=[], observations=["obs"], inferences=[],
            dimensions_m=dict(width=1, depth=1, height=1, tolerance_fraction=0.1, basis="estimated"),
            required_components=["body"], excluded_components=[],
            reference_views=[], reference_mode="not_required", build_route="manual",
            triangle_budget=500, texture_max_edge=512, collision_policy="box", lod_required=False,
            origin="base_center", orientation="blender_z_up_front_minus_y",
            provenance=[dict(source_type="user", source_label="t", rights="owned", evidence=[], provider=None, model=None, prompt_sha256=None)],
        )

    def test_gate_and_spec(self):
        fake_style = dict(kind="style_profile", entity_id="entity1", revision_id="rev1", content_sha256="a"*64)
        fake_scene = dict(kind="scene_reference", entity_id="entity2", revision_id="rev2", content_sha256="b"*64)
        self.post(self.url, "records", "new_revision", dict(kind="asset_spec", entity_id=None, base_ref=None, input_refs=[], expected_row_version=0, payload=self.spec_payload(fake_style, fake_scene)), status=409)
        style, scene = self.prepare_scene()
        self.post(self.url, "records", "new_revision", dict(kind="asset_spec", entity_id=None, base_ref=None, input_refs=[], expected_row_version=0, payload=self.spec_payload(style, scene)))
        page = self.c.get(self.url).json()
        self.assertEqual(len(page["heads"]), 1)
        spec = page["history"][-1]["ref"]
        self.post(
            self.url,
            "reviews",
            "submit_review",
            dict(target_ref=spec, decision="approve", gate="spec", reason="ok", evidence_refs=[], waived_advisory_codes=[], expected_row_version=page["version"]),
            confirm="extraction-production-" + spec["content_sha256"],
        )
        spec_payload = next(
            x["record"]["payload"] for x in self.c.get(self.url).json()["history"] if x["ref"] == spec
        )
        manifest = dict(
            scene=scene,
            definitions=[dict(asset_id=spec_payload["asset_id"], name=spec_payload["name"], category="prop", spec=spec, priority="P1", disposition="include", variant_of=None)],
            instances=[],
        )
        v2 = self.c.get(self.url).json()["version"]
        self.post(self.url, "records", "new_revision", dict(kind="asset_manifest", entity_id=None, base_ref=None, input_refs=[], expected_row_version=v2, payload=manifest))
        self.assertEqual(len(self.c.get(self.url).json()["heads"]), 2)

    def test_negatives(self):
        style, scene = self.prepare_scene()
        spec = self.spec_payload(style, scene)
        # invalid bbox
        spec["regions"] = [dict(image_sha256="0"*64, bbox_xywh_norm=[0,0,2,2], occlusion="none", confidence="high", observed="x", inferred=[])]
        self.post(self.url, "records", "new_revision", dict(kind="asset_spec", entity_id=None, base_ref=None, input_refs=[], expected_row_version=0, payload=spec), status=422)
        # valid spec draft
        spec = self.spec_payload(style, scene)
        rec = self.post(self.url, "records", "new_revision", dict(kind="asset_spec", entity_id=None, base_ref=None, input_refs=[], expected_row_version=0, payload=spec), key="r1")
        sref = rec["record_ref"]
        saved = next(x["record"]["payload"] for x in self.c.get(self.url).json()["history"] if x["ref"] == sref)
        asset_id = saved["asset_id"]
        # manifest save without spec approval should succeed
        manifest = dict(scene=scene, definitions=[dict(asset_id=asset_id, name=saved["name"], category="prop", spec=sref, priority="P1", disposition="include", variant_of=None)], instances=[])
        self.post(self.url, "records", "new_revision", dict(kind="asset_manifest", entity_id=None, base_ref=None, input_refs=[], expected_row_version=1, payload=manifest))
        saved_manifest = self.c.get(self.url).json()["history"][-1]["record"]["payload"]
        self.assertEqual(saved_manifest["definitions"][0]["disposition"], "include")
        # stale spec ref after revision
        rev = self.post(self.url, "records", "new_revision", dict(kind="asset_spec", entity_id=sref["entity_id"], base_ref=sref, input_refs=[], expected_row_version=2, payload=dict(spec, name="V2")))
        sref2 = rev["record_ref"]
        stale_manifest = dict(manifest, definitions=[dict(asset_id=asset_id, name=saved["name"], category="prop", spec=sref, priority="P1", disposition="include", variant_of=None)])
        self.post(self.url, "records", "new_revision", dict(kind="asset_manifest", entity_id=None, base_ref=None, input_refs=[], expected_row_version=3, payload=stale_manifest), status=409)
        # cross-kind override
        self.post(self.url, "records", "new_revision", dict(kind="asset_manifest", entity_id=sref2["entity_id"], base_ref=sref2, input_refs=[], expected_row_version=3, payload=manifest), status=409)
        # instance with bad region
        bad_instance_manifest = dict(manifest, instances=[dict(instance_id="inst1", asset_id=asset_id, region=dict(image_sha256="0"*64, bbox_xywh_norm=[0,0,0.1,0.1], occlusion="none", confidence="high", observed="x", inferred=[]), estimated_transform=None, confidence="high")])
        self.post(self.url, "records", "new_revision", dict(kind="asset_manifest", entity_id=None, base_ref=None, input_refs=[], expected_row_version=3, payload=bad_instance_manifest), status=409)
