import importlib
import sys

import pytest


@pytest.mark.parametrize("module", ["scripts.generate_audio", "scripts.bootstrap"])
def test_operational_scripts_print_their_help(module, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", [module, "--help"])
    with pytest.raises(SystemExit) as stopped:
        importlib.import_module(module).main()
    assert stopped.value.code == 0
    assert "usage" in capsys.readouterr().out.lower()
