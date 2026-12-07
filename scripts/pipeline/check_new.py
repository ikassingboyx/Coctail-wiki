"""Find cocktail recipes / ingredients that are not fully wired up yet.

Checks (all recipe sources: data/recipes/cocktails/*.json, data/recipes/allrec.json, data/recipes/cocktails-2.json):
  1. recipe in a bulk file without its own data/recipes/cocktails/<slug>.json
  2. recipe ingredient (after data/ingredients/aliases.json) missing from data/ingredients/ingredients.json
  2b. recipe file whose ingredient wording is not the registered name ("Fresh Lime Juice" -> "Lime Juice");
      --fix-names rewrites those files
  3. ingredient without assets/svg/ingredients/<slug>/<slug>.svg
  4. cocktail without assets/svg/cocktails/<slug>/<slug>.svg
  5. recipe glassware not mapped in assets/svg/templates/glasses/glasses.json (glasswareToGlass)
  6. cocktail without its making-of animation assets/animations/<slug>/<slug>.svg

Usage:
  python3 scripts/pipeline/check_new.py          human report, exit 1 when something is missing
  python3 scripts/pipeline/check_new.py --json   machine-readable report
  python3 scripts/pipeline/check_new.py --fix-names   rewrite recipe files to the registered ingredient names, then report
  python3 scripts/pipeline/check_new.py --hook   for the UserPromptSubmit hook: prints nothing when all is done,
                                                 otherwise a short task list for Claude (always exits 0)
Workflow that fixes what this reports: .claude/skills/add-cocktail/SKILL.md
"""
import json
import os
import re
import sys
import unicodedata

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
REC_DIR = os.path.join(ROOT, 'data', 'recipes', 'cocktails')
BULK = [os.path.join(ROOT, 'data', 'recipes', f) for f in ('allrec.json', 'cocktails-2.json')]
ING_LIST = os.path.join(ROOT, 'data', 'ingredients', 'ingredients.json')
ALIASES = os.path.join(ROOT, 'data', 'ingredients', 'aliases.json')
SVG = os.path.join(ROOT, 'assets', 'svg')
GLASSES = os.path.join(SVG, 'templates', 'glasses', 'glasses.json')
ANIM = os.path.join(ROOT, 'assets', 'animations')

_EXTRA = {'ł': 'l', 'Ł': 'L', 'ø': 'o', 'Ø': 'O', 'æ': 'ae', 'Æ': 'AE', 'ß': 'ss', 'œ': 'oe', 'Œ': 'OE', 'đ': 'd', 'Đ': 'D'}


def slugify(name):
    """SVGSPEC section 1: lowercase ASCII, accents stripped, every run of non-alphanumerics -> '-'."""
    s = ''.join(_EXTRA.get(c, c) for c in name)
    s = ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


def _load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def name_resolver():
    """Recipe wording -> registered ingredient name, or None when the wording stands for several ingredients.

    Same rule as resolveIngredientName() in apps/api/src/recipes.ts (the API applies it when a recipe is posted):
      1. data/ingredients/aliases.json, by exact wording, then ignoring case, accents and punctuation;
      2. the registered name with the same slug ("maraschino liqueur" -> "Maraschino Liqueur");
      3. otherwise the wording itself: a new ingredient, to be registered by the add-cocktail workflow.
    An alias whose value is a list ("Orange, Lemon and Apple") splits one line into several ingredients; how to
    share the amount is a person's call, so those return None and are never rewritten automatically."""
    names = _load(ING_LIST, [])
    aliases = _load(ALIASES, {})
    by_slug = {slugify(n): n for n in names}
    alias_by_slug = {slugify(k): v for k, v in aliases.items()}

    def resolve(wording):
        target = aliases[wording] if wording in aliases else alias_by_slug.get(slugify(wording), wording)
        if isinstance(target, list):
            return None
        return by_slug.get(slugify(target), target)

    def targets(wording):
        """Every registered (or new) ingredient a recipe line stands for."""
        target = aliases[wording] if wording in aliases else alias_by_slug.get(slugify(wording), wording)
        return [resolve(t) or t for t in target] if isinstance(target, list) else [resolve(wording)]

    return resolve, targets


def recipes():
    """slug -> (recipe, source). The per-cocktail file wins over the bulk files."""
    out = {}
    for path in BULK:
        data = _load(path, [])
        for r in data if isinstance(data, list) else []:
            if isinstance(r, dict) and r.get('name'):
                out.setdefault(r.get('slug') or slugify(r['name']), (r, os.path.relpath(path, ROOT)))
    if os.path.isdir(REC_DIR):
        for fn in sorted(os.listdir(REC_DIR)):
            if fn.endswith('.json'):
                r = _load(os.path.join(REC_DIR, fn), None)
                if isinstance(r, dict):
                    out[fn[:-5]] = (r, os.path.relpath(os.path.join(REC_DIR, fn), ROOT))
    return out


def check():
    recs = recipes()
    names = set(_load(ING_LIST, []))
    g2g = _load(GLASSES, {}).get('glasswareToGlass', {})

    resolve, targets = name_resolver()

    report = {'recipe_files': [], 'new_ingredients': {}, 'ingredient_names': [], 'ingredient_svgs': [], 'cocktail_svgs': [],
              'unmapped_glassware': {}, 'animations': []}
    for slug, (r, src) in sorted(recs.items()):
        has_file = os.path.isfile(os.path.join(REC_DIR, slug + '.json'))
        if not has_file:
            report['recipe_files'].append({'slug': slug, 'source': src})
        for ing in r.get('ingredients', []):
            wording = ing.get('name', '')
            for n in targets(wording):
                if n and n not in names:
                    report['new_ingredients'].setdefault(n, []).append(slug)
            if has_file:
                registered = resolve(wording)
                if registered != wording:
                    report['ingredient_names'].append({'recipe': slug, 'from': wording, 'to': registered})
        if not os.path.isfile(os.path.join(SVG, 'cocktails', slug, slug + '.svg')):
            report['cocktail_svgs'].append(slug)
        if not os.path.isfile(os.path.join(ANIM, slug, slug + '.svg')):
            report['animations'].append(slug)
        gw = r.get('glassware')
        if gw and gw not in g2g:
            report['unmapped_glassware'].setdefault(gw, []).append(slug)
    # ingredient SVGs: everything in the list plus the new names that are about to be added
    for n in sorted(names | set(report['new_ingredients'])):
        s = slugify(n)
        if not os.path.isfile(os.path.join(SVG, 'ingredients', s, s + '.svg')):
            report['ingredient_svgs'].append({'name': n, 'slug': s})
    return report


def is_clean(rep):
    return not any(rep.values())


def text(rep, hook=False):
    lines = []
    if hook:
        lines.append('[cocktail pipeline] New or incomplete cocktail data detected. Before answering anything else, run the '
                     'add-cocktail workflow (.claude/skills/add-cocktail/SKILL.md) for these items, unless the user says to skip it:')
    if rep['recipe_files']:
        lines.append('- Recipes without their own data/recipes/cocktails/<slug>.json: ' +
                     ', '.join(f"{x['slug']} (from {x['source']})" for x in rep['recipe_files']))
    if rep['new_ingredients']:
        lines.append('- New ingredients (not in data/ingredients/ingredients.json, not an alias): ' +
                     '; '.join(f"{n} (used by {', '.join(s)})" for n, s in sorted(rep['new_ingredients'].items())))
    if rep['ingredient_names']:
        auto = [x for x in rep['ingredient_names'] if x['to']]
        manual = [x for x in rep['ingredient_names'] if not x['to']]
        if auto:
            lines.append('- Recipe ingredient names that are not the registered name (fix with '
                         '`python3 scripts/pipeline/check_new.py --fix-names`, then rebuild those animations): ' +
                         '; '.join(f"{x['recipe']}: \"{x['from']}\" -> \"{x['to']}\"" for x in auto))
        if manual:
            lines.append('- Recipe lines that stand for several ingredients (split them by hand, sharing the amount): ' +
                         '; '.join(f"{x['recipe']}: \"{x['from']}\"" for x in manual))
    if rep['ingredient_svgs']:
        lines.append('- Ingredient SVGs missing: ' + ', '.join(f"{x['name']} -> assets/svg/ingredients/{x['slug']}/{x['slug']}.svg" for x in rep['ingredient_svgs']))
    if rep['unmapped_glassware']:
        lines.append('- Glassware not in glasses.json glasswareToGlass: ' +
                     '; '.join(f"\"{g}\" (used by {', '.join(s)})" for g, s in sorted(rep['unmapped_glassware'].items())))
    if rep['cocktail_svgs']:
        lines.append('- Cocktail SVGs missing: ' + ', '.join(rep['cocktail_svgs']))
    if rep['animations']:
        lines.append('- Making-of animations missing (build after the cocktail SVG): ' + ', '.join(rep['animations']))
    if not hook and is_clean(rep):
        lines.append('All recipes, ingredients, SVGs and animations are complete.')
    return '\n'.join(lines)


def fix_names():
    """Rewrites data/recipes/cocktails/*.json so every ingredient uses its registered name. Key order, 2-space
    indent and the file's final newline (or its absence) are kept. Returns [(recipe, from, to)]."""
    resolve, _ = name_resolver()
    changed = []
    for fn in sorted(os.listdir(REC_DIR)) if os.path.isdir(REC_DIR) else []:
        if not fn.endswith('.json'):
            continue
        path = os.path.join(REC_DIR, fn)
        raw = open(path, encoding='utf-8').read()
        recipe = json.loads(raw)
        edits = []
        for ing in recipe.get('ingredients', []):
            registered = resolve(ing.get('name', ''))
            if registered and registered != ing['name']:
                edits.append((fn[:-5], ing['name'], registered))
                ing['name'] = registered
        if edits:
            out = json.dumps(recipe, indent=2, ensure_ascii=False) + ('\n' if raw.endswith('\n') else '')
            with open(path, 'w', encoding='utf-8') as f:
                f.write(out)
            changed += edits
    return changed


def main():
    args = sys.argv[1:]
    if '--fix-names' in args:
        for recipe, old, new in fix_names():
            print(f'{recipe}: "{old}" -> "{new}"')
    if '--hook' in args:
        try:
            rep = check()
            if not is_clean(rep):
                print(text(rep, hook=True))
        except Exception as e:  # never break the user's prompt
            print(f'[cocktail pipeline] check_new.py failed: {e}')
        return 0
    rep = check()
    print(json.dumps(rep, indent=2, ensure_ascii=False) if '--json' in args else text(rep))
    return 0 if is_clean(rep) else 1


if __name__ == '__main__':
    sys.exit(main())
