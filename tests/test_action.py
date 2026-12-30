import subprocess
from pathlib import Path

import pytest
import yaml


@pytest.fixture()
def steps():
    action = Path(__file__).parents[1] / "action.yml"
    return yaml.safe_load(action.read_text())["runs"]["steps"]


def run_moved(steps, tmp_path, workspace, variables):
    output = tmp_path / "output"
    summary = tmp_path / "summary"
    summary.touch()
    subprocess.run(
        ["bash", "-e", "-c", steps[0]["run"]],
        cwd=tmp_path,
        env={
            "WORKSPACE": workspace,
            "VARIABLES": variables,
            "GITHUB_OUTPUT": str(output),
            "GITHUB_STEP_SUMMARY": str(summary),
        },
        check=True,
    )
    return output.read_text(), summary.read_text()


def test_moved_step(steps):
    moved = steps[0]
    assert moved["id"] == "moved"
    assert moved["shell"] == "bash"
    assert moved["env"] == {
        "WORKSPACE": "${{ inputs.workspace }}",
        "VARIABLES": "${{ inputs.variables }}",
    }
    assert "${{" not in moved["run"]
    assert "inputs.token" not in moved["run"]


@pytest.mark.parametrize(
    "variables",
    ["version=1.2.3", "a=$(id)\nb=`touch executed`\nc='single' \"double\"", ""],
)
def test_moved_workspace(steps, tmp_path, variables):
    workspace = "control-plane-apps-dev"
    output, summary = run_moved(steps, tmp_path, workspace, variables)

    assert output == "moved=true\n"
    assert workspace in summary
    assert "HCP Terraform does not manage this workspace" in summary
    assert "this job set no variables" in summary
    assert f"```\n{variables}\n```" in summary
    assert not (tmp_path / "executed").exists()


@pytest.mark.parametrize(
    "workspace",
    [
        "control-plane-apps-dev ",
        " control-plane-apps-dev",
        "control-plane-apps-dev\n",
        "Control-Plane-Apps-Dev",
    ],
)
def test_normalized_moved_workspace(steps, tmp_path, workspace):
    output, summary = run_moved(steps, tmp_path, workspace, "version=1.2.3")

    assert output == "moved=true\n"
    assert summary.startswith(f"### {workspace}\n\n")


@pytest.mark.parametrize(
    "workspace",
    [
        "control-plane-apps-prod-new",
        "control-plane-apps-dev-old",
        "x-control-plane-apps-dev",
    ],
)
def test_managed_workspace(steps, tmp_path, workspace):
    output, summary = run_moved(steps, tmp_path, workspace, "version=1.2.3")

    assert output == "moved=false\n"
    assert summary == ""


def test_step_conditions(steps):
    guard = "steps.moved.outputs.moved != 'true'"
    conditions = {
        "Install python": guard,
        "Install requirements": guard,
        "Get workspace id": guard,
        "Update variables": guard + " && inputs.variables != ''",
        "Trigger run": guard + " && inputs.apply == 'true'",
    }
    assert [step["name"] for step in steps[1:]] == list(conditions)
    for step in steps[1:]:
        assert step["if"] == "${{ " + conditions[step["name"]] + " }}"
