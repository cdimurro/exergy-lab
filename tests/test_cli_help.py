from __future__ import annotations

import argparse

import pytest

from exergy_lab import cli, vmcp_cli


def _parsers(parser: argparse.ArgumentParser):
    yield parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for child in set(action.choices.values()):
                yield from _parsers(child)


def test_help_renders_for_every_command():
    parsers = list(_parsers(cli.build_parser()))
    assert len(parsers) > 1
    for parser in parsers:
        assert parser.format_help()


def test_standalone_vmcp_help_renders(capsys):
    with pytest.raises(SystemExit) as exit_info:
        vmcp_cli.main(["--help"])
    assert exit_info.value.code == 0
    assert "--compact" in capsys.readouterr().out
