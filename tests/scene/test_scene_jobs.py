import os
import sys
import uuid
from unittest.mock import patch

sys.path.insert(0, "tests/local")
import test_api
from packages.domain import scenes
from packages.domain.styles import snapshot as style_snapshot
from packages.pipeline import scene_jobs
from packages.providers import scene as provider


class SceneJobs(test_api.unittest.TestCase):
    connect = test_api.Local.connect
    create = test_api.Local.create

    def setUp(self):
        test_api.Local.setUp(self)
        self.pid = self.create().json()["project_id"]
        surl = f"/api/v1/projects/{self.pid}/styles"
        self.c.post(
            surl + "/records",
            json=dict(
                command="new_revision",
                payload=dict(
                    kind="style_profile",
                    entity_id=None,
                    base_ref=None,
                    input_refs=[],
                    expected_row_version=0,
                    payload=dict(
                        name="S",
                        art_direction="D",
                        negative_constraints=["N"],
                        palette=["#112233"],
                        geometry_style="g",
                        material_style="m",
                        character_heads=None,
                        camera=dict(pitch_degrees=45, yaw_degrees=0, projection="orthographic"),
                        unit="m",
                        target="godot4",
                        reference_images=[],
                        budgets=[dict(category="prop", max_triangles=100, max_texture_edge=512, lod_required=False)],
                    ),
                ),
            ),
            headers={"Idempotency-Key": "s1"},
        )
        s = self.c.get(surl).json()
        self.style = s["history"][0]["ref"]
        self.c.post(
            surl + "/reviews",
            json=dict(
                command="submit_review",
                payload=dict(target_ref=self.style, decision="approve", gate="style", reason="ok", evidence_refs=[], waived_advisory_codes=[], expected_row_version=1),
            ),
            headers={"Idempotency-Key": "s2", "X-Confirm": "budget-production-" + self.style["content_sha256"]},
        )
        self.c.post(
            surl + "/select",
            json=dict(command="select_style", payload=dict(target_ref=self.style, expected_row_version=2)),
            headers={"Idempotency-Key": "s3"},
        )
        self.env = patch.dict(os.environ, SCENE_PROVIDER="synthetic", SCENE_TEST="1")
        self.env.start()
        self.addCleanup(self.env.stop)

    def generate(self, brief, key):
        with self.store.transaction(True) as db:
            body = dict(
                command="generate_scene",
                payload=dict(
                    style_ref=self.style,
                    brief=brief,
                    source_artifacts=[],
                    prompt_overrides=None,
                ),
            )
            return scene_jobs.command(db, self.pid, "generate", body, key)

    def test_generate_creates_new_revision(self):
        self.generate("first", "k1")
        scene_jobs.tick(self.store)
        with self.store.transaction() as db:
            s = scenes.snapshot(db, self.pid)
            self.assertEqual(len(s["heads"]), 1)
            first = next(iter(s["heads"].values()))
            j = scene_jobs.jobs(db, self.pid)[0]
            self.assertEqual(j["record"]["status"], "succeeded")
            self.assertEqual(j["record"]["output_refs"], [first])
            self.assertIsNone(s["current"])
            self.assertEqual(s["reviews"], {})
        self.generate("second", "k2")
        scene_jobs.tick(self.store)
        with self.store.transaction() as db:
            s = scenes.snapshot(db, self.pid)
            self.assertEqual(len(s["heads"]), 2)
            j2 = scene_jobs.jobs(db, self.pid)[1]
            self.assertNotEqual(j2["record"]["output_refs"][0], first)
            self.assertEqual(s["current"], None)
