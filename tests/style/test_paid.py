"""Offline fault lab. No external connections."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, "tests/local")
import test_api
from apps.api import service
from packages.pipeline import style_jobs as q
from packages.providers import openai_http as api
from packages.storage.local import Store

PID = "project_test"
BODY = dict(command="suggest_style", payload=dict(brief="spring", source_artifacts=[]))


def submit(store, key="key", risk=""):
    with store.transaction(True) as db:
        return q.command(db, PID, "suggest", BODY, key, "paid:0:v1:" + risk)


def provider_response(**overrides):
    out = dict(
        request_id="req_test",
        trace="req_test",
        model=api.MODEL,
        id="chatcmpl-test",
        object="chat.completion",
        usage=dict(
            prompt_tokens=100,
            completion_tokens=200,
            total_tokens=300,
            prompt_tokens_details=dict(cached_tokens=20),
        ),
        choices=[
            dict(
                finish_reason="stop",
                message=dict(
                    role="assistant",
                    content=q.Synthetic().generate("", "test")["content"],
                ),
            )
        ],
    )
    out.update(overrides)
    return out


def make_receipt(**overrides):
    raw = provider_response()
    raw.update(overrides)
    usage = overrides.get("usage") or dict(
        input=raw["usage"]["prompt_tokens"],
        cached=raw["usage"]["prompt_tokens_details"]["cached_tokens"],
        output=raw["usage"]["completion_tokens"],
    )
    return dict(
        request_id=raw["request_id"],
        trace=raw["trace"],
        completion=raw["id"],
        model=raw["model"],
        usage=usage,
        content=raw.get("content", raw["choices"][0]["message"]["content"]),
        actual=None,
    )


def child(root, phase):
    store = Store(root)

    def send(*args, **kwargs):
        with (root / "sent").open("a") as f:
            f.write("send\n")
        if phase == "sent":
            os._exit(77)
        return provider_response()

    provider = api.OpenAI(api.MODEL, send)
    if phase == "before":
        with store.transaction(True) as db:
            q.command(db, PID, "suggest", BODY, "key", "paid:0:v1:")
            os._exit(77)
    if phase == "intent":
        with store.transaction(True) as db:
            q.claim(db)
        os._exit(77)
    if phase == "received":
        q.record_receipt = lambda *a, **k: os._exit(77)
    if phase == "settle":
        q.settle_receipt = lambda *a, **k: os._exit(77)
    if phase == "receipt":
        q.commit_output = lambda *a, **k: os._exit(77)
    if phase == "commit":
        original = q.commit_output

        def fail(db, job):
            original(db, job)
            db.execute("PRAGMA defer_foreign_keys=ON")
            db.execute("INSERT INTO style_events VALUES('missing',1,'unused',x'00')")

        q.commit_output = fail
    try:
        q.tick(store, provider)
    except sqlite3.IntegrityError as e:
        if phase == "commit" and "FOREIGN KEY" in str(e):
            os._exit(78)
        raise


class Paid(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.rates = dict(
            model=api.MODEL,
            version="v1",
            currency="USD",
            verified=q.now(-10),
            input=750,
            cached=75,
            output=4500,
            single=50000000,
            project=100000000,
        )
        env = patch.dict(
            os.environ,
            STYLE_API_KEY="offline-only",
            STYLE_PROVIDER="openai",
            STYLE_PAID="yes",
            STYLE_PRICING=json.dumps(self.rates),
        )
        env.start()
        self.addCleanup(env.stop)

    def store(self, name):
        root = self.root / name
        root.mkdir()
        store = Store(root)
        with store.transaction(True) as db:
            db.execute(
                "INSERT INTO projects VALUES(?,?,?,0,0)", (PID, "Test", q.now())
            )
        return store

    def test_crashes(self):
        phases = ("before", "intent", "sent", "received", "settle", "receipt", "commit")
        with_receipt = ("settle", "receipt", "commit")
        with_settled = ("receipt", "commit")
        for phase in phases:
            with self.subTest(phase=phase):
                store = self.store(phase)
                if phase != "before":
                    submit(store)
                result = subprocess.run(
                    [sys.executable, "-B", __file__, str(store.root), phase],
                    env=dict(os.environ, PYTHONPATH="."),
                )
                self.assertEqual(result.returncode, 78 if phase == "commit" else 77)
                with store.transaction(True) as db:
                    self.assertFalse(q.snapshot(db, PID)["history"])
                    if phase == "before":
                        self.assertFalse(q.jobs(db))
                        continue
                    j = q.jobs(db)[0]
                    self.assertEqual("receipt" in j, phase in with_receipt)
                    j["record"]["attempts"][0]["lease_expires_at"] = q.now(-1)
                    db.execute("UPDATE style_jobs SET body=?", (q.encode(j),))
                for _ in range(2):
                    child(store.root, "restart")
                sent = store.root / "sent"
                self.assertEqual(
                    sent.read_text() if sent.exists() else "",
                    "" if phase == "intent" else "send\n",
                )
                with store.transaction(True) as db:
                    j = q.jobs(db)[0]
                    if phase in with_settled:
                        self.assertEqual(j["record"]["status"], "failed")
                        self.assertEqual(j["record"]["error_code"], "expired_attempt")
                        self.assertEqual(j["estimated_cost"], 961500)
                        self.assertEqual(j["hold"], 0)
                        self.assertEqual(j["reserved"], 0)
                    elif phase == "settle":
                        self.assertEqual(j["record"]["status"], q.UNKNOWN)
                        self.assertEqual(j["billing"], "unknown")
                        self.assertEqual(j["hold"], j["maximum"])
                        r = j["record"]
                        action = dict(
                            command="job_action",
                            payload=dict(
                                job_id=r["job_id"],
                                action="reconcile",
                                reason="verified",
                                expected_row_version=r["row_version"],
                                rerun_nonce=None,
                                evidence_refs=[],
                            ),
                        )
                        q.command(db, PID, "action", action, "first")
                        with self.assertRaises(q.Fault):
                            q.command(db, PID, "action", action, "again")
                        self.assertEqual(len(q.snapshot(db, PID)["history"]), 0)
                        self.assertEqual(q.jobs(db)[0]["estimated_cost"], 961500)
                        self.assertEqual(q.jobs(db)[0]["hold"], 0)
                        self.assertEqual(q.jobs(db)[0]["record"]["status"], "failed")
                    else:
                        self.assertEqual(j["record"]["status"], q.UNKNOWN)
                        self.assertEqual(j["billing"], "unknown")
                        self.assertEqual(j["reserved"], 0)
                        self.assertEqual(j["hold"], j["maximum"])
                        self.assertIsNone(j["estimated_cost"])
                        self.assertIsNone(j["bill"])
                print(phase, "OK")

    def test_money(self):
        store = self.store("race")
        _, bound = api.quote(self.rates, q.prompt("spring"))
        self.rates.update(single=bound, project=bound)
        os.environ["STYLE_PRICING"] = json.dumps(self.rates)

        def compete(i):
            try:
                return bool(submit(store, str(i)))
            except q.Fault as e:
                self.assertEqual(e.code, "budget")
                return False

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(compete, range(4))), 1)
        with store.transaction(True) as db:
            j = q.claim(db)
            j["record"]["attempts"][0]["fence"] = 99
            with self.assertRaises(q.Fault):
                q.guarded(db, j)

    def test_transport(self):
        store = self.store("transport")
        submit(store)
        with patch.object(api.http.client, "HTTPSConnection") as factory:
            conn = factory.return_value
            res = conn.getresponse.return_value
            res.status = 200
            res.read.return_value = q.encode(provider_response())
            res.getheader.return_value = "req_test"
            q.tick(store)
            conn.request.assert_called_once()
            self.assertEqual(conn.request.call_args.args, ("POST", "/v1/chat/completions"))
            with store.transaction() as db:
                j = q.jobs(db)[0]
                self.assertEqual(j["record"]["status"], "succeeded")
                self.assertEqual(j["estimated_cost"], 961500)
                self.assertEqual(j["reserved"], 0)
                self.assertIsNone(j["bill"])
                self.assertNotIn("offline-only", str(j))
                self.assertEqual(
                    conn.request.call_args.kwargs["headers"]["X-Client-Request-Id"],
                    j["client_id"],
                )

    def test_blocked(self):
        for field, value in [
            ("model", "other"),
            ("input", 0),
            ("verified", q.now(-800000)),
            ("currency", "EUR"),
        ]:
            with patch.dict(
                os.environ,
                STYLE_PRICING=json.dumps(dict(self.rates, **{field: value})),
            ):
                self.assertIsNone(api.policy())
        with patch.dict(os.environ, STYLE_PAID="no"):
            self.assertIsNone(api.policy())
        with patch.dict(os.environ, STYLE_MODELS="gpt-other-model"):
            self.assertIsNone(api.policy())

    def test_unknown_risk(self):
        store = self.store("unknown")
        submit(store)
        with patch.object(api.http.client, "HTTPSConnection") as factory:
            factory.return_value.getresponse.side_effect = TimeoutError
            q.tick(store)
            q.tick(store)
            factory.return_value.request.assert_called_once()
        with store.transaction() as db:
            old = q.jobs(db)[0]
        with self.assertRaises(q.Fault):
            submit(store, "other")
        new = submit(store, "other", old["record"]["job_id"])
        self.assertNotEqual(new["job_id"], old["record"]["job_id"])
        with store.transaction() as db:
            self.assertEqual(q.jobs(db)[0], old)

    def test_pre_send_refusal_not_unknown(self):
        store = self.store("refusal")
        submit(store)
        with patch.object(q, "policy", side_effect=[self.rates, None]):
            q.tick(store)
        with store.transaction() as db:
            j = q.jobs(db)[0]
            self.assertEqual(j["record"]["status"], "cancelled")
            self.assertEqual(j["billing"], "not_sent")
            self.assertEqual(j["reserved"], 0)
            self.assertEqual(j["hold"], 0)

    def test_budget_breach(self):
        store = self.store("breach")
        submit(store)
        with store.transaction(True) as db:
            claimed = q.claim(db)
        with store.transaction(True) as db:
            j = q.read_job(db, claimed["record"]["job_id"])
            client_id = j["client_id"]
            j["maximum"] = 11508000
            j["reserved"] = 11508000
            j["estimated_input"] = 1000
            db.execute(
                "UPDATE style_jobs SET body=? WHERE id=?",
                (q.encode(j), j["record"]["job_id"]),
            )
        receipt = make_receipt(
            request_id=client_id,
            usage=dict(input=101200, cached=0, output=0, total_tokens=101200),
        )
        with store.transaction(True) as db:
            q.record_receipt(db, claimed, receipt)
            q.settle_receipt(db, claimed)
        with store.transaction(True) as db:
            q.commit_output(db, claimed)
            j = q.jobs(db)[0]
            self.assertEqual(j["record"]["status"], q.BREACH)
            self.assertEqual(j["billing"], "breach")
            self.assertEqual(j["estimated_cost"], 75900000)
            self.assertEqual(j["reserved"], 0)
            self.assertEqual(j["hold"], 0)
            self.assertFalse(q.snapshot(db, PID)["history"])
            self.assertEqual(j["breach"]["maximum"], 11508000)
            with self.assertRaises(q.Fault) as err:
                q.command(db, PID, "suggest", BODY, "new", "paid:0:v1:")
            self.assertEqual(err.exception.code, "budget_breach")
        # Human acknowledge releases the send gate; the recorded breach cost
        # still occupies the project budget and is preserved.
        with store.transaction(True) as db:
            j = q.jobs(db)[0]
            action = dict(
                command="job_action",
                payload=dict(
                    job_id=j["record"]["job_id"],
                    action="acknowledge",
                    reason="checked",
                    expected_row_version=j["record"]["row_version"],
                    rerun_nonce=None,
                    evidence_refs=[],
                ),
            )
            q.command(db, PID, "action", action, "first")
            self.assertEqual(q.blocking(q.jobs(db, PID)), [])
            self.assertEqual(q.attention(q.jobs(db, PID)), [])

    def test_late_receipt(self):
        store = self.store("late")
        submit(store)
        with store.transaction(True) as db:
            claimed = q.claim(db)
        with store.transaction(True) as db:
            j = q.read_job(db, claimed["record"]["job_id"])
            client_id = j["client_id"]
            j["record"]["attempts"][0]["lease_expires_at"] = q.now(-1)
            db.execute(
                "UPDATE style_jobs SET body=? WHERE id=?",
                (q.encode(j), j["record"]["job_id"]),
            )
            q.claim(db)  # running -> unknown_outcome
        receipt = make_receipt(request_id=client_id)
        with store.transaction(True) as db:
            q.record_receipt(db, claimed, receipt)
        with store.transaction(True) as db:
            q.settle_receipt(db, claimed)
        with store.transaction(True) as db:
            q.commit_output(db, claimed)
            j = q.jobs(db)[0]
            self.assertEqual(j["record"]["status"], "failed")
            self.assertEqual(j["record"]["error_code"], "expired_attempt")
            self.assertEqual(j["estimated_cost"], 961500)
            self.assertEqual(j["billing"], "pending_invoice")
            self.assertEqual(j["hold"], 0)
            self.assertFalse(q.snapshot(db, PID)["history"])
            # Duplicate identical receipt is a no-op; a different receipt conflicts.
            q.record_receipt(db, claimed, receipt)
            with self.assertRaises(q.Fault) as err:
                q.record_receipt(
                    db, claimed, make_receipt(request_id=client_id, trace="req_other")
                )
            self.assertEqual(err.exception.code, "receipt_conflict")

    def test_wrong_identity_receipt(self):
        store = self.store("identity")
        submit(store)
        with store.transaction(True) as db:
            claimed = q.claim(db)
        with store.transaction(True) as db:
            with self.assertRaises(q.Fault) as err:
                q.record_receipt(
                    db,
                    claimed,
                    make_receipt(request_id="wrong-client", trace="req_other"),
                )
            self.assertEqual(err.exception.code, "receipt")

    def test_invalid_output(self):
        store = self.store("invalid")
        variants = [
            None,
            "",
            {"name": "not a string"},
            ["list"],
            "{not json",
        ]
        for i, content in enumerate(variants):
            with self.subTest(content=content):
                submit(store, "inv" + str(i))
                with store.transaction(True) as db:
                    claimed = q.claim(db)
                with store.transaction(True) as db:
                    client_id = q.read_job(db, claimed["record"]["job_id"])["client_id"]
                with store.transaction(True) as db:
                    q.record_receipt(
                        db, claimed, make_receipt(request_id=client_id, content=content)
                    )
                    q.settle_receipt(db, claimed)
                with store.transaction(True) as db:
                    q.commit_output(db, claimed)
                    j = q.jobs(db)[i]
                    self.assertEqual(j["record"]["status"], "failed")
                    self.assertEqual(j["record"]["error_code"], "invalid_output")
                    self.assertEqual(j["estimated_cost"], 961500)
                    self.assertFalse(q.snapshot(db, PID)["history"])

    def test_usage_missing_is_unknown(self):
        store = self.store("missing-usage")
        submit(store)
        with patch.object(api.http.client, "HTTPSConnection") as factory:
            res = factory.return_value.getresponse.return_value
            res.status = 200
            data = provider_response()
            del data["usage"]
            res.read.return_value = q.encode(data)
            res.getheader.return_value = "req_test"
            q.tick(store)
        with store.transaction() as db:
            j = q.jobs(db)[0]
            self.assertEqual(j["record"]["status"], q.UNKNOWN)
            self.assertEqual(j["billing"], "unknown")
            self.assertEqual(j["hold"], j["maximum"])
            self.assertIsNone(j["estimated_cost"])

    def test_claim_blocked_by_breach(self):
        store = self.store("gate")
        os.environ["STYLE_PRICING"] = json.dumps(dict(self.rates, project=50000000))
        submit(store, "A")
        submit(store, "B")
        with store.transaction(True) as db:
            a = q.claim(db)
            b_id = next(
                j["record"]["job_id"]
                for j in q.jobs(db)
                if j["record"]["job_id"] != a["record"]["job_id"]
            )
        with store.transaction(True) as db:
            j = q.read_job(db, a["record"]["job_id"])
            client = j["client_id"]
            j["maximum"] = 11508000
            j["reserved"] = 11508000
            j["estimated_input"] = 1000
            db.execute(
                "UPDATE style_jobs SET body=? WHERE id=?",
                (q.encode(j), j["record"]["job_id"]),
            )
        rec = make_receipt(
            request_id=client,
            usage=dict(input=101200, cached=0, output=0),
        )
        with store.transaction(True) as db:
            q.record_receipt(db, a, rec)
            q.settle_receipt(db, a)
        sent = []

        def send(path, body, rid, *, timeout, max_bytes):
            sent.append(rid)
            return provider_response()

        q.tick(store, api.OpenAI(api.MODEL, send))
        self.assertEqual(sent, [])
        with store.transaction() as db:
            b = q.read_job(db, b_id)
            self.assertEqual(b["record"]["status"], "cancelled")
            self.assertEqual(b["billing"], "not_sent")
            self.assertEqual(b["reserved"], 0)
        # Acknowledge the breach, then a new request must still re-check the
        # actual remaining budget and cannot bypass it.
        with store.transaction(True) as db:
            a = q.read_job(db, a["record"]["job_id"])
            action = dict(
                command="job_action",
                payload=dict(
                    job_id=a["record"]["job_id"],
                    action="acknowledge",
                    reason="human checked",
                    expected_row_version=a["record"]["row_version"],
                    rerun_nonce=None,
                    evidence_refs=[],
                ),
            )
            q.command(db, PID, "action", action, "ack")
        with self.assertRaises(q.Fault) as err:
            submit(store, "C")
        self.assertEqual(err.exception.code, "budget")

    def test_invalid_usage_stays_unknown(self):
        usages = [
            dict(input="bad", cached=0, output=0),
            dict(input=0, cached=0, output=10),
            dict(input=10, cached=20, output=0),
            dict(input=10, cached=0, output=-1),
            dict(input=10, cached=0, output=999999),
        ]
        for i, usage in enumerate(usages):
            with self.subTest(usage=usage):
                store = self.store("bad-usage" + str(i))
                submit(store)
                with store.transaction(True) as db:
                    claimed = q.claim(db)
                with store.transaction(True) as db:
                    client = q.read_job(db, claimed["record"]["job_id"])["client_id"]
                rec = make_receipt(request_id=client, usage=usage)
                with store.transaction(True) as db:
                    q.record_receipt(db, claimed, rec)
                    q.settle_receipt(db, claimed)
                    q.commit_output(db, claimed)
                    j = q.read_job(db, claimed["record"]["job_id"])
                    self.assertEqual(j["record"]["status"], q.UNKNOWN)
                    self.assertEqual(j["record"]["error_code"], "invalid_usage")
                    self.assertEqual(j["billing"], "unknown")
                    self.assertGreater(j["hold"], 0)
                    self.assertEqual(j["recovery"], "receipt")
                    self.assertFalse(q.snapshot(db, PID)["history"])

    def test_refusal_and_truncation_no_draft(self):
        variants = [
            dict(refusal="blocked by policy"),
            dict(finish_reason="length"),
            dict(finish_reason="content_filter"),
            dict(role="user"),
        ]
        for i, variant in enumerate(variants):
            with self.subTest(variant=variant):
                store = self.store("refusal" + str(i))
                submit(store)
                data = provider_response()
                data["choices"][0]["finish_reason"] = variant.get(
                    "finish_reason", "stop"
                )
                if "refusal" in variant:
                    data["choices"][0]["message"]["refusal"] = variant["refusal"]
                if "role" in variant:
                    data["choices"][0]["message"]["role"] = variant["role"]
                with patch.object(api.http.client, "HTTPSConnection") as factory:
                    res = factory.return_value.getresponse.return_value
                    res.status = 200
                    res.read.return_value = q.encode(data)
                    res.getheader.return_value = "req_test"
                    q.tick(store)
                with store.transaction() as db:
                    j = q.jobs(db)[0]
                    self.assertEqual(j["record"]["status"], "failed")
                    self.assertEqual(j["record"]["error_code"], "invalid_output")
                    self.assertEqual(j["estimated_cost"], 961500)
                    self.assertFalse(q.snapshot(db, PID)["history"])

    def test_acknowledge_cas(self):
        store = self.store("ack")
        os.environ["STYLE_PRICING"] = json.dumps(dict(self.rates, project=50000000))
        submit(store)
        with store.transaction(True) as db:
            claimed = q.claim(db)
        with store.transaction(True) as db:
            j = q.read_job(db, claimed["record"]["job_id"])
            client = j["client_id"]
            j["maximum"] = 11508000
            j["reserved"] = 11508000
            j["estimated_input"] = 1000
            db.execute(
                "UPDATE style_jobs SET body=? WHERE id=?",
                (q.encode(j), j["record"]["job_id"]),
            )
        rec = make_receipt(
            request_id=client,
            usage=dict(input=101200, cached=0, output=0),
        )
        with store.transaction(True) as db:
            q.record_receipt(db, claimed, rec)
            q.settle_receipt(db, claimed)
        with store.transaction(True) as db:
            j = q.read_job(db, claimed["record"]["job_id"])
            before = j["record"]["row_version"]
            updated_before = j["record"]["updated_at"]
            action = dict(
                command="job_action",
                payload=dict(
                    job_id=j["record"]["job_id"],
                    action="acknowledge",
                    reason="human checked",
                    expected_row_version=before,
                    rerun_nonce=None,
                    evidence_refs=[],
                ),
            )
            q.command(db, PID, "action", action, "ack")
            j = q.read_job(db, claimed["record"]["job_id"])
            self.assertEqual(j["billing"], "breach_acknowledged")
            self.assertEqual(j["record"]["row_version"], before + 1)
            self.assertNotEqual(j["record"]["updated_at"], updated_before)
            self.assertIn(
                "human checked", [row[2] for row in j["audit"]]
            )
            with self.assertRaises(q.Fault):
                q.command(db, PID, "action", action, "ack2")


class PaidApi(test_api.unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root)
        self.c = test_api.TestClient(
            test_api.build(self.store, 8766),
            base_url=test_api.URL,
            headers={"Origin": test_api.URL},
        )
        token = (self.root / "pair.key").read_text()
        result = self.c.post("/pair", headers={"X-Pair": token})
        self.c.headers.update({"X-CSRF-Token": result.json()["csrf"]})
        created = self.c.post(
            "/projects",
            json={"name": "Pilot", "target": "godot4"},
            headers={"Idempotency-Key": "first"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.pid = created.json()["project_id"]
        self.url = f"/api/v1/projects/{self.pid}/styles"
        rates = dict(
            model=api.MODEL,
            version="v1",
            currency="USD",
            verified=q.now(-10),
            input=750,
            cached=75,
            output=4500,
            single=50000000,
            project=100000000,
        )
        env = patch.dict(
            os.environ,
            STYLE_API_KEY="offline-only",
            STYLE_PROVIDER="openai",
            STYLE_PAID="yes",
            STYLE_PRICING=json.dumps(rates),
        )
        env.start()
        self.addCleanup(env.stop)

    def suggest(self, key="dup", brief="spring"):
        return self.c.post(
            self.url + "/suggest",
            json=dict(
                command="suggest_style",
                payload=dict(brief=brief, source_artifacts=[]),
            ),
            headers={"Idempotency-Key": key, "X-Confirm": "paid:0:v1:"},
        )

    def test_idempotent_paid(self):
        first = self.suggest()
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json(), self.suggest().json())
        self.assertEqual(self.suggest(brief="other").status_code, 409)
        with self.store.transaction() as db:
            self.assertEqual(len(q.jobs(db, self.pid)), 1)

    def test_archive_gating(self):
        self.assertEqual(self.suggest("job").status_code, 200)
        blocked = self.c.delete(
            f"/projects/{self.pid}",
            headers={"If-Match": '"0"', "Idempotency-Key": "arch1"},
        )
        self.assertEqual(blocked.status_code, 409, blocked.text)
        self.assertEqual(blocked.json()["error"]["code"], "paid_attention")
        with self.store.transaction() as db:
            j = q.jobs(db, self.pid)[0]
            rid = j["record"]["row_version"]
            job_id = j["record"]["job_id"]
        self.c.post(
            self.url + "/action",
            json=dict(
                command="job_action",
                payload=dict(
                    job_id=job_id,
                    action="cancel",
                    reason="cleanup",
                    expected_row_version=rid,
                    rerun_nonce=None,
                    evidence_refs=[],
                ),
            ),
            headers={"Idempotency-Key": "cancel1"},
        )
        archived = self.c.delete(
            f"/projects/{self.pid}",
            headers={"If-Match": '"0"', "Idempotency-Key": "arch2"},
        )
        self.assertEqual(archived.status_code, 204, archived.text)

    def test_archive_race(self):
        self.assertEqual(self.suggest("job").status_code, 200)
        with self.store.transaction() as db:
            j = q.jobs(db, self.pid)[0]
            job_id = j["record"]["job_id"]
            rid = j["record"]["row_version"]
        cancel_action = dict(
            command="job_action",
            payload=dict(
                job_id=job_id,
                action="cancel",
                reason="cleanup",
                expected_row_version=rid,
                rerun_nonce=None,
                evidence_refs=[],
            ),
        )
        barrier = threading.Barrier(2)
        outcomes = []

        def cancel():
            barrier.wait()
            with self.store.transaction(True) as db:
                q.command(db, self.pid, "action", cancel_action, "c1")
            outcomes.append("cancelled")

        def archive():
            barrier.wait()
            try:
                service.mutate(
                    self.store,
                    "local",
                    "DELETE",
                    "arch",
                    {"expected_row_version": 0},
                    self.pid,
                )
                outcomes.append("archived")
            except q.Fault as e:
                outcomes.append("blocked:" + e.code)

        with ThreadPoolExecutor(2) as pool:
            pool.submit(cancel)
            pool.submit(archive)
        self.assertIn("cancelled", outcomes)
        if "archived" not in outcomes:
            self.assertIn("blocked:paid_attention", outcomes)
            service.mutate(
                self.store,
                "local",
                "DELETE",
                "arch2",
                {"expected_row_version": 0},
                self.pid,
            )
        with self.store.transaction() as db:
            row = db.execute(
                "SELECT archived FROM projects WHERE project_id=?", (self.pid,)
            ).fetchone()
            self.assertEqual(row[0], 1)
            self.assertEqual(q.attention(q.jobs(db, self.pid)), [])

    def test_reconcile_bad_content_no_500(self):
        self.assertEqual(self.suggest("job").status_code, 200)
        with self.store.transaction(True) as db:
            claimed = q.claim(db)
        with self.store.transaction(True) as db:
            j = q.read_job(db, claimed["record"]["job_id"])
            j["record"]["attempts"][0]["lease_expires_at"] = q.now(-1)
            db.execute(
                "UPDATE style_jobs SET body=? WHERE id=?",
                (q.encode(j), j["record"]["job_id"]),
            )
            q.claim(db)
            current = q.read_job(db, claimed["record"]["job_id"])
        with self.store.transaction(True) as db:
            client_id = q.read_job(db, claimed["record"]["job_id"])["client_id"]
            q.record_receipt(
                db, claimed, make_receipt(request_id=client_id, content={"bad": True})
            )
        r = self.c.post(
            self.url + "/action",
            json=dict(
                command="job_action",
                payload=dict(
                    job_id=claimed["record"]["job_id"],
                    action="reconcile",
                    reason="verified",
                    expected_row_version=current["record"]["row_version"],
                    rerun_nonce=None,
                    evidence_refs=[],
                ),
            ),
            headers={"Idempotency-Key": "rec1"},
        )
        self.assertEqual(r.status_code, 200, r.text)
        with self.store.transaction() as db:
            j = q.jobs(db, self.pid)[0]
            self.assertEqual(j["record"]["status"], "failed")
            self.assertEqual(j["estimated_cost"], 961500)


if __name__ == "__main__":
    child(Path(sys.argv[1]), sys.argv[2])
