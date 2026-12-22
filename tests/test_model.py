import unittest

from server.market import demo
from server.model import VERSIONS, frozen, opinion
from server.quant import Config, indicators
from server.replay import experiment


class ModelTests(unittest.TestCase):
    def test_numeric_models_and_temporal_splits(self):
        for name in VERSIONS:
            m = frozen(name)
            r = m["report"]
            self.assertEqual(r["dates"], sorted(set(r["dates"])))
            self.assertGreater(r["examples"], 0)
            self.assertEqual(len(m["trees"]), 60)
            self.assertEqual({x["symbol"] for x in r["results"]}, set(VERSIONS[name]))
            self.assertEqual(len(r["results"]), 4 * len(VERSIONS[name]))
            with self.assertRaises(ValueError):
                frozen("untrusted")

    def test_filter_only_scores_eligible_proposals(self):
        _, bars = demo(1800000000)
        sig = {
            "decision": "BUY",
            "checks": {"Spread": True},
            "features": indicators(bars["DOGE"][-120:]),
        }
        self.assertIsNotNone(opinion("DOGE", sig, "D1"))
        self.assertIsNone(opinion("DOGE", sig, "K2"))
        for action in ["SELL", "HOLD", "REJECT"]:
            self.assertIsNone(opinion("DOGE", {**sig, "decision": action}, "D1"))
        sig["checks"]["Spread"] = False
        self.assertIsNone(opinion("DOGE", sig, "D1"))

    def test_comparison_does_not_change_ordinary_replay(self):
        args = (
            "SOL",
            demo(1800000000)[1]["SOL"][-220:],
            100,
            Config(strategies={}),
            0.08,
        )
        basic = experiment(*args)
        trial = experiment(*args, research=True)
        self.assertEqual(set(trial.pop("modelRuns")), {"K1", "K2", "Original"})
        self.assertEqual(basic, trial)
