from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import yaml

from .models import Node


def _safe_name(name: str, index: int, used: set[str]) -> str:
    clean = " ".join(name.split()).strip() or f"node-{index:03d}"
    candidate = clean[:80]
    suffix = 2
    while candidate in used:
        candidate = f"{clean[:70]}-{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def prepare_names(nodes: list[Node]) -> None:
    used: set[str] = {"AUTO", "PROXY", "BENCHMARK", "DIRECT"}
    for index, node in enumerate(nodes, start=1):
        node.name = _safe_name(node.name, index, used)
        if node.clash:
            node.clash["name"] = node.name


def _rename_uri(uri: str, scheme: str, name: str) -> str:
    if scheme == "vmess" and uri.startswith("vmess://"):
        try:
            encoded = uri.split("://", 1)[1].split("#", 1)[0]
            padded = encoded + "=" * (-len(encoded) % 4)
            payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
            payload["ps"] = name
            rendered = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            return "vmess://" + base64.urlsafe_b64encode(rendered).decode("ascii").rstrip("=")
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError, binascii.Error):
            return uri
    main = uri.split("#", 1)[0]
    return f"{main}#{quote(name, safe='')}"


def _rank(nodes: list[Node], *, stable: bool = False, fast: bool = False) -> list[Node]:
    eligible = [node for node in nodes if node.clash and node.latency_ms is not None]
    if stable:
        eligible = [
            node for node in eligible
            if node.metadata.get("latency_sample_count", 0) >= 2
            and node.metadata.get("latency_jitter_ms") is not None
        ]
        eligible.sort(key=lambda node: (
            node.metadata.get("latency_jitter_ms", 10**9),
            node.metadata.get("latency_p95_ms", 10**9),
            node.latency_ms or 10**9,
            -(node.speed_mbps or 0),
        ))
    elif fast:
        eligible = [node for node in eligible if node.speed_mbps is not None]
        eligible.sort(key=lambda node: (
            -(node.speed_mbps or 0),
            node.latency_ms or 10**9,
        ))
    else:
        eligible.sort(key=lambda node: (
            node.metadata.get("latency_jitter_ms", 10**9),
            -(node.speed_mbps or 0),
            node.latency_ms or 10**9,
        ))
    return eligible[:20]


def _proxy_groups(nodes: list[Node]) -> list[dict]:
    names = [node.name for node in nodes if node.clash]
    if not names:
        return [{"name": "🚀 日常使用", "type": "select", "proxies": ["DIRECT"]}]

    stable = _rank(nodes, stable=True)
    fast = _rank(nodes, fast=True)
    daily = _rank(nodes) or nodes[:20]
    stable_names = [node.name for node in stable] or ["DIRECT"]
    fast_names = [node.name for node in fast] or ["DIRECT"]
    daily_names = [node.name for node in daily if node.clash]

    groups = [
        {
            "name": "🚀 日常使用（综合优选）",
            "type": "url-test",
            "url": "https://www.google.com/generate_204",
            "interval": 300,
            "tolerance": 80,
            "proxies": daily_names,
        },
        {
            "name": "🛡️ 稳定连接（多轮复测）",
            "type": "url-test",
            "url": "https://www.google.com/generate_204",
            "interval": 600,
            "tolerance": 50,
            "proxies": stable_names,
        },
        {
            "name": "⚡ 高速应用（已完成速度测试）",
            "type": "url-test",
            "url": "https://www.google.com/generate_204",
            "interval": 600,
            "tolerance": 100,
            "proxies": fast_names,
        },
        {
            "name": "🤖 Gemini候选（稳定性筛选，非风控认证）",
            "type": "select",
            "proxies": stable_names,
        },
        {
            "name": "🔁 故障备用",
            "type": "fallback",
            "url": "https://www.google.com/generate_204",
            "interval": 300,
            "proxies": stable_names,
        },
        {"name": "🧪 手动选择节点", "type": "select", "proxies": names},
        {"name": "🌐 直连", "type": "select", "proxies": ["DIRECT"]},
    ]
    return groups


def write_outputs(output_dir: Path, nodes: list[Node], source_errors: list[dict[str, str]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    prepare_names(nodes)

    uris = [_rename_uri(node.uri, node.scheme, node.name) for node in nodes if node.uri]
    raw = "\n".join(uris) + ("\n" if uris else "")
    encoded = base64.b64encode(raw.encode("utf-8")).decode("ascii")
    (output_dir / "v2ray.txt").write_text(encoded + "\n", encoding="ascii")
    (output_dir / "v2ray-raw.txt").write_text(raw, encoding="utf-8")

    proxies = [node.clash for node in nodes if node.clash]
    clash_config = {
        "mixed-port": 7890,
        "allow-lan": False,
        "mode": "rule",
        "log-level": "warning",
        "ipv6": False,
        "proxies": proxies,
        "proxy-groups": _proxy_groups(nodes),
        "rules": ["MATCH,🚀 日常使用（综合优选）"],
    }
    (output_dir / "clash.yaml").write_text(
        yaml.safe_dump(clash_config, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "node_count": len(nodes),
        "quality_recheck_count": sum(bool(node.metadata.get("latency_sample_count")) for node in nodes),
        "source_errors": source_errors,
        "nodes": [node.report_dict() for node in nodes],
        "limitations": [
            "Latency and speed measurements reflect the runner network, not every end user's location.",
            "IP reputation, residential status, and Google account eligibility are not measured; the Gemini group is only a network-quality candidate list, not an account-safety guarantee.",
            "A/B independent regional pools require measurements from both A and B networks.",
        ],
    }
    (output_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    rows = "".join(
        f"<tr><td>{index}</td><td>{node.name}</td><td>{node.scheme}</td>"
        f"<td>{node.latency_ms or '-'} ms</td><td>{node.speed_mbps or '-'} Mbps</td>"
        f"<td>{node.metadata.get('latency_jitter_ms', '-')} ms</td></tr>"
        for index, node in enumerate(nodes, start=1)
    )
    page = f"""<!doctype html>
<meta charset="utf-8">
<title>Node subscriptions</title>
<style>body{{font:16px system-ui,sans-serif;max-width:1100px;margin:40px auto;padding:0 20px}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #ddd;padding:8px;text-align:left}}code{{background:#f3f3f3;padding:2px 4px}}</style>
<h1>场景化节点订阅</h1>
<p>生成时间 {report['generated_at']}；通过基础测试节点 {len(nodes)} 个。</p>
<p>分组：日常综合优选 / 稳定连接 / 高速应用 / Gemini候选（稳定性筛选，非风控认证）/ 故障备用 / 手动选择。</p>
<p>注意：本报告不代表 A/B 两地实测，也不提供 IP 纯净度或账号安全保证。</p>
<ul><li><a href="v2ray.txt">V2Ray Base64 subscription</a></li><li><a href="clash.yaml">Clash/Mihomo config</a></li><li><a href="v2ray-raw.txt">Raw links</a></li><li><a href="report.json">JSON report</a></li></ul>
<table><thead><tr><th>#</th><th>节点</th><th>协议</th><th>延迟</th><th>速度</th><th>波动</th></tr></thead><tbody>{rows}</tbody></table>
"""
    (output_dir / "index.html").write_text(page, encoding="utf-8")
