"""Print one full character record or a restricted visual subset."""
import argparse
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1] / 'characters'
parser = argparse.ArgumentParser()
parser.add_argument('name')
parser.add_argument('--variant')
args = parser.parse_args()
cid = json.loads((root/'index.json').read_text()).get(args.name)
if not cid:
    parser.error('未找到姓名或编号')
p = json.loads((root/cid/'profile.json').read_text())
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
