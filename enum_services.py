#!/usr/bin/env python3
"""
Enumerate Windows services with status, startup type, and binary path.
No external dependencies required.
"""

import subprocess
import re
import csv
import sys
from datetime import datetime


def get_services_subprocess():
    """Parse sc query output for all services."""
    result = subprocess.run(
        ["sc", "query", "type=", "service", "state=", "all"],
        capture_output=True, text=True, timeout=30
    )
    services = []
    current = {}

    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            continue

        match = re.match(r"SERVICE_NAME\s*:\s*(.+)", line)
        if match:
            if current:
                services.append(current)
            current = {"name": match.group(1)}
            continue

        match = re.match(r"DISPLAY_NAME\s*:\s*(.+)", line)
        if match:
            current["display_name"] = match.group(1)
            continue

        match = re.match(r"STATE\s*:\s*(\d+)\s+(\w+)", line)
        if match:
            current["state_code"] = int(match.group(1))
            current["state"] = match.group(2)
            continue

        match = re.match(r"TYPE\s*:\s*(\d+)\s+(\w+)", line)
        if match:
            current["type_code"] = int(match.group(1))
            current["type"] = match.group(2)

    if current:
        services.append(current)

    return services


def get_service_config(name):
    """Get startup type and binary path for a service via sc qc."""
    try:
        result = subprocess.run(
            ["sc", "qc", name],
            capture_output=True, text=True, timeout=10
        )
        config = {"startup_type": "UNKNOWN", "binary_path": ""}

        for line in result.stdout.splitlines():
            line = line.strip()
            match = re.match(r"START_TYPE\s*:\s*\d+\s+(\w+)", line)
            if match:
                config["startup_type"] = match.group(1)
            match = re.match(r"BINARY_PATH_NAME\s*:\s*(.+)", line)
            if match:
                config["binary_path"] = match.group(1)

        return config
    except Exception:
        return {"startup_type": "ERROR", "binary_path": ""}


def get_services_wmi():
    """Alternative: use WMI for richer data (requires wmi module)."""
    try:
        import wmi
    except ImportError:
        print("WMI module not installed. Install with: pip install wmi")
        return []

    c = wmi.WMI()
    services = []
    for svc in c.Win32_Service():
        services.append({
            "name": svc.Name,
            "display_name": svc.DisplayName,
            "state": svc.State.upper(),
            "startup_type": svc.StartMode,
            "binary_path": svc.PathName,
            "process_id": svc.ProcessId,
            "account": svc.StartName,
            "description": svc.Description or "",
        })
    return services


STATE_MAP = {
    "STOPPED": "STOPPED",
    "RUNNING": "RUNNING",
    "PAUSED": "PAUSED",
    "START_PENDING": "STARTING",
    "STOP_PENDING": "STOPPING",
    "CONTINUE_PENDING": "RESUMING",
    "PAUSE_PENDING": "PAUSING",
}


def format_output(services, show_all=False):
    """Print a formatted table of services."""
    if not show_all:
        services = [s for s in services if s.get("state") == "RUNNING"]

    # Column widths
    name_w = max(len(s["name"]) for s in services) + 2 if services else 20
    disp_w = max(len(s.get("display_name", "")) for s in services) + 2 if services else 30
    state_w = 12
    start_w = 12

    header = f"{'NAME':<{name_w}} {'DISPLAY_NAME':<{disp_w}} {'STATE':<{state_w}} {'STARTUP':<{start_w}} BINARY_PATH"
    print(header)
    print("-" * len(header))

    for svc in sorted(services, key=lambda x: x["name"].lower()):
        state = svc.get("state", "UNKNOWN")
        startup = svc.get("startup_type", "UNKNOWN")
        binary = svc.get("binary_path", "")
        print(f"{svc['name']:<{name_w}} {svc.get('display_name', ''):<{disp_w}} {state:<{state_w}} {startup:<{start_w}} {binary}")


def export_csv(services, filename):
    """Export services to CSV."""
    if not services:
        return
    fields = ["name", "display_name", "state", "startup_type", "binary_path", "process_id", "account", "description"]
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(services)
    print(f"\nExported {len(services)} services to {filename}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Enumerate Windows services")
    parser.add_argument("-a", "--all", action="store_true", help="Show all services (not just running)")
    parser.add_argument("--wmi", action="store_true", help="Use WMI backend (richer data, requires 'pip install wmi')")
    parser.add_argument("--config", action="store_true", help="Fetch startup type + binary path per service (slower)")
    parser.add_argument("--csv", metavar="FILE", help="Export to CSV file")
    parser.add_argument("--filter", metavar="STR", help="Filter by name or display name (case-insensitive)")
    parser.add_argument("--stopped", action="store_true", help="Show only stopped services")
    args = parser.parse_args()

    # Collect services
    if args.wmi:
        services = get_services_wmi()
        if not services:
            sys.exit(1)
    else:
        services = get_services_subprocess()
        if args.config:
            print(f"Fetching config for {len(services)} services...", file=sys.stderr)
            for i, svc in enumerate(services):
                cfg = get_service_config(svc["name"])
                svc.update(cfg)
                if (i + 1) % 50 == 0:
                    print(f"  {i+1}/{len(services)}", file=sys.stderr)

    # Filters
    if args.filter:
        flt = args.filter.lower()
        services = [s for s in services if flt in s["name"].lower() or flt in s.get("display_name", "").lower()]

    if args.stopped:
        services = [s for s in services if s.get("state") in ("STOPPED", "UNKNOWN")]
    elif not args.all:
        services = [s for s in services if s.get("state") == "RUNNING"]

    # Output
    if args.csv:
        export_csv(services, args.csv)
    else:
        format_output(services, show_all=args.all or args.stopped)

    print(f"\nTotal: {len(services)} services")


if __name__ == "__main__":
    main()
