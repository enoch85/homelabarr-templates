#!/usr/bin/env python3
"""Scan all Docker Compose YAML templates and generate index.json."""

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML not installed. Run: pip3 install pyyaml")
    sys.exit(1)

REPO_ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", ".github", "scripts", "examples", "node_modules"}

CURATED_CATEGORIES = {
    "ai", "backup", "cloud", "crypto", "downloads", "drivers",
    "game-servers", "home-automation", "media-management", "media-servers",
    "monitoring", "myapps", "networking", "other", "productivity",
    "security", "self-hosted", "selfhosted", "system", "transcoding",
    "virtual-desktops", "tools",
}


def humanize_name(filename: str) -> str:
    name = filename.replace("-", " ").replace("_", " ")
    words = []
    for word in name.split():
        if word.lower() in ("ai", "gpu", "cpu", "api", "ui", "vpn", "dns", "ip", "tv", "nfs", "ssh"):
            words.append(word.upper())
        elif word.lower() in ("webui",):
            words.append("WebUI")
        else:
            words.append(word.capitalize())
    return " ".join(words)


def sanitize_yaml_content(raw: str) -> str:
    """Replace ${VAR} patterns with placeholder strings so PyYAML doesn't choke."""
    return re.sub(r'\$\{([^}]+)\}', r'ENVVAR_\1', raw)


def extract_env_var_names(service: dict) -> list:
    env = service.get("environment", [])
    names = []
    if isinstance(env, list):
        for item in env:
            item = str(item)
            if "=" in item:
                key = item.split("=", 1)[0].strip().lstrip("- ")
                if key:
                    names.append(key)
    elif isinstance(env, dict):
        names = list(env.keys())
    return names


def extract_ports(service: dict) -> list:
    ports = service.get("ports", [])
    result = []
    for p in ports:
        p = str(p)
        # Strip protocol suffix for cleaner output
        result.append(p)
    return result


def has_traefik_labels(service: dict) -> bool:
    labels = service.get("labels", [])
    if isinstance(labels, list):
        return any("traefik" in str(l).lower() for l in labels)
    elif isinstance(labels, dict):
        return any("traefik" in str(k).lower() for k in labels)
    return False


def has_authelia(service: dict) -> bool:
    labels = service.get("labels", [])
    text = str(labels).lower()
    return "authelia" in text


def has_healthcheck(service: dict) -> bool:
    return "healthcheck" in service


def has_resource_limits(service: dict) -> bool:
    deploy = service.get("deploy", {})
    if isinstance(deploy, dict):
        return "resources" in deploy
    return False


def has_named_volumes(compose: dict) -> bool:
    return "volumes" in compose and isinstance(compose.get("volumes"), dict) and len(compose["volumes"]) > 0


def extract_networks(compose: dict, first_service: dict) -> list:
    nets = set()
    # From top-level networks
    top = compose.get("networks", {})
    if isinstance(top, dict):
        nets.update(top.keys())
    # From service-level networks
    svc_nets = first_service.get("networks", [])
    if isinstance(svc_nets, list):
        nets.update(str(n) for n in svc_nets)
    elif isinstance(svc_nets, dict):
        nets.update(svc_nets.keys())
    return sorted(nets)


def parse_template(yml_path: Path, source: str, category: str) -> Optional[dict]:
    raw = yml_path.read_text(encoding="utf-8", errors="replace")

    # Try parsing raw first, fall back to sanitized
    compose = None
    for content in [raw, sanitize_yaml_content(raw)]:
        try:
            compose = yaml.safe_load(content)
            break
        except yaml.YAMLError:
            continue

    if not compose or not isinstance(compose, dict):
        return None

    services = compose.get("services", {})
    if not services or not isinstance(services, dict):
        return None

    first_service_name = next(iter(services))
    first_service = services[first_service_name]
    if not isinstance(first_service, dict):
        return None

    name = yml_path.stem
    image = first_service.get("image", "")
    image = str(image) if image else ""

    traefik = has_traefik_labels(first_service)
    authelia = has_authelia(first_service)
    healthcheck = has_healthcheck(first_service)
    resource_limits = has_resource_limits(first_service)
    named_volumes = has_named_volumes(compose)

    if traefik and (healthcheck or resource_limits):
        quality = "gold"
    elif traefik or healthcheck:
        quality = "silver"
    else:
        quality = "bronze"

    restart = first_service.get("restart", "")
    restart = str(restart) if restart else ""

    return {
        "name": name,
        "displayName": humanize_name(name),
        "category": category,
        "source": source,
        "image": image,
        "ports": extract_ports(first_service),
        "hasTraefik": traefik,
        "hasAuthelia": authelia,
        "hasHealthcheck": healthcheck,
        "hasResourceLimits": resource_limits,
        "hasNamedVolumes": named_volumes,
        "envVars": extract_env_var_names(first_service),
        "networks": extract_networks(compose, first_service),
        "quality": quality,
        "restartPolicy": restart,
    }


def collect_templates() -> tuple:
    templates = []
    failures = 0

    # Curated: top-level category dirs
    for entry in sorted(REPO_ROOT.iterdir()):
        if not entry.is_dir():
            continue
        if entry.name in SKIP_DIRS or entry.name == "community":
            continue
        if entry.name not in CURATED_CATEGORIES:
            continue
        for yml in sorted(entry.glob("*.yml")):
            result = parse_template(yml, "curated", entry.name)
            if result:
                templates.append(result)
            else:
                failures += 1
                print(f"  SKIP (parse error): {yml.relative_to(REPO_ROOT)}")

    # Community: community/<category>/<app>.yml
    community_dir = REPO_ROOT / "community"
    if community_dir.is_dir():
        for cat_dir in sorted(community_dir.iterdir()):
            if not cat_dir.is_dir() or cat_dir.name in SKIP_DIRS:
                continue
            for yml in sorted(cat_dir.glob("*.yml")):
                result = parse_template(yml, "community", cat_dir.name)
                if result:
                    templates.append(result)
                else:
                    failures += 1
                    print(f"  SKIP (parse error): {yml.relative_to(REPO_ROOT)}")

    return templates, failures


def build_index(templates: list[dict]) -> dict:
    categories = {}
    quality_dist = {"gold": 0, "silver": 0, "bronze": 0}
    unique_names = set()

    for t in templates:
        cat = t["category"]
        categories[cat] = categories.get(cat, 0) + 1
        quality_dist[t["quality"]] += 1
        unique_names.add(t["name"])

    return {
        "version": 2,
        "generated": datetime.now(timezone.utc).isoformat(),
        "totalTemplates": len(templates),
        "uniqueApps": len(unique_names),
        "categories": dict(sorted(categories.items())),
        "qualityDistribution": quality_dist,
        "templates": templates,
    }


def main():
    print(f"Scanning templates in {REPO_ROOT} ...")
    templates, failures = collect_templates()
    index = build_index(templates)

    output_path = REPO_ROOT / "index.json"
    output_path.write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n")

    print(f"\nDone. Wrote {output_path}")
    print(f"  Total templates: {index['totalTemplates']}")
    print(f"  Unique apps:     {index['uniqueApps']}")
    print(f"  Categories:      {len(index['categories'])}")
    print(f"  Quality:         {index['qualityDistribution']}")
    print(f"  Parse failures:  {failures}")


if __name__ == "__main__":
    main()
