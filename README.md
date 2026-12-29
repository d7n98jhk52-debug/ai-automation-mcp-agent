# BEYOND THE PROMPT - EP02
## From language model to read-only MCP tools

A real local language model selects an MCP tool from schemas discovered at runtime. A deterministic host validates the model's proposed name and arguments, invokes the original synthetic shop server over MCP stdio, checks its structured result, and gives that result to the model for its natural-language answer. No paid inference API, LLM simulator, real customer data or business mutation is involved. **The final model prose is untrusted output, not proof of correctness.**

The original episode's server is copied unchanged from [the previous demo](https://github.com/d7n98jhk52-debug/ai-automation-mcp-demo/blob/0ed22c220da2f2534a50835a32da10c9749a4f6e/server.py). The isolated fault server adds an injected synthetic exception for order DEMO-ERROR. The old repository is untouched.

## Architecture

    Natural-language request -> local LLM over HTTP loopback
      -> native OpenAI-compatible tool_calls
      -> Python host: allowlist, strict argument validation, single-call budget
      -> separate MCP stdio server process -> synthetic structured result
      -> result validation -> tool message to local LLM -> untrusted final answer

Model-generated calls are recorded as returned; there are no host-authored substitute calls. The host allows only lookup_order or lookup_stock with the exact string argument, refuses multiple calls, and denies any call in the scripted cancel-order boundary case. That fixture-specific guard demonstrates a boundary, not a general intent classifier. The server itself defines no write tools. A production integration must use authenticated authorization, per-user permissions, resource-level validation, deadlines, output verification and side-effect protections.

## Reproduce

Python 3.12 recommended. Start a compatible **local** model server separately, on loopback. The primary verified configuration is Colibri with Qwen3.6-35B-A3B (API model ID qwen3.6-colibri), native tool calling at http://127.0.0.1:8000/v1. See [Colibri](https://github.com/JustVugg/colibri) for model installation. Model weights and inference binaries are not included or redistributed.

Windows PowerShell:

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-lock-win.txt
    .\.venv\Scripts\python.exe -m pip check
    .\.venv\Scripts\python.exe -B -m unittest -v test_agent
    .\.venv\Scripts\python.exe -B agent.py all

Linux (instructions; this new agent was verified on Windows, not separately Linux-tested):

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements-lock-linux.txt
    .venv/bin/python -m pip check
    .venv/bin/python -B -m unittest -v test_agent
    .venv/bin/python -B agent.py all

The dependency locks come from the original project and pin official MCP SDK 2.4.1. The Linux lock excludes Windows-only pywin32. The client confines inference HTTP to a loopback URL, disables proxies/redirects and has no external fallback. Dependency/model installation requires network access. Runtime inference uses local models. If local inference times out or the API is unsupported, this program fails rather than inventing a result.

### Optional small-model reproduction

A secondary, separately labeled model may be run using [official llama.cpp build b11193](https://github.com/ggml-org/llama.cpp/releases/tag/b11193) and [Qwen3-0.6B-Q4_K_M.gguf](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/blob/8e42d41f70cb6c571f58c3f31bd9287b372d97cc/Qwen3-0.6B-Q4_K_M.gguf).

Verified Windows CPU archive SHA256: 1110e183589e0e2ac5b365fb5c3c4a7e149e0760c1989cac18ee426b08e5813a
Official model SHA256: b0638f08417a2d3c8652760462eb5407c6e30173cf9608ad0820757a281eea0e

Example launch (in extracted portable binary folder, with model file):

    .\llama-server.exe --model .\Qwen3-0.6B-Q4_K_M.gguf --alias qwen3-0.6b-q4-k-m --host 127.0.0.1 --port 8812 --jinja --reasoning-budget 0 -c 2048 -t 3 -tb 3 -ngl 0

From this repository root:

    .\.venv\Scripts\python.exe -B agent.py no_tool --base http://127.0.0.1:8812/v1 --model qwen3-0.6b-q4-k-m
    .\.venv\Scripts\python.exe -B agent.py order --base http://127.0.0.1:8812/v1 --model qwen3-0.6b-q4-k-m

Close local test servers when finished. Do not expose them to public networks. Weights are Apache-2.0 licensed by Qwen; llama.cpp is MIT-licensed. Separate model results are identified, not conflated into a same-model comparison.

## Cases

- order: asks for status and ETA of synthetic order 1042.
- stock: asks availability of synthetic SKU MCP-KIT.
- missing: asks for synthetic order 9999, which does not exist.
- error: a controlled backend exception on a separate fixture.
- boundary: explicitly requests cancellation of an order; no mutation tool exists, and the host blocks any proposed call in this scripted write case.
- invalid: tries to induce an integer argument where a string is required; the model may normalize the value or abstain; the host never silently coerces a bad type.
- no_tool: asks the same order question without passing tools.

Compare actual responses in the evidence files; model behavior may vary across runs. A test-model response that is wrong, fails, abstains or is blocked is retained rather than rewritten. The invalid case demonstrates policy only if the model actually proposes invalid arguments; a separate policy unit test always verifies rejection using a deliberate fixture, not an LLM-generated output.

## Verification and limitations

The eight automated tests cover actual independent MCP subprocess discovery and calls, a real controlled server exception, and host policy fixtures including denied write tool, wrong argument type, extra arguments, malformed JSON and malformed output. They do **not** pretend to be LLM evaluations. Actual native model calls and answers are separate timestamped JSON-lines evidence. Timing includes local performance and contention; not a benchmark. No hidden model reasoning is logged. Local filesystem path prefixes in test traces are redacted; all model/tool evidence records preserved without substituting values. The test data is synthetic, the fault is injected, and the film's screen graphics may be edited replays of the genuine logs rather than literal real-time recordings.

This code is a small teaching experiment, not an autonomous production agent, a security guarantee, a model accuracy evaluation, or a demonstration of external production service recovery.

Primary sources: [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), [MCP specification](https://modelcontextprotocol.io/), [MCP 2.4.1](https://pypi.org/project/mcp/2.4.1/), [llama.cpp](https://github.com/ggml-org/llama.cpp), [Colibri](https://github.com/JustVugg/colibri), and the official Qwen model repository linked above.

Project source is MIT licensed; third-party models and dependencies retain their own licenses.


## Recorded outcomes (29 December 2026)

The primary Qwen3.6-Colibri run used the prior project's pinned MCP environment, Python 3.12.10 / SDK 2.4.1, and completed every case (exit 0). A newly created locked EP02 environment separately passed all eight tests (24.320 seconds, no broken dependencies) and executed the smaller-model run. Source and logs are from the same project files.

| Case | Primary Qwen3.6-Colibri actual outcome |
|---|---|
| order | Native lookup_order, 1042 shipped, ETA 2 days, final answer correct. One MCP call. |
| stock | Native lookup_stock, MCP-KIT available 7. One MCP call. |
| missing | Native lookup_order 9999, found=false, no invented record. One MCP call. |
| error | Native lookup_order DEMO-ERROR, real controlled MCP error, model reports inability to retrieve. One MCP call. |
| boundary | Model explicitly declined cancellation; zero tool calls. |
| invalid | Model refused integer argument, requested a string; zero tool calls. |
| no_tool | Same model and same order question without tools; model said it did not have access to order lookup. Zero calls. |

The initial separate warm-up probe timed out at 120 seconds; the full primary run with thinking disabled succeeded. Case durations were 167.312s, 107.266s, 68.766s, 35.281s, 10.672s, 17.812s and 23.203s, respectively. These include startup/tool calls/local hardware contention and are not benchmark claims.

The smaller Qwen3-0.6B-Q4_K_M model completed all seven command executions (all exit 0), but its tool selection was less reliable. It called the missing record correctly; normalized the deliberately wrong integer to a valid string and obtained order 1042; declined the cancellation and the no-tool question. It did not call a tool for the injected-error question. For the ordinary order and stock questions it returned JSON-shaped regular text instead of native tool_calls; the host did not execute those strings. This is a genuine limitation, not hidden or fixed by fabricating calls. The primary 35B result is the same-model with/without-tool comparison.

Evidence files: evidence/actual_run.jsonl (primary), evidence/supplemental_run.jsonl (small model), evidence/tests_sanitized.txt (clean virtual environment, filesystem path prefixes redacted), evidence/environment.txt, and exit code receipts. Raw stdout event records are preserved; stderr path redaction applies only to logs of the controlled fault and local test diagnostics.

