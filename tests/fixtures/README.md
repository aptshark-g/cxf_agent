# Frozen parser baseline

`agent_llm_legacy_20261113.c` is the exact E66 pre-migration source, SHA-256
`54ff43400142e5f3698beac6229b0326d4f347f176a750b9364e82ce438dc23c`.
It is only an immutable benchmark fixture. Default make/native builds never link
it and no production failure path falls back to it. Do not apply new fixes here;
the maintained response parser is `tests/agent_json.c`.
# E69 numeric HTTP candidate

`agent_http_numeric_20261113.c` is the frozen E69 candidate, not linked by default.
Its provider median improved 0.264ms but full CLI median regressed 0.239ms
(20/36 slower); keep the negative result and use `build_cli_latency.py --numeric`
for explicit experimental rebuilds. Do not evolve this snapshot as a second
production transport. Default `tests/agent_http.c` remains byte-identical to E68.

