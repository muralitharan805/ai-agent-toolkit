#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
TOOLKIT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd -P)"
MANIFEST_HELPER="${SCRIPT_DIR}/toolkit_manifest.py"
PLUGIN_COMPILER="${SCRIPT_DIR}/plugin_compiler.py"

MODE="workspace"
TARGET_DIR="."
TARGET_TOOL="antigravity"
FORCE=false
CLEAN=false
SYNC_ALL=false
DESCRIBE_GLOBAL=false
EXPORT_MODE=false
EXPORT_SKILLS_MODE="both"
EXPORT_OUT="dist/skills"
EXPORT_PROMPT_OUT="dist/prompts"
EXPORT_COPY=false
EXPORT_SCRIPT="${TOOLKIT_ROOT}/tools/packagers/export-skills/skills/scripts/export_skills.py"
SELECTORS=()
AGGREGATED_RULE_FILES=()
PLUGIN_RULE_FILES=()
INSTRUCTIONS_FILE=""
PLUGIN_INSTRUCTIONS_FILE=""
PLUGIN_INSTRUCTIONS_AGGREGATE=""
PLUGIN_MANIFEST_ROOT=""
START_TAG="<!-- AGENT_TOOLKIT_START -->"
END_TAG="<!-- AGENT_TOOLKIT_END -->"

CONSUMER_ROOTS=("frameworks" "infra" "domains" "shared")

# Tool directory registry.
# Workspace destinations are resolved relative to --target.
# Global destinations are absolute under HOME and are enabled only for tools
# explicitly supported by parse_arguments/setup_scope_paths.
SHARED_WORKSPACE_ROOT=".agents"
CLAUDE_WORKSPACE_ROOT=".claude"
CLAUDE_GLOBAL_ROOT="${CLAUDE_CONFIG_DIR:-${HOME}/.claude}"

ANTIGRAVITY_GLOBAL_ROOT="${HOME}/.gemini"
ANTIGRAVITY_GLOBAL_SKILLS_LEGACY="${HOME}/.gemini/antigravity/skills"
ANTIGRAVITY_GLOBAL_SKILLS="${HOME}/.gemini/config/skills"
ANTIGRAVITY_GLOBAL_WORKFLOWS="${HOME}/.gemini/config/workflows"
ANTIGRAVITY_GLOBAL_GLOBAL_WORKFLOWS="${HOME}/.gemini/config/global_workflows"
ANTIGRAVITY_GLOBAL_PLUGINS="${HOME}/.gemini/config/plugins"
ANTIGRAVITY_GLOBAL_RULES_FILE="${HOME}/.gemini/GEMINI.md"

DEFAULT_GLOBAL_MODULES=(
  "shared/thanglish-mentor-persona"
  "shared/agent-action-guard"
  "shared/clean-code-and-maintainability"
  "shared/code-quality-and-devex"
)

usage() {
  cat <<'EOF'
Usage:
  context.sh -w [selectors...] [--tool antigravity|codex|cursor|claude] [--target <project>] [--force]
  context.sh -g [selectors...] [--tool antigravity|codex|claude] [--force]
  context.sh --describe-global --tool antigravity|codex|claude
  context.sh -w| -g [selectors...] --clean [--force]
  context.sh -e [selectors...] [--tool chatgpt|gemini|both] [--mode zip|prompt|both] [--out dist/skills] [--prompt-out dist/prompts] [-c|--copy]
  context.sh -P, --prompt [selectors...] [--tool chatgpt|gemini|both] [-c|--copy]

Scope:
  -w, --workspace           Sync into a project workspace. Default scope.
  -g, --global              Sync into the selected tool's global context.
  --describe-global         Print global paths and default selectors as JSON without writing files.
  -e, --export, --export-zip Package selectors into ChatGPT/Gemini skill zip files / prompts.
  -P, --prompt              Shortcut to export selectors directly as raw system prompts.

Export options:
      --mode MODE           Export mode: zip, prompt, or both (default: both).
  -c, --copy                Copy generated system prompt directly to system clipboard.
      --prompt-out PATH     Output directory for prompt markdown files (default: dist/prompts).

Tool selection:
  -T, --tool, --tools NAME  antigravity (default), codex, cursor, or claude.
                            Global sync supports antigravity, codex, and claude.
                            Export mode (-e, -P) supports chatgpt, gemini, both, or all.

Targeting:
      --target PATH         Workspace project root. Default: current directory.
      --out PATH            Output directory for exported zip archives (default: dist/skills).

Selectors:
  Pass toolkit paths, shorthand paths, parent directories, or globs.
  Quote globs so this script expands them against the toolkit catalog.

  context.sh -w 'angular/*' --target ~/work/app
  context.sh -w angular/core --tool codex --target ~/work/app
  context.sh -w frameworks/angular --target ~/work/app
  context.sh -w tools/generators/generate-skill --target ~/work/toolkit-dev
  context.sh -w plugins/docker-ops --tool antigravity --target ~/work/app
  context.sh -w plugins/docker-ops --tool claude --target ~/work/app
  context.sh -w plugins/docker-ops --tool codex --target ~/work/app
  context.sh -g shared/security-baseline --tool antigravity
  context.sh -g --tool codex
  context.sh -e shared/thanglish-mentor-persona --tool both
  context.sh -P shared/thanglish-mentor-persona -c
  context.sh -e 'shared/*' --tool chatgpt --mode prompt

Options:
  -a, --all                 Sync all consumer catalog roots (frameworks, infra, domains, shared).
  -p, --preset NAME         angular-spa | nestjs-api | strapi-cms | docker-dev | fullstack-app
      --clean               Remove toolkit-managed context from the selected scope.
      --force               Allow overwrite of unmanaged/modified targets; with --clean,
                            also remove locally modified toolkit-managed targets.
      --force-clean         Alias for --clean --force.
  -h, --help                Show help.
EOF
}

fail() {
  echo "Error: $*" >&2
  exit 1
}

need_value() {
  [[ $# -ge 2 && -n "${2:-}" && "${2:-}" != -* ]] || fail "Option '$1' requires a value."
}

validate_tool() {
  if [[ "$EXPORT_MODE" == true ]]; then
    case "$TARGET_TOOL" in
      chatgpt|gemini|both|all) ;;
      antigravity) TARGET_TOOL="both" ;;
      *) fail "Unsupported export tool '$TARGET_TOOL'. Supported: chatgpt, gemini, both, all" ;;
    esac
    case "$EXPORT_SKILLS_MODE" in
      zip|prompt|both) ;;
      *) fail "Unsupported export mode '$EXPORT_SKILLS_MODE'. Supported: zip, prompt, both" ;;
    esac
    return
  fi
  case "$TARGET_TOOL" in
    antigravity|codex|cursor|claude) ;;
    *) fail "Unsupported tool '$TARGET_TOOL'. Supported: antigravity, codex, cursor, claude" ;;
  esac
}

parse_preset() {
  local preset="$1"
  case "$preset" in
    angular-spa) SELECTORS+=("frameworks/angular" "infra/cloudflare" "shared") ;;
    nestjs-api) SELECTORS+=("frameworks/nestjs" "infra/postgres" "infra/redis" "shared") ;;
    strapi-cms) SELECTORS+=("frameworks/strapi-v5" "infra/postgres" "shared") ;;
    docker-dev) SELECTORS+=("infra/docker" "infra/postgres" "infra/redis" "shared") ;;
    fullstack-app) SELECTORS+=("frameworks/angular" "frameworks/nestjs" "infra/docker" "infra/postgres" "infra/redis" "shared") ;;
    *) fail "Unknown preset '$preset'." ;;
  esac
}

parse_arguments() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      -w|--workspace)
        MODE="workspace"
        shift
        ;;
      -g|--global)
        MODE="global"
        shift
        ;;
      --describe-global)
        MODE="global"
        DESCRIBE_GLOBAL=true
        shift
        ;;
      -e|--export|--export-zip)
        EXPORT_MODE=true
        shift
        ;;
      -P|--prompt)
        EXPORT_MODE=true
        EXPORT_SKILLS_MODE="prompt"
        shift
        ;;
      --mode)
        need_value "$@"
        EXPORT_SKILLS_MODE="$2"
        shift 2
        ;;
      -c|--copy)
        EXPORT_COPY=true
        shift
        ;;
      --prompt-out)
        need_value "$@"
        EXPORT_PROMPT_OUT="$2"
        shift 2
        ;;
      --out)
        need_value "$@"
        EXPORT_OUT="$2"
        shift 2
        ;;
      -T|--tool|--tools)
        need_value "$@"
        TARGET_TOOL="$2"
        shift 2
        ;;
      --target)
        need_value "$@"
        TARGET_DIR="$2"
        shift 2
        ;;
      --force)
        FORCE=true
        shift
        ;;
      --clean)
        CLEAN=true
        shift
        ;;
      --force-clean)
        CLEAN=true
        FORCE=true
        shift
        ;;
      -a|--all)
        SYNC_ALL=true
        shift
        ;;
      -p|--preset)
        need_value "$@"
        parse_preset "$2"
        shift 2
        ;;
      -s|--shared)
        SELECTORS+=("shared")
        shift
        ;;
      -f|--framework|--frameworks)
        if [[ $# -ge 2 && -n "${2:-}" && "${2:-}" != -* ]]; then
          IFS=',' read -ra values <<< "$2"
          for value in "${values[@]}"; do SELECTORS+=("frameworks/${value}"); done
          shift 2
        else
          SELECTORS+=("frameworks")
          shift
        fi
        ;;
      -i|--infra|--infras)
        if [[ $# -ge 2 && -n "${2:-}" && "${2:-}" != -* ]]; then
          IFS=',' read -ra values <<< "$2"
          for value in "${values[@]}"; do SELECTORS+=("infra/${value}"); done
          shift 2
        else
          SELECTORS+=("infra")
          shift
        fi
        ;;
      -d|--domain|--domains)
        if [[ $# -ge 2 && -n "${2:-}" && "${2:-}" != -* ]]; then
          IFS=',' read -ra values <<< "$2"
          for value in "${values[@]}"; do SELECTORS+=("domains/${value}"); done
          shift 2
        else
          SELECTORS+=("domains")
          shift
        fi
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      -*) fail "Unknown option '$1'. Use --help." ;;
      *)
        SELECTORS+=("$1")
        shift
        ;;
    esac
  done

  validate_tool
  if [[ "$EXPORT_MODE" == true ]]; then
    return 0
  fi
  if [[ "$MODE" == "global" && "$TARGET_DIR" != "." ]]; then
    fail "--target is workspace-only. Global destinations are tool-defined."
  fi
  if [[ "$MODE" == "global" && "$TARGET_TOOL" == "cursor" ]]; then
    fail "Global context is supported for antigravity, codex, and claude. Use -w for cursor."
  fi
}

setup_scope_paths() {
  if [[ "$MODE" == "workspace" ]]; then
    python3 "$MANIFEST_HELPER" check-destinations --directory "$TARGET_DIR"
    mkdir -p "$TARGET_DIR"
    local project_root
    project_root="$(cd "$TARGET_DIR" && pwd)"

    case "$TARGET_TOOL" in
      antigravity)
        MANIFEST_ROOT="${project_root}/${SHARED_WORKSPACE_ROOT}"
        TARGET_SKILLS_DIR="${MANIFEST_ROOT}/skills"
        TARGET_RULES_DIR="${MANIFEST_ROOT}/rules"
        TARGET_WORKFLOWS_DIR="${MANIFEST_ROOT}/workflows"
        TARGET_PLUGINS_DIR="${MANIFEST_ROOT}/plugins"
        PLUGIN_MANIFEST_ROOT="$MANIFEST_ROOT"
        ;;
      codex)
        MANIFEST_ROOT="${project_root}/${SHARED_WORKSPACE_ROOT}"
        TARGET_SKILLS_DIR="${MANIFEST_ROOT}/skills"
        TARGET_RULES_DIR=""
        TARGET_WORKFLOWS_DIR=""
        TARGET_PLUGINS_DIR="${project_root}/.codex/plugins"
        PLUGIN_MANIFEST_ROOT="${project_root}/.codex"
        ;;
      cursor)
        MANIFEST_ROOT="${project_root}/${SHARED_WORKSPACE_ROOT}"
        TARGET_SKILLS_DIR="${MANIFEST_ROOT}/skills"
        TARGET_RULES_DIR=""
        TARGET_WORKFLOWS_DIR=""
        TARGET_PLUGINS_DIR=""
        PLUGIN_MANIFEST_ROOT=""
        ;;
      claude)
        MANIFEST_ROOT="${project_root}/${CLAUDE_WORKSPACE_ROOT}"
        TARGET_SKILLS_DIR="${MANIFEST_ROOT}/skills"
        TARGET_RULES_DIR=""
        TARGET_WORKFLOWS_DIR=""
        TARGET_PLUGINS_DIR="${MANIFEST_ROOT}/plugins"
        PLUGIN_MANIFEST_ROOT="$MANIFEST_ROOT"
        PLUGIN_INSTRUCTIONS_FILE="${project_root}/CLAUDE.md"
        PLUGIN_INSTRUCTIONS_AGGREGATE="claude_rules"
        ;;
    esac
    if [[ "$TARGET_TOOL" == "codex" ]]; then
      INSTRUCTIONS_FILE="${project_root}/AGENTS.md"
      INSTRUCTIONS_MANIFEST_ROOT="$MANIFEST_ROOT"
      INSTRUCTIONS_AGGREGATE="agents_rules"
    fi
    SCOPE_LABEL="workspace:${project_root} (${TARGET_TOOL})"
  else
    TARGET_RULES_DIR=""
    case "$TARGET_TOOL" in
      antigravity)
        MANIFEST_ROOT="${ANTIGRAVITY_GLOBAL_ROOT}"
        TARGET_SKILLS_DIR="${ANTIGRAVITY_GLOBAL_SKILLS_LEGACY}"
        MIRROR_SKILLS_DIR="${ANTIGRAVITY_GLOBAL_SKILLS}"
        TARGET_WORKFLOWS_DIR="${ANTIGRAVITY_GLOBAL_WORKFLOWS}"
        TARGET_GLOBAL_WORKFLOWS_DIR="${ANTIGRAVITY_GLOBAL_GLOBAL_WORKFLOWS}"
        TARGET_PLUGINS_DIR="${ANTIGRAVITY_GLOBAL_PLUGINS}"
        PLUGIN_MANIFEST_ROOT="$MANIFEST_ROOT"
        INSTRUCTIONS_FILE="${ANTIGRAVITY_GLOBAL_RULES_FILE}"
        INSTRUCTIONS_MANIFEST_ROOT="$MANIFEST_ROOT"
        INSTRUCTIONS_AGGREGATE="gemini_rules"
        ;;
      codex)
        MANIFEST_ROOT="${HOME}/.agents"
        TARGET_SKILLS_DIR="${MANIFEST_ROOT}/skills"
        TARGET_WORKFLOWS_DIR=""
        INSTRUCTIONS_MANIFEST_ROOT="${CODEX_HOME:-${HOME}/.codex}"
        TARGET_PLUGINS_DIR="${INSTRUCTIONS_MANIFEST_ROOT}/plugins"
        PLUGIN_MANIFEST_ROOT="$INSTRUCTIONS_MANIFEST_ROOT"
        INSTRUCTIONS_FILE="${INSTRUCTIONS_MANIFEST_ROOT}/AGENTS.md"
        INSTRUCTIONS_AGGREGATE="agents_rules"
        ;;
      claude)
        MANIFEST_ROOT="$CLAUDE_GLOBAL_ROOT"
        TARGET_SKILLS_DIR="${MANIFEST_ROOT}/skills"
        TARGET_WORKFLOWS_DIR=""
        TARGET_PLUGINS_DIR="${MANIFEST_ROOT}/plugins"
        PLUGIN_MANIFEST_ROOT="$MANIFEST_ROOT"
        PLUGIN_INSTRUCTIONS_FILE="${MANIFEST_ROOT}/CLAUDE.md"
        PLUGIN_INSTRUCTIONS_AGGREGATE="claude_rules"
        ;;
    esac
    SCOPE_LABEL="global:${INSTRUCTIONS_MANIFEST_ROOT:-$MANIFEST_ROOT} (${TARGET_TOOL})"
  fi

  if [[ "$DESCRIBE_GLOBAL" == true ]]; then
    python3 - "$TARGET_SKILLS_DIR" "${MIRROR_SKILLS_DIR:-}" "$INSTRUCTIONS_FILE" \
      "$MANIFEST_ROOT" "${INSTRUCTIONS_MANIFEST_ROOT:-}" "${TARGET_WORKFLOWS_DIR:-}" \
      "${TARGET_GLOBAL_WORKFLOWS_DIR:-}" "${TARGET_PLUGINS_DIR:-}" "${DEFAULT_GLOBAL_MODULES[@]}" <<'PY'
import json
from pathlib import Path
import sys

skills, mirror, instructions, manifest, aggregate, workflows, global_workflows, plugins = sys.argv[1:9]
files = [str(Path(root) / ".toolkit-manifest.json") for root in (manifest, aggregate) if root]
if instructions:
    files.extend([instructions, instructions + ".bak"])
if Path(instructions).name == "AGENTS.md":
    files.append(str(Path(instructions).with_name("AGENTS.override.md")))
print(json.dumps(dict(
    scopeRoot=aggregate or manifest,
    instructions=instructions or None,
    destinations=[p for p in (skills, mirror, instructions, workflows, global_workflows, plugins) if p],
    trees=[p for p in (skills, mirror, workflows, global_workflows, plugins) if p],
    files=list(dict.fromkeys(files)),
    defaults=sys.argv[9:],
)))
PY
    return
  fi
  local -a check=(python3 "$MANIFEST_HELPER" check-destinations
    --file "$MANIFEST_ROOT/.toolkit-manifest.json")
  local destination
  for destination in "$MANIFEST_ROOT" "$TARGET_SKILLS_DIR" "${TARGET_RULES_DIR:-}" \
    "${TARGET_WORKFLOWS_DIR:-}" "${MIRROR_SKILLS_DIR:-}" \
    "${TARGET_GLOBAL_WORKFLOWS_DIR:-}" "${INSTRUCTIONS_MANIFEST_ROOT:-}"; do
    if [[ -n "$destination" ]]; then
      check+=(--directory "$destination")
    fi
  done
  if [[ "$TARGET_TOOL" == "antigravity" && -n "${TARGET_PLUGINS_DIR:-}" ]]; then
    check+=(--directory "$TARGET_PLUGINS_DIR")
  fi
  if [[ -n "$INSTRUCTIONS_FILE" ]]; then
    check+=(--file "$INSTRUCTIONS_FILE" --file "$INSTRUCTIONS_FILE.bak"
      --file "$INSTRUCTIONS_MANIFEST_ROOT/.toolkit-manifest.json")
  fi
  "${check[@]}"
  mkdir -p "$MANIFEST_ROOT" "$TARGET_SKILLS_DIR"
  [[ -n "${TARGET_RULES_DIR:-}" ]] && mkdir -p "$TARGET_RULES_DIR"
  [[ -n "${TARGET_WORKFLOWS_DIR:-}" ]] && mkdir -p "$TARGET_WORKFLOWS_DIR"
  [[ "$TARGET_TOOL" == "antigravity" && -n "${TARGET_PLUGINS_DIR:-}" ]] && mkdir -p "$TARGET_PLUGINS_DIR"
  [[ -n "${MIRROR_SKILLS_DIR:-}" ]] && mkdir -p "$MIRROR_SKILLS_DIR"
  [[ -n "${TARGET_GLOBAL_WORKFLOWS_DIR:-}" ]] && mkdir -p "$TARGET_GLOBAL_WORKFLOWS_DIR"
  if [[ -n "${INSTRUCTIONS_MANIFEST_ROOT:-}" ]]; then
    mkdir -p "$INSTRUCTIONS_MANIFEST_ROOT"
  fi
}

tool_supports_kind() {
  local kind="$1"
  if [[ "$TARGET_TOOL" == "antigravity" ]]; then
    return 0
  fi
  if [[ "$kind" == "skill" ]]; then
    return 0
  fi
  if [[ "$kind" == "plugin" && ( "$TARGET_TOOL" == "claude" || "$TARGET_TOOL" == "codex" ) ]]; then
    return 0
  fi
  return 1
}

skip_unsupported() {
  local kind="$1"
  local name="$2"
  echo "  [${TARGET_TOOL}] ↪ skipping ${kind} '${name}' (unsupported target type for this tool/scope)."
}

strip_yaml_frontmatter() {
  local file="$1"
  awk '
    BEGIN { in_fm = 0; seen_first = 0 }
    !seen_first {
      if ($0 ~ /^[[:space:]]*$/) next
      seen_first = 1
      if ($0 ~ /^---[[:space:]]*$/) { in_fm = 1; next }
    }
    in_fm {
      if ($0 ~ /^---[[:space:]]*$/) { in_fm = 0 }
      next
    }
    { print }
  ' "$file"
}

manifest_key_for_target() {
  python3 - "$MANIFEST_ROOT" "$1" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1]).expanduser().resolve()
target = Path(sys.argv[2]).expanduser().resolve(strict=False)
print(target.relative_to(root).as_posix())
PY
}

manifest_status() {
  local key="$1" target="$2" source="$3"
  python3 "$MANIFEST_HELPER" status \
    --root "$MANIFEST_ROOT" \
    --key "$key" \
    --target "$target" \
    --source "$source" \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])'
}

manifest_record() {
  local key="$1" target="$2" source="$3" kind="$4"
  python3 "$MANIFEST_HELPER" record \
    --root "$MANIFEST_ROOT" \
    --key "$key" \
    --target "$target" \
    --source "$source" \
    --toolkit-root "$TOOLKIT_ROOT" \
    --kind "$kind" \
    --scope "$MODE" \
    --tool "$TARGET_TOOL" >/dev/null
}

sync_managed_path() {
  local source="$1" target="$2" kind="$3" label="$4"
  local key state
  local path_type="--file"
  [[ ! -d "$source" ]] || path_type="--directory"
  python3 "$MANIFEST_HELPER" check-destinations "$path_type" "$target"
  key="$(manifest_key_for_target "$target")"
  state="$(manifest_status "$key" "$target" "$source")"

  case "$state" in
    missing) echo "  [$label] + $(basename "$target")" ;;
    adoptable)
      manifest_record "$key" "$target" "$source" "$kind"
      echo "  [$label] Adopted existing identical $(basename "$target") without rewriting it."
      return 0
      ;;
    clean) echo "  [$label] ~ updating $(basename "$target")" ;;
    unmanaged)
      if [[ "$FORCE" != true ]]; then
        echo "  [$label] Protected existing unmanaged $(basename "$target"); skipping."
        return 0
      fi
      echo "  [$label] ! force replacing unmanaged $(basename "$target")"
      ;;
    modified)
      if [[ "$FORCE" != true ]]; then
        echo "  [$label] Local modifications detected in $(basename "$target"); skipping."
        return 0
      fi
      echo "  [$label] ! force replacing modified $(basename "$target")"
      ;;
    *) fail "Unknown manifest state '$state' for '$target'." ;;
  esac

  if [[ -d "$source" ]]; then
    rm -rf "$target"
    mkdir -p "$target"
    cp -R "$source/." "$target/"
  else
    mkdir -p "$(dirname "$target")"
    rm -f "$target"
    cp "$source" "$target"
  fi
  manifest_record "$key" "$target" "$source" "$kind"
}

sync_single_skill() {
  local skill_dir="$1"
  local custom_name="${2:-}"
  [[ -d "$skill_dir" ]] || return 0
  tool_supports_kind skill || { skip_unsupported skill "$(basename "$skill_dir")"; return 0; }

  local name="${custom_name:-$(basename "$skill_dir")}" dest
  dest="${TARGET_SKILLS_DIR}/${name}"
  sync_managed_path "$skill_dir" "$dest" skill Skill

  if [[ "$MODE" == "global" && -n "${MIRROR_SKILLS_DIR:-}" ]]; then
    sync_managed_path "$skill_dir" "${MIRROR_SKILLS_DIR}/${name}" skill Skill
  fi
}

append_aggregated_rule() {
  local rule_file="$1"
  local existing
  for existing in "${AGGREGATED_RULE_FILES[@]:-}"; do
    [[ "$existing" == "$rule_file" ]] && return 0
  done
  python3 "$MANIFEST_HELPER" check-rule --toolkit-root "$TOOLKIT_ROOT" --source "$rule_file"
  AGGREGATED_RULE_FILES+=("$rule_file")
}

sync_single_rule() {
  local rule_file="$1"
  [[ -f "$rule_file" ]] || return 0

  if [[ -n "${INSTRUCTIONS_FILE:-}" ]]; then
    append_aggregated_rule "$rule_file"
    return 0
  fi

  if ! tool_supports_kind rule; then
    skip_unsupported rule "$(basename "$rule_file")"
    return 0
  fi
  sync_managed_path "$rule_file" "${TARGET_RULES_DIR}/$(basename "$rule_file")" rule Rule
}

sync_single_workflow() {
  local file="$1"
  [[ -f "$file" ]] || return 0
  if ! tool_supports_kind workflow; then
    skip_unsupported workflow "$(basename "$file")"
    return 0
  fi
  sync_managed_path "$file" "${TARGET_WORKFLOWS_DIR}/$(basename "$file")" workflow Workflow
  if [[ "$MODE" == "global" && -n "${TARGET_GLOBAL_WORKFLOWS_DIR:-}" ]]; then
    sync_managed_path "$file" "${TARGET_GLOBAL_WORKFLOWS_DIR}/$(basename "$file")" workflow Workflow
  fi
}

append_plugin_rule() {
  local rule_file="$1"
  local existing
  for existing in "${PLUGIN_RULE_FILES[@]:-}"; do
    [[ "$existing" == "$rule_file" ]] && return 0
  done
  python3 "$MANIFEST_HELPER" check-rule --toolkit-root "$TOOLKIT_ROOT" --source "$rule_file"
  PLUGIN_RULE_FILES+=("$rule_file")
}

sync_single_plugin() {
  local plugin_dir="$1"
  [[ -d "$plugin_dir" ]] || return 0
  local name
  name="$(basename "$plugin_dir")"
  if ! tool_supports_kind plugin; then
    skip_unsupported plugin "$name"
    return 0
  fi

  local dest="${TARGET_PLUGINS_DIR}/${name}"
  local mroot="${PLUGIN_MANIFEST_ROOT:-$MANIFEST_ROOT}"
  python3 "$MANIFEST_HELPER" check-destinations \
    --directory "$mroot" \
    --directory "$TARGET_PLUGINS_DIR" \
    --file "$mroot/.toolkit-manifest.json" \
    --directory "$dest"
  mkdir -p "$mroot" "$TARGET_PLUGINS_DIR"

  local key state
  key="$(python3 - "$mroot" "$dest" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1]).expanduser().resolve()
target = Path(sys.argv[2]).expanduser().resolve(strict=False)
print(target.relative_to(root).as_posix())
PY
)"
  state="$(python3 "$MANIFEST_HELPER" status \
    --root "$mroot" \
    --key "$key" \
    --target "$dest" \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])')"

  case "$state" in
    missing) echo "  [Plugin:${TARGET_TOOL}] + ${name}" ;;
    clean) echo "  [Plugin:${TARGET_TOOL}] ~ updating ${name}" ;;
    unmanaged)
      if [[ "$FORCE" != true ]]; then
        echo "  [Plugin:${TARGET_TOOL}] Protected existing unmanaged ${name}; skipping."
        return 0
      fi
      echo "  [Plugin:${TARGET_TOOL}] ! force replacing unmanaged ${name}"
      ;;
    modified)
      if [[ "$FORCE" != true ]]; then
        echo "  [Plugin:${TARGET_TOOL}] Local modifications detected in ${name}; skipping."
        return 0
      fi
      echo "  [Plugin:${TARGET_TOOL}] ! force replacing modified ${name}"
      ;;
    *) fail "Unknown manifest state '$state' for plugin '$dest'." ;;
  esac

  local staging compile_json compile_status=0
  staging="$(mktemp -d)"
  compile_json="$(python3 "$PLUGIN_COMPILER" compile \
    --plugin-dir "$plugin_dir" \
    --toolkit-root "$TOOLKIT_ROOT" \
    --tool "$TARGET_TOOL" \
    --output-dir "$staging")" || compile_status=$?
  if [[ "$compile_status" -ne 0 ]]; then
    rm -rf "$staging"
    fail "Failed to compile plugin '${name}' for '${TARGET_TOOL}'."
  fi

  rm -rf "$dest"
  mkdir -p "$dest"
  cp -R "$staging/." "$dest/"
  rm -rf "$staging"

  python3 "$MANIFEST_HELPER" record \
    --root "$mroot" \
    --key "$key" \
    --target "$dest" \
    --source "$plugin_dir" \
    --toolkit-root "$TOOLKIT_ROOT" \
    --kind plugin \
    --scope "$MODE" \
    --tool "$TARGET_TOOL" >/dev/null

  local hint rule_path
  hint="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["activation_hint"])' "$compile_json")"
  hint="${hint//<emitted-path>/$dest}"
  echo "  [Plugin:${TARGET_TOOL}] ℹ ${hint}"

  if [[ "$TARGET_TOOL" == "codex" || "$TARGET_TOOL" == "claude" ]]; then
    while IFS= read -r rule_path; do
      [[ -n "$rule_path" ]] || continue
      if [[ "$TARGET_TOOL" == "codex" ]]; then
        append_aggregated_rule "$rule_path"
      else
        append_plugin_rule "$rule_path"
      fi
    done < <(python3 -c 'import json,sys; [print(r) for r in json.loads(sys.argv[1]).get("rules", [])]' "$compile_json")
  fi
}

is_module_dir() {
  local dir="$1"
  [[ -d "$dir/skills" || -d "$dir/rules" || -d "$dir/workflows" || -d "$dir/plugins" ]]
}

sync_module_dir() {
  local module_dir="$1"
  local module_name
  module_name="$(basename "$module_dir")"
  echo "Module: ${module_dir#"$TOOLKIT_ROOT"/}"

  local r
  if [[ -n "$INSTRUCTIONS_FILE" && -d "$module_dir/rules" ]]; then
    for r in "$module_dir"/rules/*.md; do [[ -f "$r" ]] && append_aggregated_rule "$r"; done
  fi

  if [[ -f "$module_dir/skills/SKILL.md" ]]; then
    sync_single_skill "$module_dir/skills" "$module_name"
  elif [[ -d "$module_dir/skills" ]]; then
    local s
    for s in "$module_dir"/skills/*; do
      [[ -d "$s" ]] && sync_single_skill "$s"
    done
  fi

  if [[ -z "$INSTRUCTIONS_FILE" && -d "$module_dir/rules" ]]; then
    for r in "$module_dir"/rules/*.md; do [[ -f "$r" ]] && sync_single_rule "$r"; done
  fi

  if [[ -d "$module_dir/workflows" ]]; then
    local w
    for w in "$module_dir"/workflows/*.md; do [[ -f "$w" ]] && sync_single_workflow "$w"; done
  fi

  if [[ -d "$module_dir/plugins" ]]; then
    local p
    for p in "$module_dir"/plugins/*; do [[ -d "$p" ]] && sync_single_plugin "$p"; done
  fi
}

dispatch_path() {
  local path="$1"
  if [[ -f "$path" ]]; then
    case "$(basename "$(dirname "$path")")" in
      rules) sync_single_rule "$path" ;;
      workflows) sync_single_workflow "$path" ;;
      skills)
        local skill_parent
        skill_parent="$(dirname "$path")"
        if [[ "$(basename "$skill_parent")" == "skills" ]]; then
          sync_single_skill "$skill_parent" "$(basename "$(dirname "$skill_parent")")"
        else
          sync_single_skill "$skill_parent"
        fi
        ;;
      *)
        if [[ "$(basename "$path")" == "SKILL.md" ]]; then
          sync_single_skill "$(dirname "$path")"
        else
          echo "Warning: unrecognized file '$path'; skipped."
        fi
        ;;
    esac
    return
  fi

  [[ -d "$path" ]] || { echo "Warning: '$path' does not exist; skipped."; return; }

  if [[ -f "$path/plugin.json" ]]; then
    sync_single_plugin "$path"
    return
  fi
  if [[ -f "$path/SKILL.md" ]]; then
    if [[ "$(basename "$path")" == "skills" ]]; then
      sync_single_skill "$path" "$(basename "$(dirname "$path")")"
    else
      sync_single_skill "$path"
    fi
    return
  fi
  if is_module_dir "$path"; then
    sync_module_dir "$path"
    return
  fi

  if [[ -d "$path" && "$(basename "$path")" == "plugins" ]]; then
    local p_entry found_p=0
    for p_entry in "$path"/*; do
      if [[ -d "$p_entry" && -f "$p_entry/plugin.json" ]]; then
        sync_single_plugin "$p_entry"
        found_p=1
      fi
    done
    if [[ "$found_p" -eq 1 ]]; then
      return
    fi
  fi

  local module found=0
  while IFS= read -r module; do
    [[ -n "$module" ]] || continue
    sync_module_dir "$module"
    found=1
  done < <(
    find "$path" \
      -type d \( -name .git -o -name .agents -o -name .claude -o -name node_modules -o -name examples -o -name evals -o -name references -o -name assets -o -name scripts \) -prune -o \
      -type d \( -name skills -o -name rules -o -name workflows -o -name plugins \) -print 2>/dev/null \
      | sed 's|/[^/]*$||' | sort -u
  )
  [[ "$found" -eq 1 ]] || echo "Warning: no context modules found under '$path'."
}

contains_glob() {
  [[ "$1" == *'*'* || "$1" == *'?'* || "$1" == *'['* ]]
}

emit_pattern_matches() {
  local pattern="$1"
  compgen -G "$pattern" 2>/dev/null || true
}

resolve_selector() {
  local selector="${1%/}"
  local -a candidates=()
  local candidate root

  if [[ -e "$selector" ]]; then
    if [[ -d "$selector" ]]; then
      (cd "$selector" && pwd)
    else
      echo "$(cd "$(dirname "$selector")" && pwd)/$(basename "$selector")"
    fi
    return 0
  fi

  while IFS= read -r candidate; do
    [[ -e "$candidate" ]] && candidates+=("$candidate")
  done < <(emit_pattern_matches "$TOOLKIT_ROOT/$selector")

  if [[ "${#candidates[@]}" -eq 0 ]]; then
    for root in "${CONSUMER_ROOTS[@]}" tools plugins; do
      while IFS= read -r candidate; do
        [[ -e "$candidate" ]] && candidates+=("$candidate")
      done < <(emit_pattern_matches "$TOOLKIT_ROOT/$root/$selector")
    done
  fi

  if [[ "${#candidates[@]}" -eq 0 ]] && ! contains_glob "$selector"; then
    while IFS= read -r candidate; do
      [[ -e "$candidate" ]] && candidates+=("$candidate")
    done < <(find "$TOOLKIT_ROOT" -mindepth 1 -maxdepth 4 -name "$selector" \
      ! -path '*/.git/*' ! -path '*/.agents/*' ! -path '*/.claude/*' 2>/dev/null | sort)
  fi

  if [[ "${#candidates[@]}" -eq 0 ]]; then
    return 1
  fi

  printf '%s\n' "${candidates[@]}" | awk '!seen[$0]++'
}

sync_selectors() {
  local selector resolved matched
  for selector in "$@"; do
    matched=0
    while IFS= read -r resolved; do
      [[ -n "$resolved" ]] || continue
      matched=1
      dispatch_path "$resolved"
    done < <(resolve_selector "$selector" || true)
    [[ "$matched" -eq 1 ]] || echo "Warning: selector '$selector' matched nothing."
  done
}

sync_all_consumer_context() {
  local root
  for root in "${CONSUMER_ROOTS[@]}"; do
    [[ -d "$TOOLKIT_ROOT/$root" ]] && dispatch_path "$TOOLKIT_ROOT/$root"
  done
}

register_aggregated_rules_to() {
  local mroot="$1" agg_name="$2"
  shift 2
  [[ $# -gt 0 ]] || return 0

  local -a cmd=(
    python3 "$MANIFEST_HELPER" aggregate-add
    --root "$mroot"
    --name "$agg_name"
    --toolkit-root "$TOOLKIT_ROOT"
    --validate-rules
  )
  local rule_file
  for rule_file in "$@"; do
    cmd+=(--source "$rule_file")
  done
  "${cmd[@]}" >/dev/null
}

register_aggregated_rules() {
  if [[ -n "${INSTRUCTIONS_FILE:-}" && "${#AGGREGATED_RULE_FILES[@]}" -gt 0 ]]; then
    register_aggregated_rules_to "$INSTRUCTIONS_MANIFEST_ROOT" "$INSTRUCTIONS_AGGREGATE" "${AGGREGATED_RULE_FILES[@]}"
  fi
  if [[ -n "${PLUGIN_INSTRUCTIONS_FILE:-}" && "${#PLUGIN_RULE_FILES[@]}" -gt 0 ]]; then
    python3 "$MANIFEST_HELPER" check-destinations \
      --file "$PLUGIN_INSTRUCTIONS_FILE" --file "$PLUGIN_INSTRUCTIONS_FILE.bak"
    register_aggregated_rules_to "$MANIFEST_ROOT" "$PLUGIN_INSTRUCTIONS_AGGREGATE" "${PLUGIN_RULE_FILES[@]}"
  fi
}

registered_rule_sources() {
  local mroot="${1:-$INSTRUCTIONS_MANIFEST_ROOT}"
  local agg_name="${2:-$INSTRUCTIONS_AGGREGATE}"
  python3 "$MANIFEST_HELPER" aggregate-list \
    --root "$mroot" \
    --toolkit-root "$TOOLKIT_ROOT" \
    --name "$agg_name" \
    | python3 -c 'import json,sys; [print(x) for x in json.load(sys.stdin)["sources"]]'
}

render_instructions_target() {
  local target_file="$1" mroot="$2" agg_name="$3" mode="${4:-write}"
  [[ -n "$target_file" ]] || return 0

  local sources temp=""
  if [[ "$mode" != "clear-check" ]]; then
    sources="$(registered_rule_sources "$mroot" "$agg_name")" || return
  fi
  if [[ "$mode" == "write" ]]; then
    temp="$(mktemp)"
  else
    sources=""
  fi

  local source
  while IFS= read -r source; do
    [[ -n "$source" ]] || continue
    if [[ -f "$source" ]]; then
      strip_yaml_frontmatter "$source" >> "$temp"
      printf '\n\n' >> "$temp"
    else
      echo "  [Rule] ! source missing: $source"
    fi
  done <<< "${sources:-}"

  local render_status=0
  python3 - "$target_file" "$temp" "$START_TAG" "$END_TAG" "$mode" <<'PY' || render_status=$?
from pathlib import Path
import os
import secrets
import stat
import sys

path = Path(sys.argv[1]).absolute()
start, end = sys.argv[3], sys.argv[4]
flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
parent_fd = os.open(path.anchor, flags)
for part in path.parent.parts[1:]:
    next_fd = os.open(part, flags, dir_fd=parent_fd)
    os.close(parent_fd)
    parent_fd = next_fd

def read_instructions(name):
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
    except FileNotFoundError:
        return "", 0o644
    with os.fdopen(fd, "rb") as handle:
        mode = os.fstat(handle.fileno()).st_mode
        if not stat.S_ISREG(mode):
            raise ValueError(f"Expected regular instruction file: {name}")
        return handle.read().decode("utf-8"), stat.S_IMODE(mode)

def atomic_write(name, content, mode):
    temporary = ".toolkit-instructions-" + secrets.token_hex(16)
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode, dir_fd=parent_fd)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content.encode("utf-8"))
        os.replace(temporary, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
    finally:
        try:
            os.unlink(temporary, dir_fd=parent_fd)
        except FileNotFoundError:
            pass

existing, mode = read_instructions(path.name)
lines = existing.splitlines(keepends=True)
starts = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == start]
ends = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == end]
if (starts or ends) and (len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]):
    sys.exit(f"Invalid toolkit block markers in {path}.")
if sys.argv[5] != "write":
    sys.exit(0)

buffer = Path(sys.argv[2]).read_text(encoding="utf-8").strip()
block = f"{start}\n\n{buffer}\n\n{end}\n" if buffer else ""

if starts:
    updated = "".join(lines[:starts[0]]) + block + "".join(lines[ends[0] + 1:])
elif block:
    separator = "\n" if existing and not existing.endswith("\n") else ""
    updated = existing + separator + block
else:
    updated = existing

if updated != existing:
    if existing:
        atomic_write(path.name + ".bak", existing, 0o600)
    atomic_write(path.name, updated, mode)

if path.name == "GEMINI.md" and len(updated.encode("utf-8")) > 24000:
    print(f"  [Warning] {path.name} exceeds Antigravity's 24,000-byte per-file limit and will be truncated.", file=sys.stderr)
if path.name == "AGENTS.md" and len(updated.encode("utf-8")) > 32768:
    print(f"  [Warning] {path.name} exceeds Codex's default 32 KiB instruction budget.", file=sys.stderr)
if path.name == "AGENTS.md":
    override = path.with_name("AGENTS.override.md")
    if override.is_file() and override.stat().st_size:
        print(f"  [Warning] Codex prioritizes {override} over {path.name}.", file=sys.stderr)

PY

  [[ -z "$temp" ]] || rm -f "$temp"
  [[ "$render_status" -eq 0 ]] || return "$render_status"
  if [[ "$mode" == "write" ]]; then
    echo "Instructions: reconciled toolkit block in $target_file"
  fi
}

render_instructions() {
  local mode="${1:-write}"
  if [[ -n "${INSTRUCTIONS_FILE:-}" ]]; then
    render_instructions_target "$INSTRUCTIONS_FILE" "$INSTRUCTIONS_MANIFEST_ROOT" "$INSTRUCTIONS_AGGREGATE" "$mode"
  fi
  if [[ -n "${PLUGIN_INSTRUCTIONS_FILE:-}" ]]; then
    if [[ "$mode" != "write" || -f "$PLUGIN_INSTRUCTIONS_FILE" || -n "$(registered_rule_sources "$MANIFEST_ROOT" "$PLUGIN_INSTRUCTIONS_AGGREGATE")" ]]; then
      python3 "$MANIFEST_HELPER" check-destinations \
        --file "$PLUGIN_INSTRUCTIONS_FILE" --file "$PLUGIN_INSTRUCTIONS_FILE.bak"
      render_instructions_target "$PLUGIN_INSTRUCTIONS_FILE" "$MANIFEST_ROOT" "$PLUGIN_INSTRUCTIONS_AGGREGATE" "$mode"
    fi
  fi
}


normalized_source_prefix() {
  local source="$1"
  python3 - "$TOOLKIT_ROOT" "$source" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1]).resolve()
source = Path(sys.argv[2]).resolve()
try:
    print(source.relative_to(root).as_posix())
except ValueError:
    print(str(source))
PY
}

run_cleanup() {
  local -a prefixes=()
  local selector resolved matches

  if [[ "${#SELECTORS[@]}" -gt 0 ]]; then
    for selector in "${SELECTORS[@]}"; do
      matches="$(resolve_selector "$selector")" || fail "No context matches '$selector'; cleanup canceled."
      while IFS= read -r resolved; do
        [[ -n "$resolved" ]] && prefixes+=("$(normalized_source_prefix "$resolved")")
      done <<< "$matches"
    done
  fi

  local -a cmd=(python3 "$MANIFEST_HELPER" clean --root "$MANIFEST_ROOT")
  [[ "$FORCE" == true ]] && cmd+=(--force)
  if [[ "$MODE" == "workspace" || "$TARGET_TOOL" != "antigravity" ]]; then
    # Release only this tool's claim, including when .agents is shared.
    cmd+=(--tool "$TARGET_TOOL")
    if [[ "$TARGET_TOOL" != "antigravity" ]]; then
      cmd+=(--kind skill)
      if [[ "$TARGET_TOOL" == "claude" ]]; then
        cmd+=(--kind plugin)
      fi
    fi
  fi
  local prefix
  for prefix in "${prefixes[@]}"; do cmd+=(--source-prefix "$prefix"); done

  local output
  output="$("${cmd[@]}")"
  python3 - "$output" <<'PY'
import json, sys
r = json.loads(sys.argv[1])
for key in r["removed"]:
    print(f"  [Clean] - {key}")
for key in r["missing"]:
    print(f"  [Clean] = forgot missing {key}")
for key in r["modified"]:
    print(f"  [Clean] ! preserved locally modified {key}")
for key in r["released"]:
    print(f"  [Clean] = released {key}; retained for other tool owners")
print(f"Cleanup complete. Remaining managed entries: {r['remaining']}")
PY

  if [[ -n "${PLUGIN_MANIFEST_ROOT:-}" && "$PLUGIN_MANIFEST_ROOT" != "$MANIFEST_ROOT" && -f "${PLUGIN_MANIFEST_ROOT}/.toolkit-manifest.json" ]]; then
    local -a pcmd=(python3 "$MANIFEST_HELPER" clean --root "$PLUGIN_MANIFEST_ROOT" --tool "$TARGET_TOOL" --kind plugin)
    [[ "$FORCE" == true ]] && pcmd+=(--force)
    for prefix in "${prefixes[@]}"; do pcmd+=(--source-prefix "$prefix"); done
    local poutput
    poutput="$("${pcmd[@]}")"
    python3 - "$poutput" <<'PY'
import json, sys
r = json.loads(sys.argv[1])
for key in r["removed"]:
    print(f"  [Clean:Plugin] - {key}")
for key in r["modified"]:
    print(f"  [Clean:Plugin] ! preserved locally modified {key}")
PY
  fi

  if [[ -n "${INSTRUCTIONS_FILE:-}" ]]; then
    local -a aggregate_cmd=(
      python3 "$MANIFEST_HELPER" aggregate-remove
      --root "$INSTRUCTIONS_MANIFEST_ROOT"
      --name "$INSTRUCTIONS_AGGREGATE"
    )
    for prefix in "${prefixes[@]}"; do
      aggregate_cmd+=(--source-prefix "$prefix")
    done
    "${aggregate_cmd[@]}" >/dev/null
  fi
  if [[ -n "${PLUGIN_INSTRUCTIONS_FILE:-}" ]]; then
    local -a pagg_cmd=(
      python3 "$MANIFEST_HELPER" aggregate-remove
      --root "$MANIFEST_ROOT"
      --name "$PLUGIN_INSTRUCTIONS_AGGREGATE"
    )
    for prefix in "${prefixes[@]}"; do
      pagg_cmd+=(--source-prefix "$prefix")
    done
    "${pagg_cmd[@]}" >/dev/null
  fi
  if [[ -n "${INSTRUCTIONS_FILE:-}" || -n "${PLUGIN_INSTRUCTIONS_FILE:-}" ]]; then
    render_instructions
  fi
}

main() {
  parse_arguments "$@"

  if [[ "$EXPORT_MODE" == true ]]; then
    local -a export_args=()
    if [[ "${#SELECTORS[@]}" -gt 0 ]]; then
      export_args+=("${SELECTORS[@]}")
    elif [[ "$SYNC_ALL" == true ]]; then
      export_args+=("shared/*" "frameworks/*" "infra/*" "domains/*")
    else
      export_args+=("shared/*")
    fi
    local -a export_cmd=(
      python3 "$EXPORT_SCRIPT" "${export_args[@]}"
      --tool "$TARGET_TOOL"
      --mode "$EXPORT_SKILLS_MODE"
      --out "$EXPORT_OUT"
      --prompt-out "$EXPORT_PROMPT_OUT"
    )
    if [[ "$EXPORT_COPY" == true ]]; then
      export_cmd+=(--copy)
    fi
    "${export_cmd[@]}"
    exit 0
  fi

  setup_scope_paths
  if [[ "$DESCRIBE_GLOBAL" == true ]]; then
    return
  fi
  if [[ "$CLEAN" == true && "${#SELECTORS[@]}" -eq 0 ]]; then
    render_instructions clear-check
  else
    render_instructions check
  fi

  echo "AI Agent Toolkit Context"
  echo "Scope : $SCOPE_LABEL"
  echo "Mode  : $([[ "$CLEAN" == true ]] && echo clean || echo sync)"

  if [[ "$CLEAN" == true ]]; then
    run_cleanup
    exit 0
  fi

  if [[ "$SYNC_ALL" == true ]]; then
    sync_all_consumer_context
  elif [[ "${#SELECTORS[@]}" -gt 0 ]]; then
    sync_selectors "${SELECTORS[@]}"
  elif [[ "$MODE" == "global" ]]; then
    sync_selectors "${DEFAULT_GLOBAL_MODULES[@]}"
  else
    sync_selectors shared
  fi

  register_aggregated_rules
  render_instructions
  echo "Context sync complete."
}

main "$@"
