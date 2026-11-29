import pathlib
import subprocess
import sys


def test_missing_report_template_fails(tmp_path: pathlib.Path) -> None:
  topology = tmp_path / "topology.yml"
  topology.write_text("provider: clab\ndefaults.device: frr\nnodes:\n  r1: {}\n", encoding="utf-8")
  output = tmp_path / "missing.txt"

  result = subprocess.run(
    [
      sys.executable,
      "-c",
      "from netsim.cli import main; main()",
      "report",
      "-t",
      str(topology),
      "missing-report",
      str(output),
    ],
    cwd=tmp_path,
    capture_output=True,
    text=True,
  )

  assert result.returncode != 0
  assert 'Cannot find "missing-report.j2"' in result.stderr
  assert "Created missing-report report" not in result.stdout
  assert not output.exists()
