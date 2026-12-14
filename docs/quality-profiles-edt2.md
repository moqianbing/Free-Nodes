# Quality profiles and EDT2 compatibility

## What this branch changes

The generated Mihomo configuration uses scenario-oriented Chinese group names:

- 日常使用（综合优选）
- 稳定连接（多轮复测）
- 高速应用（速度优先）
- Gemini候选（稳定性筛选，非风控认证）
- 故障备用
- 手动选择节点

The stable list is limited to up to 20 nodes with repeated latency samples. The fast list is limited to up to 20 nodes with a completed download-speed test; if none have a completed speed test, the group falls back to DIRECT rather than pretending unmeasured nodes are fast. If fewer nodes pass, the list remains smaller; the builder does not pad it with weak candidates.

The benchmark rechecks up to 120 initial candidates for three additional latency samples and records median latency, sample range (jitter), and a p95-like sample statistic. This is runner-side screening, not a continuous uptime SLA.

## Important limitations

1. A GitHub-hosted runner or one self-hosted runner cannot establish independent A and B regional pools. Each location must run the same benchmark from its own network and publish its own result. Until that exists, the generated output is one runner-observed candidate pool, not two falsely labeled regional pools.
2. The project does not query a trustworthy IP reputation / residential-vs-datacenter database. Therefore the Gemini group is explicitly a network-quality candidate list only. It is not a clean-IP certification, does not predict account bans, and cannot guarantee Gemini access.
3. A clean-looking GeoIP country is not proof of residential IP reputation or Google account eligibility. Keep the same legitimate network location consistently and follow Google's supported-region and account rules.
4. Public free proxy nodes are third-party endpoints. Do not use them for sensitive logins, payment activity, or important accounts.

## EDT2

The EDT2 tutorial's custom preferred-IP API expects IP:port entries (and supports certain CSV/API subscription inputs). Free-Nodes outputs full proxy protocol records such as VLESS/VMess/Trojan/Shadowsocks in Clash/Mihomo format. These are different data models. This branch does not modify the existing EDT2 Pages deployment or claim a direct backend integration.

For now, import the Free-Nodes Clash subscription separately in Clash Verge Rev alongside the existing EDT2 profile. A future adapter would require a verified EDT2-supported input format and a deliberate mapping; proxy server URIs cannot be converted into Cloudflare preferred edge IPs by renaming fields.
