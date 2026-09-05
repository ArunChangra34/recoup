"""
Import boundary check to ensure generator and detectors are strictly isolated.
"""
import sys
import importlib
import pytest

def test_synth_does_not_import_detectors():
    """Verify synth module does not import from recoup.detectors"""
    import synth.generate
    import synth.ground_truth
    
    for mod_name, mod in sys.modules.items():
        if mod_name.startswith("synth"):
            if hasattr(mod, "__file__") and mod.__file__:
                with open(mod.__file__, "r") as f:
                    content = f.read()
                    assert "recoup.detectors" not in content, f"synth module {mod_name} imports recoup.detectors!"
                    assert "from recoup import detectors" not in content

def test_detectors_do_not_import_synth():
    """Verify detectors module does not import from synth"""
    import recoup.detectors
    
    for mod_name, mod in sys.modules.items():
        if mod_name.startswith("recoup.detectors"):
            if hasattr(mod, "__file__") and mod.__file__:
                with open(mod.__file__, "r") as f:
                    content = f.read()
                    assert "synth" not in content, f"detector module {mod_name} imports synth!"
