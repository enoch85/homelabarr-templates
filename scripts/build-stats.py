#!/usr/bin/env python3
"""Generate STATS.md from index.json catalog data."""

import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path


def fmt(n: int) -> str:
    return f"{n:,}"


def pct(part: int, total: int) -> str:
    if total == 0:
        return "0.0%"
    return f"{part / total * 100:.1f}%"


def bar(part: int, total: int, width: int = 30) -> str:
    if total == 0:
        return ""
    filled = round(part / total * width)
    return "#" * filled + "." * (width - filled)


def parse_registry(image: str) -> str:
    if not image:
        return "unknown"
    if image.startswith("ghcr.io/"):
        return "ghcr.io"
    if image.startswith("lscr.io/"):
        return "lscr.io"
    if image.startswith("quay.io/"):
        return "quay.io"
    if image.startswith("gcr.io/"):
        return "gcr.io"
    if image.startswith("registry.gitlab.com/"):
        return "registry.gitlab.com"
    # No prefix means Docker Hub
    return "Docker Hub"


def main():
    repo_root = Path(__file__).resolve().parent.parent
    index_path = repo_root / "index.json"

    if not index_path.exists():
        print(f"Error: {index_path} not found. Run the index builder first.", file=sys.stderr)
        sys.exit(1)

    with open(index_path) as f:
        data = json.load(f)

    templates = data.get("templates", [])
    total = len(templates)
    generated = data.get("generated", datetime.now().isoformat())

    curated = [t for t in templates if t.get("source") == "curated"]
    community = [t for t in templates if t.get("source") == "community"]
    curated_count = len(curated)
    community_count = len(community)

    unique_apps = data.get("uniqueApps", len(set(t.get("name", "") for t in templates)))
    categories = data.get("categories", {})
    quality_dist = data.get("qualityDistribution", {})

    # Build per-category breakdowns from templates
    cat_details = {}
    for t in templates:
        cat = t.get("category", "uncategorized")
        if cat not in cat_details:
            cat_details[cat] = {"total": 0, "curated": 0, "community": 0, "gold": 0, "silver": 0, "bronze": 0}
        cat_details[cat]["total"] += 1
        if t.get("source") == "curated":
            cat_details[cat]["curated"] += 1
        else:
            cat_details[cat]["community"] += 1
        q = t.get("quality", "bronze")
        if q in ("gold", "silver", "bronze"):
            cat_details[cat][q] += 1

    # Feature coverage
    features = {
        "Traefik support": sum(1 for t in templates if t.get("hasTraefik")),
        "Authelia support": sum(1 for t in templates if t.get("hasAuthelia")),
        "Health checks": sum(1 for t in templates if t.get("hasHealthcheck")),
        "Resource limits": sum(1 for t in templates if t.get("hasResourceLimits")),
        "Named volumes": sum(1 for t in templates if t.get("hasNamedVolumes")),
    }

    # Top images
    image_counter = Counter(t.get("image", "unknown") for t in templates if t.get("image"))
    top_images = image_counter.most_common(20)

    # Registries
    registry_counter = Counter(parse_registry(t.get("image", "")) for t in templates)
    registries = registry_counter.most_common()

    # Networks
    network_counter = Counter()
    for t in templates:
        nets = t.get("networks", [])
        if not nets:
            network_counter["none (default bridge)"] += 1
        else:
            for n in nets:
                network_counter[n] += 1

    # Build markdown
    lines = []
    w = lines.append

    w("# HomelabARR Templates -- Catalog Statistics")
    w("")
    w(f"Generated: {generated}")
    w("")

    # Overview
    w("## Overview")
    w("")
    w(f"| Metric            | Count |")
    w(f"|-------------------|-------|")
    w(f"| Total templates   | {fmt(total)} |")
    w(f"| Unique apps       | {fmt(unique_apps)} |")
    w(f"| Curated templates | {fmt(curated_count)} |")
    w(f"| Community templates | {fmt(community_count)} |")
    w("")

    # Quality distribution
    gold = quality_dist.get("gold", sum(1 for t in templates if t.get("quality") == "gold"))
    silver = quality_dist.get("silver", sum(1 for t in templates if t.get("quality") == "silver"))
    bronze = quality_dist.get("bronze", sum(1 for t in templates if t.get("quality") == "bronze"))

    w("## Quality Distribution")
    w("")
    w(f"| Tier   | Count | Pct    | Bar                            |")
    w(f"|--------|-------|--------|--------------------------------|")
    w(f"| Gold   | {fmt(gold):>5} | {pct(gold, total):>6} | `{bar(gold, total)}` |")
    w(f"| Silver | {fmt(silver):>5} | {pct(silver, total):>6} | `{bar(silver, total)}` |")
    w(f"| Bronze | {fmt(bronze):>5} | {pct(bronze, total):>6} | `{bar(bronze, total)}` |")
    w("")

    # Categories
    w("## Categories")
    w("")
    w("| Category | Total | Curated | Community | Gold | Silver | Bronze |")
    w("|----------|-------|---------|-----------|------|--------|--------|")
    for cat in sorted(cat_details.keys()):
        d = cat_details[cat]
        w(f"| {cat} | {fmt(d['total'])} | {fmt(d['curated'])} | {fmt(d['community'])} | {fmt(d['gold'])} | {fmt(d['silver'])} | {fmt(d['bronze'])} |")
    w("")

    # Feature coverage
    w("## Feature Coverage")
    w("")
    w("| Feature          | Count | Coverage |")
    w("|------------------|-------|----------|")
    for feat, count in features.items():
        w(f"| {feat} | {fmt(count)} | {pct(count, total)} |")
    w("")

    # Top images
    w("## Top Docker Images")
    w("")
    w("| # | Image | Templates |")
    w("|---|-------|-----------|")
    for i, (img, count) in enumerate(top_images, 1):
        w(f"| {i} | `{img}` | {fmt(count)} |")
    w("")

    # Registries
    w("## Image Registries")
    w("")
    w("| Registry | Count | Share |")
    w("|----------|-------|-------|")
    for reg, count in registries:
        w(f"| {reg} | {fmt(count)} | {pct(count, total)} |")
    w("")

    # Networks
    w("## Network Modes")
    w("")
    w("| Network | Templates | Share |")
    w("|---------|-----------|-------|")
    for net, count in network_counter.most_common():
        w(f"| {net} | {fmt(count)} | {pct(count, total)} |")
    w("")

    output = "\n".join(lines)
    stats_path = repo_root / "STATS.md"
    stats_path.write_text(output)
    print(f"Wrote {stats_path} ({total} templates)")


if __name__ == "__main__":
    main()
