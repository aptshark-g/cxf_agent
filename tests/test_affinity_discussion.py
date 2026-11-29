import unittest

from discuss_session_affinity import ARMS, CARDS, LATE, NAMES, first_view, request_for, speakers


class DiscussionProtocol(unittest.TestCase):
    def test_views_and_reveal(self):
        self.assertTrue(first_view("masked", "甲").keys().isdisjoint(first_view("masked", "乙")))
        for arm in ARMS:
            for name in NAMES:
                peer = next(other for other in NAMES if other != name)
                history = {(i, n): f"原话-{i}-{n}" for i in range(4) for n in speakers(i)}
                for stage in range(5):
                    if name not in speakers(stage):
                        continue
                    messages = request_for(arm, name, stage, history)
                    public = "\n".join(m["content"] for m in messages)
                    for card, snippet in CARDS.items():
                        self.assertEqual(snippet in public, stage >= 2 or card in first_view(arm, name))
                    for snippet in LATE.values():
                        self.assertEqual(snippet in public, stage >= 3)
                    for (previous, author), speech in history.items():
                        self.assertEqual(speech in public, previous < stage)
                        if previous < stage:
                            role = "assistant" if name == author else "user"
                            self.assertTrue(any(m["role"] == role and speech in m["content"] for m in messages))
                    if stage == 1:
                        self.assertIn(f"对方{peer}的初稿", messages[-1]["content"])
        self.assertEqual(set(CARDS), set(first_view("masked", "甲")) | set(first_view("masked", "乙")))
        self.assertEqual(first_view("shared", "甲"), first_view("shared", "乙"))
        self.assertEqual(first_view("shared", "乙"), CARDS)


if __name__ == "__main__":
    unittest.main()
