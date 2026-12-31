"""IPC con un proceso real mínimo: límites, cancelación y cierre sin fugas."""

import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from docking_matrix.structures import colab_bridge


class BridgeProcessTests(unittest.TestCase):
    def test_process_roundtrip_cancel_restart_and_close(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "colab_bridge_worker.py").write_text(
                "import sys,json\n"
                "print(json.dumps({'event':'ready','url':'https://colab.research.google.com/#fake_private_token'}),flush=True)\n"
                "for line in sys.stdin:\n"
                "    m=json.loads(line)\n"
                "    if m['op']=='close':break\n"
                "    if m['op']=='cancel' or m.get('name')=='hang':continue\n"
                "    print(json.dumps({'id':m['id'],'result':{'connected':True,'timeout':m.get('timeout')}}),flush=True)\n",
                encoding="utf-8",
            )
            bridge = colab_bridge.ColabBridge(sys.executable, root / "logs")
            with patch.object(colab_bridge, "__file__", str(root / "controller.py")):
                try:
                    bridge.start()
                    self.assertTrue(bridge.request("status")["connected"])
                    self.assertEqual(bridge.request("call", timeout=1000)["timeout"], 999)
                    stop = threading.Event()
                    stop.set()
                    with self.assertRaises(InterruptedError):
                        bridge.request("call", stop=stop)
                    with self.assertRaises(TimeoutError):
                        bridge.request("call", name="hang", timeout=0.1)
                    self.assertEqual(bridge._pending, {})
                    bridge.close()
                    self.assertTrue(bridge.process.stdin.closed)
                    self.assertTrue(bridge.process.stdout.closed)
                    self.assertFalse(bridge._reader.is_alive())
                    bridge.start()
                    self.assertTrue(bridge.request("status")["connected"])
                finally:
                    bridge.close()
            self.assertEqual(bridge.url, "")
            self.assertNotIn("fake_private_token", (root / "logs/bridge.log").read_text())
