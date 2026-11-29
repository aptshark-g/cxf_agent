import json
import unittest

from discuss_affinity_reveal import ARMS, CARDS, SCHEMAS, TURN, request


def tagged(schema, prefix):
    return {k: tagged(v, f"{prefix}/{k}") if isinstance(v, dict) else f"<{prefix}/{k}>"
            for k, v in schema.items()}


class BilateralViews(unittest.TestCase):
    def test_round_trips_and_role_isolation(self):
        opening = tagged(SCHEMAS[0], "P")
        for arm in ARMS:
            speeches = {0: opening}
            for stage in range(1, len(TURN)):
                speeches[stage] = tagged(SCHEMAS[stage], f"{arm}/{stage}")
            for stage in range(len(TURN)):
                with self.subTest(arm=arm, stage=stage):
                    body = json.loads(request(stage, arm, speeches)[1]["content"])
                    self.assertEqual(body["共同材料"], CARDS)
                    v = body["可读发言"]
                    if stage == 0:
                        self.assertEqual(v, {})
                    elif arm == "masked" and stage == 1:
                        self.assertEqual(v, {"甲原案摘录": {"可观察特征": opening["可观察特征"]}})
                    elif arm == "masked" and stage == 4:
                        self.assertEqual(v, {"甲原案": opening, "乙给的两份假想现象": {
                            k: speeches[3][k] for k in ("现象一", "现象二")}})
                    else:
                        self.assertEqual(v, {"甲原案": opening, **{TURN[i]: speeches[i] for i in range(1, stage)}})
            self.assertEqual(speeches[0], opening)


if __name__ == "__main__":
    unittest.main()
