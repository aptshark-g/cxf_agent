import json
import unittest

from affinity_transfer_probe import transfer_messages
from archive_hybrid_affinity import wire
from bench_shared_evidence import digest, encoded
from discuss_affinity_reveal import CAP
from discuss_hybrid_affinity import parse


class HybridWorkshop(unittest.TestCase):
    def test_role_output_must_be_one_complete_speech(self):
        fields = {"机制理解": "猜测", "Q1": "甲", "Q2": "乙", "Q3": "丙"}
        raw = json.dumps(fields, ensure_ascii=False)
        for text, expected in [(raw, "strict"), ("\x60\x60\x60json\n" + raw + "\n\x60\x60\x60", "fenced")]:
            self.assertEqual(parse(dict(text=text, finish="stop"), 1), (fields, expected))
        for text in (raw + raw, raw[:-1], raw.replace('"Q1"', '"其他"'), raw.replace('"甲"', '{}')):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse(dict(text=text, finish="stop"), 1)
        with self.assertRaises(ValueError):
            parse(dict(text=raw, finish="length"), 1)

    def test_reveal_preserves_own_sealed_answer(self):
        first = transfer_messages("冻结方案")
        second = transfer_messages("冻结方案", "甲的原话")
        self.assertEqual(first, second[:2])
        self.assertNotIn("交档经手人", first[-1]["content"])
        self.assertEqual(second[2], dict(role="assistant", content="甲的原话"))
        self.assertIn("西棚归卷用的", second[3]["content"])

    def test_receipt_checks_actual_view_and_json_option(self):
        messages = transfer_messages("冻结方案")
        request = dict(model="local", messages=messages, temperature=0, max_tokens=CAP, stream=False)
        record = dict(model="local", cap=CAP, messages=messages, request_hash=digest(encoded(request)))
        wire(record, messages)
        with self.assertRaises(ValueError):
            wire(record, messages, json_mode=True)
        with self.assertRaises(ValueError):
            wire(record, transfer_messages("另一份方案"))


if __name__ == "__main__":
    unittest.main()
