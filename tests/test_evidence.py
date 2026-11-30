import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "mathmodel-copilot" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import evidence  # noqa: E402


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws = Path(self._tmp.name) / "ws"
        self.assertEqual(evidence.main(["init", str(self.ws)]), 0)
        (self.ws / "code" / "q1.py").write_text("print(0.12)\n", encoding="utf-8")
        (self.ws / "data" / "a.csv").write_text("x,y\n1,2\n", encoding="utf-8")
        (self.ws / "figures" / "fit.png").write_bytes(b"png-bytes")

    def run_cli(self, *argv):
        return evidence.main(["--workspace", str(self.ws), *argv])

    def record_all(self):
        self.assertEqual(
            self.run_cli(
                "record", "q1.rmse", "--value", "0.12",
                "--source", "code/q1.py", "--input", "data/a.csv",
            ),
            0,
        )
        self.assertEqual(
            self.run_cli(
                "record", "q1.fig_fit", "--file", "figures/fit.png",
                "--source", "code/q1.py",
            ),
            0,
        )

    def write_paper(self, text):
        (self.ws / "paper" / "paper.md").write_text(text, encoding="utf-8")

    def test_init_creates_layout_and_keeps_existing_ledger(self):
        for name in evidence.WORKSPACE_DIRS:
            self.assertTrue((self.ws / name).is_dir())
        self.assertTrue((self.ws / "decisions.md").is_file())
        self.record_all()
        self.assertEqual(evidence.main(["init", str(self.ws)]), 0)
        self.assertIn("q1.rmse", evidence.load_ledger(self.ws)["records"])

    def test_check_passes_and_render_substitutes(self):
        self.record_all()
        self.write_paper("RMSE 为 {{ev:q1.rmse}}。\n![拟合](../figures/fit.png)\n")
        self.assertEqual(self.run_cli("check"), 0)
        self.assertEqual(self.run_cli("render"), 0)
        built = (self.ws / "paper" / "build" / "paper.md").read_text(encoding="utf-8")
        self.assertIn("RMSE 为 0.12。", built)
        self.assertNotIn("{{ev:", built)

    def test_unregistered_value_fails(self):
        self.record_all()
        self.write_paper("R2 为 {{ev:q1.r2}}。\n")
        self.assertEqual(self.run_cli("check"), 1)
        self.assertEqual(self.run_cli("render"), 1)
        self.assertFalse((self.ws / "paper" / "build").exists())

    def test_unregistered_figure_fails(self):
        self.record_all()
        self.write_paper("![残差](../figures/residual.png)\n")
        self.assertEqual(self.run_cli("check"), 1)

    def test_modified_source_makes_result_stale(self):
        self.record_all()
        self.write_paper("RMSE 为 {{ev:q1.rmse}}。\n")
        (self.ws / "code" / "q1.py").write_text("print(0.34)\n", encoding="utf-8")
        self.assertEqual(self.run_cli("check"), 1)

    def test_modified_input_makes_result_stale(self):
        self.record_all()
        self.write_paper("RMSE 为 {{ev:q1.rmse}}。\n")
        (self.ws / "data" / "a.csv").write_text("x,y\n1,3\n", encoding="utf-8")
        self.assertEqual(self.run_cli("check"), 1)

    def test_modified_figure_makes_result_stale(self):
        self.record_all()
        self.write_paper("![拟合](../figures/fit.png)\n")
        (self.ws / "figures" / "fit.png").write_bytes(b"other")
        self.assertEqual(self.run_cli("check"), 1)

    def test_figure_key_cannot_be_used_as_value(self):
        self.record_all()
        self.write_paper("结果 {{ev:q1.fig_fit}}\n")
        self.assertEqual(self.run_cli("check"), 1)

    def test_record_rejects_bad_arguments(self):
        self.assertEqual(self.run_cli("record", "k", "--source", "code/q1.py"), 2)
        self.assertEqual(
            self.run_cli("record", "k", "--value", "1", "--source", "code/missing.py"), 2
        )
        self.assertEqual(
            self.run_cli("record", "bad key", "--value", "1", "--source", "code/q1.py"), 2
        )
        outside = Path(self._tmp.name) / "outside.py"
        outside.write_text("", encoding="utf-8")
        self.assertEqual(
            self.run_cli("record", "k", "--value", "1", "--source", str(outside)), 2
        )

    def test_record_from_json_formats_and_tracks_result_file(self):
        result = self.ws / "results" / "q1.json"
        result.write_text('{"q1": {"rmse": 0.123456, "share": 0.4567}, "rows": [10, 20]}', encoding="utf-8")
        base = ["--source", "code/q1.py", "--from", "results/q1.json"]
        self.assertEqual(self.run_cli("record", "q1.rmse", *base, "--field", "q1.rmse", "--format", ".3f"), 0)
        self.assertEqual(self.run_cli("record", "q1.share", *base, "--field", "q1.share", "--format", ".1%"), 0)
        self.assertEqual(self.run_cli("record", "q1.rows", *base, "--field", "rows.1"), 0)
        records = evidence.load_ledger(self.ws)["records"]
        self.assertEqual(records["q1.rmse"]["value"], "0.123")
        self.assertEqual(records["q1.share"]["value"], "45.7%")
        self.assertEqual(records["q1.rows"]["value"], "20")
        self.write_paper("RMSE {{ev:q1.rmse}}，占比 {{ev:q1.share}}，{{ev:q1.rows}} 行。\n")
        self.assertEqual(self.run_cli("check"), 0)
        result.write_text('{"q1": {"rmse": 0.2, "share": 0.5}, "rows": [10, 20]}', encoding="utf-8")
        self.assertEqual(self.run_cli("check"), 1)

    def test_record_from_json_rejects_bad_requests(self):
        (self.ws / "results" / "q1.json").write_text('{"a": {"b": 1}, "s": "x"}', encoding="utf-8")
        (self.ws / "results" / "bad.json").write_text("{", encoding="utf-8")
        base = ["record", "k", "--source", "code/q1.py"]
        for extra in (
            ["--from", "results/q1.json"],
            ["--from", "results/q1.json", "--field", "missing"],
            ["--from", "results/q1.json", "--field", "a"],
            ["--from", "results/q1.json", "--field", "s", "--format", ".2f"],
            ["--from", "results/bad.json", "--field", "a"],
            ["--from", "results/q1.json", "--field", "a.b", "--value", "1"],
            ["--value", "1", "--format", ".2f"],
        ):
            self.assertEqual(self.run_cli(*base, *extra), 2, extra)

    def test_workspace_option_is_accepted_after_the_command(self):
        self.assertEqual(evidence.main(["status", "--workspace", str(self.ws)]), 0)
        self.assertEqual(
            evidence.main(["record", "k", "--value", "1", "--source", "code/q1.py", "--workspace", str(self.ws)]), 0
        )
        self.assertIn("k", evidence.load_ledger(self.ws)["records"])

    def test_decide_appends_rows_and_repairs_missing_table(self):
        args = ["decide", "--stage", "选模型", "--decision", "用 A|B", "--reason", "两行\n理由", "--by", "小王"]
        self.assertEqual(self.run_cli(*args), 0)
        self.assertEqual(self.run_cli(*args, "--rejected", "C"), 0)
        lines = (self.ws / "decisions.md").read_text(encoding="utf-8").splitlines()
        rows = [line for line in lines if line.startswith("| 20")]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].count("|"), 7)
        self.assertIn("| 用 A／B | — | 两行 理由 | 小王 |", rows[0])
        self.assertIn("| C |", rows[1])
        self.assertEqual(sum(line.startswith("| 时间") for line in lines), 1)

        (self.ws / "decisions.md").write_text("# 我的记录\n\n- 随手写的\n", encoding="utf-8")
        self.assertEqual(self.run_cli(*args), 0)
        text = (self.ws / "decisions.md").read_text(encoding="utf-8")
        self.assertIn("- 随手写的", text)
        self.assertIn("| 时间 | 阶段 | 决定 |", text)
        self.assertIn("| 小王 |", text)

    def test_check_without_paper_reports_error(self):
        self.assertEqual(self.run_cli("check"), 2)

    def test_status_runs(self):
        self.assertEqual(self.run_cli("status"), 0)
        self.record_all()
        self.assertEqual(self.run_cli("status"), 0)


if __name__ == "__main__":
    unittest.main()
