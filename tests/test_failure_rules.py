"""Inject typical engine messages without running a process on a GPU."""
from pathlib import Path
import unittest

import yaml

BACKEND = Path(__file__).resolve().parents[1] / "packs/backend/io/flexserv/backend"
FAULTS = {
    "gpu_memory": "torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 200 MiB",
    "port_in_use": "bind failed with errno 98: ADDRESS ALREADY IN USE",
    "unknown_option": "serve: error: unrecognized arguments: --unknown-option",
    "missing_file": "FileNotFoundError: [Errno 2] No such file or directory: config.json",
    "wrong_heads": "Total number of attention heads (12) must be divisible by tensor parallel size (5)",
    "network_interface": "NCCL WARN Bootstrap : no socket interface found",
    "driver_too_old": "CUDA driver version is insufficient for CUDA runtime version",
    "disk_full": "OSError: [Errno 28] No space left on device",
}


def matching_codes(rules, message):
    return [rule["code"] for rule in rules
            if any(text.casefold() in message.casefold() for text in rule["patterns"])]


class FailureRules(unittest.TestCase):
    def test_each_engine_recognizes_eight_faults_in_file_order(self):
        for engine in ("vllm", "sglang"):
            rules = yaml.safe_load((BACKEND / engine / "conf/failures.yaml").read_bytes())
            self.assertEqual([rule["code"] for rule in rules], list(FAULTS))
            for rule in rules:
                self.assertEqual(set(rule), {"code", "patterns", "explanation", "action"})
                self.assertTrue(all(text.strip() for text in rule["patterns"]))
                self.assertTrue(rule["explanation"].endswith(".") and rule["action"].endswith("."))
            for code, message in FAULTS.items():
                with self.subTest(engine=engine, code=code):
                    self.assertEqual(matching_codes(rules, message), [code])
            self.assertEqual(matching_codes(rules, "Server stopped."), [])
            self.assertEqual(matching_codes(rules, FAULTS["disk_full"] + "\n" + FAULTS["port_in_use"]),
                             ["port_in_use", "disk_full"])
