"""
Copyright 2026 Inmanta

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

Contact: code@inmanta.com
"""

import argparse

import click
import pytest
from click.testing import CliRunner

from inmanta import main, moduletool
from inmanta.app import cmd_parser


@pytest.mark.parametrize(
    "command, option, dest",
    [
        (["project", "install"], "--strict-deps-check", "strict_deps_check"),
        (["project", "install"], "--no-strict-deps-check", "no_strict_deps_check"),
        (["project", "update"], "--strict-deps-check", "strict_deps_check"),
        (["compile"], "--no-strict-deps-check", "no_strict_deps_check"),
        (["module", "add", "std"], "--v2", "v2"),
    ],
)
def test_deprecated_flag(command: list[str], option: str, dest: str, recwarn: pytest.WarningsRecorder) -> None:
    """
    A deprecated flag is still accepted and raises a deprecation warning, the command without it raises none.
    """
    parser: argparse.ArgumentParser = cmd_parser()
    assert getattr(parser.parse_args(command), dest) is False
    assert not [warning for warning in recwarn.list if issubclass(warning.category, moduletool.CommandDeprecationWarning)]

    with pytest.warns(moduletool.CommandDeprecationWarning, match=f"The {option} option is deprecated"):
        assert getattr(parser.parse_args([*command, option]), dest) is True


def test_deprecated_click_flag(recwarn: pytest.WarningsRecorder) -> None:
    """
    A deprecated flag of inmanta-cli raises a deprecation warning when it is used.
    """

    @click.command()
    @click.option("--push", is_flag=True, callback=main.warn_deprecated_flag)
    def command(push: bool) -> None:
        pass

    assert CliRunner().invoke(command, []).exit_code == 0
    assert not [warning for warning in recwarn.list if issubclass(warning.category, FutureWarning)]

    with pytest.warns(FutureWarning, match="The --push option is deprecated"):
        assert CliRunner().invoke(command, ["--push"]).exit_code == 0
