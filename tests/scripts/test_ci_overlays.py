# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Check the CI overlays against the applications Zaza actually deploys."""

import unittest
from pathlib import Path

import jinja2
import yaml

from tests.scripts.ci_matrix import CHARMS, dev_bundles, suite_dir


def render_overlay(bundle, **context):
    """Render the bundle's companion template with Zaza's strict Jinja settings."""
    path = bundle.parent / "overlays" / f"{bundle.name}.j2"
    template = jinja2.Template(path.read_text(), undefined=jinja2.StrictUndefined)
    return yaml.safe_load(template.render(**context))["applications"]


class TestOverlays(unittest.TestCase):
    def test_local_runs_keep_the_base_bundle(self):
        """Without the CI variable, Zaza must not override any application."""
        for owner in CHARMS:
            for bundle in dev_bundles(owner):
                with self.subTest(bundle=bundle):
                    self.assertEqual(render_overlay(bundle), {})

    def test_only_the_upgrade_target_starts_on_charmhub(self):
        """Install each peer from the candidate directory, including aliases."""
        # YAML must preserve quotes and literal backslashes in checkout paths.
        artifacts = Path(r'/ci/charm builds/"candidate"\test')
        refresh = "zaza.charm_tests.lifecycle.refresh.CharmRefreshAll"
        for owner in CHARMS:
            config = yaml.safe_load((suite_dir(owner) / "tests/tests.yaml").read_text())
            for bundle in dev_bundles(owner):
                with self.subTest(owner=owner, bundle=bundle):
                    base = yaml.safe_load(bundle.read_text())["applications"]
                    overrides = render_overlay(bundle, TEST_CHARM_DIR=str(artifacts))
                    self.assertLessEqual(overrides.keys(), base.keys())

                    for name, app in base.items():
                        charm = app["charm"].removeprefix("ch:")
                        if charm not in CHARMS:
                            # External charms and the proxy's existing local paths.
                            self.assertNotIn(name, overrides)
                        elif name == owner and refresh in config["tests"]:
                            # Installing the candidate now would skip the upgrade.
                            self.assertNotIn(name, overrides)
                        else:
                            local = overrides[name]
                            expected = artifacts / f"{charm}_ubuntu-26.04-amd64.charm"
                            self.assertEqual(Path(local["charm"]), expected)
                            # A local archive must not inherit the Charmhub channel.
                            self.assertEqual(local["channel"], "")
