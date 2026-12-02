"""Synthetic catalogue tests; never use the configured production library."""
import hashlib
import json
import shutil

import pytest
from paranam import storage_relocation as relocation
from paranam.sly_library import CaptureLibrary


@pytest.fixture
def scenario(tmp_path, monkeypatch):
    monkeypatch.setenv('PARANAM_STORAGE_CONFIG', str(tmp_path / 'settings' / 'storage.json'))
    monkeypatch.delenv('PARANAM_SLY_DATA_ROOT', raising=False)
    lib = CaptureLibrary(tmp_path / 'library')
    pairs = [(tmp_path / 'old-a', tmp_path / 'new-a'), (tmp_path / 'old-b', tmp_path / 'new-b')]
    ids = []
    for i in range(3):
        old, new = pairs[int(i == 2)]
        src = old / f'project{i}'
        src.mkdir(parents=True)
        entries = []
        for j in range(25):
            wav = src / f'take{j}.wav'
            wav.write_bytes(f'signal {(i % 2)*25+j}'.encode())
            entries.append(dict(y_path=wav.name, status='captured', params={'Gain': j}))
        project = dict(version=1, entries=entries, user_metadata=dict(gear_model='TriAxis', gear_type='preamp', name='Lead', notes='Original'))
        (src / 'capture_project.json').write_text(json.dumps(project))
        ids.extend(lib.register_project(src))
        if i == 2:
            project['user_metadata'].update(gear_model='TriAxis + 2:90', gear_type='amp', name='Deep', notes='Updated')
            (src / 'capture_project.json').write_text(json.dumps(project))
        shutil.copytree(src, new / src.name)
    selection = lib.create_selection('test', ids)
    return lib, pairs, ids, selection


def test_reconcile_and_restore(scenario):
    lib, pairs, ids, selection = scenario
    before, recipe = lib.read_bytes(), selection.read_bytes()
    plan = relocation.build(lib, pairs)
    assert not plan.errors, plan.errors
    assert len(plan.reconciliations) == 1
    assert len(plan.reconciliations[0][-1]) == 4
    assert lib.read_bytes() == before
    with pytest.raises(ValueError):
        relocation.apply(lib, plan, confirmed=True)
    folder = relocation.apply(lib, plan, confirmed=True, reconcile_confirmed=True)
    assert json.loads((folder / 'report.json').read_bytes())['reconciliations']
    after = lib.read_existing()
    assert after['captures'] == json.loads(before)['captures']
    assert set(after['projects']) == set(json.loads(before)['projects'])
    assert selection.read_bytes() == recipe
    for old, new in pairs:
        old.rename(old.with_suffix('.offline'))
    result = relocation.inspect(lib)
    assert [result[k] for k in ('projects','captures','assets','references','valid')] == [3,75,50,75,75]
    assert all(lib.resolve(i).is_file() for i in ids)
    relocation.restore(lib, folder, confirmed=True)
    assert lib.read_bytes() == before


@pytest.mark.parametrize('change', ['gain','nested','unknown','missing','number'])
def test_reject_technical_changes(scenario, change):
    lib, pairs, *_ = scenario
    for root in pairs[1]:
        path = root / 'project2' / 'capture_project.json'
        d = json.loads(path.read_bytes())
        if change == 'gain': d['entries'][0]['params']['Gain'] = 999
        elif change == 'nested': d['user_metadata']['virtual_reamp'] = {'source': 'other'}
        elif change == 'unknown': d['user_metadata']['extra'] = 'new'
        elif change == 'missing': del d['user_metadata']['name']
        else: d['user_metadata']['name'] = 42
        path.write_text(json.dumps(d))
    assert relocation.build(lib, pairs).errors


def test_changed_after_preview(scenario):
    lib, pairs, *_ = scenario
    before = lib.read_bytes()
    plan = relocation.build(lib, pairs)
    assert not plan.errors
    for root in pairs[1]:
        path = root / 'project2' / 'capture_project.json'
        d = json.loads(path.read_bytes())
        d['user_metadata']['notes'] = 'Changed after preview'
        path.write_text(json.dumps(d))
    with pytest.raises(ValueError):
        relocation.apply(lib, plan, confirmed=True, reconcile_confirmed=True)
    assert lib.read_bytes() == before


def test_independent_source_required(scenario):
    lib, pairs, *_ = scenario
    (pairs[1][0] / 'project2' / 'capture_project.json').unlink()
    assert relocation.build(lib, pairs).errors


def test_audio_still_strict(scenario):
    lib, pairs, *_ = scenario
    (pairs[1][1] / 'project2' / 'take0.wav').write_bytes(b'changed')
    assert relocation.build(lib, pairs).errors


def test_cancelled_reconciliation(scenario):
    lib, pairs, *_ = scenario
    before = lib.read_bytes()
    plan = relocation.build(lib, pairs)
    with pytest.raises(InterruptedError):
        relocation.apply(lib, plan, confirmed=True, reconcile_confirmed=True, cancel=lambda: True)
    assert lib.read_bytes() == before
