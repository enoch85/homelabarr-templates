#!/usr/bin/env python3
"""Update README.md stats from index.json so numbers never drift."""

import json
import re
import sys
from pathlib import Path


def fmt(n: int) -> str:
    return f"{n:,}"


def url_encode_number(n: int) -> str:
    """Format number with commas, then percent-encode commas for shields.io URLs."""
    return fmt(n).replace(",", "%2C")


def main():
    repo_root = Path(__file__).resolve().parent.parent
    index_path = repo_root / "index.json"
    readme_path = repo_root / "README.md"

    if not index_path.exists():
        print(f"Error: {index_path} not found. Run the index builder first.", file=sys.stderr)
        sys.exit(1)

    with open(index_path) as f:
        data = json.load(f)

    templates = data.get("templates", [])
    total_templates = data.get("totalTemplates", len(templates))
    unique_apps = data.get("uniqueApps", len(set(t.get("name", "") for t in templates)))
    quality_dist = data.get("qualityDistribution", {})
    gold = quality_dist.get("gold", 0)
    categories = data.get("categories", [])
    cat_count = len(categories) if isinstance(categories, list) else len(categories.keys())

    curated_count = sum(1 for t in templates if t.get("source") == "curated")
    community_count = sum(1 for t in templates if t.get("source") == "community")
    traefik_count = sum(1 for t in templates if t.get("hasTraefik"))
    healthcheck_count = sum(1 for t in templates if t.get("hasHealthcheck"))

    text = readme_path.read_text()

    # Badge URLs — match the shields.io pattern and replace the encoded number
    badge_replacements = {
        r"templates-[\d%2C,]+-blue": f"templates-{url_encode_number(total_templates)}-blue",
        r"unique_apps-[\d%2C,]+-green": f"unique_apps-{url_encode_number(unique_apps)}-green",
        r"gold_tier-[\d%2C,]+-gold": f"gold_tier-{url_encode_number(gold)}-gold",
        r"health_checks-[\d%2C,]+-brightgreen": f"health_checks-{url_encode_number(healthcheck_count)}-brightgreen",
        r"traefik_ready-[\d%2C,]+-purple": f"traefik_ready-{url_encode_number(traefik_count)}-purple",
        r"categories-\d+-orange": f"categories-{cat_count}-orange",
    }
    for pattern, replacement in badge_replacements.items():
        text = re.sub(pattern, replacement, text)

    # Prose stats
    text = re.sub(
        r"\*\*[\d,]+\+? unique self-hosted apps\*\*",
        f"**{fmt(unique_apps)}+ unique self-hosted apps**",
        text,
    )
    text = re.sub(
        r"\*\*[\d,]+\+? deployable Docker Compose YAMLs\*\*",
        f"**{fmt(total_templates)}+ deployable Docker Compose YAMLs**",
        text,
    )
    text = re.sub(
        r"across \d+ categories",
        f"across {cat_count} categories",
        text,
    )
    text = re.sub(
        r"all [\d,]+\+? apps",
        f"all {fmt(total_templates)}+ apps",
        text,
    )

    # Comparison line — update the "We have X+" number
    text = re.sub(
        r"We have [\d,]+\+",
        f"We have {fmt(unique_apps)}+",
        text,
    )

    # Section headers
    text = re.sub(
        r"Curated Templates \([\d,]+\)",
        f"Curated Templates ({fmt(curated_count)})",
        text,
    )
    text = re.sub(
        r"Community Apps \([\d,]+\+?\)",
        f"Community Apps ({fmt(community_count)})",
        text,
    )

    readme_path.write_text(text)
    print(f"Updated {readme_path} — {fmt(total_templates)} templates, {fmt(unique_apps)} apps, {cat_count} categories")


if __name__ == "__main__":
    main()
