"""Rebuild the single-character pages from the research tables. Python 3.10+."""
import csv
import json
import hashlib
import os
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[1])
out = Path('characters')
out.mkdir(exist_ok=True)
data = json.loads(Path('data/cast.json').read_text())
ids = data['ids']
base = 'https://www.shinchosha.co.jp/12kokuki/'
raw = 'https://raw.githubusercontent.com/lpearf-pixel/Twelve-Kingdoms/main/'


def read(name):
    with open('data/' + name + '.csv', newline='') as file:
        return list(csv.reader(file))[1:]


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


people = read('characters')
assets = {row[0]: row for row in read('character-assets')}
assert set(ids) == set(assets) == {r[0] for r in people}
assert len(set(ids.values())) == len(ids)
names = {}
for name, _, alt, *_ in people:
    for key in [name, ids[name], *alt.split('/'), *data['aliases'].get(name, [])]:
        if key:
            assert names.setdefault(key, ids[name]) == ids[name]
save(out / 'index.json', names)
frames = {r[0]: r for r in read('tv-frames')}
for *row, ref in data['extra_frames']:
    assert row[0] not in frames and row[1:3] == frames[ref][1:3]
    frames[row[0]] = row + frames[ref][-2:]
sources = {k: (v, base + 'series/' + k + '.html') for k, v in data['books'].items()}
sources['TV'] = ('TV 限定 · Tubi', 'https://tubitv.com/tv-shows/556866/s01-e02-shadow-of-the-moon-sea-of-the-shadow-pt-2')
sources['R'] = ('待逐章复核 · 项目工作表', raw + 'data/characters.csv')
sources['F41'] = ('TV 41 · 09:16', raw + 'assets/stills/ep41/09-16.jpg')
sources['F01'] = ('TV 01 · 课堂同框', raw + 'assets/stills/ep01/10-36.jpg')
sources['CV15'] = ('分集配音资料 · 要の弟 卓', 'https://www.mau2.com/anime/juunikokuki/casts?page=2')
sources['AG13'] = ('动画原案展目 54 页', 'https://yamadakawaraban.ninja-web.net/TVanimationTwelveKingdomsCharacterBlueprintList_osaka20240502.pdf')
sources['AG59'] = ('动画原案大阪展目 59 页', 'https://yamadakawaraban.ninja-web.net/TVanimationTwelveKingdomsCharacterBlueprintList_osaka20240502.pdf#page=1')
sources['HOU11'] = ('二手人物条目，待核原文与正片', 'https://renote.net/articles/9630/page/11')
sources['EN8'] = ('二手人物条目，待核正片', 'https://renote.net/articles/9630/page/8')
sources['KOU9'] = ('二手人物条目，待核原文与正片', 'https://renote.net/articles/9630/page/9')
sources['EN7'] = ('二手人物条目，待核原文与正片', 'https://renote.net/articles/9630/page/7')
sources['K23'] = ('二手人物资料，待核原文', 'https://renote.net/articles/9630/page/10')
sources['T03'] = ('TV 03 · 分集配图，时间待核', next(r[5] for r in read('portrait-index') if r[0]=='EP03-C057'))
sources['D40'] = ('TV 第40集 · d动画商城剧情简介', 'https://animestore.docomo.ne.jp/animestore/ci_pc?partId=11296040&workId=11296')
for number in (39,43):
    sources[f'D{number}'] = (f'TV 第{number}集 · d动画商城剧情简介',
        f'https://animestore.docomo.ne.jp/animestore/ci_pc?workId=11296&partId=11296{number:03}')
sources.update(data.get('tv_dialogue_sources', {}))
sources.update(data.get('tv_sources', {}))
sources.update(data.get('credit_sources', {}))
# Chapter excerpts are primary narrative text even when hosted on a book page.
novel_text_sources = {
    'windLower12', 'windLower16', 'tonan13', 'bird13',
    'citeWind10', 'citeWind20', 'tonanInnTW', 'windSpringTW', 'winterTW', 'silver19TW',
    'twilightGardenTW', 'birdTW', 'moonRoofTW', 'sea14Root', 'sea25Root', 'sea25Snow',
}
edges = []
for a, b, label, period, key in data['edges']:
    title, url = sources[key]
    edges.append(dict(subject=ids[a], object=ids[b], subject_name=a, object_name=b,
                      relation=label, period=period, source=title, url=url,
                      evidence='tv_dialogue_secondary' if key in data.get('tv_dialogue_sources', {}) else 'tv_synopsis' if key in data.get('tv_sources', {}) else 'novel_text' if key in novel_text_sources else {'windHou301':'novel_excerpt_secondary','kokeiText':'novel_excerpt_secondary','flowers65':'publisher_commentary','kasho185':'publisher_commentary','D39':'tv_synopsis','D43':'tv_synopsis','D40':'tv_synopsis','T03':'tv_preview','KEI94':'provisional','EN7':'provisional','EN8':'provisional','HOU11':'provisional','KOU9':'provisional','K23':'provisional','R':'provisional','TV':'tv','F41':'tv','F01':'tv','CV15':'cast_credit','kizan135':'catalog','tonan114':'catalog','wind47':'catalog','silver177':'catalog','silver_tai':'catalog','AG13':'catalog','AG59':'catalog'}.get(key,'publisher_synopsis')))
save(out / 'relations.json', edges)
colors = read('character-colors') + data['extra_colors']
sample_points = {}
for who, area, color, x, y, key, path in colors:
    point = (path, int(x), int(y))
    if point in sample_points:
        raise ValueError(f'重复取色 {point} · {sample_points[point]} / {key} {area}')
    sample_points[point] = f'{key} {area}'

refs = read('portrait-index')
designs = {}
design_index = {r[0]:r for r in refs if r[3]=='第三方造型参考'}
seen_designs = set()
for key, cid, phase, angle, foot, digest, width, height in read('design-references'):
    _, who, _, _, notes, source, image, status, date = design_index[key]
    assert key not in seen_designs and ids[who] == cid and key == 'AC'+source.split('=')[-1]
    assert not phase or phase in {v[0] for v in data['variants'][who]}
    seen_designs.add(key)
    designs.setdefault(cid, []).append(dict(id=key, variant=phase or None, view=angle,
        feet_visible=foot!='遮足', foot_note=foot, source=source, image=image, sha256=digest,
        size=[int(width),int(height)], notes=notes, status=status, date=date, evidence='third_party',
        official_color=False, turnaround_verified=False))
    if key in data.get('approved_designs', {}):
        expected = data['approved_designs'][key]
        if not phase or expected != dict(character=cid, variant=phase, sha256=digest):
            raise ValueError(f'{key} 造型、人物或图片已变更，请重新核对')
        designs[cid][-1]['project_approved'] = True
    if key in data.get('review_designs', {}):
        assert key not in data.get('approved_designs', {})
        designs[cid][-1].update(project_approved=False, review_question=data['review_designs'][key])
def panel_html(item):
    width, label = (339, item['work']) if (item['id'].startswith(('Z01','BOOK8P185-','BOOK5P','BOOK3-','BOOK4-','BOOK2U-','BOOK1P055-','BOOK6P285-')) or item['work'] == '黄昏の岸 暁の天') else (650, '左初版，右新版')
    return (f'<a href="{item["source"]}"><img src="{item["image"]}" width="{width}" alt="{label}（上）"><br>'
            f'<img src="{item["image_bottom"]}" width="{width}" alt="{label}（下）"></a>')

pending = {}
candidate_ids = set()
for k, who, work, kind, notes, url, image, status, date in refs:
    if kind not in ('第三方待核', '出版待核', '分集待核'):
        continue
    cid = ids[who]
    assert k.startswith('R') and k not in candidate_ids and k not in data['approved_designs']
    assert sum(r[0] == k for r in refs) == 1
    candidate_ids.add(k)
    pending.setdefault(cid, []).append(dict(id=k, source=url, image=image, work=work,
        notes=notes, status=status, date=date, review_question=data['review_designs'][k],
        project_approved=False, evidence='publisher_cover' if kind == '出版待核' else 'third_party', variant=None, episode=None, time=None))
    if kind == '分集待核':
        episode = data['review_episodes'][k]
        assert 1 <= episode <= 45
        pending[cid][-1].update(evidence='episode_preview', episode=episode)
assert set(data.get('review_designs', {})) <= seen_designs | candidate_ids
assert seen_designs == set(design_index)
assert set(data.get('approved_designs', {})) <= seen_designs
previews = {}
external = {r[0]: r for r in refs if r[3]=='分集配图'}
seen = set()
for key, ep, cid, view, phase, digest, part, x, y, rgb, feet, body, supplement in read('episode-images'):
    _, who, _, _, notes, source, image, status, date = external[key]
    prefix = key[:2]
    assert prefix in ('EP', 'DA', 'UN', 'AT', 'HU', 'BC', 'FD', 'PV', 'AB', 'MY', 'LE')
    # ABEMA lists several different thumbnails per episode.
    stem = f'{prefix}{int(ep):02}'
    if prefix == 'AB':
        stem += {'thumb001.png': 'c', 'thumb002.png': 'a', 'thumb003.png': 'b'}[image.split('?')[0].split('/')[-1]]
    assert key == f'{stem}-{cid}' and ids[who] == cid and key not in seen
    assert not phase or phase in {v[0] for v in data['variants'][who]}
    seen.add(key)
    sample = dict(part=part, xy=[int(x), int(y)], hex=rgb) if rgb else None
    assert {feet, body, supplement} <= {'0','1'} and body <= feet
    previews.setdefault(cid, []).append(dict(id=key, episode=int(ep), time=None, source=source,
        image=image, sha256=digest, view=view, variant=phase or None, notes=notes, status=status,
        date=date, feet_visible=feet=='1', full_body=body=='1', preview_sample=sample))
    if prefix == 'EP' and key.split('-')[0] in {'EP15', 'EP19'}:
        previews[cid][-1].update(provider='Tubi', size=[408,583],
            supplemental_view=(supplement == '1'))
    elif prefix == 'LE':
        previews[cid][-1].update(provider='Lemino', size=[1920,1080] if stem == 'LE44' else [3840,2160],
            supplemental_view=(supplement == '1'))
    elif prefix == 'MY':
        previews[cid][-1].update(provider='MyVideo', size=[1000,726] if stem == 'MY17' else [1000,628],
            supplemental_view=(supplement == '1'))
    elif prefix == 'DA':
        previews[cid][-1].update(provider='dアニメストア', size=[208,117],
            supplemental_view=(supplement == '1'))
    elif prefix == 'UN':
        previews[cid][-1].update(provider='U-NEXT', size=([700,393] if key.split('-')[0] in {'UN01', 'UN02', 'UN05', 'UN06', 'UN09', 'UN10'}
                  else [320,180] if 'p=W320' in image else [1200,675]),
            supplemental_view=(supplement == '1'))
    elif prefix == 'BC':
        previews[cid][-1].update(provider='Bandai Channel', size=[960,540],
            supplemental_view=(supplement == '1'))
    elif prefix == 'PV':
        previews[cid][-1].update(provider='Prime Video', size=[720,405],
            supplemental_view=(supplement == '1'))
    elif prefix == 'FD':
        previews[cid][-1].update(provider='FOD', size=[1000,563],
            supplemental_view=(supplement == '1'))
    elif prefix == 'HU':
        previews[cid][-1].update(provider='Hulu 日本', size=[331,186],
            supplemental_view=(supplement == '1'))
    elif prefix == 'AB':
        previews[cid][-1].update(provider='ABEMA', size={'AB03c': [768,432], 'AB45c': [960,720]}.get(stem, [189,146]),
            supplemental_view=(supplement == '1'))
    elif stem == 'AT36':
        previews[cid][-1].update(provider='Apple TV 美国', size=[1200,675],
            supplemental_view=(supplement == '1'))
    elif prefix == 'AT':
        previews[cid][-1].update(provider='Apple TV 日本', size=[340,261],
            supplemental_view=(supplement == '1'))
assert seen == set(external)
table = []
# These labels identify research evidence, not information known by the character.
note_groups = {
    '配音与辨认线索': ('TV 台词定位（待核）', 'TV 配音定位', 'TV 配音署名', 'TV 配音待核',
                   'TV 身份待核', 'TV 第44集 · 身份待核'),
    '出版目录线索': ('出版目录', '展目索引', '目录列名'),
    '检索名与读音': ('出版方名单 · 检索名与读音', '别名索引', '第三方读音'),
    '二手文献线索': ('小说人名索引（待核）', '小说二手梗概（待核）', '二手索引 · 待核',
                 '论文转引', '论文概述', '出版书评'),
}
note_headings = {kind: title for title, kinds in note_groups.items() for kind in kinds}

for name, group, alt, role, focus, episodes, *_ in people:
    cid = ids[name]
    folder = out / cid
    folder.mkdir(exist_ok=True)
    _, _, hero, _, pages, _, views, gap = assets[name]
    aliases = [k for k, v in names.items() if v == cid and k not in (name, cid)]
    links = [e for e in edges if cid in (e['subject'], e['object'])]
    versions = []
    assignment = {}
    for tag, title, keys, note in data['variants'].get(name, []):
        versions.append(dict(id=tag, title=title, note=note, frame_ids=keys.split()))
        for key in keys.split():
            assert frames[key][3] == name and key not in assignment
            assignment[key] = tag
    shots = []
    for f, ep, time, who, pose, detail, source, path in frames.values():
        if who != name:
            continue
        path = path.removeprefix('../')
        sha = hashlib.sha256(Path(path).read_bytes()).hexdigest() if path else None
        shots.append(dict(id=f, episode=int(ep), time=time, source=source, view=pose, notes=detail,
                          variant=assignment.get(f), path=path or None, url=raw+path if path else None, sha256=sha))
    shots.sort(key=lambda s: (s['id'] != hero, s['episode'], s['time']))
    palette = []
    for who, area, color, x, y, key, path in colors:
        if who == name:
            assert frames[key][3] == name and frames[key][-1] == path
            palette.append(dict(part=area, hex=color, xy=[int(x),int(y)], frame=key))
    pub = [dict(id=k, work=w, type=t, notes=n, source=u, image=img, status=status, date=date)
           for k, who, w, t, n, u, img, status, date in refs if names.get(who)==cid and k not in frames and k not in external and k not in design_index and k not in candidate_ids]
    covers = {'C001':[2], 'C021':[3], 'C022':[3], 'C030':[4], 'C031':[4]}
    for vol in covers.get(cid, []):
        title, url = sources[str(vol)]
        book = {2:52,3:54,4:55,5:56,9:61,10:62}[vol]
        pub.append(dict(id='BOOK'+str(vol), work=title, type='卷封', notes='作品整体用色，仅作篇章参考，不认定画中每个人的身份',
                        source=url, image=base+f'img/common/book/1240{book}/pc_book.png',status='外链'))
    for item in pub + pending.get(cid, []):
        if item['id'] in data.get('publication_panels', {}):
            item['image_bottom'] = data['publication_panels'][item['id']]
    phases = data.get('publication_variants', {}).get(name, {})
    assert set(phases) <= {p['id'] for p in pub}
    for p in pub:
        if p['id'] in phases:
            p['variant'] = phases[p['id']]
            assert p['variant'] in {v['id'] for v in versions}
    profile = dict(schema=1, id=cid, name=name, aliases=aliases, group=group, role=role, focus=focus,
                   variants=versions, frames=shots, colors=palette, publications=pub, relations=links,
                   candidate_episodes=list(map(int,episodes.split())), artbook_pages=pages,
                   turnaround=views, missing=gap, production_ready=False)
    exceptions = data['non_cast_candidates'].get(cid, [])
    if exceptions:
        seen = set()
        for entry in exceptions:
            ep = entry['episode']
            assert ep in profile['candidate_episodes'] and ep not in seen
            seen.add(ep)
            if 'ref' in entry:
                pool = shots if entry['kind'] == 'tv_frame' else previews[cid]
                assert any(x['id'] == entry['ref'] and x['episode'] == ep for x in pool)
                entry['source'] = next(r[5] for r in refs if r[0] == entry['ref'] and r[1] == name)
        profile['non_cast_candidates'] = exceptions
    if cid in pending:
        profile['review_candidates'] = pending[cid]
    if cid in previews:
        profile['episode_images'] = previews[cid]
    if cid in designs:
        profile['design_references'] = designs[cid]
    phases_by_source = data.get('knowledge_variants', {}).get(name, {})
    assert set(phases_by_source.values()) <= {v['id'] for v in versions}
    knowledge = [dict(source=sources[k][0], url=sources[k][1], kind=kind, notes=note,
                      **({'variant': phases_by_source[k]} if k in phases_by_source else {}))
                 for actor,k,kind,note in data.get('knowledge_notes', []) if actor == name]
    if knowledge:
        profile['knowledge_notes'] = knowledge
    if name in data.get('cast_namesakes', {}):
        group_info = data['cast_namesakes'][name]
        assert all(names[n] == cid for n in group_info['names'])
        profile['cast_namesakes'] = dict(names=group_info['names'], ids=[ids[n] for n in group_info['characters']])
    save(folder / 'profile.json', profile)
    actual = [s for s in shots if s['path']]
    table.append(f'|[{name}]({cid}/) | {role} | {len(actual)} | {sum(not s.get("supplemental_view") for s in previews.get(cid, []))} | {len(links)} | {gap} |')
    md = [f'# {name} · {cid}', '[人物目录](../) · [读取 JSON](profile.json) · [画集索引](../../docs/model-sheets.md)',
          role + '　｜　' + group + '　｜　检索名 ' + '、'.join(aliases or [name]),
          f'**{len(actual)} 张电视画面**　{focus}。画集查页 {pages or "待查"}。待补 {gap}。']
    if any(name in group["characters"] for group in data.get('cast_namesakes', {}).values()):
        md.append('[同名配音分集对照](../../docs/stills.md#同名配音分集对照) · 候选集只用于定位，不能据此认定画中人物。')
    if cid in ('C017','C018','C019','C020'):
        md.append('[升山时期的服装证据与画集页码](../../docs/tonan.md)')
    def show(s):
        title = f"第 {s['episode']} 集 {s['time']} · {s['view']}"
        md.append(f"![{title}](../../{s['path']})\n\n[{title}]({s['source']}) · {s['id']} · {s['variant'] or '阶段待核'}　{s['notes']}")
    if actual:
        show(actual[0])
    else:
        md.append('暂无电视截图。候选集号仅作检索线索。')
    if versions:
        md.append('## 剧情阶段与造型判断（含剧透）')
        for v in versions:
            md.append(f"**{v['title']}** `{v['id']}`　{v['note']}　{' / '.join(v['frame_ids']) or '暂无已归类镜头'}")
    if links:
        md.append('## 人物关系与发生时点')
        for e in links:
            a,b = e['subject'],e['object']
            md.append(f"- [{e['subject_name']}](../{a}/) → [{e['object_name']}](../{b}/)　{e['relation']} · {e['period']}　[{e['source']}]({e['url']})")
    else:
        md.append('人物关系待核，空表不代表没有交集。')
    # Keep credit and catalogue evidence separate from in-story knowledge.
    sections = {}
    for item in knowledge:
        heading = note_headings.get(item['kind'], '当时所知与行动')
        sections.setdefault(heading, []).append(item)
    for heading, items in sections.items():
        md.append('## ' + heading)
        for item in items:
            md.append(f"**{item['kind']}** · [{item['source']}]({item['url']})　{item['notes']}")
    if palette:
        svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="480" height="{len(palette)*36}"><rect width="100%" height="100%" fill="#f5f4ef"/>']
        for i,c in enumerate(palette):
            y = i*36
            svg.append(f'<rect x="6" y="{y+4}" width="82" height="28" fill="{c["hex"]}"/><text x="102" y="{y+24}" font-size="16">{c["part"]}　{c["hex"]}　{c["frame"]}　{c["xy"]}</text>')
        (folder/'colors.svg').write_text(''.join(svg)+'</svg>\n')
        md += ['## 镜头色样','![镜头色值与坐标](colors.svg)','原图左上为原点，5×5 像素中位数。保留环境光偏色，不作官方标准色。']
    if len(actual)>1:
        md.append('## 其余电视画面')
        for s in actual[1:]:
            show(s)
    for s in shots:
        if not s['path']:
            md.append(f"仅定位 · [{s['id']} 第 {s['episode']} 集 {s['time']}]({s['source']})　{s['notes']}")
    if cid in pending:
        profile['review_candidates'] = pending[cid]
    if cid in previews:
        md.append('## [分集配图](../../docs/episode-images.md) · 平台外链，时间码待核')
        for item in previews[cid]:
            label = f"{item.get('provider','Tubi')} 第 {item['episode']} 集 · {item['id']}"
            sample = item['preview_sample']
            extra = f" 配图取色 {sample['part']} `{sample['hex']}` {sample['xy']}" if sample else ''
            target = item['image'] if '原分集页回访跳转' in item['status'] else item['source']
            md.append(f"[![{label}]({item['image']})]({target})\n\n{label}　{item['notes']}{extra}")
    if cid in designs:
        md.append('## [第三方造型参考](../../docs/design-references.md) · 原稿及官方颜色待核')
        for d in designs[cid]:
            caption = f"{d['id']} · {d['view']} · {d['foot_note']}"
            if d.get('project_approved'):
                caption += f" · 项目已采纳（{d['variant']}）"
            if d.get('review_question'):
                caption += ' · 待逐图确认，暂不采纳'
            md.append(f"[![{caption}]({d['image']})]({d['source']})\n\n{caption}　{d['notes']}")
    if cid in pending:
        md.append('## 待核图片')
        md.append('[逐张确认](../../docs/design-review.md) · 未采纳，不用于制作或取色。')
        for item in pending[cid]:
            md.append(panel_html(item) if item.get("image_bottom") else f"[![{item['id']} {name}]({item['image']})]({item['source']})")
            md.append(f"{item['id']} · {item['work']} · {item['status']}。{item['notes']} {item['review_question']}")
    if pub:
        md.append('## 出版图与辅助线索 · 外链可能失效')
        for p in pub:
            if p.get('image_bottom'):
                md.append(panel_html(p))
            elif p['id'].startswith(('P','BOOK','BX','DVD','TAI')) or p['id']=='Z01':
                md.append(f"![{p['work']} {p['type']}]({p['image']})")
            md.append(f"[{p['id']} {p['work']} · {p['type']}]({p['source']})　{p['notes']} · [{p['status']}]({p['image']})")
    md.append('候选集号　' + (episodes or '待查'))
    if exceptions:
        md.append('### 未匹配个人署名的候选集')
        for entry in exceptions:
            label = entry.get('ref', '来源')
            md.append(f"第 {entry['episode']} 集 · [{label}]({entry['source']})　{entry['note']}")
    (folder/'README.md').write_text('\n\n'.join(md)+'\n')
(out/'README.md').write_text(Path('tools/cast-guide.md').read_text()+'\n'+'\n'.join(table)+'\n')
