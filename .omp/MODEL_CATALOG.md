# OMP Model Catalog

This file is the repository-level reference for model identifiers that may be used in OMP routing.

Responsibilities are intentionally separated:

- `.omp/MODEL_CATALOG.md` — provider/model inventory and selection notes.
- `.omp/config.yml` — runtime source of truth for active role routing, advisor routing, and fallback chains.
- `.omp/WATCHDOG.yml` — advisor behavior/policy when present; it should not become the primary model-routing source.

Before changing `.omp/config.yml`, resolve the target model here and verify it is still exposed by the active provider with `omp models`.

> Last provider/reference review: 2026-10-27 (public OMP/OpenCode references; local authenticated provider inventory not verified).
>
> Provider catalogs can change independently of this repository. Runtime discovery wins over this snapshot when they disagree.

## Selector format

OMP selectors use:

```text
<omp-provider>/<provider-model-id>:<effort>
```

Examples:

```text
anthropic/claude-opus-5-5:high
openai-codex/gpt-6-sol:medium
commandcode/deepseek/deepseek-v4-pro
```

Reasoning effort is not part of the base model ID. Only append an effort that the active OMP provider exposes for that model.


### Current direct-provider generation baseline

The latest direct-provider generation baseline recognized by this repository is:

- Claude Opus tier: `anthropic/claude-opus-5-5`
- Claude Sonnet tier: `anthropic/claude-sonnet-5-5`
- OpenAI high-reasoning Astra tier: `openai-codex/gpt-6-astra` (discovered Codex SKU; not yet repo-approved for routing)
- OpenAI Sol tier: `openai-codex/gpt-6-sol`
- OpenAI Luna tier: `openai-codex/gpt-6-luna`
- OpenAI Terra tier: `openai-codex/gpt-6.1-terra` (replaces GPT-5.6 Terra in approved repository routing as of 2026-10-27).

`claude-sonnet-5-5` is the latest Sonnet generation announced by Anthropic on 2026-09-28. It supersedes Sonnet 5 for same-tier evaluation, but active OMP routing remains whatever is explicitly configured in `.omp/config.yml` until a routing change is approved and the selector is confirmed with `omp models`.

These are direct-provider reference choices. Do not infer that an extension-backed provider such as `commandcode` exposes the same generation solely because the direct provider does; verify that provider independently before changing its selectors.

---

## Provider: `anthropic`

Direct Anthropic models currently approved by this repository.

| Model | OMP selector base | Repo-approved efforts | Preferred use | Current status |
| --- | --- | --- | --- | --- |
| Claude Opus 5.5 | `anthropic/claude-opus-5-5` | `medium`, `high` | orchestration, requirement analysis, planning, independent review | approved |
| Claude Sonnet 5.5 | `anthropic/claude-sonnet-5-5` | runtime-verify | implementation, bounded engineering execution, UI/UX design, fast iterative coding | latest Sonnet; verify selector/effort with `omp models` |
| Claude Haiku 5.5 | `anthropic/claude-haiku-5-5` | runtime-verify | fast low-cost subagents, classification, bounded execution | candidate only; direct Anthropic selector not confirmed from inspected OMP runtime evidence |
| Claude Sonnet 5 | `anthropic/claude-sonnet-5` | `medium`, `high` | existing implementation/design/fallback routes | approved legacy generation |
| Claude Sonnet 4.6 | `anthropic/claude-sonnet-4-6` | `high` | test fallback, verification-oriented execution | approved fallback |

### Haiku 5.5 discovery note (2026-10-20)

OMP has publicly documented `claude-haiku-5-5` for OpenCode Go and Zen gateways; this does **not** establish that an identical `anthropic/claude-haiku-5-5` selector is discoverable for a direct Anthropic account. It is recorded here only as a direct-provider candidate pending `omp models anthropic` verification. Do not copy OpenCode gateway transport settings or credentials into direct Anthropic configuration.

Evidence: https://github.com/can1357/oh-my-pi/issues/15243 .

### Sonnet 5.5 adoption note

Anthropic positions Claude Sonnet 5.5 as the direct successor to Sonnet 5, with materially higher agentic/coding performance, 30%+ faster generation, and the same published token pricing as Sonnet 5. For this repository, prefer Sonnet 5.5 when evaluating a same-tier replacement for existing Sonnet 5 routes.

Do not silently rewrite active routing from this catalog. First verify `anthropic/claude-sonnet-5-5` and its supported effort levels with `omp models`, then update `.omp/config.yml` in a separate approved routing change.

### Current routing notes

| Role/use | Selector |
| --- | --- |
| Main/default | `anthropic/claude-opus-5-5:high` |
| Analyze | `anthropic/claude-opus-5-5:medium` |
| Plan | `anthropic/claude-opus-5-5:high` |
| Implement fallback | `anthropic/claude-sonnet-5:medium` |
| Test fallback #1 | `anthropic/claude-sonnet-4-6:high` |
| Design | `anthropic/claude-sonnet-5:high` |
| Default fallback | `anthropic/claude-sonnet-5:high` |
| Review/advisor fallback | `anthropic/claude-opus-5-5:medium` |
| Thinker fallback #2 | `anthropic/claude-opus-5-5:medium` |

---

## Provider: `openai-codex`

Direct OpenAI Codex models currently approved by this repository.

| Model | OMP selector base | Repo-approved efforts | Preferred use | Current status |
| --- | --- | --- | --- | --- |
| GPT-6 Astra | `openai-codex/gpt-6-astra` | runtime-verify | demanding orchestration, deep reasoning, long-context architecture work | OMP Codex backend observed; candidate for repo approval |
| GPT-6 Sol | `openai-codex/gpt-6-sol` | `medium`, `high` | advisor, technical reasoning, architecture challenge, code review | approved |
| GPT-6.1 Terra | `openai-codex/gpt-6.1-terra` | `medium` (repo routing); other efforts runtime-verify | exploration, scoped code fixes, computer use, testing and implementation fallback | approved route; verify Codex OMP availability |
| GPT-5.6 Terra | `openai-codex/gpt-5.6-terra` | `high` (historical) | prior exploration and testing baseline | legacy; retained for rollback reference |
| GPT-6 Luna | `openai-codex/gpt-6-luna` | `max` | lower-cost fallback for bounded execution | approved fallback |

### New-generation Codex discovery notes (updated 2026-10-27)

- OpenAI released GPT-6.1 Terra on 2026-10-26 (model ID `gpt-6.1-terra`); `medium` effort is supported by the OpenAI API. OpenAI documents it as available in Codex, but this repository cannot independently query the user's installed OMP Codex registry. Source: https://developers.openai.com/api/docs/models/gpt-6.1-terra and https://developers.openai.com/api/docs/changelog .
- `gpt-6-astra`, `gpt-6-sol`, and `gpt-6-luna` have been observed on the authenticated Codex backend in OMP reports. Availability still depends on the installed OMP version and subscription account.
- OMP 18.2.10 fixed a Codex discovery client-version issue that previously hid Sol/Luna on some installations; refresh the model cache when a known SKU is absent.
- `gpt-6.1-sol` is documented through an OpenCode-specific route, **not verified as an `openai-codex` selector**. Do not invent or adopt `openai-codex/gpt-6.1-sol` without an actual `omp models openai-codex` result.
- The Codex subscription backend may report a different context ceiling from the direct OpenAI API even for similarly named models. Do not copy API context limits into this table.
- Check `omp models refresh` then `omp models openai-codex`; validate effort with the installed OMP model picker before assigning roles.

Evidence: https://github.com/can1357/oh-my-pi/issues/12884 , https://github.com/can1357/oh-my-pi/issues/13257 , https://github.com/can1357/oh-my-pi/issues/10920 .

### Current routing notes

| Role/use | Selector |
| --- | --- |
| Default advisor | `openai-codex/gpt-6-sol:medium` |
| Thinker primary | `openai-codex/gpt-6-sol:medium` |
| Explore | `openai-codex/gpt-6.1-terra:medium` |
| Test fallback | `openai-codex/gpt-6.1-terra:medium` |
| Review | `openai-codex/gpt-6-sol:medium` |
| Planner fallback/advisor candidate | `openai-codex/gpt-6-sol:high` |
| Execution fallback | `openai-codex/gpt-6.1-terra:medium` |
| Low-cost execution fallback | `openai-codex/gpt-6-luna:max` |

---

## Provider: `commandcode`

Command Code is an extension-backed OMP provider. Use the provider-qualified form:

```text
commandcode/<command-code-model-id>
```

Example:

```text
commandcode/deepseek/deepseek-v4-pro
```

The provider refreshes its model inventory from the Command Code model API. Because availability and supported reasoning efforts can change, **do not copy an effort suffix from another provider**. Run `omp models` and use the exact selector/effort exposed by the installed Command Code provider.

Official model catalog:

- https://commandcode.ai/docs/reference/cli/models
- https://commandcode.ai/docs/provider

OMP provider integration reference:

- https://github.com/patlux/pi-commandcode-provider

### Recommended / approved for `self_agents`

Use this table first when selecting a Command Code model for `.omp/config.yml`.

These entries are intentionally narrower than the full upstream inventory. They represent the models currently considered relevant to this repository's coding-agent architecture. They are **not active runtime routing** until referenced from `.omp/config.yml`.

| Status | Model | OMP selector base | Approved effort | Preferred role/use | Selection note |
| --- | --- | --- | --- | --- | --- |
| recommended | DeepSeek V4 Pro | `commandcode/deepseek/deepseek-v4-pro` | `high` | tester advisor, reasoning advisor | primary deep-reasoning guard for verification sessions and an independent reasoning option |
| recommended | DeepSeek V4 Flash | `commandcode/deepseek/deepseek-v4-flash` | runtime-discovered | explorer, tester, execution fallback | fast reasoning/execution profile suitable for high-frequency subagents |
| recommended | DeepSeek V4.1 Flash | `commandcode/deepseek/deepseek-v4.1-flash` | `high`, `max` | tester primary, explore fallback, execution | `max` for testing primary sessions; `high` for cross-provider exploration fallback; pair tester sessions with DeepSeek V4 Pro:high advisor |
| recommended | GLM-5.3 | `commandcode/zai-org/GLM-5.3` | runtime-discovered | implementation fallback, review fallback | coding-focused high-capability candidate |
| recommended | GLM-5.3 Flash | `commandcode/z-ai/glm-5.3-flash` | `high` | implementer primary, explorer, low-cost execution | primary implementation executor at high effort; fast lower-cost coding profile |
| recommended | GLM-5.2 | `commandcode/zai-org/GLM-5.2` | `high` | implementer advisor, long-horizon coding/reasoning | active side advisor for `implementer`; also a mature long-horizon coding/reasoning alternative |
| recommended | Qwen 3.8 Max 0902 | `commandcode/Qwen/Qwen3.8-Max-0902` | `medium` | thinker fallback, long-horizon implementation, exploration | cross-provider thinker fallback at medium effort; also a stronger coding/tool-use candidate for larger tasks |
| recommended | Qwen 3.8 Max | `commandcode/Qwen/Qwen3.8-Max` | runtime-discovered | implementation, exploration | autonomous long-horizon coding candidate without the version-pinned 0902 variant |
| recommended | Qwen 3.8 Flash | `commandcode/Qwen/Qwen3.8-Flash` | runtime-discovered | low-cost exploration/execution | inexpensive high-frequency agent candidate |
| recommended | Kimi K2.7 Code | `commandcode/moonshotai/Kimi-K2.7-Code` | runtime-discovered | long-horizon implementation, codebase exploration | coding-specialized Kimi candidate for sustained repository work |
| candidate | Kimi K3 | `commandcode/moonshotai/Kimi-K3` | runtime-discovered | long-context exploration, implementation | useful when long-context repository work dominates |
| candidate | MiniMax M3 | `commandcode/MiniMaxAI/MiniMax-M3` | runtime-discovered | implementation fallback | alternative end-to-end software-engineering model |

### Selection priority

When several Command Code models can satisfy the same role, prefer this order of consideration:

| Workload | Preferred candidates |
| --- | --- |
| Thinker / independent solution review | GPT-6 Sol:medium → Qwen 3.8 Max 0902:medium → Claude Opus 5.5:medium |
| Implementation session | GLM-5.3 Flash:high primary + GLM-5.2:high advisor |
| Testing / verification session | DeepSeek V4.1 Flash:max primary + DeepSeek V4 Pro:high advisor |
| Independent advisor / reasoning | DeepSeek V4 Pro → GLM-5.3 → GLM-5.2 |
| Alternative implementation executor | GLM-5.3 → Qwen 3.8 Max 0902 → Kimi K2.7 Code → Qwen 3.8 Max → GLM-5.2 → MiniMax M3 |
| Exploration / repository search | DeepSeek V4.1 Flash:high → DeepSeek V4 Flash → Qwen 3.8 Flash → GLM-5.3 Flash |
| Alternative testing / verification executor | DeepSeek V4 Flash → GLM-5.3 Flash |
| Lowest-cost bounded execution | Qwen 3.8 Flash → GLM-5.3 Flash |

This ordering is a repository preference, not a benchmark claim. Re-evaluate it when provider pricing, quality, latency, or model availability changes.

### Available models snapshot

The table below is the broader Command Code inventory snapshot. Treat these entries as **runtime-discovered / unapproved by default** unless they also appear in the recommended table above.

Do not route production agents to one of these models solely because it appears in the snapshot. First verify it with `omp models`, evaluate it for the intended role, and promote it to the recommended table when appropriate.

| Origin | Model | Command Code model ID | OMP selector base | Typical fit |
| --- | --- | --- | --- | --- |
| Alibaba | Qwen 3.6 Max Preview | `Qwen/Qwen3.6-Max-Preview` | `commandcode/Qwen/Qwen3.6-Max-Preview` | efficient agent execution |
| Alibaba | Qwen 3.6 Plus | `Qwen/Qwen3.6-Plus` | `commandcode/Qwen/Qwen3.6-Plus` | agentic coding/reasoning |
| Alibaba | Qwen 3.7 Flash | `Qwen/Qwen3.7-Flash` | `commandcode/Qwen/Qwen3.7-Flash` | low-cost execution |
| Alibaba | Qwen 3.7 Max | `Qwen/Qwen3.7-Max` | `commandcode/Qwen/Qwen3.7-Max` | long-horizon coding |
| Alibaba | Qwen 3.7 Plus | `Qwen/Qwen3.7-Plus` | `commandcode/Qwen/Qwen3.7-Plus` | balanced coding/reasoning |
| Alibaba | Qwen 3.8 27B | `Qwen/Qwen3.8-27B` | `commandcode/Qwen/Qwen3.8-27B` | compact agentic work |
| Alibaba | Qwen 3.8 Flash | `Qwen/Qwen3.8-Flash` | `commandcode/Qwen/Qwen3.8-Flash` | fast low-cost coding |
| Alibaba | Qwen 3.8 Max | `Qwen/Qwen3.8-Max` | `commandcode/Qwen/Qwen3.8-Max` | autonomous long-horizon coding |
| Alibaba | Qwen 3.8 Max 0902 | `Qwen/Qwen3.8-Max-0902` | `commandcode/Qwen/Qwen3.8-Max-0902` | stronger coding/tool use |
| Alibaba | Qwen 3.8 Omni Flash | `Qwen/Qwen3.8-Omni-Flash` | `commandcode/Qwen/Qwen3.8-Omni-Flash` | multimodal agent work |
| Anthropic | Claude Fable 5 | `claude-fable-5` | `commandcode/claude-fable-5` | deep reasoning/agents |
| Anthropic | Claude Fable 5.1 | `claude-fable-5-1` | `commandcode/claude-fable-5-1` | demanding reasoning/long-horizon agents |
| Anthropic | Claude Haiku 4.5 | `claude-haiku-4-5` | `commandcode/claude-haiku-4-5` | fast lightweight tasks |
| Anthropic | Claude Opus 4.7 | `claude-opus-4-7` | `commandcode/claude-opus-4-7` | agents/coding |
| Anthropic | Claude Opus 4.8 | `claude-opus-4-8` | `commandcode/claude-opus-4-8` | agents/coding |
| Anthropic | Claude Opus 5 | `claude-opus-5` | `commandcode/claude-opus-5` | deep reasoning/agents/coding |
| Anthropic | Claude Sonnet 4.6 | `claude-sonnet-4-6` | `commandcode/claude-sonnet-4-6` | fast capable coding |
| Anthropic | Claude Sonnet 5 | `claude-sonnet-5` | `commandcode/claude-sonnet-5` | balanced coding/intelligence |
| DeepSeek | DeepSeek V4 Flash | `deepseek/deepseek-v4-flash` | `commandcode/deepseek/deepseek-v4-flash` | fast reasoning/execution |
| DeepSeek | DeepSeek V4 Flash Fast | `deepseek/deepseek-v4-flash-fast` | `commandcode/deepseek/deepseek-v4-flash-fast` | low-latency execution |
| DeepSeek | DeepSeek V4 Flash Vision | `deepseek/deepseek-v4-flash-vision-exp` | `commandcode/deepseek/deepseek-v4-flash-vision-exp` | reasoning with vision |
| DeepSeek | DeepSeek V4 Pro | `deepseek/deepseek-v4-pro` | `commandcode/deepseek/deepseek-v4-pro` | long-context reasoning/advisor/execution |
| DeepSeek | DeepSeek V4.1 Flash | `deepseek/deepseek-v4.1-flash` | `commandcode/deepseek/deepseek-v4.1-flash` | fast reasoning with vision |
| Google | Gemini 3.1 Flash Lite | `google/gemini-3.1-flash-lite` | `commandcode/google/gemini-3.1-flash-lite` | high-volume lightweight work |
| Google | Gemini 3.5 Flash | `google/gemini-3.5-flash` | `commandcode/google/gemini-3.5-flash` | parallel agentic coding |
| Google | Gemini 3.5 Flash Lite | `google/gemini-3.5-flash-lite` | `commandcode/google/gemini-3.5-flash-lite` | low-cost subagents |
| Google | Gemini 3.6 Flash | `google/gemini-3.6-flash` | `commandcode/google/gemini-3.6-flash` | fast general coding |
| Google | Gemini 3.7 Flash | `google/gemini-3.7-flash` | `commandcode/google/gemini-3.7-flash` | coding/agentic workflows |
| Google | Gemini 3.8 Flash | `google/gemini-3.8-flash` | `commandcode/google/gemini-3.8-flash` | newer fast reasoning |
| inclusionAI | Ling 3.0 Flash Sante | `inclusionai/ling-3.0-flash-sante:free` | `commandcode/inclusionai/ling-3.0-flash-sante:free` | lightweight specialist/code |
| Meituan | LongCat 2.0 | `meituan/LongCat-2.0` | `commandcode/meituan/LongCat-2.0` | long-context agentic coding |
| Meta | Muse Spark 1.1 | `meta/muse-spark-1.1` | `commandcode/meta/muse-spark-1.1` | agentic/tool-use work |
| Meta | Muse Spark 1.2 | `meta/muse-spark-1.2` | `commandcode/meta/muse-spark-1.2` | large-codebase agentic coding |
| Meta | Muse Spark 1.2 Contributor | `meta/muse-spark-1.2-contributor` | `commandcode/meta/muse-spark-1.2-contributor` | low-cost agentic coding |
| Meta | Muse Spark 1.3 | `meta/muse-spark-1.3` | `commandcode/meta/muse-spark-1.3` | multimodal long-horizon work |
| Meta | Muse Spark 1.3 Contributor | `meta/muse-spark-1.3-contributor` | `commandcode/meta/muse-spark-1.3-contributor` | low-cost multimodal agentic work |
| MiniMax | MiniMax M2.5 | `MiniMaxAI/MiniMax-M2.5` | `commandcode/MiniMaxAI/MiniMax-M2.5` | full-stack agentic development |
| MiniMax | MiniMax M2.7 | `MiniMaxAI/MiniMax-M2.7` | `commandcode/MiniMaxAI/MiniMax-M2.7` | end-to-end software engineering |
| MiniMax | MiniMax M3 | `MiniMaxAI/MiniMax-M3` | `commandcode/MiniMaxAI/MiniMax-M3` | frontier coding/agents |
| Moonshot AI | Kimi K2.5 | `moonshotai/Kimi-K2.5` | `commandcode/moonshotai/Kimi-K2.5` | multimodal/frontend coding |
| Moonshot AI | Kimi K2.6 | `moonshotai/Kimi-K2.6` | `commandcode/moonshotai/Kimi-K2.6` | long-horizon coding with vision |
| Moonshot AI | Kimi K2.7 Code | `moonshotai/Kimi-K2.7-Code` | `commandcode/moonshotai/Kimi-K2.7-Code` | long-horizon coding |
| Moonshot AI | Kimi K2.7 Code HighSpeed | `moonshotai/Kimi-K2.7-Code-Highspeed` | `commandcode/moonshotai/Kimi-K2.7-Code-Highspeed` | high-speed long-horizon coding |
| Moonshot AI | Kimi K3 | `moonshotai/Kimi-K3` | `commandcode/moonshotai/Kimi-K3` | long-horizon coding/knowledge work |
| NVIDIA | Nemotron 3 Ultra | `nvidia/nemotron-3-ultra-550b-a55b` | `commandcode/nvidia/nemotron-3-ultra-550b-a55b` | autonomous reasoning/agents |
| OpenAI | GPT-5.3 Codex | `gpt-5.3-codex` | `commandcode/gpt-5.3-codex` | coding |
| OpenAI | GPT-5.4 | `gpt-5.4` | `commandcode/gpt-5.4` | complex general work |
| OpenAI | GPT-5.4 Mini | `gpt-5.4-mini` | `commandcode/gpt-5.4-mini` | fast cost-effective work |
| OpenAI | GPT-5.5 | `gpt-5.5` | `commandcode/gpt-5.5` | complex general work |
| OpenAI | GPT-5.6 Luna | `gpt-5.6-luna` | `commandcode/gpt-5.6-luna` | cost-sensitive workloads |
| OpenAI | GPT-5.6 Sol | `gpt-5.6-sol` | `commandcode/gpt-5.6-sol` | professional reasoning |
| OpenAI | GPT-5.6 Terra | `gpt-5.6-terra` | `commandcode/gpt-5.6-terra` | intelligence/cost balance |
| OpenAI | GPT-6 Astra | `gpt-6-astra` | `commandcode/gpt-6-astra` | demanding reasoning/agents |
| Poolside | Laguna S 2.1 | `poolside/laguna-s-2.1-free` | `commandcode/poolside/laguna-s-2.1-free` | agentic coding/long-horizon work |
| Sakana AI | Fugu Ultra | `sakana/fugu-ultra` | `commandcode/sakana/fugu-ultra` | multi-agent orchestration |
| StepFun | Step 3.5 Flash | `stepfun/Step-3.5-Flash` | `commandcode/stepfun/Step-3.5-Flash` | fast agentic reasoning |
| StepFun | Step 3.7 Flash | `stepfun/Step-3.7-Flash` | `commandcode/stepfun/Step-3.7-Flash` | multimodal reasoning |
| Tencent | Tencent Hy3 | `tencent/hy3-paid` | `commandcode/tencent/hy3-paid` | reasoning/tool use |
| Tencent | Tencent Hy4 Preview | `tencent/hy4-preview` | `commandcode/tencent/hy4-preview` | sustained multi-step coding |
| Thinking Machines | Inkling | `thinkingmachines/inkling` | `commandcode/thinkingmachines/inkling` | multimodal reasoning |
| Thinking Machines | Inkling Small | `thinkingmachines/inkling-small` | `commandcode/thinkingmachines/inkling-small` | lower-cost reasoning |
| xAI | Grok 4.5 | `xai/grok-4.5` | `commandcode/xai/grok-4.5` | coding/agentic/knowledge work |
| xAI | Grok 4.6 | `xai/grok-4.6` | `commandcode/xai/grok-4.6` | coding/STEM/knowledge work |
| Xiaomi | MiMo V2.5 | `xiaomi/mimo-v2.5` | `commandcode/xiaomi/mimo-v2.5` | efficient long-context coding |
| Xiaomi | MiMo V2.5 Pro | `xiaomi/mimo-v2.5-pro` | `commandcode/xiaomi/mimo-v2.5-pro` | high-capability long-context coding |
| Z AI | GLM-5 | `zai-org/GLM-5` | `commandcode/zai-org/GLM-5` | planning/reasoning |
| Z AI | GLM-5.1 | `zai-org/GLM-5.1` | `commandcode/zai-org/GLM-5.1` | autonomous coding |
| Z AI | GLM-5.2 | `zai-org/GLM-5.2` | `commandcode/zai-org/GLM-5.2` | long-horizon coding |
| Z AI | GLM-5.2 Fast | `zai-org/GLM-5.2-Fast` | `commandcode/zai-org/GLM-5.2-Fast` | high-throughput coding |
| Z AI | GLM-5.3 | `zai-org/GLM-5.3` | `commandcode/zai-org/GLM-5.3` | frontier coding |
| Z AI | GLM-5.3 Flash | `z-ai/glm-5.3-flash` | `commandcode/z-ai/glm-5.3-flash` | fast affordable coding |
| Z AI | GLM-5.3 FlashX | `z-ai/glm-5.3-flashx` | `commandcode/z-ai/glm-5.3-flashx` | high-speed coding |

---

## Configuration rules

When changing model routing:

1. Read this catalog first.
2. Read the current `.omp/config.yml`; it remains the runtime source of truth.
3. For dynamic providers such as `commandcode`, run `omp models` before writing a selector.
4. Use the provider-qualified model ID exactly as OMP reports it.
5. Append only an effort level that OMP exposes for the selected provider/model.
6. Keep primary model routing, advisor routing, and fallback routing explicit.
7. Prefer cross-family advisor routing when independent review is the objective.
8. Do not place per-agent model selection inside WATCHDOG unless an explicit override is intentionally required.
9. When a model disappears or is replaced upstream, mark it deprecated here before removing downstream routing references.

## Adding or updating a provider

Add one provider section with a table containing at least:

| Field | Meaning |
| --- | --- |
| Model | Human-readable model name |
| OMP selector base | Exact provider-qualified ID |
| Effort | Supported or repository-approved reasoning effort |
| Preferred use | Intended role/workload |
| Status | approved, candidate, fallback-only, deprecated, or runtime-discovered |

For dynamic catalogs, also record the upstream discovery command or endpoint and the last verification date.


---

## October 20, 2026 catalog refresh — discovery candidates

This section records newly surfaced upstream model IDs without changing the repository's approved routing matrix. **Presence in an upstream list does not prove that the current authenticated OMP provider exposes the model.** Check `omp models refresh` and `omp models` before adopting any selector; do not assume reasoning effort support.

| Source/provider | Model | Candidate selector base | Verification status |
| --- | --- | --- | --- |
| OpenCode Console | GPT-6.1 Sol | `opencode/gpt-6.1-sol` | Published OpenCode model ID; OMP provider selector requires runtime confirmation |
| OpenCode Console | GPT-6 Astra | `opencode/gpt-6-astra` | Published OpenCode model ID; OMP provider selector requires runtime confirmation |
| OpenCode Console | GPT-6 Sol | `opencode/gpt-6-sol` | Published OpenCode model ID; distinct from direct Codex routing |
| OpenCode Console | GPT-6 Luna | `opencode/gpt-6-luna` | Published OpenCode model ID; distinct from direct Codex routing |
| OpenCode Go | Claude Haiku 5.5 | `opencode-go/claude-haiku-5-5` | Community-reported gateway roster; verify account availability |
| OpenCode Go | Kimi K3 | `opencode-go/kimi-k3` | Community-reported gateway roster; verify account availability |
| OpenCode Go | MiniMax M3 | `opencode-go/minimax-m3` | Community-reported gateway roster; verify account availability |
| OpenCode Go | Qwen 3.8 Max | `opencode-go/qwen3.8-max` | Community-reported gateway roster; verify account availability |
| OpenCode Go | GLM 5.3 Flash | `opencode-go/glm-5.3-flash` | Community-reported gateway roster; verify account availability |
| OpenCode Go | DeepSeek V4.1 Flash | `opencode-go/deepseek-v4.1-flash` | Community-reported gateway roster; verify account availability |

The OpenCode Console IDs above are published at https://dev.opencode.ai/v2/docs/console/models . OpenCode Go gateway IDs are described in https://github.com/can1357/oh-my-pi/issues/14833 ; these are community observations, not a guarantee of availability for this repository.

### OMP catalog mechanics

OMP's bundled catalog is an offline baseline. Dynamic discovery and shared models.dev metadata can add models without an OMP binary update, but provider/account availability and effort levels remain runtime-specific. See https://github.com/can1357/oh-my-pi/blob/main/docs/models.md . Do not edit generated upstream `models.json` or `rules.json` to maintain this repository reference document.

### Compatibility and migration policy

- Preserve all existing approved model entries, legacy generations, and fallback guidance until independently validated replacements are approved.
- The candidate selectors above are **not** substitutions for `anthropic/*`, `openai-codex/*`, or `commandcode/*` selectors.
- Do not automatically promote an OpenCode Go or OpenCode Console model to an active role.
- No changes to `.omp/config.yml`, advisor routing, WATCHDOG, or retry chains are authorized by this refresh.


## 2026-10-27 routing alignment

- `.omp/config.yml` now selects `openai-codex/gpt-6.1-terra:medium` for `modelRoles.explore` and the `task`, `implement`, and `test` fallback chains.
- GPT-5.6 Terra remains cataloged as a historical generation for rollback/documentation; it is no longer selected in these four active routes.
- Other role/advisor models, retry ordering, and effort settings remain unchanged.
- After pulling the change, run `omp models refresh` and `omp models openai-codex` to confirm this selector is exposed by the installed OMP version and authenticated Codex provider.
