"""Character reference images: candidates -> lock -> every cut with that character references it."""
from io import BytesIO
from types import SimpleNamespace
import yaml, pytest
from PIL import Image
from test_studio_execution import native, proposal, send, wait
from test_studio_contract import duo
import nk_studio_charref as R
from nk_studio_tasks import register_work
from nk_studio_delete import preview, delete


def work(a, n, q=None):
    _, _, fp = a.studio.target(n); d = a.studio.read(fp); register_work(a.studio, n['root'], n['ep'], q or duo(), [], d)
    return a.kit / 'episodes' / n['ep']


def cand(a, n, key, i=1, color='red'):
    d = R.cand_dir(a.kit / 'episodes' / n['ep'], key); d.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', (40, 60), color).save(d / f'cand_{i}.png'); return f'cand_{i}.png'


def char(a, n, key):
    return yaml.safe_load((a.kit / 'characters' / f"{n['ep']}_{key}.yaml").read_text(encoding='utf-8'))


def png(color='red'):
    b = BytesIO(); Image.new('RGB', (30, 40), color).save(b, format='PNG'); return b.getvalue()


def test_cast_lists_characters_and_candidates(native):
    a, n = native; work(a, n); cand(a, n, 'hero')
    cs = {c['key']: c for c in R.cast(a.studio, '0', n['ep'])}
    assert set(cs) == {'hero', 'spirit'} and cs['hero']['candidates'] == ['cand_1.png'] and not cs['hero']['ref']
    assert cs['spirit']['subject_type'] == 'creature'


def test_lock_candidate_writes_character_file_and_session_upload(native):
    a, n = native; work(a, n); f = cand(a, n, 'hero')
    r = R.action(a.studio, dict(n, key='hero', action='lock', candidate=f))
    assert char(a, n, 'hero')['assistant_ref'] == r['ref'] and (a.kit / '_assistant' / 'images' / (r['ref'] + '.png')).is_file()
    _, _, fp = a.studio.target(n); assert r['ref'] in a.studio.read(fp)['uploads']
    with pytest.raises(ValueError):
        R.action(a.studio, dict(n, key='hero', action='lock', candidate='../../conti.yaml'))
    R.action(a.studio, dict(n, key='hero', action='unlock')); assert 'assistant_ref' not in char(a, n, 'hero')


def test_lock_from_attachment(native):
    a, n = native; work(a, n); img = a.images.put(png('green'), 'design.png')
    R.action(a.studio, dict(n, key='hero', action='lock', image=img['id']))
    assert char(a, n, 'hero')['assistant_ref'] == img['id']


def test_missing_gates_and_skip_allows(native):
    a, n = native; work(a, n)
    assert set(R.missing(a.studio, '0', n['ep'], [1])) == {'소년', '영물'}
    R.action(a.studio, dict(n, key='hero', action='lock', candidate=cand(a, n, 'hero')))
    R.action(a.studio, dict(n, key='spirit', action='skip'))
    assert R.missing(a.studio, '0', n['ep'], [1]) == [] and char(a, n, 'spirit')['assistant_ref'] == 'none'
    assert [c for c in R.cast(a.studio, '0', n['ep']) if c['key'] == 'spirit'][0]['skip']


def test_next_proposal_blocked_until_characters_ready(native, monkeypatch):
    a, n = native; work(a, n)
    monkeypatch.setattr(a, '_ollama', lambda *x, **kw: {'reply': '1번 컷', 'proposal': {'kind': 'next', 'cut': 1, 'reason': '첫 컷', 'sentence': ''}})
    state = send(a, n, '1번 컷 그려줘'); assert state['proposal']
    with pytest.raises(ValueError, match='고정하지 않은 인물'):
        a.studio.apply(dict(n, proposal=state['proposal']['id']))
    assert not a.app.jobs


def test_first_cut_requires_all_ready_then_queues_cut_one(native):
    a, n = native; work(a, n)
    with pytest.raises(ValueError, match='고정하지 않은'):
        R.action(a.studio, dict(n, action='first_cut'))
    R.action(a.studio, dict(n, key='hero', action='skip')); R.action(a.studio, dict(n, key='spirit', action='skip'))
    R.action(a.studio, dict(n, action='first_cut')); t = a.studio.state(n)['tasks'][-1]
    assert t['cuts'] == [1] and a.app.jobs[-1][0][:2] == ['ep', 'studio-job']


def test_generate_queues_charsheet_task(native):
    a, n = native; work(a, n); R.action(a.studio, dict(n, key='hero', action='generate'))
    t = a.studio.state(n)['tasks'][-1]
    assert t['kind'] == 'charsheet' and t['chars'] == ['hero'] and '소년' in t['label']
    with pytest.raises(ValueError, match='진행'):
        R.action(a.studio, dict(n, key='hero', action='generate'))


def test_cut_reference_uses_only_that_cuts_locked_characters(native, monkeypatch):
    a, n = native
    img = a.images.put(png('red'), 'x')['id']; img2 = a.images.put(png('blue'), 'y')['id']
    boy = {'name': 'b', 'assistant_ref': img}; girl = {'name': 'g', 'assistant_ref': img2}; deer = {'name': 'd'}
    W = SimpleNamespace(ep_dir=lambda kit, ep: str(a.kit / 'episodes' / ep), _cut_char=lambda _c, cut: {'boy': boy, 'deer': deer}.get(cut.get('char')))
    assert R.cut_reference(None, a.kit, {}, n['ep'], None, W, {'id': 1, 'char': 'boy'}, True, {}) == ('charref.png', R.STRENGTH)
    assert R.cut_reference(None, a.kit, {}, n['ep'], None, W, {'id': 2, 'char': 'deer'}, True, {}) is None
    half = {'id': 3, '_roles': [({'side': 'left'}, boy), ({'side': 'right'}, deer)]}
    assert R.cut_reference(None, a.kit, {}, n['ep'], None, W, half, True, {}) is None
    uploaded = []; comfy = SimpleNamespace(upload_input=lambda path, name, sub: uploaded.append((path, sub)) or name)
    monkeypatch.setattr('nk_studio_reference.preflight', lambda cfg: True)
    nk = SimpleNamespace(load_presets=lambda: {})
    both = {'id': 4, '_roles': [({'side': 'right'}, girl), ({'side': 'left'}, boy)]}
    up, opts = R.cut_reference(nk, a.kit, {}, n['ep'], comfy, W, both, False, {})
    sheet = Image.open(uploaded[0][0])
    assert sheet.getpixel((5, 5)) == (255, 0, 0) and sheet.getpixel((sheet.width - 5, 5)) == (0, 0, 255)   # left boy, right girl
    assert uploaded[0][1] == 'nk_studio/' + n['ep'] and opts == R.STRENGTH


def test_cut_reference_takes_only_the_head_of_a_clothes_less_character(native, monkeypatch):
    a, n = native
    img = a.images.put(png('red'), 'x')['id']; img2 = a.images.put(png('blue'), 'y')['id']
    dressed = {'name': 'd', 'assistant_ref': img, 'anima': 'A girl with long black hair wearing a green jacket.', 'tags_full': '1girl, black hair, green jacket'}
    bare = {'name': 'b', 'assistant_ref': img2, 'anima': 'A boy with short brown hair.', 'tags_full': '1boy, brown hair'}
    deer = {'name': 'r', 'assistant_ref': a.images.put(png('green'), 'z')['id'], 'subject_type': 'creature', 'anima': 'A giant silver deer with antlers.', 'tags_full': 'deer, quadruped, silver fur, antlers'}
    W = SimpleNamespace(ep_dir=lambda kit, ep: str(a.kit / 'episodes' / ep), _cut_char=lambda _c, cut: cut['_char'])
    cropped = []
    def head(im):
        cropped.append(im.size); return Image.new('RGB', (im.width, 10), 'white')
    monkeypatch.setattr('nk_studio_wear.head_crop', head)
    monkeypatch.setattr('nk_studio_reference.preflight', lambda cfg: True)
    uploaded = []; comfy = SimpleNamespace(upload_input=lambda path, name, sub: uploaded.append(path) or name)
    nk = SimpleNamespace(load_presets=lambda: {})
    # 옷이 없는 고정 외형: 기준 그림에서 얼굴·머리만 참조해야 컷에서 정한 옷이 나온다
    R.cut_reference(nk, a.kit, {}, n['ep'], comfy, W, {'id': 1, '_char': bare}, False, {})
    assert cropped == [(30, 40)]
    # 옷이 있는 고정 외형: 전신 그대로 참조
    R.cut_reference(nk, a.kit, {}, n['ep'], comfy, W, {'id': 2, '_char': dressed}, False, {})
    assert cropped == [(30, 40)]
    # 이 컷에서 옷을 갈아입힌 사람도 얼굴·머리만
    R.cut_reference(nk, a.kit, {}, n['ep'], comfy, W, {'id': 3, '_char': dict(dressed, _wear='striped pajamas')}, False, {})
    assert cropped == [(30, 40)] * 2
    # 비인간 체형(사슴·용)은 옷이 없어도 전신 그대로 참조: 머리만 자르면 몸을 잃는다
    R.cut_reference(nk, a.kit, {}, n['ep'], comfy, W, {'id': 4, '_char': deer}, False, {})
    assert cropped == [(30, 40)] * 2
    # 컷이 스스로 알몸을 요구한 사람(dress_cast가 put한 _nude): 옷이 바뀐 컷처럼 얼굴·머리만
    R.cut_reference(nk, a.kit, {}, n['ep'], comfy, W, {'id': 5, '_char': dict(dressed, _nude=True)}, False, {})
    assert cropped == [(30, 40)] * 3


def test_locked_cuts_for_two_person_routing():
    conti = {'_cast': {'a': {'assistant_ref': 'x' * 32}, 'b': {'assistant_ref': 'y' * 32}, 'c': {}},
             'cuts': [{'id': 1, 'cast': [{'char': 'a'}, {'char': 'b'}]}, {'id': 2, 'cast': [{'char': 'a'}, {'char': 'c'}]}, {'id': 3, 'char': 'a'}]}
    assert R.locked_cuts(conti) == {1}


def test_work_delete_removes_locked_image_unless_another_character_uses_it(native):
    a, n = native; work(a, n); r = R.action(a.studio, dict(n, key='hero', action='lock', candidate=cand(a, n, 'hero')))
    img = a.kit / '_assistant' / 'images' / (r['ref'] + '.png')
    (a.kit / 'characters' / 'someone_else.yaml').write_text(yaml.safe_dump({'name': 'someone_else', 'assistant_ref': r['ref']}), encoding='utf-8')
    b = dict(n, scope='work'); delete(a.studio, dict(b, token=preview(a.studio, b)['token']))
    assert img.is_file()
    n2 = a.studio.new({}); work(a, n2); r2 = R.action(a.studio, dict(n2, key='hero', action='lock', candidate=cand(a, n2, 'hero', color='green')))
    img2 = a.kit / '_assistant' / 'images' / (r2['ref'] + '.png'); b = dict(n2, scope='work')
    delete(a.studio, dict(b, token=preview(a.studio, b)['token']))
    assert not img2.exists() and not (a.kit / 'characters' / f"{n2['ep']}_hero.yaml").exists()
