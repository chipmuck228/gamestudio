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
    require(isinstance(content, str), "invalid_output")
    require(len(content.encode()) <= 32768, "output_limit")
    try:
        profile = json.loads(content)
    except (ValueError, TypeError, RecursionError):
        require(False, "invalid_output")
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


from .openai_http import OpenAI,policy


def enabled():
    return bool(policy()) or (os.getenv("STYLE_PROVIDER")=="synthetic" and os.getenv("STYLE_TEST")=="1")


def mode():
    if policy():
        return "openai_enabled"
    if os.getenv("STYLE_PROVIDER") == "synthetic" and os.getenv("STYLE_TEST") == "1":
        return "synthetic"
    if os.getenv("STYLE_PROVIDER") == "openai":
        return "openai_disabled"
    return "manual"


def hint():
    return {
        "manual": "手工创作模式。运行 scripts/stop.sh 后设置 STYLE_PROVIDER=synthetic STYLE_TEST=1 再启动，可切换为合成测试模式。",
        "synthetic": "合成测试模式：使用预设测试数据，不产生费用，不代表真实 AI 理解。",
        "openai_disabled": "真实 AI 尚未启用：需在服务端设置 STYLE_PROVIDER=openai、STYLE_PAID=yes、STYLE_API_KEY 与已核实的 STYLE_PRICING。",
        "openai_enabled": "真实 AI 已启用，但仍须通过授权与预算门禁后才发送请求。",
    }.get(mode(), "未知运行模式")


def reason():
    if policy():
        return "OpenAI · 标准 USD 费率"
    return "synthetic/test" if enabled() else "付费通道未授权或费率不可用，手工编辑可用"
