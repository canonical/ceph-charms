# Copyright 2016 Canonical Ltd
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#  http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os
import re

from unittest.mock import (
    patch,
    MagicMock,
)

import jinja2

import utils

from charmhelpers.contrib.openstack import context as os_context

from test_utils import CharmTestCase

TO_PATCH = [
    'application_version_set',
    'get_upstream_version',
    'https',
    'relation_ids',
    'relation_get',
    'related_units',
    'socket',
    'cmp_pkgrevno',
    'init_is_systemd',
    'unitdata',
    'config',
    'leader_get',
    'leader_set',
]


class CephRadosGWUtilTests(CharmTestCase):
    def setUp(self):
        super(CephRadosGWUtilTests, self).setUp(utils, TO_PATCH)
        self.get_upstream_version.return_value = '10.2.2'
        self.socket.gethostname.return_value = 'testhost'
        self.config.side_effect = self.test_config.get

    def test_assess_status(self):
        with patch.object(utils, 'assess_status_func') as asf:
            callee = MagicMock()
            asf.return_value = callee
            utils.assess_status('test-config')
            asf.assert_called_once_with('test-config')
            callee.assert_called_once_with()
            self.get_upstream_version.assert_called_with(
                utils.VERSION_PACKAGE
            )
            self.application_version_set.assert_called_with('10.2.2')

    @patch.object(utils, 'get_optional_interfaces')
    @patch.object(utils, 'check_optional_config_and_relations')
    @patch.object(utils, 'REQUIRED_INTERFACES')
    @patch.object(utils, 'services')
    @patch.object(utils, 'make_assess_status_func')
    def test_assess_status_func(self,
                                make_assess_status_func,
                                services,
                                REQUIRED_INTERFACES,
                                check_optional_relations,
                                get_optional_interfaces):
        services.return_value = 's1'
        REQUIRED_INTERFACES.copy.return_value = {'int': ['test 1']}
        get_optional_interfaces.return_value = {'opt': ['test 2']}
        utils.assess_status_func('test-config')
        # ports=None whilst port checks are disabled.
        make_assess_status_func.assert_called_once_with(
            'test-config',
            {'int': ['test 1'], 'opt': ['test 2']},
            charm_func=check_optional_relations,
            services='s1', ports=None)

    def test_pause_unit_helper(self):
        with patch.object(utils, '_pause_resume_helper') as prh:
            utils.pause_unit_helper('random-config')
            prh.assert_called_once_with(utils.pause_unit, 'random-config')
        with patch.object(utils, '_pause_resume_helper') as prh:
            utils.resume_unit_helper('random-config')
            prh.assert_called_once_with(utils.resume_unit, 'random-config')

    @patch('os.path.isdir')
    @patch.object(utils, 'service_name')
    def test_resource_map_mpm_event_absent_without_apache(
            self, mock_service_name, mock_isdir):
        mock_service_name.return_value = 'radosgw@localhost'
        mock_isdir.return_value = False
        self.https.return_value = False
        self.test_config.set('mpm-max-request-workers', 400)
        resources = utils.resource_map()
        self.assertNotIn(utils.APACHE_MPM_EVENT_CONF, resources.keys())

    @patch('os.path.isdir')
    @patch.object(utils, 'service_name')
    def test_mpm_event_managed_without_requiring_apache_for_http(
            self, mock_service_name, mock_isdir):
        mock_service_name.return_value = 'radosgw@localhost'
        mock_isdir.return_value = True
        self.https.return_value = False
        self.assertIn(utils.APACHE_MPM_EVENT_CONF, utils.resource_map())
        self.assertNotIn('apache2', utils.services())
        self.assertNotIn(utils.APACHE_MPM_EVENT_CONF, utils.restart_map())

    @patch('os.path.isdir')
    @patch.object(utils, 'service_name')
    def test_resource_map_mpm_event_present_when_configured(
            self, mock_service_name, mock_isdir):
        mock_service_name.return_value = 'radosgw@localhost'
        mock_isdir.return_value = True
        self.https.return_value = False
        self.test_config.set('mpm-max-request-workers', 400)
        resources = utils.resource_map()
        self.assertIn(utils.APACHE_MPM_EVENT_CONF, resources.keys())

    def _render_mpm_event_conf(self):
        """Render mpm_event.conf from the current resource map contexts."""
        entry = utils.resource_map()[utils.APACHE_MPM_EVENT_CONF]
        ctxt = {}
        for generator in entry['contexts']:
            ctxt.update(generator())
        template = os.path.join(
            os.path.dirname(os_context.__file__),
            'templates', 'mpm_event.conf')
        with open(template) as f:
            return jinja2.Template(f.read()).render(**ctxt)

    @patch.object(os_context, 'config')
    @patch('os.path.isdir')
    @patch.object(utils, 'service_name')
    def test_mpm_event_conf_reset_restores_defaults(
            self, mock_service_name, mock_isdir, mock_ctxt_config):
        # Resetting mpm-max-request-workers must re-render
        # mpm_event.conf with the distro default instead of leaving the
        # previously tuned value in place.
        mock_service_name.return_value = 'radosgw@localhost'
        mock_isdir.return_value = True
        self.https.return_value = True
        mock_ctxt_config.side_effect = self.test_config.get

        self.assertEqual(['apache2'],
                         utils.restart_map()[utils.APACHE_MPM_EVENT_CONF])
        self.test_config.set('mpm-max-request-workers', 400)
        self.assertRegex(
            self._render_mpm_event_conf(),
            re.compile(r'^\s*MaxRequestWorkers\s+400\s*$', re.M))

        self.test_config.set('mpm-max-request-workers', None)
        self.assertRegex(
            self._render_mpm_event_conf(),
            re.compile(r'^\s*MaxRequestWorkers\s+150\s*$', re.M))

    @patch.object(utils, 'services')
    def test_pause_resume_helper(self, services):
        f = MagicMock()
        services.return_value = 's1'
        with patch.object(utils, 'assess_status_func') as asf:
            asf.return_value = 'assessor'
            utils._pause_resume_helper(f, 'some-config')
            asf.assert_called_once_with('some-config')
            # ports=None whilst port checks are disabled.
            f.assert_called_once_with('assessor', services='s1', ports=None)

    def _setup_relation_data(self, data):
        self.relation_ids.return_value = data.keys()
        self.related_units.side_effect = (
            lambda rid: data[rid].keys()
        )
        self.relation_get.side_effect = (
            lambda attr, rid, unit: data[rid][unit].get(attr)
        )

    def test_systemd_based_radosgw_old_style(self):
        _relation_data = {
            'mon:1': {
                'ceph-mon/0': {
                    'radosgw_key': 'testkey',
                },
                'ceph-mon/1': {
                    'radosgw_key': 'testkey',
                },
                'ceph-mon/2': {
                    'radosgw_key': 'testkey',
                },
            }
        }
        self._setup_relation_data(_relation_data)
        self.assertFalse(utils.systemd_based_radosgw())

    def test_systemd_based_radosgw_new_style(self):
        _relation_data = {
            'mon:1': {
                'ceph-mon/0': {
                    'rgw.testhost_key': 'testkey',
                },
                'ceph-mon/1': {
                    'rgw.testhost_key': 'testkey',
                },
                'ceph-mon/2': {
                    'rgw.testhost_key': 'testkey',
                },
            }
        }
        self._setup_relation_data(_relation_data)
        self.assertTrue(utils.systemd_based_radosgw())

    @patch.object(utils.os.path, 'exists')
    def test_ready_for_service(self, mock_exists):
        mock_exists.return_value = True
        _relation_data = {
            'mon:1': {
                'ceph-mon/0': {
                    'rgw.testhost_key': 'testkey',
                },
                'ceph-mon/1': {
                    'rgw.testhost_key': 'testkey',
                },
                'ceph-mon/2': {
                    'rgw.testhost_key': 'testkey',
                },
            }
        }
        self._setup_relation_data(_relation_data)
        self.assertTrue(utils.ready_for_service())
        mock_exists.assert_called_with(
            '/etc/ceph/ceph.client.rgw.testhost.keyring'
        )

    @patch.object(utils.os.path, 'exists')
    def test_ready_for_service_legacy(self, mock_exists):
        mock_exists.return_value = True
        _relation_data = {
            'mon:1': {
                'ceph-mon/0': {
                    'radosgw_key': 'testkey',
                },
                'ceph-mon/1': {
                    'radosgw_key': 'testkey',
                },
                'ceph-mon/2': {
                    'radosgw_key': 'testkey',
                },
            }
        }
        self._setup_relation_data(_relation_data)
        self.assertTrue(utils.ready_for_service())
        mock_exists.assert_called_with(
            '/etc/ceph/keyring.rados.gateway'
        )

    @patch.object(utils.os.path, 'exists')
    def test_ready_for_service_legacy_skip(self, mock_exists):
        mock_exists.return_value = True
        _relation_data = {
            'mon:1': {
                'ceph-mon/0': {
                    'radosgw_key': 'testkey',
                },
                'ceph-mon/1': {
                    'radosgw_key': 'testkey',
                },
                'ceph-mon/2': {
                    'radosgw_key': 'testkey',
                },
            }
        }
        self._setup_relation_data(_relation_data)
        self.assertFalse(utils.ready_for_service(legacy=False))

    def test_not_ready_for_service(self):
        _relation_data = {
            'mon:1': {
                'ceph-mon/0': {
                },
                'ceph-mon/1': {
                },
                'ceph-mon/2': {
                },
            }
        }
        self._setup_relation_data(_relation_data)
        self.assertFalse(utils.ready_for_service())

    @patch.object(utils.os.path, 'exists')
    def test_ready_for_service_no_keyring(self, mock_exists):
        mock_exists.return_value = False
        _relation_data = {
            'mon:1': {
                'ceph-mon/0': {
                    'rgw.testhost_key': 'testkey',
                },
                'ceph-mon/1': {
                    'rgw.testhost_key': 'testkey',
                },
                'ceph-mon/2': {
                    'rgw.testhost_key': 'testkey',
                },
            }
        }
        self._setup_relation_data(_relation_data)
        self.assertFalse(utils.ready_for_service())
        mock_exists.assert_called_with(
            '/etc/ceph/ceph.client.rgw.testhost.keyring'
        )

    def test_request_per_unit_key(self):
        self.init_is_systemd.return_value = False
        self.cmp_pkgrevno.return_value = -1
        self.assertFalse(utils.request_per_unit_key())
        self.init_is_systemd.return_value = True
        self.cmp_pkgrevno.return_value = 1
        self.assertTrue(utils.request_per_unit_key())
        self.init_is_systemd.return_value = False
        self.cmp_pkgrevno.return_value = 1
        self.assertFalse(utils.request_per_unit_key())

        self.cmp_pkgrevno.assert_called_with('radosgw', '12.2.0')

    @patch.object(utils, 'systemd_based_radosgw')
    def test_service_name(self, mock_systemd_based_radosgw):
        mock_systemd_based_radosgw.return_value = True
        self.assertEqual(utils.service_name(),
                         'ceph-radosgw@rgw.testhost')
        mock_systemd_based_radosgw.return_value = False
        self.assertEqual(utils.service_name(),
                         'radosgw')

    def test_restart_nonce_changed_new(self):
        _db_data = {}
        mock_db = MagicMock()
        mock_db.get.side_effect = lambda key: _db_data.get(key)
        self.unitdata.kv.return_value = mock_db
        self.assertTrue(utils.restart_nonce_changed('foobar'))
        mock_db.set.assert_called_once_with('restart_nonce',
                                            'foobar')
        mock_db.flush.assert_called_once_with()

    def test_restart_nonce_changed_existing(self):
        _db_data = {
            'restart_nonce': 'foobar'
        }
        mock_db = MagicMock()
        mock_db.get.side_effect = lambda key: _db_data.get(key)
        self.unitdata.kv.return_value = mock_db
        self.assertFalse(utils.restart_nonce_changed('foobar'))
        mock_db.set.assert_not_called()
        mock_db.flush.assert_not_called()

    def test_restart_nonce_changed_changed(self):
        _db_data = {
            'restart_nonce': 'foobar'
        }
        mock_db = MagicMock()
        mock_db.get.side_effect = lambda key: _db_data.get(key)
        self.unitdata.kv.return_value = mock_db
        self.assertTrue(utils.restart_nonce_changed('soofar'))
        mock_db.set.assert_called_once_with('restart_nonce',
                                            'soofar')
        mock_db.flush.assert_called_once_with()

    def test_multisite_deployment(self):
        self.test_config.set('zone', 'testzone')
        self.test_config.set('zonegroup', 'testzonegroup')
        self.test_config.set('realm', 'testrealm')
        self.assertTrue(utils.multisite_deployment())
        self.test_config.set('realm', None)
        self.assertFalse(utils.multisite_deployment())

    def test_listen_port(self):
        self.https.return_value = False
        self.assertEqual(80, utils.listen_port())
        self.https.return_value = True
        self.assertEqual(443, utils.listen_port())
        self.test_config.set('port', 42)
        self.assertEqual(42, utils.listen_port())

    def test_set_s3_app(self):
        self.leader_get.return_value = None
        utils.set_s3_app('myapp', 'b', 'a', 's')
        self.leader_set.assert_called_once_with({
            's3-apps':
            '{"myapp": {"bucket": "b", "access-key": "a", "secret-key": "s"}}'
        })

    def test_s3_app(self):
        self.leader_get.return_value = '{"myapp": "a"}'
        s3_info = utils.s3_app('myapp')
        self.assertEqual(s3_info, 'a')
        self.leader_get.assert_called_once_with('s3-apps')
