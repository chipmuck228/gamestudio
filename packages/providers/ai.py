"""Unified, fail-closed config for three AI providers. No automatic calls."""

import os
import re
import httpx

PROVIDERS = {
    "gemini": {
        "base": "https://generativelanguage.googleapis.com",
        "default_proxy": "http://127.0.0.1:7897",
        "models": ("text", "vision", "image"),
    },
    "deepseek": {
        "base": "https://api.deepseek.com",
        "default_proxy": "",
        "models": ("text",),
    },
    "openai": {
        "base": "https://api.openai.com",
        "default_proxy": "http://127.0.0.1:7897",
        "models": ("text", "vision", "image"),
    },
}


def env(name):
    return os.getenv("AI_" + name.upper() + "_" + "API_KEY", "")


def model(name, kind):
    return os.getenv(f"AI_{name.upper()}_{kind.upper()}_MODEL", "")


def status(name):
    cfg = PROVIDERS[name]
    key = env(name)
    models = {}
    for kind in cfg["models"]:
        m = model(name, kind)
        if m:
            models[kind] = m
    proxy = os.getenv(f"AI_{name.upper()}_PROXY", cfg["default_proxy"])
    return {
        "provider": name,
        "base": cfg["base"],
        "key_set": bool(key),
        "models": models,
        "proxy": proxy,
        "enabled": bool(key) and bool(models),
    }


def all_status():
    return {name: status(name) for name in PROVIDERS}


def client(name, timeout=30):
    cfg = PROVIDERS[name]
    proxy = os.getenv(f"AI_{name.upper()}_PROXY", cfg["default_proxy"])
    return httpx.Client(
        base_url=cfg["base"],
        timeout=timeout,
        proxy=proxy or None,
        headers={"Authorization": "Bearer " + env(name)} if env(name) else {},
    )


def allowed(name, kind, requested):
    configured = model(name, kind)
    return bool(
        env(name)
        and configured
        and requested == configured
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,127}", requested)
    )
