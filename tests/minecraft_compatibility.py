#!/usr/bin/env python3
"""Discover published releases and run the verified plugin and probe on each real server."""

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from collections import deque
from contextlib import contextmanager
from itertools import islice
from pathlib import Path

API = "https://fill.papermc.io/v3/projects"
USER_AGENT = "AliienItemBlacklist-Compatibility/1.0 (https://github.com/aliien15/AliienItemBlacklist)"
LOWEST = (1, 21, 1)
HIGHEST = (26, 3, 0)


def release_number(version):
    if not re.fullmatch(r"\d+(?:\.\d+){1,2}", version):
        return None

    parts = tuple(map(int, version.split(".")))
    return parts + (0,) * (3 - len(parts))


def in_range(version):
    number = release_number(version)
    return number is not None and LOWEST <= number <= HIGHEST


def request_json(url):
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=45) as response:
                return json.load(response)
        except (OSError, ValueError):
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def select_build(project, version):
    builds = request_json(f"{API}/{project}/versions/{version}/builds")
    if not isinstance(builds, list) or not builds:
        raise ValueError(f"No build metadata for {project} {version}")

    stable = [build for build in builds if build["channel"] == "STABLE"]
    if not stable:
        print(f"Excluding {project} {version}: no STABLE build")
        return None

    build = max(stable, key=lambda value: int(value["id"]))
    download = build["downloads"]["server:default"]
    checksum = download["checksums"]["sha256"]

    if not re.fullmatch(r"[a-fA-F0-9]{64}", checksum):
        raise ValueError("Missing or invalid server SHA-256")
    if not download["url"].startswith("https://fill-data.papermc.io/"):
        raise ValueError("Unexpected server download host")

    return {
        "project": project,
        "minecraft": version,
        "java": "25" if release_number(version)[0] >= 26 else "21",
        "build": build["id"],
        "channel": build["channel"],
        "url": download["url"],
        "sha256": checksum.lower(),
    }


def discover():
    targets = []
    for project in ("paper", "folia"):
        groups = request_json(f"{API}/{project}")["versions"]
        versions = sorted(
            {
                version
                for group in groups.values()
                for version in group
                if in_range(version)
            },
            key=release_number,
        )

        if not versions:
            raise ValueError(
                f"No published releases for {project} in the requested range"
            )
        if project == "paper" and not {"1.21.1", "26.3"}.issubset(versions):
            raise ValueError("Paper's requested lower/upper endpoint is missing")

        targets.extend((project, version) for version in versions)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(select_build, *target) for target in targets]
        # A failed lookup fails discovery; it must never silently remove a version.
        rows = [future.result() for future in futures]

    rows = [row for row in rows if row is not None]
    paper = {row["minecraft"] for row in rows if row["project"] == "paper"}

    if not {"1.21.1", "26.3"} <= paper:
        raise ValueError("Both Paper endpoints must have STABLE builds")
    if not any(row["project"] == "folia" for row in rows):
        raise ValueError("No STABLE Folia builds in range")

    return {"include": rows}


def download_server(row, destination):
    request = urllib.request.Request(row["url"], headers={"User-Agent": USER_AGENT})
    with (
        urllib.request.urlopen(request, timeout=120) as response,
        destination.open("wb") as output,
    ):
        shutil.copyfileobj(response, output)

    actual = hashlib.sha256(destination.read_bytes()).hexdigest()
    if actual != row["sha256"]:
        raise ValueError(f"Server checksum mismatch: {actual}")


@contextmanager
def server_console(path):
    """Keep successful runs quiet and show the probe exception on failure."""
    try:
        with path.open("w") as log:
            yield log
    except Exception:
        # Shutdown messages can push the probe stack trace out of the log tail.
        lines = deque(maxlen=100)
        try:
            with path.open(encoding="utf-8", errors="replace") as log:
                for line in log:
                    if "Compatibility probe failed" in line:
                        lines.clear()
                        lines.append(line)
                        lines.extend(islice(log, lines.maxlen - 1))
                        break
                    lines.append(line)
        except OSError as error:
            print(f"Could not read {path}: {error}", file=sys.stderr)
        if lines:
            print("Server output from console.log:", file=sys.stderr)
            for line in lines:
                print(f"| {line.rstrip()}", file=sys.stderr)
        raise


def run_server(row, plugin, probe, directory, java, timeout):
    if directory.exists():
        raise ValueError(f"Use a fresh server directory: {directory}")

    directory.mkdir(parents=True)
    (directory / "target.json").write_text(json.dumps(row, indent=2) + "\n")
    (directory / "plugins").mkdir()
    shutil.copyfile(probe, directory / "plugins/AliienItemBlacklistCompatibility.jar")
    shutil.copyfile(plugin, directory / "plugins/AliienItemBlacklist.jar")

    with zipfile.ZipFile(plugin) as jar:
        settings = jar.read("settings.yml").decode("utf-8")
    settings = settings.replace("check-for-updates: true", "check-for-updates: false")
    (directory / "plugins/AliienItemBlacklist").mkdir()
    (directory / "plugins/AliienItemBlacklist/settings.yml").write_text(settings)

    (directory / "plugins/AliienItemBlacklist/config.yml").write_text(
        "blacklisted-items: [DIAMOND]\nconfig-version: 1\n"
    )
    (directory / "plugins/bStats").mkdir()
    (directory / "plugins/bStats/config.yml").write_text("enabled: false\n")

    download_server(row, directory / "server.jar")

    # These are disposable CI worlds, never an existing server or user database.
    (directory / "eula.txt").write_text("eula=true\n")
    (directory / "server.properties").write_text(
        "online-mode=false\nserver-ip=127.0.0.1\nserver-port=0\n"
        "view-distance=2\nsimulation-distance=2\nspawn-protection=0\n"
        "generate-structures=false\nlevel-type=minecraft:flat\n"
        'generator-settings={"layers":[{"block":"minecraft:bedrock","height":1},'
        '{"block":"minecraft:stone","height":2},{"block":"minecraft:grass_block","height":1}],'
        '"biome":"minecraft:plains"}\n'
        "sync-chunk-writes=false\npause-when-empty-seconds=-1\n"
    )

    # Folia's region pool must also be small enough for GitHub's two-core runners.
    (directory / "config").mkdir()
    (directory / "config/paper-global.yml").write_text(
        "threaded-regions:\n  threads: 1\n"
    )

    result_path = directory / "plugins/AliienItemBlacklistCompatibility/result.json"
    with server_console(directory / "console.log") as log:
        process = subprocess.Popen(
            [
                java,
                "-Xms512M",
                "-Xmx1536M",
                "-XX:ActiveProcessorCount=2",
                "-jar",
                "server.jar",
                "--nogui",
            ],
            cwd=directory,
            stdin=subprocess.PIPE,
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
        )

        try:
            deadline = time.monotonic() + timeout
            while process.poll() is None and not result_path.exists():
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Server probe timed out after {timeout}s")
                time.sleep(1)

            if process.poll() is not None:
                raise RuntimeError(
                    "Server stopped before the runner requested shutdown"
                )
            result = (
                json.loads(result_path.read_text()) if result_path.exists() else None
            )

            if process.poll() is None:
                process.stdin.write("stop\n")
                process.stdin.flush()
            process.wait(timeout=90)

            if process.returncode != 0:
                raise RuntimeError(f"Server exited with status {process.returncode}")
            if not result or result.get("success") is not True:
                raise RuntimeError(f"Probe failed or never completed: {result}")
            checks = result.get("checks")
            if (
                not isinstance(checks, dict)
                or set(checks) != {"enabled", "command", "blocked", "allowed"}
                or not all(value is True for value in checks.values())
            ):
                raise RuntimeError(f"Missing or failed assertions: {result}")
            if result.get("minecraft") != row["minecraft"]:
                raise RuntimeError(f"Wrong Minecraft runtime: {result}")
            if result.get("folia") is not (row["project"] == "folia"):
                raise RuntimeError(f"Wrong scheduler implementation: {result}")

            print(json.dumps({"target": row, "result": result}, indent=2))
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    matrix = sub.add_parser("matrix")
    matrix.add_argument("--output", type=Path, required=True)

    run = sub.add_parser("run")
    run.add_argument("--target", required=True, help="One JSON matrix row")
    run.add_argument("--probe", type=Path, required=True)
    run.add_argument("--plugin", type=Path, required=True)
    run.add_argument("--directory", type=Path, required=True)
    run.add_argument("--java", default="java")
    run.add_argument("--timeout", type=int, default=360)
    args = parser.parse_args()

    if args.command == "matrix":
        matrix = discover()
        encoded = json.dumps(matrix, separators=(",", ":"))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded + "\n")

        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as output:
                output.write(f"matrix={encoded}\n")

        for row in matrix["include"]:
            print(
                f"{row['project']} {row['minecraft']} build {row['build']} "
                f"({row['channel']}, Java {row['java']})"
            )
    else:
        row = json.loads(args.target)
        run_server(
            row,
            args.plugin.resolve(),
            args.probe.resolve(),
            args.directory.resolve(),
            args.java,
            args.timeout,
        )


if __name__ == "__main__":
    main()
