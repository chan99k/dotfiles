import unittest

import checklist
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


BODY = "\r\n".join([
    "## Checklist",
    "",
    "- [ ] 비밀값, 토큰, 개인 정보가 들어가지 않았다 (공개 저장소)",
    "- [ ] 원작자(참고용 원본) 경로나 식별자를 걸러냈다 (차용 시)",
    "- [x] Brewfile 변경이 필요하면 반영했다",
    "- [ ] 새 맥 세팅 절차(brew bundle 후 stow .)에 영향이 있으면 README에 적었다",
    "- [ ] 저장소에 없는 항목",
])
RULES = [
    {"match": "비밀값, 토큰, 개인 정보", "questions": ["a", "b"], "requires_clean_prefilter": True},
    {"match": "원작자", "questions": ["c"]},
    {"match": "Brewfile 변경이 필요하면", "questions": ["d"], "or_files_changed": ["Brewfile"]},
    {"match": "새 맥 세팅 절차", "questions": ["e"], "or_files_changed": ["README.md"]},
]


class ChecklistTest(unittest.TestCase):
    def verdicts(self, probs, files=()):
        res = checklist.evaluate(BODY, RULES, probs, list(files), True)
        return {r[0][:4]: r[2] for r in res}

    def test_unmapped_items_are_ignored(self):
        res = checklist.evaluate(BODY, RULES, {}, [], True)
        self.assertEqual(len(res), 4)

    def test_all_low_checks(self):
        v = self.verdicts({"a": 0.1, "b": 0.1, "c": 0.1, "d": 0.1, "e": 0.1})
        self.assertEqual(v["비밀값,"], "check")
        self.assertEqual(v["원작자("], "check")

    def test_one_high_leaves_item(self):
        v = self.verdicts({"a": 0.1, "b": 0.5, "c": 0.1, "d": 0.1, "e": 0.1})
        self.assertEqual(v["비밀값,"], "leave")

    def test_missing_probability_is_unknown(self):
        v = self.verdicts({"a": 0.1, "b": None, "c": 0.1, "d": 0.1, "e": 0.1})
        self.assertEqual(v["비밀값,"], "unknown")

    def test_already_checked_is_never_touched(self):
        v = self.verdicts({"d": 0.9})
        self.assertEqual(v["Brew"], "already")

    def test_already_checked_keeps_current_verdict_in_reason(self):
        res = checklist.evaluate(BODY, RULES, {"d": 0.9}, [], True)
        row = [r for r in res if r[2] == "already"][0]
        self.assertIn("d=0.90", row[3])

    def test_comment_footer_only_when_body_write_was_wanted_and_failed(self):
        res = checklist.evaluate(BODY, RULES, {"a": 0.1, "b": 0.1, "c": 0.9, "d": 0.9, "e": 0.9}, [], True)
        self.assertIn("바꾸지 못했다", checklist.render_comment(res, False))
        self.assertNotIn("바꾸지 못했다", checklist.render_comment(res, True))
        none = checklist.evaluate(BODY, RULES, {"a": 0.9, "b": 0.9, "c": 0.9, "d": 0.9, "e": 0.9}, [], True)
        self.assertNotIn("바꾸지 못했다", checklist.render_comment(none, False))

    def test_or_files_changed_checks_even_if_high(self):
        v = self.verdicts({"e": 0.9}, files=["README.md"])
        self.assertEqual(v["새 맥 "], "check")
        v = self.verdicts({"e": 0.9}, files=["zshrc"])
        self.assertEqual(v["새 맥 "], "leave")

    def test_apply_checks_only_flips_unchecked_and_keeps_crlf(self):
        res = checklist.evaluate(BODY, RULES, {"a": 0.1, "b": 0.1, "c": 0.9, "d": 0.1, "e": 0.9}, [], True)
        lines = [r[4] for r in res if r[2] == "check"]
        out = checklist.apply_checks(BODY, lines)
        self.assertIn("- [x] 비밀값, 토큰, 개인 정보", out)
        self.assertIn("- [ ] 원작자", out)
        self.assertIn("- [x] Brewfile", out)
        self.assertEqual(out.count("\r\n"), BODY.count("\r\n"))


if __name__ == "__main__":
    unittest.main()
