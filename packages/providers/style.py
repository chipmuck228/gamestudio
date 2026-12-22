"""No transport credentials enter job records. Paid transport is fail-closed."""

import json, os
from typing import Protocol
from packages.pipeline.core import schemas, encode, require, validators
from packages.domain.styles import check


class Provider(Protocol):
    def generate(self, prompt: str, request_id: str) -> dict: ...


def prompt(brief):
    return encode(
        dict(
            template="original-art-v1",
            brief=brief,
            target="godot4",
            instruction="Suggest original art only. Respect explicit camera, proportions, negative constraints and budgets. Never grant rights or approvals. No references.",
            schema=schemas["domain"]["$defs"]["StyleProfile"],
            category=schemas["domain"]["$defs"]["Category"],
        )
    ).decode()


def parse(content):
    require(len(content.encode()) <= 32768, "output_limit")
    profile = json.loads(content)
    encode(profile)
    require(
        validators["domain"]
        .evolve(schema=schemas["domain"]["$defs"]["StyleProfile"])
        .is_valid(profile),
        "invalid_output",
    )
    check(profile)
    require(all(b["max_triangles"] <= 100000 for b in profile["budgets"]), "budget")
    return profile


class Synthetic:
    def generate(self, prompt, request_id):
        profile = dict(
            name="Synthetic · 春光",
            art_direction="柔和天光与清晰剪影",
            palette=["#ffdede", "#597568", "#dcc99f"],
            negative_constraints=["无商标"],
            material_style="哑光",
            geometry_style="圆角低多边形",
            character_heads=3,
            camera=dict(pitch_degrees=45, yaw_degrees=0, projection="orthographic"),
            target="godot4",
            unit="m",
            reference_images=[],
            budgets=[
                dict(
                    category="prop",
                    max_triangles=1500,
                    max_texture_edge=512,
                    lod_required=False,
                )
            ],
        )
        return dict(
            content=encode(profile).decode(), request_id=request_id, usage={}, actual=0
        )


class OpenAI:
    """Chat Completions codec. No live transport until billing can be verified."""

    def __init__(self, model, transport):
        self.model = model
        self.transport = transport

    def generate(self, prompt, request_id):
        response = self.transport(
            "/v1/chat/completions",
            dict(
                model=self.model,
                messages=[dict(role="user", content=prompt)],
                max_completion_tokens=2048,
                response_format=dict(type="json_object"),
            ),
            request_id,
            timeout=30,
            max_bytes=65536,
        )
        choice = response["choices"][0]
        require(
            choice["finish_reason"] == "stop" and not choice["message"].get("refusal"),
            "refused",
        )
        return dict(
            content=choice["message"]["content"],
            request_id=response["id"],
            usage=response["usage"],
            actual=None,
        )


def enabled():
    return os.getenv("STYLE_PROVIDER") == "synthetic" and os.getenv("STYLE_TEST") == "1"


def reason():
    return (
        "synthetic/test"
        if enabled()
        else "付费通道未授权或缺乏可核验账单，手工编辑可用"
    )
