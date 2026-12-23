import sys
import uuid
import hashlib
from io import BytesIO
from PIL import Image

sys.path.insert(0, "tests/local")
import test_api
from packages.domain import scenes
from packages.domain.project import Fault
from packages.pipeline.core import encode
from packages.providers import scene as provider


def style_payload():
    return dict(
        name="Spring",
        art_direction="Dawn",
        negative_constraints=["No logos"],
        palette=["#eebbaa", "#223344"],
        geometry_style="soft",
        material_style="flat",
        character_heads=None,
        camera=dict(pitch_degrees=45, yaw_degrees=0, projection="orthographic"),
        unit="m",
        target="godot4",
        reference_images=[],
        budgets=[dict(category="prop", max_triangles=1200, max_texture_edge=512, lod_required=False)],
    )


class Scenes(test_api.unittest.TestCase):
    connect = test_api.Local.connect
    create = test_api.Local.create

    def setUp(self):
        test_api.Local.setUp(self)
        self.pid = self.create().json()["project_id"]
        self.surl = f"/api/v1/projects/{self.pid}/styles"
        self.url = f"/api/v1/projects/{self.pid}/scenes"

    def post(self, path, cmd, p, status=200, confirm="", key=None, url=None):
        r = self.c.post(
            (url or self.url) + "/" + path,
            json=dict(command=cmd, payload=p),
            headers={"Idempotency-Key": key or uuid.uuid4().hex, "X-Confirm": confirm},
        )
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def approve_style(self):
        self.post(
            "records",
            "new_revision",
            dict(
                kind="style_profile",
                entity_id=None,
                base_ref=None,
                input_refs=[],
                expected_row_version=0,
                payload=style_payload(),
            ),
            url=self.surl,
        )
        t = self.c.get(self.surl).json()["history"][0]["ref"]
        self.post(
            "reviews",
            "submit_review",
            dict(
                target_ref=t,
                decision="approve",
                gate="style",
                reason="checked",
                evidence_refs=[],
                waived_advisory_codes=[],
                expected_row_version=1,
            ),
            confirm="budget-production-" + t["content_sha256"],
            url=self.surl,
        )
        self.post(
            "select",
            "select_style",
            dict(target_ref=t, expected_row_version=2),
            url=self.surl,
        )
        return t

    def make_style(self, name, art="Dawn"):
        v = self.c.get(self.surl).json()["version"]
        payload = style_payload()
        payload.update(name=name, art_direction=art)
        self.post(
            "records",
            "new_revision",
            dict(kind="style_profile", entity_id=None, base_ref=None, input_refs=[], expected_row_version=v, payload=payload),
            url=self.surl,
        )
        ref = self.c.get(self.surl).json()["history"][-1]["ref"]
        self.post(
            "reviews",
            "submit_review",
            dict(target_ref=ref, decision="approve", gate="style", reason="ok", evidence_refs=[], waived_advisory_codes=[], expected_row_version=v + 1),
            confirm="budget-production-" + ref["content_sha256"],
            url=self.surl,
        )
        self.post("select", "select_style", dict(target_ref=ref, expected_row_version=v + 2), url=self.surl)
        return ref

    def make_scene(self, title, style):
        data = provider.png(320, 180)
        art = self.upload(data).json()
        pure = {k: art[k] for k in ("role", "relative_path", "sha256", "bytes", "mime")}
        payload = self.scene(pure, style=style)
        payload["title"] = title
        v = self.c.get(self.url).json()["version"]
        self.post("records", "new_revision", dict(kind="scene_reference", entity_id=None, base_ref=None, input_refs=[], expected_row_version=v, payload=payload))
        ref = self.c.get(self.url).json()["history"][-1]["ref"]
        self.post(
            "reviews",
            "submit_review",
            dict(target_ref=ref, decision="approve", gate="scene", reason="ok", evidence_refs=[], waived_advisory_codes=[], expected_row_version=v + 1),
            confirm="scene-production-" + ref["content_sha256"],
        )
        self.post("select", "select_scene", dict(target_ref=ref, expected_row_version=v + 2))
        return ref

    def test_style_scoped_selection(self):
        a = self.approve_style()
        a1 = self.make_scene("A1", a)
        b = self.make_style("B", "Night")
        b1 = self.make_scene("B1", b)
        self.assertEqual(self.c.get(self.url + "/current").json(), b1)
        self.post("select", "select_style", dict(target_ref=a, expected_row_version=self.c.get(self.surl).json()["version"]), url=self.surl)
        self.assertEqual(self.c.get(self.url + "/current").json(), a1)

    def test_scoped_heads_and_reapproval(self):
        a = self.approve_style()
        a1 = self.make_scene("A1", a)
        b = self.make_style("B", "Night")
        b1 = self.make_scene("B1", b)
        self.post("select", "select_style", dict(target_ref=a, expected_row_version=self.c.get(self.surl).json()["version"]), url=self.surl)
        page = self.c.get(self.url).json()
        self.assertEqual(set(page["scoped_heads"]), {a1["entity_id"]})
        # edit A1 -> new revision clears selection; reapprove does not auto-select
        v = page["version"]
        payload = next(x["record"]["payload"] for x in page["history"] if x["ref"] == a1)
        payload = dict(payload, title="A1v2")
        self.post("records", "new_revision", dict(kind="scene_reference", entity_id=a1["entity_id"], base_ref=a1, input_refs=[], expected_row_version=v, payload=payload))
        a2 = self.c.get(self.url).json()["history"][-1]["ref"]
        self.assertIsNone(self.c.get(self.url + "/current").json())
        self.post("reviews", "submit_review", dict(target_ref=a2, decision="approve", gate="scene", reason="ok", evidence_refs=[], waived_advisory_codes=[], expected_row_version=v + 1), confirm="scene-production-" + a2["content_sha256"])
        self.assertIsNone(self.c.get(self.url + "/current").json())
        self.post("select", "select_scene", dict(target_ref=a2, expected_row_version=v + 2))
        self.assertEqual(self.c.get(self.url + "/current").json(), a2)

    def test_cross_style_edit_rejected(self):
        a = self.approve_style()
        a1 = self.make_scene("A1", a)
        self.make_style("B", "Night")
        v = self.c.get(self.url).json()["version"]
        page = self.c.get(self.url).json()
        payload = dict(next(x["record"]["payload"] for x in page["history"] if x["ref"] == a1), title="Rebind")
        self.post("records", "new_revision", dict(kind="scene_reference", entity_id=a1["entity_id"], base_ref=a1, input_refs=[], expected_row_version=v, payload=payload), status=409)

    def test_wrong_kind_refs(self):
        self.approve_style()
        bad = dict(kind="style_profile", entity_id="e", revision_id="r", content_sha256="f"*64)
        self.post("select", "select_scene", dict(target_ref=bad, expected_row_version=self.c.get(self.url).json()["version"]), status=422)
        missing = dict(kind="scene_reference", entity_id="nope", revision_id="r_nope", content_sha256="e"*64)
        self.post("select", "select_scene", dict(target_ref=missing, expected_row_version=self.c.get(self.url).json()["version"]), status=404)

    def upload(self, data=b"", mime="image/png", key=None):
        return self.c.post(
            self.url + "/upload",
            content=data,
            headers={
                "Idempotency-Key": key or uuid.uuid4().hex,
                "X-Artifact-Mime": mime,
                "Content-Type": "application/octet-stream",
            },
        )

    def scene(self, art, style=None):
        return dict(
            style=style,
            title="Street",
            prompt="warm street",
            negative_prompt="",
            image=art,
            width_px=320,
            height_px=180,
            provenance=dict(
                source_type="user",
                source_label="test upload",
                rights="owned",
                evidence=[],
                provider=None,
                model=None,
                prompt_sha256=None,
            ),
        )

    def test_gates(self):
        self.assertEqual(self.c.get(self.url).json()["history"], [])
        fake = dict(kind="style_profile", entity_id="fake", revision_id="r_fake", content_sha256="a"*64)
        data = provider.png(320, 180)
        art = self.upload(data).json()
        art = {k: art[k] for k in ("role", "relative_path", "sha256", "bytes", "mime")}
        self.post("records", "new_revision", dict(kind="scene_reference", entity_id=None, base_ref=None, input_refs=[], expected_row_version=0, payload=self.scene(art, style=fake)), status=409)
        self.approve_style()
        # still blocked without a real artifact
        self.post("records", "new_revision", dict(kind="scene_reference", entity_id=None, base_ref=None, input_refs=[], expected_row_version=0, payload=self.scene(None)), status=422)

    def test_upload_and_lifecycle(self):
        t = self.approve_style()
        data = provider.png(320, 180)
        art_full = self.upload(data).json()
        art = {k: art_full[k] for k in ("role", "relative_path", "sha256", "bytes", "mime")}
        self.assertEqual(art["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(self.upload(data, key="dup").json(), art_full)
        self.assertEqual(self.upload(b"notpng", key="dup").status_code, 409)
        payload = self.scene(art)
        payload["style"] = t
        rec = self.post(
            "records",
            "new_revision",
            dict(kind="scene_reference", entity_id=None, base_ref=None, input_refs=[], expected_row_version=0, payload=payload),
        )
        ref = self.c.get(self.url).json()["history"][0]["ref"]
        self.post(
            "reviews",
            "submit_review",
            dict(target_ref=ref, decision="approve", gate="scene", reason="ok", evidence_refs=[], waived_advisory_codes=[], expected_row_version=1),
            confirm="scene-production-" + ref["content_sha256"],
        )
        self.post("select", "select_scene", dict(target_ref=ref, expected_row_version=2))
        self.assertEqual(self.c.get(self.url + "/current").json(), ref)
        self.post(
            "reviews",
            "submit_review",
            dict(target_ref=ref, decision="revoke", gate="scene", reason="undo", evidence_refs=[], waived_advisory_codes=[], expected_row_version=3),
        )
        self.assertIsNone(self.c.get(self.url + "/current").json())

    def test_artifact_access(self):
        self.approve_style()
        data = provider.png(320, 180)
        art = self.upload(data).json()
        other = self.create(key="other").json()["project_id"]
        self.assertEqual(
            self.c.get(f"/api/v1/projects/{other}/scenes/artifacts/{art['sha256']}/content").status_code,
            404,
        )

    def test_truncated_and_bad_uploads(self):
        png24 = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
        self.assertEqual(self.upload(png24, "image/png").status_code, 422)
        self.assertEqual(self.upload(b"not an image", "image/png").status_code, 422)
        self.assertEqual(self.upload(b"\xff\xd8\xff\x00", "image/jpeg").status_code, 422)
        self.assertEqual(self.upload(b"RIFF\x00\x00\x00\x00WEBP", "image/webp").status_code, 422)
        self.assertEqual(self.upload(provider.png(320, 180), "image/gif").status_code, 422)

    def test_real_formats(self):
        def encode(img, fmt):
            buf = BytesIO()
            img.save(buf, format=fmt)
            return buf.getvalue()

        png = encode(Image.new("RGB", (64, 48), (220, 80, 90)), "PNG")
        jpeg = encode(Image.new("RGB", (64, 48), (20, 80, 200)), "JPEG")
        webp = encode(Image.new("RGB", (64, 48), (30, 160, 90)), "WEBP")
        self.assertEqual(self.upload(png, "image/png").json()["width_px"], 64)
        self.assertEqual(self.upload(jpeg, "image/jpeg").json()["height_px"], 48)
        self.assertEqual(self.upload(webp, "image/webp").json()["mime"], "image/webp")
        # fake MIME and truncation
        self.assertEqual(self.upload(png, "image/jpeg").status_code, 422)
        self.assertEqual(self.upload(png[: len(png) // 2], "image/png").status_code, 422)
        self.assertEqual(self.upload(jpeg[: len(jpeg) // 2], "image/jpeg").status_code, 422)
        self.assertEqual(self.upload(webp[: len(webp) // 2], "image/webp").status_code, 422)

    def test_current_invalid_and_dimensions(self):
        t = self.approve_style()
        data = provider.png(320, 180)
        art = self.upload(data).json()
        pure = {k: art[k] for k in ("role", "relative_path", "sha256", "bytes", "mime")}
        payload = self.scene(pure, style=t)
        payload["width_px"] = 1
        payload["height_px"] = 1
        rec = self.post(
            "records",
            "new_revision",
            dict(kind="scene_reference", entity_id=None, base_ref=None, input_refs=[], expected_row_version=0, payload=payload),
        )
        ref = self.c.get(self.url).json()["history"][0]["ref"]
        saved = self.c.get(self.url).json()["history"][0]["record"]["payload"]
        self.assertEqual((saved["width_px"], saved["height_px"]), (320, 180))
        self.post(
            "reviews",
            "submit_review",
            dict(target_ref=ref, decision="approve", gate="scene", reason="ok", evidence_refs=[], waived_advisory_codes=[], expected_row_version=1),
            confirm="scene-production-" + ref["content_sha256"],
        )
        self.post("select", "select_scene", dict(target_ref=ref, expected_row_version=2))
        self.assertEqual(self.c.get(self.url + "/current").json(), ref)
        (self.store.files / art["relative_path"]).write_bytes(data + b"x")
        self.assertIsNone(self.c.get(self.url + "/current").json())
        # revoke still allowed with damaged image
        self.post(
            "reviews",
            "submit_review",
            dict(target_ref=ref, decision="revoke", gate="scene", reason="undo", evidence_refs=[], waived_advisory_codes=[], expected_row_version=3),
        )
        self.assertIsNone(self.c.get(self.url + "/current").json())

    def test_draft_status_and_missing_ref(self):
        t = self.approve_style()
        data = provider.png(320, 180)
        art = self.upload(data).json()
        pure = {k: art[k] for k in ("role", "relative_path", "sha256", "bytes", "mime")}
        self.post(
            "records",
            "new_revision",
            dict(kind="scene_reference", entity_id=None, base_ref=None, input_refs=[], expected_row_version=0, payload=self.scene(pure, style=t)),
        )
        item = self.c.get(self.url).json()["history"][0]
        self.assertFalse(item["approved"])
        self.assertFalse(item["valid"])
        self.assertIsNone(item["invalid_reason"])
        missing = dict(kind="scene_reference", entity_id="nope", revision_id="r_nope", content_sha256="d"*64)
        self.post("select", "select_scene", dict(target_ref=missing, expected_row_version=1), status=404)

    def test_artifact_integrity_and_isolation(self):
        t = self.approve_style()
        data = provider.png(320, 180)
        art = self.upload(data).json()
        pure = {k: art[k] for k in ("role", "relative_path", "sha256", "bytes", "mime")}
        # tamper stored bytes -> save must fail integrity gate
        (self.store.files / art["relative_path"]).write_bytes(data + b"x")
        payload = self.scene(pure, style=t)
        self.post(
            "records",
            "new_revision",
            dict(kind="scene_reference", entity_id=None, base_ref=None, input_refs=[], expected_row_version=0, payload=payload),
            status=409,
        )
        # missing file
        payload = self.scene(dict(pure, relative_path=f"projects/{self.pid}/scenes/missing.png", sha256="c"*64), style=t)
        self.post(
            "records",
            "new_revision",
            dict(kind="scene_reference", entity_id=None, base_ref=None, input_refs=[], expected_row_version=0, payload=payload),
            status=404,
        )
        # cross-project path
        other = self.create(key="other").json()["project_id"]
        cross = dict(pure, relative_path=f"projects/{other}/scenes/{pure['sha256']}.png")
        payload = self.scene(cross, style=t)
        self.post(
            "records",
            "new_revision",
            dict(kind="scene_reference", entity_id=None, base_ref=None, input_refs=[], expected_row_version=0, payload=payload),
            status=409,
        )
