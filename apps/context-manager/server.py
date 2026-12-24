#!/usr/bin/env python3
"""Local context catalog and reviewed sync UI. Run with --help for options."""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, urlparse

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'bin'))
from toolkit_manifest import validated_rule_path
from plugin_compiler import PLUGIN_NAME_RE, SEMVER_RE, inspect_plugin
from budget_report import measure_rule_files

class ConflictError(ValueError):
    """Raised when attempting to overwrite an existing resource without confirmation."""


STATIC = Path(__file__).parent / 'static'
ROOT_ORDER = ('frameworks', 'infra', 'shared', 'domains', 'tools')
NON_CATALOG_ROOTS = frozenset({'apps', 'bin', 'codex', 'dist', 'docs', 'node_modules', 'temp', 'tests', '__pycache__'})
SKIP_CATALOG_PARTS = frozenset({'examples', 'evals', 'references', 'assets', 'scripts', 'node_modules', '__pycache__'})
AGENTS = ('codex', 'antigravity', 'claude')
DEV_PAIR_ORIGINS = ('http://127.0.0.1:4200', 'http://localhost:4200')
PAIR_ORIGINS = ('https://seyalicraft.com', *DEV_PAIR_ORIGINS)


def context_command(args, env=None):
    proc = subprocess.run(['bash', str(ROOT / 'bin/context.sh'), *args],
                          capture_output=True, text=True, timeout=120, cwd=ROOT, env=env)
    output = proc.stdout + proc.stderr
    if proc.returncode:
        raise ValueError(output[-12000:])
    return output


def global_layout(tool, env=None):
    if tool not in AGENTS:
        raise ValueError('Unsupported global agent')
    return json.loads(context_command(['--describe-global', '--tool', tool], env))


def global_snapshot(layout):
    files = {}
    for name in layout['trees'] + layout['files']:
        path = Path(os.path.abspath(os.path.join(ROOT, name)))
        if path.resolve() != path or path.is_symlink():
            raise ValueError(f'Symlink destination is not supported: {path}')
        if not path.exists():
            continue
        is_tree = name in layout['trees']
        if (is_tree and not path.is_dir()) or (not is_tree and not path.is_file()):
            raise ValueError(f'Unexpected global destination type: {path}')
        for item in path.rglob('*') if is_tree else (path,):
            if item.is_symlink():
                raise ValueError(f'Symlink destination is not supported: {item}')
            if item.is_file():
                files[str(item)] = item.read_bytes()
            elif not item.is_dir():
                raise ValueError(f'Unsupported file type: {item}')
    return files


def sync_source_digest(selectors, files):
    sources = {selector: source_digest(selector).encode() for selector in selectors}
    for path, contents in files.items():
        if Path(path).name != '.toolkit-manifest.json':
            continue
        manifest = json.loads(contents)
        for entries in manifest.get('aggregates', {}).values():
            if not isinstance(entries, list):
                raise ValueError('Invalid registered rule source list')
            for entry in entries:
                rule = validated_rule_path(ROOT, entry)
                sources[str(rule)] = rule.read_bytes() if rule.is_file() else b''
    return digest(sources)


def global_paths(layout, staged):
    pairs = []
    for key in ('trees', 'files'):
        pairs.extend(zip(staged[key], layout[key], strict=True))
    return [(Path(local), Path(os.path.abspath(os.path.join(ROOT, real)))) for local, real in pairs]


def translate_path(path, pairs):
    for source, target in pairs:
        if path.is_relative_to(source):
            return target / path.relative_to(source)
    raise ValueError(f'Unexpected path in global preview: {path}')


def catalog_roots():
    """Discover all non-hidden top-level directories eligible for cataloging."""
    dirs = [
        entry.name for entry in ROOT.iterdir()
        if entry.is_dir() and not entry.is_symlink()
        and not entry.name.startswith('.') and entry.name not in NON_CATALOG_ROOTS
    ]
    ranked = [name for name in ROOT_ORDER if name in dirs]
    extras = sorted(name for name in dirs if name not in ROOT_ORDER)
    return ranked + extras


def is_catalog_path(path):
    """Return True if path relative to ROOT avoids hidden and non-bundle folders."""
    parts = path.relative_to(ROOT).parts
    return not any(part.startswith('.') or part in SKIP_CATALOG_PARTS for part in parts)


def read_frontmatter(text):
    """Parse optional YAML frontmatter mapping from Markdown content."""
    if not text.startswith('---'):
        return {}
    parts = text.split('---', 2)
    if len(parts) < 3:
        return {}
    meta = yaml.safe_load(parts[1])
    return meta if isinstance(meta, dict) else {}


def build_bundle_entry(bundle, category, rule_files, skill_file=None):
    """Create a normalized catalog dictionary for a skill or rule-only bundle."""
    rel = bundle.relative_to(ROOT)
    subcategory = '/'.join(rel.parts[:-1]) if len(rel.parts) > 2 else ''
    if skill_file is not None:
        text = skill_file.read_text()
        meta = read_frontmatter(text)
        return dict(
            id=str(rel), name=meta.get('name', bundle.name),
            description=meta.get('description', ''), category=category,
            subcategory=subcategory, rules=len(rule_files),
            hasSkill=True, content=text,
        )
    text = (rule_files[0].read_text() if len(rule_files) == 1 else
            '\n\n'.join(f'# {rule.name}\n\n{rule.read_text()}' for rule in rule_files))
    meta = read_frontmatter(rule_files[0].read_text())
    return dict(
        id=str(rel), name=meta.get('name', bundle.name),
        description=meta.get('description', ''), category=category,
        subcategory=subcategory, rules=len(rule_files),
        hasSkill=False, content=text,
    )


def catalog():
    """Discover all skill and rule-only bundles across all toolkit categories."""
    result = []
    for category in catalog_roots():
        root = ROOT / category
        bundles = {}
        for file in sorted(root.rglob('skills/SKILL.md')):
            if is_catalog_path(file):
                bundles[file.parent.parent] = file
        rule_bundles = {}
        for file in sorted(root.rglob('rules/*.md')):
            if is_catalog_path(file):
                rule_bundles.setdefault(file.parent.parent, []).append(file)
        for bundle in sorted(bundles.keys() | rule_bundles.keys()):
            skill_file = bundles.get(bundle)
            rule_files = sorted(rule_bundles.get(bundle, ()))
            result.append(build_bundle_entry(bundle, category, rule_files, skill_file))
    return result


def list_rule_files():
    """Return all cataloged toolkit rule files for Plugin Builder selection."""
    rules = []
    for category in catalog_roots():
        if category == 'plugins':
            continue
        root = ROOT / category
        for file in sorted(root.rglob('rules/*.md')):
            if not is_catalog_path(file) or not file.is_file():
                continue
            rel = file.relative_to(ROOT).as_posix()
            bundle = file.parent.parent.relative_to(ROOT).as_posix()
            meta = read_frontmatter(file.read_text(encoding='utf-8'))
            rules.append(dict(
                id=rel,
                bundle=bundle,
                name=file.name,
                category=category,
                description=str(meta.get('description', '')),
                bytes=file.stat().st_size,
            ))
    return rules


def plugins_catalog():
    """Discover canonical plugins under plugins/*/plugin.json with validation and budget metrics."""
    plugins_root = ROOT / 'plugins'
    if not plugins_root.is_dir():
        return []
    entries = []
    for child in sorted(plugins_root.iterdir()):
        manifest_file = child / 'plugin.json'
        if not child.is_dir() or child.is_symlink() or not manifest_file.is_file():
            continue
        info = inspect_plugin(child, ROOT)
        manifest = info.get('manifest') if isinstance(info.get('manifest'), dict) else {}
        rule_paths = [Path(p) for p in info.get('rules', [])]
        budget = measure_rule_files(rule_paths, f'plugins/{child.name}')
        skill_names = sorted(info.get('skills', {}).keys())
        agent_files = sorted(p.stem for p in (child / 'agents').glob('*.md')) if (child / 'agents').is_dir() else []
        entries.append(dict(
            id=f'plugins/{child.name}',
            name=info.get('name', child.name),
            displayName=str(manifest.get('displayName', child.name)),
            version=str(manifest.get('version', '1.0.0')),
            description=str(manifest.get('description', '')),
            category='plugins',
            subcategory='plugins',
            isPlugin=True,
            hasSkill=False,
            rules=len(rule_paths),
            skills=skill_names,
            ruleSelectors=manifest.get('rules', []) if isinstance(manifest.get('rules'), list) else [],
            skillSelectors=manifest.get('skills', []) if isinstance(manifest.get('skills'), list) else [],
            hasMcp=bool(info.get('mcp_file')),
            hasHooks=bool(info.get('hooks_file')),
            agents=agent_files,
            keywords=manifest.get('keywords', []) if isinstance(manifest.get('keywords'), list) else [],
            valid=bool(info.get('valid')),
            errors=info.get('errors', []),
            warnings=info.get('warnings', []),
            budget=budget,
            content=manifest_file.read_text(encoding='utf-8'),
        ))
    return entries


def _load_existing_plugin_manifest(name):
    """Load existing plugins/<name>/plugin.json if present (non-symlink)."""
    path = ROOT / 'plugins' / name / 'plugin.json'
    if not path.is_file() or path.is_symlink():
        return None
    loaded = json.loads(path.read_text(encoding='utf-8'))
    return loaded if isinstance(loaded, dict) else None


def build_plugin_manifest(data, existing=None):
    """Validate and construct a canonical selector-based plugin.json payload.

    When updating an existing plugin, preserves metadata fields not edited by the
    form (`hooks`, `mcp`, `logo`, `suggestedPrompts`, `homepage`, `repository`,
    `disabled`, `author`, `license`) so updates never drop them silently.
    """
    if not isinstance(data, dict):
        raise ValueError('Plugin payload must be a JSON object')
    name = str(data.get('name', '')).strip()
    if not PLUGIN_NAME_RE.fullmatch(name):
        raise ValueError('Plugin name must be lowercase kebab-case (e.g. my-docker-ops)')
    version = str(data.get('version', '1.0.0')).strip() or '1.0.0'
    if not SEMVER_RE.fullmatch(version):
        raise ValueError('Version must follow semantic versioning (e.g. 1.0.0)')
    display_name = str(data.get('displayName', '')).strip() or name.replace('-', ' ').title()
    description = str(data.get('description', '')).strip()
    if not description:
        raise ValueError('Enter a short plugin description')
    raw_skills = data.get('skills', [])
    raw_rules = data.get('rules', [])
    if not isinstance(raw_skills, list) or not isinstance(raw_rules, list):
        raise ValueError('Skills and rules must be lists of selectors')
    skills = list(dict.fromkeys(str(item).strip() for item in raw_skills if str(item).strip()))
    rules = list(dict.fromkeys(str(item).strip() for item in raw_rules if str(item).strip()))
    has_existing_extras = isinstance(existing, dict) and any(
        existing.get(k) for k in ('mcp', 'hooks')
    )
    if not skills and not rules and not has_existing_extras:
        raise ValueError('Select at least one skill or rule to build a plugin')
    raw_keywords = data.get('keywords', [])
    keywords = (
        [str(item).strip() for item in raw_keywords if str(item).strip()]
        if isinstance(raw_keywords, list)
        else [part.strip() for part in str(raw_keywords).split(',') if part.strip()]
    )
    manifest = dict(existing) if isinstance(existing, dict) else {}
    manifest.update({
        '$schema': manifest.get('$schema', 'https://antigravity.google/schemas/v1/plugin.json'),
        'name': name,
        'displayName': display_name,
        'version': version,
        'description': description,
        'skills': skills,
        'rules': rules,
        'author': manifest.get('author', {
            'name': 'ai-agent-toolkit',
            'url': 'https://github.com/muralitharan805/ai-agent-toolkit',
        }),
        'license': manifest.get('license', 'MIT'),
        'keywords': keywords or manifest.get('keywords') or ['toolkit', 'plugin'],
    })
    return name, manifest


def stage_and_inspect_plugin(data):
    """Validate candidate plugin payload inside a temp directory without writing to plugins/."""
    raw_name = str(data.get('name', '')).strip() if isinstance(data, dict) else ''
    existing = _load_existing_plugin_manifest(raw_name) if PLUGIN_NAME_RE.fullmatch(raw_name) else None
    name, manifest = build_plugin_manifest(data, existing=existing)
    target_dir = ROOT / 'plugins' / name
    with tempfile.TemporaryDirectory(prefix='plugin-preview-') as work:
        staged = Path(work) / name
        staged.mkdir(parents=True, exist_ok=True)
        # Preserve optional companion files (mcp/hooks/agents/scripts) during validation preview.
        if target_dir.is_dir() and not target_dir.is_symlink():
            for extra in ('mcp.json', 'mcp_config.json', '.mcp.json', 'hooks.json', 'README.md', 'LICENSE'):
                src_file = target_dir / extra
                if src_file.is_file() and not src_file.is_symlink():
                    (staged / extra).write_bytes(src_file.read_bytes())
        (staged / 'plugin.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        info = inspect_plugin(staged, ROOT)
    rule_paths = [Path(p) for p in info.get('rules', [])]
    budget = measure_rule_files(rule_paths, f'plugins/{name}')
    errors = list(info.get('errors', [])) + list(budget.get('errors', []))
    warnings = list(info.get('warnings', [])) + list(budget.get('warnings', []))
    old_skills = existing.get('skills', []) if isinstance(existing, dict) and isinstance(existing.get('skills'), list) else []
    old_rules = existing.get('rules', []) if isinstance(existing, dict) and isinstance(existing.get('rules'), list) else []
    new_skills = manifest.get('skills', [])
    new_rules = manifest.get('rules', [])
    return dict(
        name=name,
        exists=target_dir.exists(),
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        manifest=manifest,
        manifestJson=json.dumps(manifest, indent=2) + '\n',
        skills=sorted(info.get('skills', {}).keys()),
        rules=[Path(p).relative_to(ROOT).as_posix() for p in rule_paths if Path(p).is_relative_to(ROOT)],
        addedSkills=[s for s in new_skills if s not in old_skills],
        removedSkills=[s for s in old_skills if s not in new_skills],
        addedRules=[r for r in new_rules if r not in old_rules],
        removedRules=[r for r in old_rules if r not in new_rules],
        budget=budget,
    )


def snapshot(project, tool):
    """Read only destinations owned by the workspace CLI; reject symlink traversal."""
    if not project.is_dir() or project.resolve() != project:
        raise ValueError('Project moved or became a symlink. Register its current location.')
    if tool == 'claude':
        root = project / '.claude'
        files = global_snapshot(dict(
            trees=[str(root / 'skills'), str(root / 'plugins')],
            files=[
                str(root / '.toolkit-manifest.json'),
                str(project / 'CLAUDE.md'),
                str(project / 'CLAUDE.md.bak'),
            ],
        ))
        return {str(Path(path).relative_to(project)): contents for path, contents in files.items()}
    files = {}
    names = ('.agents', '.codex', 'AGENTS.md', 'AGENTS.md.bak', 'AGENTS.override.md') if tool == 'codex' else (
        '.agents', 'AGENTS.md', 'AGENTS.md.bak', 'AGENTS.override.md',
    )
    for name in names:
        base = project / name
        if base.is_symlink():
            raise ValueError(f'Symlink destination is not supported: {name}')
        paths = sorted(base.rglob('*')) if base.is_dir() else [base]
        for path in paths:
            if path.is_symlink():
                raise ValueError(f'Symlink destination is not supported: {path}')
            if path.is_file():
                files[str(path.relative_to(project))] = path.read_bytes()
    return files


def validate_cleanup_targets(files, trees, manifests, selectors):
    """Ensure reviewed cleanup can only touch destinations included in its snapshot."""
    for path, contents in files.items():
        manifest = Path(path)
        if manifest not in manifests:
            continue
        for key, entry in json.loads(contents).get('managed', {}).items():
            source = entry.get('source') or ''
            if selectors and not any(source == selector or source.startswith(selector + '/')
                                     for selector in selectors):
                continue
            relative = Path(entry.get('target') or key)
            target = manifest.parent / relative
            if relative.is_absolute() or '..' in relative.parts:
                raise ValueError(f'Unexpected managed cleanup path: {target}')
            if not any(target != tree and target.is_relative_to(tree) for tree in trees):
                raise ValueError(f'Unexpected managed cleanup path: {target}')


def digest(files):
    h = hashlib.sha256()
    for name, value in sorted(files.items()):
        h.update(name.encode() + b'\0' + value + b'\0')
    return h.hexdigest()


def source_digest(selector):
    base = ROOT / selector
    files = {}
    for path in sorted(base.rglob('*')):
        if path.is_symlink():
            raise ValueError('Source symlinks are not supported')
        if path.is_file():
            files[str(path.relative_to(base))] = path.read_bytes()
    return digest(files)


class Manager:
    def __init__(self, state):
        self.state = state
        saved = json.loads(state.read_text()) if state.exists() else []
        directories = {}
        for project in saved:
            directories.setdefault(project['path'], project)
        self.projects = list(directories.values())
        self.previews = {}
        self.lock = threading.Lock()

    def directories(self, data):
        path = Path(data.get('path') or Path.home()).expanduser()
        if not path.is_absolute():
            raise ValueError('Enter an absolute folder path')
        path = path.resolve(strict=True)
        if not path.is_dir():
            raise ValueError('Choose a directory')
        children = [
            {'name': child.name, 'path': str(child)}
            for child in path.iterdir()
            if not child.name.startswith('.') and not child.is_symlink() and child.is_dir()
        ]
        return {
            'path': str(path),
            'parent': str(path.parent) if path.parent != path else None,
            'children': sorted(children, key=lambda child: child['name'].casefold()),
        }

    def register(self, data):
        requested = Path(data['path']).expanduser()
        if not requested.is_absolute():
            raise ValueError('Enter an absolute project path')
        path = requested.resolve(strict=True)
        if not path.is_dir() or path == Path.home() or path == Path('/') or path == ROOT:
            raise ValueError('Choose a project directory, not the toolkit, home, or filesystem root')
        for item in self.projects:
            if item['path'] == str(path):
                return item
        item = dict(id=secrets.token_hex(8), name=data.get('name', '').strip() or path.name,
                    path=str(path))
        self.projects.append(item)
        self.state.parent.mkdir(parents=True, exist_ok=True)
        temp = self.state.with_suffix('.tmp')
        temp.write_text(json.dumps(self.projects, indent=2))
        temp.replace(self.state)
        return item

    def project(self, project_id):
        return next(p for p in self.projects if p['id'] == project_id)

    def installed(self, data):
        tool = data['tool']
        if tool not in AGENTS:
            raise ValueError('Unsupported agent')
        if data.get('scope') == 'global':
            layout = global_layout(tool)
            roots = [Path(os.path.abspath(os.path.join(ROOT, name))).parent
                     for name in layout['files'] if Path(name).name == '.toolkit-manifest.json']
            path = layout['instructions']
            instructions = Path(os.path.abspath(os.path.join(ROOT, path))) if path else None
            aggregate_root = instructions.parent if instructions else None
        else:
            project = Path(self.project(data['project'])['path'])
            if not project.is_dir() or project.resolve() != project:
                raise ValueError('Target directory is unavailable')
            roots = [project / ('.claude' if tool == 'claude' else '.agents')]
            instructions = project / 'AGENTS.md' if tool == 'codex' else None
            aggregate_root = roots[0]

        items = []
        for root in dict.fromkeys(roots):
            manifest = root / '.toolkit-manifest.json'
            if manifest.resolve() != manifest or manifest.is_symlink():
                raise ValueError('Symlink manifest is not supported')
            proc = subprocess.run(
                ['python3', str(ROOT / 'bin/toolkit_manifest.py'), 'inventory',
                 '--root', str(root), '--toolkit-root', str(ROOT), '--tool', tool],
                capture_output=True, text=True, timeout=30, cwd=ROOT,
            )
            if proc.returncode:
                reason = proc.stderr.strip().splitlines()[-1:] or ['Inventory command failed']
                raise ValueError(f'Could not read {manifest}: {reason[0]}')
            inventory = json.loads(proc.stdout)
            items.extend(inventory['items'])
            if instructions and root == aggregate_root:
                aggregate = 'agents_rules' if tool == 'codex' else 'gemini_rules'
                for source in inventory['aggregates'].get(aggregate, []):
                    items.append(dict(source=source, target=str(instructions), kind='instructions',
                                      status='instructions-registered' if instructions.is_file()
                                      else 'missing'))
        return dict(items=items)

    def export_zip(self, data):
        platform = data.get('platform')
        if platform not in ('chatgpt', 'gemini'):
            raise ValueError('Choose ChatGPT or Gemini')
        selector = data.get('selector')
        bundle = next((item for item in catalog() if item['id'] == selector), None)
        if bundle is None:
            raise ValueError('Select a catalog bundle')
        if not bundle.get('hasSkill', True):
            raise ValueError('Skill ZIP export requires a SKILL.md bundle')
        if not isinstance(bundle['name'], str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', bundle['name']):
            raise ValueError('This bundle needs a valid skill name before it can be exported')
        source_digest(selector)
        with tempfile.TemporaryDirectory(prefix='context-export-') as work:
            context_command(['-e', selector, '--tool', platform, '--mode', 'zip', '--out', work])
            archives = list(Path(work).glob('*.zip'))
            if len(archives) != 1:
                raise ValueError('Expected one ZIP archive for the selected bundle')
            archive = archives[0]
            return archive.name, archive.read_bytes()

    def run(self, tool, selector, target, remove=False):
        command = ['-w', selector, '--tool', tool, '--target', str(target)]
        if remove:
            command.append('--clean')
        return context_command(command)

    def list_plugins(self, _data=None):
        return dict(plugins=plugins_catalog(), rulesCatalog=list_rule_files())

    def preview_plugin(self, data):
        return stage_and_inspect_plugin(data)

    def create_plugin(self, data):
        preview = stage_and_inspect_plugin(data)
        if not preview['valid']:
            raise ValueError('; '.join(preview['errors']) or 'Plugin validation failed')
        plugins_root = ROOT / 'plugins'
        if plugins_root.is_symlink():
            raise ValueError('Symlink plugins root is not supported')
        plugins_root.mkdir(parents=True, exist_ok=True)
        target_dir = plugins_root / preview['name']
        if target_dir.is_symlink():
            raise ValueError('Symlink plugin directory is not supported')
        resolved_target = target_dir.resolve(strict=False)
        if not resolved_target.is_relative_to(plugins_root.resolve()):
            raise ValueError('Plugin path escapes toolkit plugins directory')
        overwrite = bool(data.get('overwrite', False))
        if target_dir.exists() and not overwrite:
            raise ConflictError(f"Plugin '{preview['name']}' already exists. Enable overwrite to update it.")
        target_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = target_dir / 'plugin.json'
        if manifest_path.is_symlink():
            raise ValueError('Symlink plugin.json is not supported')
        temp_fd, temp_name = tempfile.mkstemp(prefix='.plugin.', suffix='.tmp', dir=target_dir)
        try:
            with os.fdopen(temp_fd, 'w', encoding='utf-8') as handle:
                handle.write(preview['manifestJson'])
            os.chmod(temp_name, 0o644)
            os.replace(temp_name, manifest_path)
        except Exception:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
            raise
        created = next((p for p in plugins_catalog() if p['name'] == preview['name']), None)
        return dict(status='saved', plugin=created, plugins=plugins_catalog())

    def preview(self, data):
        operation = data.get('operation', 'sync')
        if operation not in ('sync', 'remove'):
            raise ValueError('Choose sync or remove')
        remove = operation == 'remove'
        if data.get('scope') == 'global':
            return self.preview_global(data, remove)
        if data.get('allInstalled'):
            raise ValueError('All installed context is available only for global removal')
        project = self.project(data['project'])
        tool = data.get('tool', project.get('tool', 'codex'))
        if tool not in AGENTS:
            raise ValueError('Unsupported agent')
        selector = data['selector']
        valid_ids = {c['id'] for c in catalog()} | {p['id'] for p in plugins_catalog()}
        if selector not in valid_ids:
            raise ValueError('Select a catalog bundle or plugin')
        target = Path(project['path'])
        before = snapshot(target, tool)
        if remove:
            if tool == 'claude':
                validate_cleanup_targets(
                    before,
                    [Path('.claude/skills'), Path('.claude/plugins')],
                    {Path('.claude/.toolkit-manifest.json')},
                    [selector],
                )
            elif tool == 'codex':
                validate_cleanup_targets(
                    before,
                    [Path('.agents/skills'), Path('.agents/rules'), Path('.agents/workflows'),
                     Path('.agents/plugins'), Path('.codex/plugins')],
                    {Path('.agents/.toolkit-manifest.json'), Path('.codex/.toolkit-manifest.json')},
                    [selector],
                )
            else:
                root = Path('.agents')
                validate_cleanup_targets(
                    before,
                    [root / name for name in ('skills', 'rules', 'workflows', 'plugins')],
                    {root / '.toolkit-manifest.json'},
                    [selector],
                )
        source = sync_source_digest([selector], before)
        with tempfile.TemporaryDirectory(prefix='context-preview-') as work:
            dest = Path(work)
            for name, content in before.items():
                file = dest / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(content)
            output = self.run(tool, selector, dest, remove)
            after = snapshot(dest, tool)
        return self.review(before, after, output.replace(work, str(target)),
                           dict(project=project['id'], tool=tool, selector=selector,
                                source=source, remove=remove))

    def preview_global(self, data, remove):
        tool = data['tool']
        layout = global_layout(tool)
        selector = data.get('selector')
        all_installed = data.get('allInstalled', False)
        if not isinstance(all_installed, bool) or (all_installed and (not remove or selector is not None)):
            raise ValueError('Choose either all installed global context or one bundle to remove')
        valid_ids = {c['id'] for c in catalog()} | {p['id'] for p in plugins_catalog()}
        if selector is not None and selector not in valid_ids:
            raise ValueError('Select a catalog bundle or plugin')
        selectors = [] if all_installed else layout['defaults'] if selector is None else [selector]
        command = ['-g', '--tool', tool]
        if remove:
            if not (selectors or all_installed):
                raise ValueError('No global bundles selected for removal')
            command.extend(['--clean', *selectors])
        elif selector is not None:
            command.append(selector)
        before = global_snapshot(layout)
        if remove:
            trees = [Path(os.path.abspath(os.path.join(ROOT, path))) for path in layout['trees']]
            manifests = {Path(os.path.abspath(os.path.join(ROOT, path))) for path in layout['files']
                         if Path(path).name == '.toolkit-manifest.json'}
            validate_cleanup_targets(before, trees, manifests, selectors)
        source = sync_source_digest(selectors, before)
        with tempfile.TemporaryDirectory(prefix='context-global-preview-') as work:
            env = {**os.environ, 'HOME': work, 'CODEX_HOME': str(Path(work) / 'codex-config'),
                   'CLAUDE_CONFIG_DIR': str(Path(work) / 'claude-config')}
            staged = global_layout(tool, env)
            pairs = global_paths(layout, staged)
            reverse = [(real, local) for local, real in pairs]
            for name, content in before.items():
                file = translate_path(Path(name), reverse)
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(content)
            output = context_command(command, env)
            after = {str(translate_path(Path(name), pairs)): content
                     for name, content in global_snapshot(staged).items()}
            for local, real in pairs:
                output = output.replace(str(local), str(real))
            scope_line = f"Scope : global:{layout['scopeRoot']} ({tool})"
            output = '\n'.join(scope_line if line.startswith('Scope : ') else line
                               for line in output.splitlines())
        return self.review(before, after, output, dict(
            tool=tool, layout=layout, selectors=selectors, command=command, source=source))

    def review(self, before, after, output, plan):
        changes = []
        for name in sorted(before.keys() | after.keys()):
            if name.endswith('.toolkit-manifest.json') or before.get(name) == after.get(name):
                continue
            left = before.get(name, b'').decode('utf-8', errors='replace').splitlines(True)
            right = after.get(name, b'').decode('utf-8', errors='replace').splitlines(True)
            change = 'remove' if name not in after else 'add' if name not in before else 'update'
            changes.append(dict(path=name, change=change, diff=''.join(difflib.unified_diff(
                left, right, fromfile='before/' + name, tofile='after/' + name))))
        token = secrets.token_hex(24)
        self.previews = {token: {**plan, 'target': digest(before)}}
        return dict(token=token, changes=changes, output=output)

    def sync(self, data):
        preview = self.previews.pop(data['token'], None)
        if preview is None:
            raise ValueError('Preview expired. Review a fresh preview before syncing.')
        if 'layout' in preview:
            layout = global_layout(preview['tool'])
            if layout != preview['layout']:
                raise ValueError('Global configuration changed. Refresh the preview.')
            current = global_snapshot(layout)
            if (digest(current) != preview['target']
                    or sync_source_digest(preview['selectors'], current) != preview['source']):
                raise ValueError('Source or destination changed. Refresh the preview.')
            return dict(output=context_command(preview['command']))
        project = self.project(preview['project'])
        target = Path(project['path'])
        current = snapshot(target, preview['tool'])
        if (digest(current) != preview['target']
                or sync_source_digest([preview['selector']], current) != preview['source']):
            raise ValueError('Source or destination changed. Refresh the preview.')
        return dict(output=self.run(preview['tool'], preview['selector'], target, preview['remove']))


class Handler(BaseHTTPRequestHandler):
    def send(self, code, data, content_type='application/json', filename=None):
        payload = json.dumps(data).encode() if content_type == 'application/json' else data
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(payload)))
        if filename is not None:
            self.send_header('Content-Disposition', f"attachment; filename*=UTF-8''{quote(filename, safe='')}")
        origin = self.hosted_origin()
        if origin:
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Access-Control-Expose-Headers', 'Content-Disposition')
            self.send_header('Vary', 'Origin')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def trusted(self):
        host = self.headers.get('Host', '')
        return host in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')

    def hosted_origin(self):
        origin = self.headers.get('Origin')
        configured = getattr(self.server, 'pair_origin', None)
        allowed = DEV_PAIR_ORIGINS if configured in DEV_PAIR_ORIGINS else (configured,)
        return origin if origin in allowed else None

    def bootstrap(self, token):
        with self.server.manager.lock:
            data = dict(token=token, projects=list(self.server.manager.projects),
                        catalog=catalog(), plugins=plugins_catalog(),
                        rulesCatalog=list_rule_files(),
                        globalSync={tool: global_layout(tool) for tool in AGENTS})
        return self.send(200, data)

    def do_OPTIONS(self):
        paths = ('/api/bootstrap', '/api/directories', '/api/projects', '/api/installed',
                 '/api/preview', '/api/sync', '/api/export-zip',
                 '/api/plugins', '/api/plugins/preview', '/api/plugins/create')
        origin = self.hosted_origin()
        if (not self.trusted() or not origin or self.path not in paths
                or self.headers.get('Access-Control-Request-Method') != 'POST'):
            return self.send(403, dict(error='Untrusted request'))
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', origin)
        self.send_header('Access-Control-Allow-Methods', 'POST')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Context-Token')
        self.send_header('Vary', 'Origin')
        self.end_headers()

    def do_GET(self):
        origin = self.headers.get('Origin')
        if not self.trusted() or (origin and origin not in self.local_origins()):
            return self.send(403, dict(error='Invalid host'))
        path = urlparse(self.path).path
        if path == '/api/bootstrap':
            return self.send(403, dict(error='An access code is required'))
        files = {'/': ('index.html', 'text/html; charset=utf-8'), '/app.js': ('app.js', 'text/javascript'), '/style.css': ('style.css', 'text/css')}
        if path not in files:
            return self.send(404, dict(error='Not found'))
        file, mime = files[path]
        self.send(200, (STATIC / file).read_bytes(), mime)

    def local_origins(self):
        return (f'http://127.0.0.1:{self.server.server_port}', f'http://localhost:{self.server.server_port}')

    def do_POST(self):
        origin = self.headers.get('Origin')
        hosted = bool(self.hosted_origin())
        expected = self.server.pair_token if hosted else self.server.token
        token = self.headers.get('X-Context-Token', '').encode('utf-8')
        if (not self.trusted() or (origin and not hosted and origin not in self.local_origins())
                or not secrets.compare_digest(token, expected.encode('utf-8'))):
            return self.send(403, dict(error='Untrusted request'))
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if size < 1 or size > 65536:
                raise ValueError('Invalid request size')
            data = json.loads(self.rfile.read(size))
            if self.path == '/api/bootstrap':
                return self.bootstrap(expected)
            if self.path == '/api/export-zip':
                filename, archive = self.server.manager.export_zip(data)
                return self.send(200, archive, 'application/zip', filename)
            action = {
                '/api/directories': 'directories',
                '/api/projects': 'register',
                '/api/installed': 'installed',
                '/api/preview': 'preview',
                '/api/sync': 'sync',
                '/api/plugins': 'list_plugins',
                '/api/plugins/preview': 'preview_plugin',
                '/api/plugins/create': 'create_plugin',
            }.get(self.path)
            if not action:
                return self.send(404, dict(error='Not found'))
            with self.server.manager.lock:
                result = getattr(self.server.manager, action)(data)
            self.send(200, result)
        except ConflictError as error:
            self.send(409, dict(error=str(error)))
        except (ValueError, KeyError, StopIteration, OSError, subprocess.TimeoutExpired) as error:
            self.send(400, dict(error=str(error) or 'Invalid selection'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--state', type=Path, default=Path(os.environ.get('XDG_STATE_HOME', str(Path.home() / '.local/state'))) / 'ai-agent-toolkit/projects.json')
    parser.add_argument('--pair-with', choices=PAIR_ORIGINS,
                        help='Allow the selected SeyaliCraft origin to pair with this local companion')
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.token = secrets.token_urlsafe(32)
    server.pair_origin = args.pair_with
    server.pair_token = secrets.token_urlsafe(32) if args.pair_with else None
    server.manager = Manager(args.state)
    print(f'Context Manager: http://127.0.0.1:{server.server_port}', flush=True)
    print(f'Local access code: {server.token}', flush=True)
    if args.pair_with:
        print(f'Pairing code for {args.pair_with}: {server.pair_token}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
