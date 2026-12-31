#
# Copyright (c) nexB Inc. and others. All rights reserved.
# ScanCode is a trademark of nexB Inc.
# SPDX-License-Identifier: Apache-2.0
# See http://www.apache.org/licenses/LICENSE-2.0 for the license text.
# See https://github.com/nexB/scancode-toolkit for support or download.
# See https://aboutcode.org for more information about nexB OSS projects.
#

import io
import os
import re

from packageurl import PackageURL

from packagedcode import models

"""
Collect package data from Nimble manifests.

Nimble is the package manager for the Nim programming language. A package
is described by a ``<name>.nimble`` file, which is a NimScript program.
The package metadata is declared with simple assignments such as::

    version       = "0.2.0"
    author        = "Jane Doe"
    description   = "A Nim library."
    license       = "MIT"
    srcDir        = "src"

    requires "nim >= 1.6.0"
    requires "jester >= 0.5.0", "db_connector"

The package name is the manifest file name without the ``.nimble``
extension. Only these declarative assignments are collected; arbitrary
NimScript code (tasks, hooks, conditionals) is ignored.

See https://github.com/nim-lang/nimble for the Nimble documentation.
"""

# A top-level ``key = "value"`` assignment. Values may also use a
# triple-quoted string, handled separately in parse_nimble().
ASSIGNMENT_RE = re.compile(
    r'^(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*"(?P<value>(?:[^"\\]|\\.)*)"\s*(?:#.*)?$'
)
TRIPLE_ASSIGNMENT_RE = re.compile(
    r'^(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*"""(?P<value>.*?)"""\s*(?:#.*)?$',
    re.DOTALL,
)
# A list assignment such as ``bin = @["nimble"]`` or ``skipDirs = @["tests"]``.
LIST_ASSIGNMENT_RE = re.compile(
    r'^(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*@\[(?P<values>.*)\]\s*(?:#.*)?$'
)
# ``requires "nim >= 1.6.0", "jester"`` with one or more quoted requirements.
REQUIRES_RE = re.compile(r'^requires\s+(?P<values>.+)$')
FOREIGN_DEP_RE = re.compile(r'^foreignDep\s+"(?P<value>(?:[^"\\]|\\.)*)"')
QUOTED_RE = re.compile(r'"((?:[^"\\]|\\.)*)"')

STRING_FIELDS = ('version', 'author', 'description', 'license', 'srcDir')
LIST_FIELDS = ('bin', 'installExt', 'skipDirs', 'skipFiles', 'installDirs', 'installFiles')


class NimbleManifestHandler(models.DatafileHandler):
    datasource_id = 'nimble_manifest'
    path_patterns = ('*.nimble',)
    default_package_type = 'nimble'
    default_primary_language = 'Nim'
    description = 'Nimble package manifest'
    documentation_url = 'https://github.com/nim-lang/nimble'

    @classmethod
    def parse(cls, location, package_only=False):
        manifest = parse_nimble(location)
        if not manifest:
            return

        name = os.path.splitext(os.path.basename(location))[0] or None

        parties = []
        author = manifest.get('author')
        if author:
            parties.append(models.Party(
                type=models.party_person,
                role='author',
                name=author,
            ))

        extra_data = {}
        for key in ('srcDir',) + LIST_FIELDS + ('foreign_dependencies',):
            value = manifest.get(key)
            if value:
                extra_data[key] = value

        package_data = dict(
            datasource_id=cls.datasource_id,
            type=cls.default_package_type,
            name=name,
            version=manifest.get('version'),
            description=manifest.get('description'),
            extracted_license_statement=manifest.get('license'),
            parties=parties,
            dependencies=collect_dependencies(manifest.get('requires') or []),
            primary_language=cls.default_primary_language,
            extra_data=extra_data,
        )
        yield models.PackageData.from_data(package_data, package_only)

    @classmethod
    def assign_package_to_resources(cls, package, resource, codebase, package_adder):
        return models.DatafileHandler.assign_package_to_parent_tree(
            package, resource, codebase, package_adder
        )


def parse_nimble(location):
    """
    Return a mapping of the declarative metadata in a .nimble manifest,
    or an empty mapping when the file has no recognizable metadata.
    """
    try:
        with io.open(location, encoding='utf-8', errors='replace') as loc:
            content = loc.read()
    except OSError:
        return {}

    manifest = {}
    requires = []
    foreign_dependencies = []

    # Triple-quoted assignments may span lines; collect and remove them
    # first so the line-based parsing below does not see their content.
    def collect_triple(match):
        key = match.group('key')
        if key in STRING_FIELDS and key not in manifest:
            manifest[key] = match.group('value').strip() or None
        return ''

    content = TRIPLE_ASSIGNMENT_RE.sub(collect_triple, content)

    for line in content.splitlines():
        # Only top-level (unindented) declarations are package metadata;
        # indented lines belong to tasks, hooks and conditionals.
        if not line or line[0] in ' \t#':
            continue
        line = line.strip()

        match = REQUIRES_RE.match(line)
        if match:
            requires.extend(
                unescape(value) for value in QUOTED_RE.findall(match.group('values'))
            )
            continue

        match = FOREIGN_DEP_RE.match(line)
        if match:
            foreign_dependencies.append(unescape(match.group('value')))
            continue

        match = LIST_ASSIGNMENT_RE.match(line)
        if match and match.group('key') in LIST_FIELDS:
            values = [unescape(v) for v in QUOTED_RE.findall(match.group('values'))]
            if values:
                manifest.setdefault(match.group('key'), values)
            continue

        match = ASSIGNMENT_RE.match(line)
        if match and match.group('key') in STRING_FIELDS:
            manifest.setdefault(
                match.group('key'), unescape(match.group('value')).strip() or None
            )

    if requires:
        manifest['requires'] = requires
    if foreign_dependencies:
        manifest['foreign_dependencies'] = foreign_dependencies

    # A .nimble file with no metadata at all (for example a pure task
    # script) is not a package manifest.
    if not any(manifest.get(key) for key in STRING_FIELDS + ('requires',)):
        return {}
    return manifest


def collect_dependencies(requirements):
    """
    Return DependentPackage objects for Nimble ``requires`` strings.

    A requirement is either a package name with an optional version
    constraint (``jester >= 0.5.0``) or a URL, optionally followed by a
    ``#version`` fragment (``https://github.com/user/pkg#0.1.0``).
    """
    dependencies = []
    for requirement in requirements:
        requirement = (requirement or '').strip()
        if not requirement:
            continue

        name, constraint = split_requirement(requirement)
        if not name:
            continue

        dependencies.append(models.DependentPackage(
            purl=PackageURL(type='nimble', name=name).to_string(),
            extracted_requirement=constraint,
            scope='dependency',
            is_runtime=True,
            is_optional=False,
            is_pinned=bool(constraint and constraint.startswith('==')),
        ))
    return dependencies


def split_requirement(requirement):
    """
    Split a Nimble requirement into a (name, constraint) pair.
    """
    if '://' in requirement or requirement.startswith('git@'):
        url, _, fragment = requirement.partition('#')
        name = url.rstrip('/').rsplit('/', 1)[-1]
        if name.endswith('.git'):
            name = name[:-4]
        return name or None, fragment.strip() or None

    # The name is the first token; the rest is the version constraint,
    # which may combine several operators such as ">= 1.0 & < 2.0".
    parts = requirement.split(None, 1)
    name = parts[0].strip(',') or None
    constraint = parts[1].strip() if len(parts) > 1 else None
    return name, constraint or None


def unescape(value):
    return value.replace('\\"', '"').replace('\\\\', '\\')
