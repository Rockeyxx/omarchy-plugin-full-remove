"""Panel.qml cancel-on-close and reopened-run behavior, run under node against
the real Panel.qml functions."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

PANEL = Path(__file__).resolve().parent.parent / "Panel.qml"
MODEL_JS = Path(__file__).resolve().parent.parent / "Model.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def panel_function(src: str, name: str) -> str:
    m = re.search(rf"^  function {name}\(.*?^  }}$", src, re.S | re.M)
    assert m, f"{name} not found in Panel.qml"
    return m.group(0)


def run_node(funcs: list[str], scenario: str) -> dict:
    src = PANEL.read_text()
    model_src = re.sub(r"^\.pragma library\s*", "", MODEL_JS.read_text())
    fn_src = "\n".join(panel_function(src, f) for f in funcs)
    code = f"""
const Model = (function() {{
  {model_src}
  return {{ backendArgv }};
}})();
const calls = [];
const detached = [];
let hiddenWith = null;
const replies = {{ installed: () => ({{ installed: {{}} }}) }};
const Quickshell = {{ execDetached(argv) {{ detached.push(argv); }} }};
const root = {{
  pluginDir: "/tmp/plugin",
  manifest: {{ id: "io.github.rockeyxx.full-remove" }},
  shell: {{ hide(id) {{ hiddenWith = id; }} }},
  step: "running", notice: "", error: "", busy: "", query: "", partial: false,
  selected: {{}}, selectedCount: 0, plan: null, cleanup: null, runState: null,
  leftTicks: {{}}, trashed: [], trashSince: "", confirming: "close",
  logFile: {{ reload() {{}} }}, loadLists() {{}}, loadCleanup() {{}},
  call(cmd, args, cb) {{ calls.push([cmd, args]); cb(replies[cmd] ? replies[cmd](args) : {{}}); }},
}};
with (root) {{
  var fns = (function () {{
    {fn_src}
    return {{ {", ".join(funcs)} }};
  }})();
}}
const out = {{ calls, detached }};
{scenario}
out.hiddenWith = hiddenWith;
out.confirming = root.confirming;
out.notice = root.notice;
out.step = root.step;
process.stdout.write(JSON.stringify(out));
"""
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_confirm_close_wires_to_cancel_and_close():
    src = PANEL.read_text()
    assert "root.cancelAndClose()" in src
    assert 'root.call("cancel"' not in src


def test_cancel_and_close_detaches_cancel_and_hides():
    out = run_node(
        ["hideNow", "cancelAndClose"],
        "fns.cancelAndClose();",
    )
    assert out["calls"] == []
    assert out["detached"] == [["python3", "-I", "/tmp/plugin/backend/fullremove.py", "cancel"]]
    assert out["hiddenWith"] == "io.github.rockeyxx.full-remove"
    assert out["confirming"] == ""


def test_after_run_without_plan_does_not_claim_no_leftovers():
    out = run_node(
        ["afterRun"],
        'fns.afterRun({ stage: "remove", start: "2026-12-07T10:00:00", ids: ["pacman:foo"], finished: true, cancelled: false, steps: [{}] });',
    )
    assert "No leftovers found" not in out["notice"]
    assert "Removed: foo." in out["notice"]
