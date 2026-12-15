import importlib.util
import os
from pathlib import Path
from unittest.mock import patch


def test_windows_build_identity_matches_source_and_architecture():
    path=Path(__file__).parents[1]/'tools/windows/build.py'
    spec=importlib.util.spec_from_file_location('windows_builder',path)
    builder=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    with patch.dict(os.environ,{'GITHUB_SHA':'a'*40}):
        info=builder.build_identity()
    from resumeforge import __version__
    assert info['revision']=='a'*40
    assert info['version']==__version__
    assert info['platform']=='windows-x64'
