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

from unittest.mock import patch, MagicMock, ANY, call, mock_open

import ceph_radosgw_context as context
import charmhelpers.contrib.storage.linux.ceph as ceph
import charmhelpers.fetch as fetch

from test_utils import CharmTestCase

TO_PATCH = [
    'config',
    'log',
    'relation_get',
    'relation_ids',
    'related_units',
    'cmp_pkgrevno',
    'arch',
    'socket',
    'unit_public_ip',
    'determine_api_port',
    'cmp_pkgrevno',
    'leader_get',
    'multisite',
    'utils',
]


class HAProxyContextTests(CharmTestCase):
    def setUp(self):
        super(HAProxyContextTests, self).setUp(context, TO_PATCH)
        self.relation_get.side_effect = self.test_relation.get
        self.config.side_effect = self.test_config.get
        self.cmp_pkgrevno.return_value = 1
        self.arch.return_value = 'amd64'

    @patch('ceph_radosgw_context.https')
    @patch('charmhelpers.contrib.openstack.context.is_ipv6_disabled')
    @patch('charmhelpers.contrib.openstack.context.local_address',
           return_value='10.0.0.20')
    @patch('charmhelpers.contrib.openstack.context'
           '.network_get_primary_address',
           return_value='10.0.0.20')
    @patch('charmhelpers.contrib.openstack.context.get_relation_ip')
    @patch('charmhelpers.contrib.openstack.context.mkdir')
    @patch('charmhelpers.contrib.openstack.context.local_unit')
    @patch('charmhelpers.contrib.openstack.context.config')
    @patch('charmhelpers.contrib.hahelpers.cluster.config_get')
    @patch('charmhelpers.contrib.openstack.context.relation_ids')
    @patch('charmhelpers.contrib.hahelpers.cluster.relation_ids')
    def test_ctxt(self, _harelation_ids, _ctxtrelation_ids, _haconfig,
                  _ctxtconfig, _local_unit, _mkdir, _get_relation_ip,
                  _network_get_primary_address, _local_address,
                  _is_ipv6_disabled, _mock_https):
        _mock_https.return_value = False
        _get_relation_ip.return_value = '10.0.0.10'
        _ctxtconfig.side_effect = self.test_config.get
        _haconfig.side_effect = self.test_config.get
        _harelation_ids.return_value = []
        haproxy_context = context.HAProxyContext()
        self.utils.listen_port.return_value = 80
        self.determine_api_port.return_value = 70
        expect = {
            'cephradosgw_bind_port': 70,
            'service_ports': {'cephradosgw-server': [80, 70]},
            'backend_options': {'cephradosgw-server': [{
                'option': 'httpchk GET /swift/healthcheck',
            }]},
            'https': False
        }
        self.assertEqual(expect, haproxy_context())
        _is_ipv6_disabled.assert_called_once_with()

    @patch('ceph_radosgw_context.https')
    @patch('charmhelpers.contrib.openstack.context.is_ipv6_disabled')
    @patch('charmhelpers.contrib.openstack.context.local_address',
           return_value='10.0.0.20')
    @patch('charmhelpers.contrib.openstack.context'
           '.network_get_primary_address',
           return_value='10.0.0.20')
    @patch('charmhelpers.contrib.openstack.context.get_relation_ip')
    @patch('charmhelpers.contrib.openstack.context.mkdir')
    @patch('charmhelpers.contrib.openstack.context.local_unit')
    @patch('charmhelpers.contrib.openstack.context.config')
    @patch('charmhelpers.contrib.hahelpers.cluster.config_get')
    @patch('charmhelpers.contrib.openstack.context.relation_ids')
    @patch('charmhelpers.contrib.hahelpers.cluster.relation_ids')
    def test_ctxt_haproxy_tuning(self, _harelation_ids, _ctxtrelation_ids,
                                 _haconfig, _ctxtconfig, _local_unit,
                                 _mkdir, _get_relation_ip,
                                 _network_get_primary_address, _local_address,
                                 _is_ipv6_disabled, _mock_https):
        _mock_https.return_value = False
        _get_relation_ip.return_value = '10.0.0.10'
        _ctxtconfig.side_effect = self.test_config.get
        _haconfig.side_effect = self.test_config.get
        _harelation_ids.return_value = []
        self.test_config.set('haproxy-check-timeout', 5000)
        self.test_config.set('haproxy-check-inter', 2000)
        haproxy_context = context.HAProxyContext(singlenode_mode=True)
        self.utils.listen_port.return_value = 80
        self.determine_api_port.return_value = 70
        with patch('builtins.open', mock_open()):
            ctxt = haproxy_context()
        self.assertEqual(5000, ctxt['haproxy_check_timeout'])
        self.assertEqual(' inter 2000', ctxt['haproxy_check_inter'])

    def test_backend_address_uses_binding_primary_instead_of_vip(self):
        haproxy_context = context.context.HAProxyContext()
        vip = '10.0.0.10'
        unit_address = '10.0.0.11'

        with patch(
                'charmhelpers.contrib.openstack.context.get_relation_ip',
                return_value=vip), \
                patch('charmhelpers.contrib.openstack.context.config',
                      return_value=vip), \
                patch(
                    'charmhelpers.contrib.openstack.context'
                    '.network_get_primary_address',
                    return_value=unit_address):
            address = haproxy_context._get_backend_address(
                'public', '10.0.0.0/24')

        self.assertEqual(unit_address, address)


class MonContextTest(CharmTestCase):
    maxDiff = None

    def setUp(self):
        super(MonContextTest, self).setUp(context, TO_PATCH)
        self.config.side_effect = self.test_config.get
        self.unit_public_ip.return_value = '10.255.255.255'
        self.cmp_pkgrevno.side_effect = lambda *args: 1
        self.arch.return_value = 'amd64'
        self.test_config.set('zonegroup', 'zonegroup1')
        self.test_config.set('realm', 'realmX')

    @staticmethod
    def plain_list_stub(key):
        if key == "zone":
            return ["default"]
        if key == "zonegroup":
            return ["zonegroup1"]
        if key == "realm":
            return ["realmX"]
        else:
            return []

    @patch('ceph_radosgw_context.https')
    @patch('charmhelpers.contrib.hahelpers.cluster.relation_ids')
    @patch('charmhelpers.contrib.hahelpers.cluster.config_get')
    @patch.object(ceph, 'config', lambda *args:
                  '{"client.radosgw.gateway": {"rgw init timeout": 60}}')
    @patch.object(context, 'ensure_host_resolvable_v6')
    def test_ctxt(
        self, mock_ensure_rsv_v6, mock_config_get, mock_relation_ids,
        mock_https,
    ):
        mock_https.return_value = False
        mock_relation_ids.return_value = []
        mock_config_get.side_effect = self.test_config.get
        self.socket.gethostname.return_value = 'testhost'
        mon_ctxt = context.MonContext()
        addresses = ['10.5.4.1', '10.5.4.2', '10.5.4.3']

        def _relation_get(attr, unit, rid):
            if attr == 'ceph-public-address':
                return addresses.pop()
            elif attr == 'auth':
                return 'cephx'
            elif attr == 'rgw.testhost_key':
                return 'testkey'
            elif attr == 'fsid':
                return 'testfsid'

        self.relation_get.side_effect = _relation_get
        self.relation_ids.return_value = ['mon:6']
        self.related_units.return_value = ['ceph/0', 'ceph/1', 'ceph/2']
        self.multisite.plain_list = self.plain_list_stub
        self.determine_api_port.return_value = 70
        expect = {
            'auth_supported': 'cephx',
            'hostname': 'testhost',
            'mon_hosts': '10.5.4.1 10.5.4.2 10.5.4.3',
            'old_auth': False,
            'systemd_rgw': True,
            'unit_public_ip': '10.255.255.255',
            'use_syslog': 'false',
            'loglevel': 1,
            'port': 70,
            'client_radosgw_gateway': {'rgw init timeout': 60},
            'ipv6': False,
            'rgw_zone': 'default',
            'fsid': 'testfsid',
            'rgw_swift_versioning': False,
            'frontend': 'beast',
            'relaxed_s3_bucket_names': False,
            'rgw_zonegroup': 'zonegroup1',
            'rgw_realm': 'realmX',
            'behind_https_proxy': False,
            'virtual_hosted_bucket_enabled': False,
        }
        self.assertEqual(expect, mon_ctxt())
        self.assertFalse(mock_ensure_rsv_v6.called)

        self.test_config.set('prefer-ipv6', True)
        addresses = ['10.5.4.1', '10.5.4.2', '10.5.4.3']
        expect['ipv6'] = True
        expect['port'] = "[::]:%s" % (70)
        self.assertEqual(expect, mon_ctxt())
        self.assertTrue(mock_ensure_rsv_v6.called)

    @patch('ceph_radosgw_context.https')
    @patch.object(ceph, 'config', lambda *args:
                  '{"client.radosgw.gateway": {"rgw init timeout": 60}}')
    @patch.object(context, 'ensure_host_resolvable_v6')
    def test_ctxt_with_https_proxy(self, mock_ensure_rsv_v6, mock_https):
        mock_https.return_value = True
        self.socket.gethostname.return_value = 'testhost'
        mon_ctxt = context.MonContext()
        addresses = ['10.5.4.1', '10.5.4.2', '10.5.4.3']

        def _relation_get(attr, unit, rid):
            if attr == 'ceph-public-address':
                return addresses.pop()
            elif attr == 'auth':
                return 'cephx'
            elif attr == 'rgw.testhost_key':
                return 'testkey'
            elif attr == 'fsid':
                return 'testfsid'

        self.relation_get.side_effect = _relation_get
        self.relation_ids.return_value = ['mon:6']
        self.related_units.return_value = ['ceph/0', 'ceph/1', 'ceph/2']
        self.multisite.plain_list = self.plain_list_stub
        self.determine_api_port.return_value = 70
        expect = {
            'auth_supported': 'cephx',
            'hostname': 'testhost',
            'mon_hosts': '10.5.4.1 10.5.4.2 10.5.4.3',
            'old_auth': False,
            'systemd_rgw': True,
            'unit_public_ip': '10.255.255.255',
            'use_syslog': 'false',
            'loglevel': 1,
            'port': 70,
            'client_radosgw_gateway': {'rgw init timeout': 60},
            'ipv6': False,
            'rgw_zone': 'default',
            'fsid': 'testfsid',
            'rgw_swift_versioning': False,
            'frontend': 'beast',
            'relaxed_s3_bucket_names': False,
            'rgw_zonegroup': 'zonegroup1',
            'rgw_realm': 'realmX',
            'behind_https_proxy': True,
            'virtual_hosted_bucket_enabled': False,
        }
        self.assertEqual(expect, mon_ctxt())
        self.assertFalse(mock_ensure_rsv_v6.called)

        self.test_config.set('prefer-ipv6', True)
        addresses = ['10.5.4.1', '10.5.4.2', '10.5.4.3']
        expect['ipv6'] = True
        expect['port'] = "[::]:%s" % (70)
        self.assertEqual(expect, mon_ctxt())
        self.assertTrue(mock_ensure_rsv_v6.called)

    @patch('ceph_radosgw_context.https')
    @patch('charmhelpers.contrib.hahelpers.cluster.relation_ids')
    @patch('charmhelpers.contrib.hahelpers.cluster.config_get')
    @patch.object(ceph, 'config', lambda *args:
                  '{"client.radosgw.gateway": {"rgw init timeout": 60}}')
    @patch.object(context, 'ensure_host_resolvable_v6')
    def test_list_of_addresses_from_ceph_proxy(
        self, mock_ensure_rsv_v6, mock_config_get, mock_relation_ids,
        mock_https,
    ):
        mock_https.return_value = False
        mock_relation_ids.return_value = []
        mock_config_get.side_effect = self.test_config.get
        self.socket.gethostname.return_value = 'testhost'
        mon_ctxt = context.MonContext()
        addresses = ['10.5.4.1 10.5.4.2 10.5.4.3']
        self.cmp_pkgrevno.return_value = 1

        def _relation_get(attr, unit, rid):
            if attr == 'ceph-public-address':
                return addresses.pop()
            elif attr == 'auth':
                return 'cephx'
            elif attr == 'rgw.testhost_key':
                return 'testkey'
            elif attr == 'fsid':
                return 'testfsid'

        self.relation_get.side_effect = _relation_get
        self.relation_ids.return_value = ['mon:6']
        self.multisite.plain_list = self.plain_list_stub
        self.related_units.return_value = ['ceph-proxy/0']
        self.determine_api_port.return_value = 70
        expect = {
            'auth_supported': 'cephx',
            'hostname': 'testhost',
            'mon_hosts': '10.5.4.1 10.5.4.2 10.5.4.3',
            'old_auth': False,
            'systemd_rgw': True,
            'unit_public_ip': '10.255.255.255',
            'use_syslog': 'false',
            'loglevel': 1,
            'port': 70,
            'client_radosgw_gateway': {'rgw init timeout': 60},
            'ipv6': False,
            'rgw_zone': 'default',
            'fsid': 'testfsid',
            'rgw_swift_versioning': False,
            'frontend': 'beast',
            'relaxed_s3_bucket_names': False,
            'rgw_zonegroup': 'zonegroup1',
            'rgw_realm': 'realmX',
            'behind_https_proxy': False,
            'virtual_hosted_bucket_enabled': False,
        }
        self.assertEqual(expect, mon_ctxt())
        self.assertFalse(mock_ensure_rsv_v6.called)

        self.test_config.set('prefer-ipv6', True)
        addresses = ['10.5.4.1 10.5.4.2 10.5.4.3']
        expect['ipv6'] = True
        expect['port'] = "[::]:%s" % (70)
        self.assertEqual(expect, mon_ctxt())
        self.assertTrue(mock_ensure_rsv_v6.called)

    @patch.object(context, 'format_ipv6_addr', lambda *_: None)
    @patch('ceph_radosgw_context.https')
    @patch('charmhelpers.contrib.hahelpers.cluster.relation_ids')
    @patch('charmhelpers.contrib.hahelpers.cluster.config_get')
    @patch.object(ceph, 'config', lambda *args:
                  '{"client.radosgw.gateway": {"rgw init timeout": 60}}')
    def test_ctxt_missing_data(self, mock_config_get, mock_relation_ids,
                               mock_https):
        mock_https.return_value = False
        mock_relation_ids.return_value = []
        mock_config_get.side_effect = self.test_config.get
        self.socket.gethostname.return_value = 'testhost'
        mon_ctxt = context.MonContext()
        self.relation_get.return_value = None
        self.relation_ids.return_value = ['mon:6']
        self.related_units.return_value = ['ceph/0', 'ceph/1', 'ceph/2']
        self.assertEqual({}, mon_ctxt())

    @patch('ceph_radosgw_context.https')
    @patch('charmhelpers.contrib.hahelpers.cluster.relation_ids')
    @patch('charmhelpers.contrib.hahelpers.cluster.config_get')
    @patch.object(ceph, 'config', lambda *args:
                  '{"client.radosgw.gateway": {"rgw init timeout": 60}}')
    def test_ctxt_inconsistent_auths(self, mock_config_get, mock_relation_ids,
                                     mock_https):
        mock_https.return_value = False
        mock_relation_ids.return_value = []
        mock_config_get.side_effect = self.test_config.get
        self.socket.gethostname.return_value = 'testhost'
        mon_ctxt = context.MonContext()
        addresses = ['10.5.4.1', '10.5.4.2', '10.5.4.3']
        auths = ['cephx', 'cephy', 'cephz']

        def _relation_get(attr, unit, rid):
            if attr == 'ceph-public-address':
                return addresses.pop()
            elif attr == 'auth':
                return auths.pop()
            elif attr == 'rgw.testhost_key':
                return 'testkey'
            elif attr == 'fsid':
                return 'testfsid'

        self.relation_get.side_effect = _relation_get
        self.relation_ids.return_value = ['mon:6']
        self.related_units.return_value = ['ceph/0', 'ceph/1', 'ceph/2']
        self.multisite.plain_list = self.plain_list_stub
        self.determine_api_port.return_value = 70
        expect = {
            'auth_supported': 'none',
            'hostname': 'testhost',
            'mon_hosts': '10.5.4.1 10.5.4.2 10.5.4.3',
            'old_auth': False,
            'systemd_rgw': True,
            'unit_public_ip': '10.255.255.255',
            'use_syslog': 'false',
            'loglevel': 1,
            'port': 70,
            'client_radosgw_gateway': {'rgw init timeout': 60},
            'ipv6': False,
            'rgw_zone': 'default',
            'fsid': 'testfsid',
            'rgw_swift_versioning': False,
            'frontend': 'beast',
            'relaxed_s3_bucket_names': False,
            'rgw_zonegroup': 'zonegroup1',
            'rgw_realm': 'realmX',
            'behind_https_proxy': False,
            'virtual_hosted_bucket_enabled': False,
        }
        self.assertEqual(expect, mon_ctxt())

    @patch('ceph_radosgw_context.https')
    @patch('charmhelpers.contrib.hahelpers.cluster.relation_ids')
    @patch('charmhelpers.contrib.hahelpers.cluster.config_get')
    @patch.object(ceph, 'config', lambda *args:
                  '{"client.radosgw.gateway": {"rgw init timeout": 60}}')
    def test_ctxt_consistent_auths(self, mock_config_get, mock_relation_ids,
                                   mock_https):
        mock_https.return_value = False
        mock_relation_ids.return_value = []
        mock_config_get.side_effect = self.test_config.get
        self.socket.gethostname.return_value = 'testhost'
        mon_ctxt = context.MonContext()
        addresses = ['10.5.4.1', '10.5.4.2', '10.5.4.3']
        auths = ['cephx', 'cephx', 'cephx']

        def _relation_get(attr, unit, rid):
            if attr == 'ceph-public-address':
                return addresses.pop()
            elif attr == 'auth':
                return auths.pop()
            elif attr == 'rgw.testhost_key':
                return 'testkey'
            elif attr == 'fsid':
                return 'testfsid'

        self.relation_get.side_effect = _relation_get
        self.relation_ids.return_value = ['mon:6']
        self.related_units.return_value = ['ceph/0', 'ceph/1', 'ceph/2']
        self.determine_api_port.return_value = 70
        self.multisite.plain_list = self.plain_list_stub
        expect = {
            'auth_supported': 'cephx',
            'hostname': 'testhost',
            'mon_hosts': '10.5.4.1 10.5.4.2 10.5.4.3',
            'old_auth': False,
            'systemd_rgw': True,
            'unit_public_ip': '10.255.255.255',
            'use_syslog': 'false',
            'loglevel': 1,
            'port': 70,
            'client_radosgw_gateway': {'rgw init timeout': 60},
            'ipv6': False,
            'rgw_zone': 'default',
            'fsid': 'testfsid',
            'rgw_swift_versioning': False,
            'frontend': 'beast',
            'relaxed_s3_bucket_names': False,
            'rgw_zonegroup': 'zonegroup1',
            'rgw_realm': 'realmX',
            'behind_https_proxy': False,
            'virtual_hosted_bucket_enabled': False,
        }
        self.assertEqual(expect, mon_ctxt())

    def test_resolve_http_frontend(self):
        _test_version = '12.2.0'

        def _compare_version(package, version):
            return fetch.apt_pkg.version_compare(
                _test_version, version
            )

        # Older releases, default and invalid configuration
        self.cmp_pkgrevno.side_effect = _compare_version
        self.assertEqual('civetweb', context.resolve_http_frontend())

        # Default for Octopus but not Pacific
        _test_version = '15.2.0'
        self.assertEqual('beast', context.resolve_http_frontend())

        self.arch.return_value = 's390x'
        self.assertEqual('civetweb', context.resolve_http_frontend())

        # Default for Pacific and later
        _test_version = '16.2.0'
        self.assertEqual('beast', context.resolve_http_frontend())
        self.arch.return_value = 'amd64'
        self.assertEqual('beast', context.resolve_http_frontend())

    def test_validate_http_frontend(self):
        _test_version = '12.2.0'

        def _compare_version(package, version):
            return fetch.apt_pkg.version_compare(
                _test_version, version
            )

        self.cmp_pkgrevno.side_effect = _compare_version

        # Invalid configuration option
        with self.assertRaises(ValueError):
            context.validate_http_frontend('foobar')

        # beast config but ceph pre mimic
        with self.assertRaises(ValueError):
            context.validate_http_frontend('beast')

        # Mimic with valid configuration
        _test_version = '13.2.0'
        context.validate_http_frontend('beast')
        context.validate_http_frontend('civetweb')

        # beast config on unsupported s390x/octopus
        _test_version = '15.2.0'
        self.arch.return_value = 's390x'
        with self.assertRaises(ValueError):
            context.validate_http_frontend('beast')

        # beast config on s390x/pacific
        _test_version = '16.2.0'
        context.validate_http_frontend('beast')

    @patch('ceph_radosgw_context.https')
    @patch('charmhelpers.contrib.hahelpers.cluster.relation_ids')
    @patch('charmhelpers.contrib.hahelpers.cluster.config_get')
    @patch.object(ceph, 'config', lambda *args:
                  '{"client.radosgw.gateway": {"rgw init timeout": 60}}')
    def test_ctxt_inconsistent_fsids(self, mock_config_get, mock_relation_ids,
                                     mock_https):
        mock_https.return_value = False
        mock_relation_ids.return_value = []
        mock_config_get.side_effect = self.test_config.get
        self.socket.gethostname.return_value = 'testhost'
        mon_ctxt = context.MonContext()
        addresses = ['10.5.4.1', '10.5.4.2', '10.5.4.3']
        fsids = ['testfsid', 'testfsid', None]

        def _relation_get(attr, unit, rid):
            if attr == 'ceph-public-address':
                return addresses.pop()
            elif attr == 'auth':
                return 'cephx'
            elif attr == 'rgw.testhost_key':
                return 'testkey'
            elif attr == 'fsid':
                return fsids.pop()

        self.relation_get.side_effect = _relation_get
        self.relation_ids.return_value = ['mon:6']
        self.related_units.return_value = ['ceph/0', 'ceph/1', 'ceph/2']
        self.multisite.plain_list = self.plain_list_stub
        self.determine_api_port.return_value = 70
        expect = {
            'auth_supported': 'cephx',
            'hostname': 'testhost',
            'mon_hosts': '10.5.4.1 10.5.4.2 10.5.4.3',
            'old_auth': False,
            'systemd_rgw': True,
            'unit_public_ip': '10.255.255.255',
            'use_syslog': 'false',
            'loglevel': 1,
            'port': 70,
            'client_radosgw_gateway': {'rgw init timeout': 60},
            'ipv6': False,
            'rgw_zone': 'default',
            'fsid': 'testfsid',
            'rgw_swift_versioning': False,
            'frontend': 'beast',
            'relaxed_s3_bucket_names': False,
            'rgw_zonegroup': 'zonegroup1',
            'rgw_realm': 'realmX',
            'behind_https_proxy': False,
            'virtual_hosted_bucket_enabled': False,
        }
        self.assertEqual(expect, mon_ctxt())

    @patch('ceph_radosgw_context.https')
    @patch('charmhelpers.contrib.hahelpers.cluster.relation_ids')
    @patch('charmhelpers.contrib.hahelpers.cluster.config_get')
    @patch.object(ceph, 'config', lambda *args:
                  '{"client.radosgw.gateway": {"rgw init timeout": 60}}')
    def test_ctxt_virtual_hosted_bucket(self, mock_config_get,
                                        mock_relation_ids, mock_https):
        mock_https.return_value = False
        mock_relation_ids.return_value = []
        self.test_config.set('virtual-hosted-bucket-enabled', True)
        self.test_config.set('os-public-hostname', 'rgw.example.com')
        mock_config_get.side_effect = self.test_config.get
        self.socket.gethostname.return_value = 'testhost'
        mon_ctxt = context.MonContext()
        addresses = ['10.5.4.1', '10.5.4.2', '10.5.4.3']

        def _relation_get(attr, unit, rid):
            if attr == 'ceph-public-address':
                return addresses.pop()
            elif attr == 'auth':
                return 'cephx'
            elif attr == 'rgw.testhost_key':
                return 'testkey'
            elif attr == 'fsid':
                return 'testfsid'

        self.relation_get.side_effect = _relation_get
        self.relation_ids.return_value = ['mon:6']
        self.related_units.return_value = ['ceph/0', 'ceph/1', 'ceph/2']
        self.multisite.plain_list = self.plain_list_stub
        self.determine_api_port.return_value = 70
        expect = {
            'auth_supported': 'cephx',
            'hostname': 'testhost',
            'mon_hosts': '10.5.4.1 10.5.4.2 10.5.4.3',
            'old_auth': False,
            'systemd_rgw': True,
            'unit_public_ip': '10.255.255.255',
            'use_syslog': 'false',
            'loglevel': 1,
            'port': 70,
            'client_radosgw_gateway': {'rgw init timeout': 60},
            'ipv6': False,
            'rgw_zone': 'default',
            'fsid': 'testfsid',
            'rgw_swift_versioning': False,
            'frontend': 'beast',
            'relaxed_s3_bucket_names': False,
            'rgw_zonegroup': 'zonegroup1',
            'rgw_realm': 'realmX',
            'behind_https_proxy': False,
            'virtual_hosted_bucket_enabled': True,
            'public_hostname': 'rgw.example.com',
        }
        self.assertEqual(expect, mon_ctxt())

    @patch('ceph_radosgw_context.https')
    @patch('charmhelpers.contrib.hahelpers.cluster.relation_ids')
    @patch('charmhelpers.contrib.hahelpers.cluster.config_get')
    @patch.object(ceph, 'config', lambda *args:
                  '{"client.radosgw.gateway": {"rgw init timeout": 60}}')
    def test_ctxt_virtual_hosted_bucket_multiple_hostnames(
        self, mock_config_get, mock_relation_ids, mock_https,
    ):
        mock_https.return_value = False
        mock_relation_ids.return_value = []
        self.test_config.set('virtual-hosted-bucket-enabled', True)
        self.test_config.set(
            'os-public-hostname',
            'rgw.example.com, s3.example.com, rgw.example.com',
        )
        mock_config_get.side_effect = self.test_config.get
        self.socket.gethostname.return_value = 'testhost'
        mon_ctxt = context.MonContext()
        addresses = ['10.5.4.1', '10.5.4.2', '10.5.4.3']

        def _relation_get(attr, unit, rid):
            if attr == 'ceph-public-address':
                return addresses.pop()
            elif attr == 'auth':
                return 'cephx'
            elif attr == 'rgw.testhost_key':
                return 'testkey'
            elif attr == 'fsid':
                return 'testfsid'

        self.relation_get.side_effect = _relation_get
        self.relation_ids.return_value = ['mon:6']
        self.related_units.return_value = ['ceph/0', 'ceph/1', 'ceph/2']
        self.multisite.plain_list = self.plain_list_stub
        self.determine_api_port.return_value = 70

        self.assertEqual(
            'rgw.example.com,s3.example.com',
            mon_ctxt()['public_hostname'],
        )


class LdapContextTest(CharmTestCase):

    def setUp(self):
        super(LdapContextTest, self).setUp(context, TO_PATCH)
        self.config.side_effect = self.test_config.get

    def test_ldap_not_configured(self):
        """Returns empty dict when ldap-uri is not set."""
        self.test_config.set('ldap-uri', '')
        self.assertEqual({}, context.LdapContext()())

    @patch('os.fdopen')
    @patch('os.open')
    def test_ldap_with_bind_password(self, mock_os_open, mock_fdopen):
        """Secret file path is included and password is written when set."""
        passwd = 's3cr3t'
        mock_os_open.return_value = 3

        written = []
        mock_fh = MagicMock()
        mock_fh.__enter__ = lambda s: s
        mock_fh.__exit__ = lambda s, *a: False
        mock_fh.write.side_effect = written.append
        mock_fdopen.return_value = mock_fh

        self.test_config.set('ldap-uri', 'ldaps://ldap.example.com')
        self.test_config.set('ldap-search-base', 'ou=users,dc=example,dc=com')
        self.test_config.set('ldap-bind-dn', 'cn=admin,dc=example,dc=com')
        self.test_config.set('ldap-bind-password', passwd)
        self.test_config.set('ldap-user-attr', 'uid')
        self.test_config.set('ldap-search-filter',
                             '(objectclass=posixAccount)')

        result = context.LdapContext()()

        self.assertEqual(result['ldap_uri'], 'ldaps://ldap.example.com')
        self.assertEqual(result['ldap_search_base'],
                         'ou=users,dc=example,dc=com')
        self.assertEqual(result['ldap_bind_dn'], 'cn=admin,dc=example,dc=com')
        self.assertEqual(result['ldap_secret_file'], context.LDAP_SECRET_FILE)
        self.assertEqual(result['ldap_user_attr'], 'uid')
        self.assertEqual(result['ldap_search_filter'],
                         '(objectclass=posixAccount)')
        mock_os_open.assert_called_once_with(context.LDAP_SECRET_FILE,
                                             ANY, 0o600)
        self.assertEqual(written, [passwd])

    def test_ldap_without_bind_password(self):
        """Test that secret file is non-existent when no password is set."""
        self.test_config.set('ldap-uri', 'ldap://ldap.example.com')
        self.test_config.set('ldap-search-base', 'ou=users,dc=example,dc=com')
        self.test_config.set('ldap-bind-password', '')

        ctx = context.LdapContext()()
        self.assertIsNone(ctx['ldap_secret_file'])
        self.assertEqual(ctx['ldap_user_attr'], 'uid')


class ApacheContextTest(CharmTestCase):

    def setUp(self):
        super(ApacheContextTest, self).setUp(context, TO_PATCH)
        self.config.side_effect = self.test_config.get

    @patch('ceph_radosgw_context.context.ApacheSSLContext.__call__')
    def test_ctxt_multiple_public_hostnames(self, mock_apache_ssl_context):
        self.test_config.set('virtual-hosted-bucket-enabled', True)
        self.test_config.set(
            'os-public-hostname', 'rgw.example.com,s3.example.com')
        self.utils.listen_port.return_value = 443
        mock_apache_ssl_context.return_value = {
            'namespace': 'ceph-radosgw',
            'endpoints': [
                ('10.0.0.10', '10.0.0.10', 443, 80),
                ('10.0.0.10', 'rgw.example.com,s3.example.com', 443, 80),
            ],
            'ext_ports': [443],
        }

        ctxt = context.ApacheSSLContext()()

        self.assertEqual(
            [
                {
                    'address': '10.0.0.10',
                    'endpoint': '10.0.0.10',
                    'cert_cn': '10.0.0.10',
                    'aliases': [],
                    'ext': 443,
                    'int': 80,
                },
                {
                    'address': '10.0.0.10',
                    'endpoint': 'rgw.example.com',
                    'cert_cn': 'rgw.example.com',
                    'aliases': ['*.rgw.example.com'],
                    'ext': 443,
                    'int': 80,
                },
                {
                    'address': '10.0.0.10',
                    'endpoint': 's3.example.com',
                    'cert_cn': 's3.example.com',
                    'aliases': ['*.s3.example.com'],
                    'ext': 443,
                    'int': 80,
                },
            ],
            ctxt['endpoints'],
        )

    @patch('ceph_radosgw_context.context.ApacheSSLContext.configure_cert')
    def test_configure_cert_expands_public_hostnames(
            self, mock_configure_cert):
        self.test_config.set(
            'os-public-hostname', 'rgw.example.com, s3.example.com,')
        ssl_context = context.ApacheSSLContext()

        ssl_context.configure_cert('rgw.example.com,s3.example.com')

        self.assertEqual(
            [call('rgw.example.com'), call('s3.example.com')],
            mock_configure_cert.call_args_list,
        )

    @patch('ceph_radosgw_context.context.ApacheSSLContext.configure_cert')
    def test_configure_cert_preserves_other_cns(self, mock_configure_cert):
        self.test_config.set(
            'os-public-hostname', 'rgw.example.com,s3.example.com')

        context.ApacheSSLContext().configure_cert('10.0.0.10')

        mock_configure_cert.assert_called_once_with('10.0.0.10')

    @patch('charmhelpers.contrib.openstack.context.os.path.isfile')
    def test_certificate_ready_requires_cert_and_key(self, isfile):
        isfile.side_effect = lambda path: path.endswith('cert_10.0.0.10')

        ready = context.ApacheSSLContext().certificate_ready(
            '10.0.0.10')

        self.assertFalse(ready)

    @patch('charmhelpers.contrib.openstack.context.config')
    def test_certificate_relation_takes_precedence_over_static_cert(
            self, config):
        self.test_config.set('ssl_cert', 'certificate')
        self.test_config.set('ssl_key', 'private-key')
        self.test_config.set('virtual-hosted-bucket-enabled', True)
        self.test_config.set(
            'os-public-hostname', 'rgw.example.com,s3.example.com')
        self.test_config.set('haproxy-enable-proxy-protocol', False)
        config.side_effect = self.test_config.get
        self.utils.listen_port.return_value = 443

        base_context = context.context.ApacheSSLContext
        with patch.object(context.context, 'https', return_value=True), \
                patch.object(context.context, 'relation_ids',
                             side_effect=lambda rel: (
                                 ['certificates:1']
                                 if rel == 'certificates' else [])), \
                patch.object(context.context, 'related_units',
                             return_value=['vault/0']), \
                patch.object(base_context, 'enable_modules'), \
                patch.object(base_context, 'get_network_addresses',
                             return_value=[(
                                 '10.0.0.10',
                                 'rgw.example.com,s3.example.com',
                             )]), \
                patch.object(context.context, 'determine_apache_port',
                             return_value=443), \
                patch.object(context.context, 'determine_api_port',
                             return_value=80), \
                patch.object(context.ApacheSSLContext,
                             'configure_cert') as mock_configure_cert:
            context.ApacheSSLContext()()

        mock_configure_cert.assert_not_called()
