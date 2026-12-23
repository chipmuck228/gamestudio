"""Unified, fail-closed config for three AI providers. No automatic calls."""

import os
import re
import json
import httpx
from pathlib import Path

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


def config_path():
    return Path(os.getenv("DATA_ROOT", ".local")) / "ai.json"


def load_config():
    try:
        return json.loads(config_path().read_text())
    except Exception:
        return {}


def save_config(cfg):
    config_path().parent.mkdir(parents=True, exist_ok=True)
    config_path().write_text(json.dumps(cfg, sort_keys=True, indent=2))


def env(name):
    return os.getenv("AI_" + name.upper() + "_" + "API_KEY") or load_config().get(name, {}).get("api_key", "")


def model(name, kind):
    key = f"AI_{name.upper()}_{kind.upper()}_MODEL"
    return os.getenv(key) or load_config().get(name, {}).get(kind + "_model", "")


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
    transport = httpx.HTTPTransport(proxy=proxy or None, trust_env=False)
    return httpx.Client(
        base_url=cfg["base"],
        timeout=timeout,
        transport=transport,
        follow_redirects=False,
        headers={"Authorization": "Bearer " + env(name)} if env(name) else {},
    )


def chat_endpoint(name):
    return "/v1/chat/completions" if name != "gemini" else "/v1beta/models/{model}:generateContent"


def adapters(name):
    """Return closed adapters. Real calls remain disabled until authorized."""

    def complete(prompt, model=None):
        if not env(name) or not allowed(name, "text", model or model(name, "text")):
            raise RuntimeError("provider not authorized")
        with client(name) as c:
            return c, chat_endpoint(name)

    return {"complete": complete}


def allowed(name, kind, requested):
    configured = model(name, kind)
    return bool(
        env(name)
        and configured
        and requested == configured
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,127}", requested)
    )
