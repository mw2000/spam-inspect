import unittest
from unittest.mock import patch, Mock
import json
import os
import sys
from pathlib import Path

root_dir = Path(__file__).parent.parent.parent
sys.path.append(str(root_dir))

from utils.rpc import get_block_traces, _flatten_debug_call_trace
from utils.types import Trace, TraceType


class TestFlattenDebugCallTrace(unittest.TestCase):
    def test_simple_call(self):
        call = {
            "from": "0xaaa",
            "to": "0xbbb",
            "gas": "0x5208",
            "gasUsed": "0x5208",
            "input": "0x",
            "output": "0x",
            "type": "CALL",
            "value": "0xde0b6b3a7640000",
        }
        traces = _flatten_debug_call_trace(call, "0xtxhash", 100, 0)
        self.assertEqual(len(traces), 1)
        t = traces[0]
        self.assertEqual(t["type"], "call")
        self.assertEqual(t["traceAddress"], [])
        self.assertEqual(t["transactionHash"], "0xtxhash")
        self.assertEqual(t["blockNumber"], 100)
        self.assertEqual(t["action"]["from"], "0xaaa")
        self.assertEqual(t["action"]["to"], "0xbbb")
        self.assertEqual(t["action"]["callType"], "call")
        self.assertEqual(t["result"]["gasUsed"], "0x5208")
        self.assertEqual(t["subtraces"], 0)

    def test_nested_calls(self):
        call = {
            "from": "0xaaa",
            "to": "0xbbb",
            "gas": "0xffff",
            "gasUsed": "0xaaaa",
            "input": "0x12345678",
            "output": "0x",
            "type": "CALL",
            "calls": [
                {
                    "from": "0xbbb",
                    "to": "0xccc",
                    "gas": "0xfff",
                    "gasUsed": "0x100",
                    "input": "0x3850c7bd",
                    "output": "0xresult",
                    "type": "STATICCALL",
                },
                {
                    "from": "0xbbb",
                    "to": "0xddd",
                    "gas": "0xfff",
                    "gasUsed": "0x200",
                    "input": "0x0902f1ac",
                    "output": "0xresult2",
                    "type": "DELEGATECALL",
                    "calls": [
                        {
                            "from": "0xddd",
                            "to": "0xeee",
                            "gas": "0xff",
                            "gasUsed": "0x50",
                            "input": "0xabcdef",
                            "output": "0x",
                            "type": "CALL",
                        }
                    ],
                },
            ],
        }
        traces = _flatten_debug_call_trace(call, "0xtx1", 200, 5)

        self.assertEqual(len(traces), 4)

        self.assertEqual(traces[0]["traceAddress"], [])
        self.assertEqual(traces[0]["subtraces"], 2)
        self.assertEqual(traces[0]["type"], "call")

        self.assertEqual(traces[1]["traceAddress"], [0])
        self.assertEqual(traces[1]["type"], "call")
        self.assertEqual(traces[1]["action"]["callType"], "staticcall")
        self.assertEqual(traces[1]["subtraces"], 0)

        self.assertEqual(traces[2]["traceAddress"], [1])
        self.assertEqual(traces[2]["type"], "delegateCall")
        self.assertEqual(traces[2]["subtraces"], 1)

        self.assertEqual(traces[3]["traceAddress"], [1, 0])
        self.assertEqual(traces[3]["type"], "call")
        self.assertEqual(traces[3]["transactionPosition"], 5)

    def test_error_trace(self):
        call = {
            "from": "0xaaa",
            "to": "0xbbb",
            "gas": "0x5208",
            "gasUsed": "0x5208",
            "input": "0x",
            "type": "CALL",
            "error": "execution reverted",
        }
        traces = _flatten_debug_call_trace(call, "0xtx", 1, 0)
        self.assertEqual(len(traces), 1)
        self.assertEqual(traces[0]["error"], "execution reverted")
        self.assertIsNone(traces[0]["result"])

    def test_create_type(self):
        call = {
            "from": "0xaaa",
            "gas": "0xfffff",
            "gasUsed": "0x10000",
            "input": "0x60806040",
            "to": "0xnewcontract",
            "output": "0xdeployedcode",
            "type": "CREATE",
        }
        traces = _flatten_debug_call_trace(call, "0xtx", 1, 0)
        self.assertEqual(traces[0]["type"], "create")
        self.assertEqual(traces[0]["action"]["init"], "0x60806040")
        self.assertEqual(traces[0]["result"]["address"], "0xnewcontract")

    def test_traces_become_trace_objects(self):
        call = {
            "from": "0xaaa",
            "to": "0xbbb",
            "gas": "0x5208",
            "gasUsed": "0x5208",
            "input": "0x3850c7bd",
            "output": "0x",
            "type": "STATICCALL",
        }
        flat = _flatten_debug_call_trace(call, "0xtx", 100, 0)
        trace = Trace(**flat[0])
        self.assertEqual(trace.type, TraceType.call)
        self.assertEqual(trace.action["input"], "0x3850c7bd")
        self.assertEqual(trace.traceAddress, [])


class TestGetBlockTraces(unittest.TestCase):
    @patch('utils.rpc._session.post')
    def test_get_block_traces_calls_debug_api(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {
            "jsonrpc": "2.0",
            "id": 1,
            "result": [
                {
                    "txHash": "0xtx1",
                    "result": {
                        "from": "0xaaa",
                        "to": "0xbbb",
                        "gas": "0x5208",
                        "gasUsed": "0x5208",
                        "input": "0x",
                        "output": "0x",
                        "type": "CALL",
                    },
                },
                {
                    "txHash": "0xtx2",
                    "result": {
                        "from": "0xccc",
                        "to": "0xddd",
                        "gas": "0xffff",
                        "gasUsed": "0xaaaa",
                        "input": "0x12345678",
                        "output": "0x",
                        "type": "CALL",
                        "calls": [
                            {
                                "from": "0xddd",
                                "to": "0xeee",
                                "gas": "0xfff",
                                "gasUsed": "0x100",
                                "input": "0x3850c7bd",
                                "output": "0xresult",
                                "type": "STATICCALL",
                            }
                        ],
                    },
                },
            ],
        }
        mock_post.return_value = mock_response

        traces = get_block_traces(25000000, "http://test-rpc")

        self.assertEqual(len(traces), 3)
        self.assertIsInstance(traces[0], Trace)

        self.assertEqual(traces[0].transactionHash, "0xtx1")
        self.assertEqual(traces[0].traceAddress, [])

        self.assertEqual(traces[1].transactionHash, "0xtx2")
        self.assertEqual(traces[1].traceAddress, [])
        self.assertEqual(traces[1].subtraces, 1)

        self.assertEqual(traces[2].transactionHash, "0xtx2")
        self.assertEqual(traces[2].traceAddress, [0])
        self.assertEqual(traces[2].action["input"], "0x3850c7bd")

        actual_payload = json.loads(mock_post.call_args[1]['data'])
        self.assertEqual(actual_payload["method"], "debug_traceBlockByNumber")
        self.assertEqual(actual_payload["params"], ["0x17d7840", {"tracer": "callTracer"}])

    @patch('utils.rpc._session.post')
    def test_error_handling(self, mock_post):
        mock_response = Mock()
        mock_response.json.return_value = {"error": {"message": "Invalid block number"}}
        mock_post.return_value = mock_response

        with self.assertRaises(Exception) as context:
            get_block_traces(25000000, "http://test-rpc")
        self.assertEqual(str(context.exception), "RPC Error: Invalid block number")


if __name__ == '__main__':
    unittest.main()
