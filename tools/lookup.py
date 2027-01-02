"""Print one full character record or a restricted visual subset."""
import argparse
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1] / 'characters'
parser = argparse.ArgumentParser()
parser.add_argument('name')
parser.add_argument('--variant')
parser.add_argument('--cast-episode', type=int, help='按配音候选集确定人物，返回该人物档案，不筛选单集镜头')
args = parser.parse_args()
cid = json.loads((root/'index.json').read_text()).get(args.name)
if not cid:
    parser.error('未找到姓名或编号')
p = json.loads((root/cid/'profile.json').read_text())
if args.cast_episode is not None:
    candidates = [p]
    if 'cast_namesakes' in p and args.name in p['cast_namesakes']['names']:
        candidates = [json.loads((root/k/'profile.json').read_text()) for k in p['cast_namesakes']['ids']]
    matches = [q for q in candidates if args.cast_episode in q['candidate_episodes']
               and all(e['episode'] != args.cast_episode for e in q.get('non_cast_candidates', []))]
    if not matches and any(args.cast_episode in q['candidate_episodes'] for q in candidates):
        parser.error('该集只有找图线索，未匹配个人署名。去掉 --cast-episode 查看 non_cast_candidates。')
    if len(matches) != 1:
        parser.error('该集未能唯一匹配配音候选，请核对集数和署名')
    p = matches[0]
    cid = p['id']
if args.variant:
    if not any(v['id']==args.variant for v in p['variants']):
        parser.error('未登记该阶段')
    frames = [s for s in p['frames'] if s['variant']==args.variant and s['path']]
    designs = [s for s in p.get('design_references', [])
               if s.get('project_approved') and s['variant'] == args.variant]
    publications = [s for s in p['publications'] if s.get('variant') == args.variant]
    previews = [s for s in p.get('episode_images', []) if s.get('variant') == args.variant]
    knowledge = [s for s in p.get('knowledge_notes', []) if s.get('variant') == args.variant]
    keys = {s['id'] for s in frames}
    p = dict(id=cid, name=p['name'], variant=args.variant, frames=frames,
             colors=[c for c in p['colors'] if c['frame'] in keys],
             production_ready=False, status='partial' if keys or designs or previews else 'missing')
    if knowledge:
        p['knowledge_notes'] = knowledge
    if previews:
        p['episode_images'] = previews
    if publications:
        p['publications'] = publications
        if not (keys or designs or previews):
            p['status'] = 'publication_only'
    if designs:
        p['design_references'] = designs
print(json.dumps(p, ensure_ascii=False, indent=2))
