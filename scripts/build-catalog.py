#!/usr/bin/env python3
"""Generate CATALOG.md from index.json — a browsable table of every app."""

import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path


def main():
    repo_root = Path(__file__).resolve().parent.parent
    index_path = repo_root / "index.json"

    if not index_path.exists():
        print(f"Error: {index_path} not found. Run the index builder first.", file=sys.stderr)
        sys.exit(1)

    with open(index_path) as f:
        data = json.load(f)

    templates = data.get("templates", [])
    generated = data.get("generated", datetime.now().isoformat())

    # Deduplicate: group by (name, category), prefer curated over community
    app_map = {}
    for t in templates:
        key = (t.get("name", ""), t.get("category", "uncategorized"))
        source = t.get("source", "community")

        if key in app_map:
            existing_source = app_map[key]["_sources"]
            existing_source.add(source)
            # If existing is community and this is curated, replace with curated data
            if source == "curated" and app_map[key].get("source") != "curated":
                sources = app_map[key]["_sources"]
                app_map[key] = dict(t)
                app_map[key]["_sources"] = sources
        else:
            app_map[key] = dict(t)
            app_map[key]["_sources"] = {source}

    # Resolve source display
    for entry in app_map.values():
        sources = entry.pop("_sources")
        if len(sources) > 1:
            entry["_display_source"] = "Both"
        elif "curated" in sources:
            entry["_display_source"] = "Curated"
        else:
            entry["_display_source"] = "Community"

    # Group by category
    by_category = defaultdict(list)
    for entry in app_map.values():
        cat = entry.get("category", "uncategorized")
        by_category[cat].append(entry)

    # Sort apps within each category
    for cat in by_category:
        by_category[cat].sort(key=lambda t: t.get("displayName", t.get("name", "")).lower())

    sorted_cats = sorted(by_category.keys())
    total_unique = len(app_map)

    # Build markdown
    lines = []
    w = lines.append

    w("# HomelabARR Templates -- Full Catalog")
    w("")
    w(f"Generated: {generated}  ")
    w(f"Total unique apps: **{total_unique:,}**  ")
    w(f"Categories: **{len(sorted_cats)}**")
    w("")

    # Table of contents
    w("## Table of Contents")
    w("")
    for cat in sorted_cats:
        anchor = cat.lower().replace(" ", "-").replace("/", "-")
        count = len(by_category[cat])
        w(f"- [{cat}](#{anchor}) ({count})")
    w("")

    # Category sections
    for cat in sorted_cats:
        apps = by_category[cat]
        w(f"## {cat}")
        w("")
        w(f"{len(apps)} apps")
        w("")
        w("| App Name | Image | Quality | Traefik | Health Check | Source |")
        w("|----------|-------|---------|---------|--------------|--------|")

        for t in apps:
            name = t.get("displayName", t.get("name", ""))
            image = f"`{t.get('image', '')}`" if t.get("image") else ""
            quality = (t.get("quality", "bronze") or "bronze").capitalize()
            traefik = "Yes" if t.get("hasTraefik") else "No"
            health = "Yes" if t.get("hasHealthcheck") else "No"
            source = t.get("_display_source", "Community")
            w(f"| {name} | {image} | {quality} | {traefik} | {health} | {source} |")

        w("")

    # Footer
    w("---")
    w("")
    w(f"**Total unique apps:** {total_unique:,}  ")
    w(f"**Categories:** {len(sorted_cats)}  ")
    w(f"**Generated:** {generated}")
    w("")

    output = "\n".join(lines)
    catalog_path = repo_root / "CATALOG.md"
    catalog_path.write_text(output)
    print(f"Wrote {catalog_path} ({total_unique} unique apps across {len(sorted_cats)} categories)")


if __name__ == "__main__":
    main()
