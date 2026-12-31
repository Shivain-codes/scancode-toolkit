#
# Copyright (c) nexB Inc. and others. All rights reserved.
# ScanCode is a trademark of nexB Inc.
# SPDX-License-Identifier: Apache-2.0
# See http://www.apache.org/licenses/LICENSE-2.0 for the license text.
# See https://github.com/nexB/scancode-toolkit for support or download.
# See https://aboutcode.org for more information about nexB OSS projects.
#

import os

from packagedcode import nimble
from packages_test_utils import PackageTester
from scancode_config import REGEN_TEST_FIXTURES


class TestNimble(PackageTester):
    test_data_dir = os.path.join(os.path.dirname(__file__), 'data')

    def test_nimble_is_package_data_file(self):
        test_file = self.get_test_loc('nimble/distances.nimble')
        assert nimble.NimbleManifestHandler.is_datafile(test_file)

    def test_parse_nimble(self):
        test_file = self.get_test_loc('nimble/distances.nimble')
        expected_loc = self.get_test_loc(
            'nimble/distances.nimble-expected.json'
        )
        packages_data = list(nimble.NimbleManifestHandler.parse(test_file))
        self.check_packages_data(
            packages_data, expected_loc, regen=REGEN_TEST_FIXTURES
        )

    def test_parse_nimble_minimal(self):
        test_file = self.get_test_loc('nimble/minimal/minimal.nimble')
        expected_loc = self.get_test_loc(
            'nimble/minimal/minimal.nimble-expected.json'
        )
        packages_data = list(nimble.NimbleManifestHandler.parse(test_file))
        self.check_packages_data(
            packages_data, expected_loc, regen=REGEN_TEST_FIXTURES
        )

    def test_split_requirement(self):
        assert nimble.split_requirement('nim >= 1.4.6') == ('nim', '>= 1.4.6')
        assert nimble.split_requirement('jester') == ('jester', None)
        assert nimble.split_requirement(
            'https://github.com/example/helper#0.1.0'
        ) == ('helper', '0.1.0')
