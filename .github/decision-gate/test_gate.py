import unittest

import gate


def fake_secret():
    # 소스에 비밀값 모양이 그대로 남지 않도록 실행 시점에 조립한다
    return "gh" + "p_" + "a" * 36


class GateTest(unittest.TestCase):
    def test_parse_diff_keeps_only_added_lines_with_file_header(self):
        diff = "\n".join([
            "diff --git a/x.sh b/x.sh",
            "--- a/x.sh",
            "+++ b/x.sh",
            "@@ -1 +1,2 @@",
            "-old",
            "+new1",
            "+new2",
        ])
        self.assertEqual(gate.parse_diff(diff), "### x.sh\nnew1\nnew2")

    def test_prefilter_reports_name_not_value(self):
        text = f"### a.zsh\nexport TOKEN={fake_secret()}\n### b.md\nfine"
        hits = gate.prefilter(text)
        self.assertEqual(hits, [("a.zsh", "github-token")])
        self.assertNotIn(fake_secret(), repr(hits))

    def test_prefilter_tracker_id(self):
        self.assertEqual(gate.prefilter("### a.md\nsee 99" + "K-12"), [("a.md", "personal-tracker-id")])

    def test_prefilter_clean(self):
        self.assertEqual(gate.prefilter("### a.md\nhello"), [])

    def test_judge_thresholds(self):
        self.assertEqual(gate.judge(0.9), "warn")
        self.assertEqual(gate.judge(0.7), "warn")
        self.assertEqual(gate.judge(0.5), "review")
        self.assertEqual(gate.judge(0.1), "ok")
        self.assertEqual(gate.judge(None), "unknown")

    def test_parse_google(self):
        resp = {"answers": {"a": {"type": "noul", "noul": 0.9, "confidence": 0.9}}}
        self.assertEqual(gate.parse_google(resp, ["a", "b"]), {"a": 0.9, "b": None})

    def test_parse_openai_refusal_becomes_unknown(self):
        resp = {"answers": [
            {"type": "predicate", "name": "a", "probability": 0.2},
            {"type": "refusal", "name": "b"},
        ]}
        self.assertEqual(gate.parse_openai(resp, ["a", "b", "c"]), {"a": 0.2, "b": None, "c": None})


if __name__ == "__main__":
    unittest.main()
