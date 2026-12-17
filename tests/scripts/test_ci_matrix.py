# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Exercise the selection policy against the actual development bundles."""

import unittest

from tests.scripts.ci_matrix import CHARMS, plan


class TestMatrix(unittest.TestCase):
    def test_build_all_but_only_run_direct_consumers(self):
        """Build every charm, but run only suites that deploy the changed one.

        Naming a charm manually should select the same jobs as changing its
        code. The proxy deploys the gateway, but not the other way around.
        """
        for charm, expected in {
            "ceph-radosgw": ["ceph-proxy", "ceph-radosgw"],
            "ceph-fs": ["ceph-fs", "ceph-nfs", "ceph-proxy"],
            "ceph-mon": CHARMS,
            "ceph-osd": CHARMS,
            "ceph-proxy": ["ceph-proxy"],
        }.items():
            with self.subTest(charm=charm):
                jobs = plan("pull_request", [f"{charm}/config.yaml"])
                self.assertEqual(jobs["builds"], CHARMS)
                self.assertEqual(jobs["suites"], expected)
                self.assertEqual(jobs["cos"], charm in ("ceph-mon", "ceph-osd"))
                self.assertEqual(plan("workflow_dispatch", [], charm), jobs)

    def test_only_source_changes_expand_to_consumers(self):
        """Combine code and test edits in one PR without adding unrelated suites.

        Gateway code selects both gateway and proxy. Editing the FS suite
        adds FS but not NFS. The OSD unit test adds no deployments.
        """
        jobs = plan("pull_request", [
            "ceph-fs/src/tests/tests.yaml",
            "ceph-osd/unit_tests/test_osd.py",
            "ceph-radosgw/a file.py",
            "ceph-radosgw/config.yaml",
        ])
        self.assertEqual(jobs["suites"], ["ceph-fs", "ceph-proxy", "ceph-radosgw"])
        self.assertFalse(jobs["cos"])

    def test_overlays_do_not_select_consumers(self):
        """A suite overlay changes neither the charm nor the separate COS bundle."""
        for suite in ("ceph-radosgw", "ceph-mon"):
            with self.subTest(suite=suite):
                overlay = f"{suite}/tests/bundles/overlays/resolute-tentacle.yaml.j2"
                jobs = plan("pull_request", [overlay])
                self.assertEqual(jobs, dict(
                    builds=CHARMS, suites=[suite], cos=False, shared_library=False
                ))

    def test_functional_test_config_only_selects_its_suite(self):
        """Test dependencies and nested tox settings do not change the charm."""
        for path in (
            "ceph-mon/test-requirements.txt",
            "ceph-fs/src/test-requirements.txt",
            "ceph-fs/src/tox.ini",
            "ceph-rbd-mirror/src/test-requirements.txt",
            "ceph-rbd-mirror/src/tox.ini",
        ):
            with self.subTest(path=path):
                owner = path.split("/")[0]
                self.assertEqual(plan("pull_request", [path]), dict(
                    builds=CHARMS, suites=[owner], cos=False, shared_library=False
                ))

    def test_unit_tests_only_need_the_build_job(self):
        """The build job runs unit tests, so no Juju deployment is needed."""
        for path in (
            "ceph-osd/unit_tests/test_osd.py",
            "ceph-mon/.stestr.conf",
            "ceph-fs/test-requirements.txt",
            "ceph-rbd-mirror/test-requirements.txt",
        ):
            with self.subTest(path=path):
                self.assertEqual(plan("pull_request", [path]), dict(
                    builds=CHARMS, suites=[], cos=False, shared_library=False
                ))

    def test_cos_assets_do_not_select_all_monitor_consumers(self):
        """Editing the COS bundle under ceph-mon changes only the COS deployment."""
        jobs = plan("pull_request", ["ceph-mon/tests/workflow_assets/ceph-cos.yaml"])
        self.assertEqual(jobs["builds"], CHARMS)
        self.assertEqual(jobs["suites"], [])
        self.assertTrue(jobs["cos"])

    def test_skip_unrelated_changes(self):
        """A PR containing only these paths needs no charm builds or test jobs."""
        jobs = plan("pull_request", [
            "README.md", "ceph-mon/README.md", "ceph-fs/terraform/main.tf",
            "tests/integration/terraform/test_ceph_proxy.py",
            "tests/conftest.py",
            ".github/workflows/pr.yaml", ".github/actions/example/action.yaml",
        ])
        self.assertFalse(any(jobs.values()))

    def test_shared_inputs_and_full_runs(self):
        """Each shared input should trigger the same full run as a nightly build.

        A manual run without a charm name also includes every charm suite,
        the COS deployment and the shared library tests.
        """
        full = dict(builds=CHARMS, suites=CHARMS, cos=True, shared_library=True)
        for path in ("charms.ceph/setup.py", "tests/scripts/actionutils.sh",
                     "constraints/func-constraints.txt", "constraints/test-constraints.txt",
                     "tests/configs/dot.zaza.yaml", "scripts/rename.sh",
                     ".github/workflows/build-and-test.yml"):
            with self.subTest(path=path):
                self.assertEqual(plan("pull_request", [path]), full)
        self.assertEqual(plan("schedule", []), full)
        self.assertEqual(plan("workflow_dispatch", []), full)

    def test_manual_dispatch_rejects_unknown_charm(self):
        """Reject a mistyped charm name rather than silently running no tests."""
        with self.assertRaises(ValueError):
            plan("workflow_dispatch", [], "not-a-charm")
