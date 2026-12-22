"""Offline scene prompt templating and a decodable synthetic image source."""

import hashlib
import json
import os
import struct
import zlib
from packages.pipeline.core import encode, sha


def enabled():
    return os.getenv("SCENE_PROVIDER") == "synthetic" and os.getenv("SCENE_TEST") == "1"


def mode():
    return "synthetic" if enabled() else "manual"


def hint():
    return (
        "合成测试模式：生成预设测试图片，不产生费用，不代表真实 AI 理解。"
        if enabled()
        else "手工上传模式：真实图像生成器尚未授权，请上传参考图。"
    )


def prompt(style, brief):
    camera = style.get("camera", {})
    return dict(
        positive=(
            f"{style.get('art_direction','')}。{brief}。"
            f"{camera.get('projection','orthographic')} 镜头，俯视 {camera.get('pitch_degrees',45)}°、"
            f"水平 {camera.get('yaw_degrees',0)}°。几何：{style.get('geometry_style','')}；"
            f"材质：{style.get('material_style','')}；色板：{'、'.join(style.get('palette',[]))}。"
        ).strip(),
        negative="、".join(style.get("negative_constraints", [])) or "",
        composition=dict(
            projection=camera.get("projection", "orthographic"),
            pitch_degrees=camera.get("pitch_degrees", 45),
            yaw_degrees=camera.get("yaw_degrees", 0),
        ),
    )


def png(width, height, rgb=(222, 174, 156)):
    raw = b"".join(
        b"\x00" + bytes(rgb) * width for _ in range(height)
    )

    def chunk(tag, payload):
        return (
            struct.pack(">I", len(payload))
            + tag
            + payload
            + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def synthetic(scene):
    data = png(320, 180)
    return dict(
        mime="image/png",
        bytes=len(data),
        sha256=sha(data),
        data=data,
        width_px=320,
        height_px=180,
    )
