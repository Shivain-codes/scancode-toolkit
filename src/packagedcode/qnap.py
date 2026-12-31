#
# Copyright (c) nexB Inc. and others. All rights reserved.
# ScanCode is a trademark of nexB Inc.
# SPDX-License-Identifier: Apache-2.0
# See http://www.apache.org/licenses/LICENSE-2.0 for the license text.
# See https://github.com/nexB/scancode-toolkit for support or download.
# See https://aboutcode.org for more information about nexB OSS projects.
#

import io
import re

from packageurl import PackageURL

from packagedcode import models

"""
Handle QNAP QPKG package metadata from qpkg.cfg files.

Every QPKG package for QNAP NAS devices (built with the QNAP Developer
Kit, QDK) carries a ``qpkg.cfg`` manifest at its root. It is a flat,
shell-like list of ``KEY="VALUE"`` assignments with ``#`` comments, for
example::

    # Name of the packaged application.
    QPKG_NAME="Hello"
    QPKG_DISPLAY_NAME="Hello World"
    QPKG_VER="1.0.0"
    QPKG_AUTHOR="Hello"
    QPKG_LICENSE="GNU General Public License v3.0"
    QPKG_SUMMARY="A Hello World Example!"
    QPKG_RC_NUM="101"
    QPKG_SERVICE_PROGRAM="Hello.sh"
    QPKG_REQUIRE="QVPN Service"
    QTS_MINI_VERSION="4.1.0"

See https://github.com/qnap-dev/QDK for the QDK and its qpkg.cfg template.
"""

# A single assignment: KEY=value, KEY="value" or KEY='value', with an
# optional trailing comment for unquoted values. Commented-out template
# lines (starting with #) never match because the key must come first.
ASSIGNMENT_RE = re.compile(
    r'^\s*(?P<key>[A-Z][A-Z0-9_]*)\s*=\s*'
    r'(?:"(?P<double>[^"]*)"|\'(?P<single>[^\']*)\'|(?P<bare>[^#\s]+))?'
    r'\s*(?:#.*)?$'
)

# A required package entry such as "PHP >= 5.3" or a plain name such as
# "QVPN Service" (QPKG names may contain spaces).
REQUIREMENT_RE = re.compile(
    r'^(?P<name>.+?)\s*(?P<operator>>=|<=|>|<|==|=)?\s*(?P<version>[^\s,]+)?$'
)

HTML_TAG_RE = re.compile(r'<[^>]+>')


class QnapQpkgCfgHandler(models.DatafileHandler):
    datasource_id = 'qnap_qpkg_cfg'
    path_patterns = ('*/qpkg.cfg',)
    default_package_type = 'qpkg'
    description = 'QNAP QPKG qpkg.cfg package metadata file'
    documentation_url = 'https://github.com/qnap-dev/QDK'

    @classmethod
    def parse(cls, location, package_only=False):
        with io.open(location, encoding='utf-8', errors='replace') as loc:
            qpkg_data = parse_qpkg_cfg(loc.read())

        if not qpkg_data.get('QPKG_NAME'):
            return

        yield build_package(qpkg_data, package_only)


def parse_qpkg_cfg(text):
    """
    Return a mapping of the assignments in a qpkg.cfg ``text``.

    Comment and blank lines are ignored, values may be double-quoted,
    single-quoted or bare, and a later assignment wins over an earlier
    one, matching how the file is sourced as shell variables by QDK.
    """
    qpkg_data = {}
    for line in text.splitlines():
        match = ASSIGNMENT_RE.match(line)
        if not match:
            continue
        value = (
            match.group('double')
            or match.group('single')
            or match.group('bare')
            or ''
        )
        qpkg_data[match.group('key')] = value.strip()
    return qpkg_data


def build_package(qpkg_data, package_only=False):
    """
    Return a PackageData object from a parsed qpkg.cfg mapping.
    """
    parties = []
    author = clean_author(qpkg_data.get('QPKG_AUTHOR'))
    if author:
        parties.append(models.Party(
            type=models.party_person,
            role='author',
            name=author,
        ))

    package_data = dict(
        datasource_id=QnapQpkgCfgHandler.datasource_id,
        type=QnapQpkgCfgHandler.default_package_type,
        name=qpkg_data.get('QPKG_NAME') or None,
        version=qpkg_data.get('QPKG_VER') or None,
        description=qpkg_data.get('QPKG_SUMMARY') or None,
        extracted_license_statement=qpkg_data.get('QPKG_LICENSE') or None,
        parties=parties,
        dependencies=collect_dependencies(qpkg_data.get('QPKG_REQUIRE')),
        extra_data=collect_extra_data(qpkg_data),
    )
    return models.PackageData.from_data(package_data, package_only)


def clean_author(author):
    """
    Return the author name without the HTML markup QNAP App Center
    allows in QPKG_AUTHOR (for example "Name<br><span>...</span>").
    """
    if not author:
        return None
    author = HTML_TAG_RE.sub(' ', author)
    author = ' '.join(author.split())
    return author or None


def collect_dependencies(require):
    """
    Return DependentPackage objects for a QPKG_REQUIRE value.

    Entries are comma-separated and may carry a version constraint,
    such as "Apache, PHP >= 5.3". A single entry without a constraint
    may be a package name containing spaces, such as "QVPN Service".
    """
    dependencies = []
    if not require:
        return dependencies

    for entry in require.split(','):
        entry = entry.strip()
        if not entry:
            continue
        match = REQUIREMENT_RE.match(entry)
        name = match.group('name').strip()
        operator = match.group('operator')
        version = match.group('version')
        if not operator:
            # No constraint: the whole entry is the package name.
            name = entry
            version = None
        purl = PackageURL(
            type=QnapQpkgCfgHandler.default_package_type,
            name=name,
            version=version if operator in ('=', '==') else None,
        ).to_string()
        dependencies.append(models.DependentPackage(
            purl=purl,
            extracted_requirement=entry if operator else None,
            scope='require',
            is_runtime=True,
            is_optional=False,
            is_pinned=operator in ('=', '=='),
        ))
    return dependencies


def collect_extra_data(qpkg_data):
    """
    Return QPKG-specific fields that have no PackageData equivalent:
    the display name, start/stop sequence number, service program,
    web interface, QTS version bounds and conflicting packages.
    """
    extra_data = {}
    for key, field in (
        ('QPKG_DISPLAY_NAME', 'display_name'),
        ('QPKG_RC_NUM', 'rc_num'),
        ('QPKG_SERVICE_PROGRAM', 'service_program'),
        ('QPKG_WEBUI', 'webui'),
        ('QPKG_WEB_PORT', 'web_port'),
        ('QTS_MINI_VERSION', 'qts_min_version'),
        ('QTS_MAX_VERSION', 'qts_max_version'),
    ):
        value = qpkg_data.get(key)
        if value:
            extra_data[field] = value

    conflict = qpkg_data.get('QPKG_CONFLICT')
    if conflict:
        extra_data['conflict'] = [
            entry.strip() for entry in conflict.split(',') if entry.strip()
        ]
    return extra_data
