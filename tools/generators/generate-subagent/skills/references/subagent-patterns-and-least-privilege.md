# Custom Subagent Patterns & Least-Privilege Allowlists

| Role Archetype | Recommended `tools:` Allowlist | `inheritMcp` | `commandExecutionPolicy` |
| :--- | :--- | :--- | :--- |
| **Read-Only Security / PR / Docker Auditor** | `["read_file", "send_message"]` | `false` | `sandbox` |
| **Read-Only Research Analyst** | `["read_file", "search_web", "send_message"]` | `false` | `sandbox` |
| **Scoped Test / Verifier** | `["read_file", "run_command", "send_message"]` | `false` | `sandbox` |
| **Scoped Builder / Fixer** | `["read_file", "edit_file", "write_file", "run_command", "send_message"]` | `false` | `sandbox` |

Always prefer the smallest toolset that accomplishes the delegated task. Set `mainAgent: false` and `subagent: true` for specialized helper agents invoked via delegation.
