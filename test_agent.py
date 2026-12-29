import unittest, asyncio
from types import SimpleNamespace
from pathlib import Path
from agent import validate_call, validate_result, get_connection, ALLOWED

def call(name,args):
    return {"type":"function","function":{"name":name,"arguments":args},"id":"mock"}

class PolicyTests(unittest.TestCase):
    def test_allowed_read(self):
        self.assertEqual(validate_call(call("lookup_order",'{"order_id":"1042"}')),("lookup_order",{"order_id":"1042"}))
    def test_mutation_denied(self):
        with self.assertRaises(ValueError): validate_call(call("cancel_order",'{"order_id":"1042"}'))
    def test_numeric_denied(self):
        with self.assertRaises(ValueError): validate_call(call("lookup_order",'{"order_id":1042}'))
    def test_extra_arg_denied(self):
        with self.assertRaises(ValueError): validate_call(call("lookup_stock",'{"sku":"MCP-KIT","write":true}'))
    def test_bad_json_denied(self):
        with self.assertRaises(ValueError): validate_call(call("lookup_order",'bad json'))
    def test_output_malformed(self):
        r=SimpleNamespace(is_error=False,structured_content={"order_id":"1042","found":True,"eta_days":"2","status":"shipped"})
        self.assertEqual(validate_result("lookup_order",{"order_id":"1042"},r)["outcome"],"malformed_tool_result")

class MCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_calls(self):
        async with get_connection(Path(__file__).with_name("server.py")) as c:
            self.assertEqual({t.name for t in (await c.list_tools()).tools},set(ALLOWED))
            for tool,args,expected in [
                ("lookup_order",{"order_id":"1042"},"success"),
                ("lookup_stock",{"sku":"MCP-KIT"},"success"),
                ("lookup_order",{"order_id":"9999"},"missing"),
            ]:
                r=await c.call_tool(tool,args)
                self.assertEqual(validate_result(tool,args,r)["outcome"],expected)
    async def test_real_controlled_error(self):
        async with get_connection(Path(__file__).with_name("fault_server.py")) as c:
            r=await c.call_tool("lookup_order",{"order_id":"DEMO-ERROR"})
            self.assertTrue(r.is_error)
            self.assertEqual(validate_result("lookup_order",{"order_id":"DEMO-ERROR"},r)["outcome"],"tool_error")

if __name__=="__main__": unittest.main(verbosity=2)

