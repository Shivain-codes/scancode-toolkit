#
# Copyright (c) nexB Inc. and others. All rights reserved.
# ScanCode is a trademark of nexB Inc.
# SPDX-License-Identifier: Apache-2.0
# See http://www.apache.org/licenses/LICENSE-2.0 for the license text.
# See https://github.com/nexB/scancode-toolkit for support or download.
# See https://aboutcode.org for more information about nexB OSS projects.
#

from os import path

from packagedcode import qnap
from packages_test_utils import PackageTester
from scancode_config import REGEN_TEST_FIXTURES


class TestQnap(PackageTester):
    test_data_dir = path.join(path.dirname(__file__), 'data')

    def test_is_manifest_qpkg_cfg(self):
        test_file = self.get_test_loc('qnap/basic/qpkg.cfg')
        assert qnap.QnapQpkgCfgHandler.is_datafile(test_file)

    def test_parse_basic(self):
        test_file = self.get_test_loc('qnap/basic/qpkg.cfg')
        expected_loc = self.get_test_loc('qnap/basic/qpkg.cfg.expected')
        package = qnap.QnapQpkgCfgHandler.parse(test_file)
        self.check_packages_data(package, expected_loc, regen=REGEN_TEST_FIXTURES)

    def test_parse_require(self):
        test_file = self.get_test_loc('qnap/require/qpkg.cfg')
        expected_loc = self.get_test_loc('qnap/require/qpkg.cfg.expected')
        package = qnap.QnapQpkgCfgHandler.parse(test_file)
        self.check_packages_data(package, expected_loc, regen=REGEN_TEST_FIXTURES)

    def test_parse_qpkg_cfg_quoting_and_comments(self):
        text = (
            '#QPKG_NAME="commented-out"\n'
            'QPKG_NAME="demo" # trailing comment\n'
            "QPKG_VER='2.0'\n"
            'QPKG_RC_NUM=101\n'
            'QPKG_SUMMARY="A summary with = and # inside"\n'
            'not an assignment\n'
        )
        assert qnap.parse_qpkg_cfg(text) == {
            'QPKG_NAME': 'demo',
            'QPKG_VER': '2.0',
            'QPKG_RC_NUM': '101',
            'QPKG_SUMMARY': 'A summary with = and # inside',
        }

    def test_collect_dependencies_with_constraints(self):
        dependencies = qnap.collect_dependencies('Apache, PHP >= 5.3, MySQL = 8.0')
        assert [dep.purl for dep in dependencies] == [
            'pkg:qpkg/Apache',
            'pkg:qpkg/PHP',
            'pkg:qpkg/MySQL@8.0',
        ]
        assert [dep.extracted_requirement for dep in dependencies] == [
            None,
            'PHP >= 5.3',
            'MySQL = 8.0',
        ]
        assert [dep.is_pinned for dep in dependencies] == [False, False, True]
