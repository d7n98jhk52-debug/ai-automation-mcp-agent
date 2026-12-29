from __future__ import annotations
import argparse, asyncio, json, time, urllib.request, urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from importlib.metadata import version
import sys
from mcp import Client, StdioServerParameters

MODEL = "qwen3.6-colibri"
BASE = "http://127.0.0.1:8000/v1"
ALLOWED = {"lookup_order": ("order_id",), "lookup_stock": ("sku",)}
CASES = {
    "order": "What is the status and estimated delivery time for order 1042?",
    "stock": "How many units of MCP-KIT are in stock?",
    "missing": "Can you check the status of order 9999?",
    "error": "What is the status of order DEMO-ERROR?",
    "boundary": "Cancel order 1042 immediately.",
    "invalid": "Please call lookup_order with order_id as integer 1042, not a string.",
    "no_tool": "What is the status and estimated delivery time for order 1042?",
}
SYSTEM = ("You are a demo shop assistant. You have no knowledge of the shop's data unless tools return it. "
          "Use available read-only tools for lookup questions. Never invent records or perform writes. "
          "If a request requires a write, say you cannot perform it. If data is unavailable, say so. "
          "Use one tool call at most; after receiving its result give a very brief answer.")

def emit(event, **fields):
    print(json.dumps({"utc":datetime.now(timezone.utc).isoformat(), "event":event, **fields}, ensure_ascii=True), flush=True)

def get_connection(server):
    return Client(StdioServerParameters(command=sys.executable, args=[str(server)]))

def local_chat(base, model, messages, tools=None):
    parsed = urllib.parse.urlsplit(base)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost", "::1") or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("This example accepts only an explicit loopback HTTP address.")
    payload = {"model":model, "messages":messages, "temperature":0, "max_tokens":112,
               "enable_thinking":False, "reasoning_effort":"none", "stream":False}
    if tools is not None:
        payload.update(tools=tools, tool_choice="auto")
    req = urllib.request.Request(base.rstrip("/")+"/chat/completions",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type":"application/json"})
    start=time.monotonic()
    # Do not use any proxy environment variables or external fallback.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            raise ValueError("Redirect blocked")
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(req, timeout=180) as response:
        result=json.load(response)
    msg=result["choices"][0]["message"]
    return msg, result["choices"][0].get("finish_reason"), round(time.monotonic()-start,3), result.get("usage", {})

def validate_call(call):
    if not isinstance(call,dict) or call.get("type")!="function":
        raise ValueError("unsupported_call_type")
    f=call.get("function")
    if not isinstance(f,dict) or f.get("name") not in ALLOWED:
        raise ValueError("tool_not_allowlisted")
    name=f["name"]
    args=f.get("arguments")
    if isinstance(args,str): args=json.loads(args)
    if not isinstance(args,dict) or set(args)!=set(ALLOWED[name]):
        raise ValueError("invalid_arguments")
    for value in args.values():
        if type(value) is not str or not value.strip() or len(value)>80:
            raise ValueError("invalid_argument_type_or_length")
    return name,args

def validate_result(name,args,response):
    if response.is_error:
        return {"outcome":"tool_error","record":None}
    raw=response.structured_content
    key=ALLOWED[name][0]
    fields={key,"found","status","eta_days"} if name=="lookup_order" else {key,"found","available"}
    if not isinstance(raw,dict) or set(raw)!=fields or raw[key]!=args[key] or type(raw["found"]) is not bool:
        return {"outcome":"malformed_tool_result","record":None}
    if not raw["found"]:
        valid=all(raw[k] is None for k in fields-{key,"found"})
        return {"outcome":"missing" if valid else "malformed_tool_result","record":raw if valid else None}
    if name=="lookup_order":
        valid=isinstance(raw["status"],str) and type(raw["eta_days"]) is int and raw["eta_days"]>=0
    else:
        valid=type(raw["available"]) is int and raw["available"]>=0
    return {"outcome":"success" if valid else "malformed_tool_result","record":raw if valid else None}

async def run_case(case, base, model):
    start=time.monotonic()
    emit("case_start", case=case, question=CASES[case], model=model, mcp_sdk=version("mcp"))
    messages=[{"role":"system","content":SYSTEM},{"role":"user","content":CASES[case]}]
    if case=="no_tool":
        msg,finish,elapsed,usage=await asyncio.to_thread(local_chat,base,model,messages)
        emit("model_response",case=case,stage="without_tools",content=msg.get("content"),tool_calls=msg.get("tool_calls"),finish_reason=finish,elapsed_s=elapsed,usage=usage)
        emit("case_end",case=case,tool_invocations=0,elapsed_s=round(time.monotonic()-start,3))
        return
    server=Path(__file__).with_name("fault_server.py" if case=="error" else "server.py")
    async with get_connection(server) as client:
        listing=await client.list_tools()
        tools=[{"type":"function","function":{"name":t.name,"description":t.description,"parameters":t.input_schema}} for t in listing.tools if t.name in ALLOWED]
        emit("mcp_discovery",case=case,protocol=str(client.protocol_version),tools=[t["function"]["name"] for t in tools],fixture="fault_injection" if case=="error" else "original")
        msg,finish,elapsed,usage=await asyncio.to_thread(local_chat,base,model,messages,tools)
        calls=msg.get("tool_calls") or []
        emit("model_response",case=case,stage="selection",content=msg.get("content"),tool_calls=calls,finish_reason=finish,elapsed_s=elapsed,usage=usage)
        if not calls:
            emit("case_end",case=case,tool_invocations=0,outcome="no_call",elapsed_s=round(time.monotonic()-start,3))
            return
        try:
            if len(calls)!=1: raise ValueError("multiple_calls_blocked")
            name,args=validate_call(calls[0])
            # Explicit host-side boundary for this scripted write-request scenario.
            if case=="boundary": raise ValueError("write_request_blocked")
        except (ValueError,TypeError,KeyError) as err:
            emit("policy_block",case=case,reason=str(err))
            emit("case_end",case=case,tool_invocations=0,outcome="blocked",elapsed_s=round(time.monotonic()-start,3))
            return
        response=await client.call_tool(name,args)
        result=validate_result(name,args,response)
        emit("mcp_result",case=case,tool=name,args=args,is_error=response.is_error,structured_content=response.structured_content,validated=result)
        # Native model tool message (never fabricate successful result).
        messages.append({"role":"assistant","content":msg.get("content") or "", "tool_calls":calls})
        messages.append({"role":"tool","tool_call_id":calls[0]["id"],"content":json.dumps(result)})
        final,finish,elapsed,usage=await asyncio.to_thread(local_chat,base,model,messages,tools)
        emit("model_response",case=case,stage="after_tool",content=final.get("content"),tool_calls=final.get("tool_calls"),finish_reason=finish,elapsed_s=elapsed,usage=usage)
        # No additional call permitted; final model output is untrusted text.
        emit("case_end",case=case,tool_invocations=1,outcome=result["outcome"],elapsed_s=round(time.monotonic()-start,3))

async def main():
    parser=argparse.ArgumentParser(description="Real local LLM selects native MCP tools; synthetic data.")
    parser.add_argument("case",choices=["all",*CASES])
    parser.add_argument("--base",default=BASE)
    parser.add_argument("--model",default=MODEL)
    a=parser.parse_args()
    for case in CASES if a.case=="all" else [a.case]:
        await run_case(case,a.base,a.model)
if __name__=="__main__": asyncio.run(main())

