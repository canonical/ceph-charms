# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Decide which charms to build and which tests to run in GitHub Actions.

When a pull request changes a charm, build all charms so each test can use
dependencies built from the same revision. Run the changed charm's own suite
and any suite whose development bundle deploys it. For example, changing
ceph-radosgw selects both the gateway and proxy suites because the proxy
bundle also deploys the gateway.

Naming a charm in a manual run selects the same suites as changing its code.
Leave the name blank for a full run, as with nightly runs and shared inputs.

Write the build and suite lists to GITHUB_OUTPUT, along with separate flags
for the Canonical Observability Stack (COS) and shared library tests.
"""

import json
import os
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
CHARMS = sorted(p.parent.name for p in ROOT.glob("*/charmcraft.yaml"))
COS_BUNDLE = ROOT / "ceph-mon/tests/workflow_assets/ceph-cos.yaml"

# Changes to these paths can affect every suite, so run the full matrix.
SHARED_INPUTS = (
    "charms.ceph/",  # Python library bundled into the charms.
    "constraints/",  # Rare edits: run all suites rather than parse tox dependencies.
    "tests/scripts/",  # CI helpers that select and run suites.
    "tests/configs/",  # Juju model defaults and Zaza settings for every suite.
    "scripts/",  # Build scripts that name and copy charm archives.
    ".github/workflows/build-and-test.yml",  # Builds and tests the charms.
)


def suite_dir(charm: str) -> Path:
    """Find the tox project; FS and RBD mirror keep theirs under src/."""
    root = ROOT / charm
    return root / "src" if (root / "src/tox.ini").is_file() else root


def dev_bundles(charm: str):
    """Yield only the bundles that func-dev deploys, not every YAML file."""
    tests = suite_dir(charm) / "tests"
    config = yaml.safe_load((tests / "tests.yaml").read_text())
    for name in config["dev_bundles"]:
        yield tests / "bundles" / f"{name}.yaml"


def deployed_charms(bundle: Path) -> set[str]:
    """Use charm references, not application names (e.g. ceph-mon-b)."""
    apps = yaml.safe_load(bundle.read_text())["applications"]
    # Both ch:ceph-mon and local ceph-mon[_platform].charm name ceph-mon.
    return {
        Path(app["charm"].removeprefix("ch:")).stem.partition("_")[0]
        for app in apps.values()
    }


def plan(event: str, files: list[str], part: str = "") -> dict:
    """Build all charms when needed, but select deployments independently."""
    if event == "schedule" or (event == "workflow_dispatch" and not part):
        return dict(builds=CHARMS, suites=CHARMS, cos=True, shared_library=True)

    changed = set()
    if event == "workflow_dispatch":
        if part not in CHARMS:
            raise ValueError(f"Unknown charm: {part}")
        # Treat the requested charm like a source change, including its consumers.
        changed.add(part)

    suites = set()
    cos = False
    unit_tests = False
    for path in files:
        owner, _, relative = path.partition("/")
        # Zaza deploys bundles, not Terraform modules. plan-terraform.yml
        # runs the core Terraform integration tests on every PR.
        if path.endswith((".md", ".rst")) or relative.startswith("terraform/"):
            continue
        if path.startswith("ceph-mon/tests/workflow_assets/"):
            cos = True
        elif owner in CHARMS:
            if relative.startswith("unit_tests/") or relative == ".stestr.conf":
                unit_tests = True  # Unit tests run in the build job.
            elif relative == "test-requirements.txt":
                unit_tests = True
                # FS and RBD mirror use separate functional dependencies in src/.
                if suite_dir(owner) == ROOT / owner:
                    suites.add(owner)
            elif relative.startswith(("tests/", "src/tests/")) or relative in (
                "src/test-requirements.txt", "src/tox.ini",
            ):
                # Root tox.ini also controls the build, but src/tox.ini does not.
                suites.add(owner)
            else:
                changed.add(owner)
        elif path.startswith(SHARED_INPUTS):
            return dict(builds=CHARMS, suites=CHARMS, cos=True, shared_library=True)

    # Select direct consumers only. Adding a suite does not change its charm.
    if changed:
        suites.update(changed)
        for charm in CHARMS:
            if any(changed & deployed_charms(b) for b in dev_bundles(charm)):
                suites.add(charm)
        cos = cos or bool(changed & deployed_charms(COS_BUNDLE))

    return dict(
        builds=CHARMS if unit_tests or suites or cos else [],
        suites=sorted(suites),
        cos=cos,
        shared_library=False,
    )


if __name__ == "__main__":
    event = os.environ["GITHUB_EVENT_NAME"]
    files = []
    if event not in ("schedule", "workflow_dispatch"):
        files = json.loads(os.environ["CHANGED_FILES"])
        if not isinstance(files, list):
            raise ValueError("Expected a JSON array of changed paths")
    jobs = plan(event, files, os.environ["INPUT_PART"])
    print(json.dumps(jobs, indent=2))
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        for key, value in jobs.items():
            print(f"{key}={json.dumps(value)}", file=output)
