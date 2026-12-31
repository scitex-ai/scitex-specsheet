"""Checks for CLI compatibility and opt-in behavior."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from scitex_specsheet._cli import main


@pytest.mark.parametrize(
    "group,old,new,args",
    [
        ("sheet", "verify", "validate", ["missing.html", "missing.pdf"]),
        ("sheet", "new", "create", ["draft", "missing.pdf"]),
        ("sheet", "check-all", "validate-all", ["--last"]),
        ("page", "stills", "extract-stills", ["missing"]),
    ],
)
def test_alias_keeps_exit_status_and_streams(tmp_path, group, old, new, args):
    # Arrange
    runner = CliRunner(env={"SCITEX_SPECSHEET_DIR": str(tmp_path)})
    # Act
    alias = runner.invoke(main, [group, old, *args])
    canonical = runner.invoke(main, [group, new, *args])
    # Assert
    assert (alias.exit_code, alias.stdout, alias.stderr) == (
        canonical.exit_code, canonical.stdout, canonical.stderr.replace(f"{group} {new} ", f"{group} {old} ")
    )


def test_root_json_lists_the_public_cli_tree():
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(main, ["--json"])
    # Assert
    assert set(json.loads(result.stdout)["subcommands"]["sheet"]["subcommands"]) == {
        "add", "create", "show-table", "status", "validate", "validate-all"
    }


def test_recursive_help_includes_full_leaf_usage():
    # Arrange
    runner = CliRunner()
    # Act
    result = runner.invoke(main, ["--help-recursive"])
    # Assert
    assert "page export [OPTIONS] FOLDER" in result.stdout


@pytest.mark.parametrize(
    "args",
    [
        ["sheet", "create", "{folder}/draft", "{folder}/sample.txt"],
        ["page", "build", "{folder}"],
        ["page", "export", "{folder}", "--zip", "{folder}/reading-sheet.zip"],
        ["sheet", "add", "{folder}"],
        ["version", "restore", "sample", "v1.0", "{folder}/restored"],
        ["install-shell-completion", "bash", "{folder}/completion.sh"],
        ["dev", "skills", "install", "{folder}/skills"],
    ],
)
def test_dry_run_keeps_the_tree_identical(tmp_path, args):
    # Arrange
    runner = CliRunner()
    (tmp_path / "sample.txt").write_text("unchanged", encoding="utf-8")
    before = {path: path.read_bytes() for path in tmp_path.rglob("*")}
    command = [value.format(folder=tmp_path) for value in args]
    # Act
    result = runner.invoke(main, [*command, "--dry-run", "-y"],
                           env={"SCITEX_SPECSHEET_DIR": str(tmp_path / "home")})
    after = {path: path.read_bytes() if path.is_file() else None for path in tmp_path.rglob("*")}
    # Assert
    assert (result.exit_code, after) == (0, before)


def test_status_json_preserves_a_missing_pass_exit_code(tmp_path):
    # Arrange
    runner = CliRunner(env={"SCITEX_SPECSHEET_DIR": str(tmp_path / "state")})
    sheet = tmp_path / "sheet.html"
    sheet.write_text("An unverified sheet.", encoding="utf-8")
    # Act
    result = runner.invoke(main, ["sheet", "status", str(sheet), "--json"])
    # Assert
    assert (result.exit_code, json.loads(result.stdout)["valid"], result.stderr) == (1, False, "")
