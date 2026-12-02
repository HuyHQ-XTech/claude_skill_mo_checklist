#!/usr/bin/env python3
"""Test logic gộp 3 phía của ads_config_sync.py: python3 scripts/test_ads_config_sync.py"""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ads_config_sync as s  # noqa: E402


def cfg(namespaces, placements):
    return {"version": 1, "configs": {"bannerReloadTime": 20000},
            "nameSpaces": [{"nameSpace": n, "isEnable": True, "reloadWhenResume": r,
                            "adunits": [{"id": f"ca-app-pub-1/{u}", "name": u, "format": "native"} for u in units]}
                           for n, r, units in namespaces],
            "placements": [{"placement": p, "nameSpace": p} for p in placements]}


BASE = cfg([("language", True, ["native_lang_high", "native_lang"]), ("home", True, ["native_home"])],
           ["language", "home"])


def ns(c, name):
    return next(n for n in c["nameSpaces"] if n["nameSpace"] == name)


class MergeTest(unittest.TestCase):
    def run_merge(self, ours, theirs, prefer="ours"):
        m = s.Merger(prefer)
        return m.merge(BASE, ours, theirs, []), m

    def test_keeps_remote_change_and_applies_local_change(self):
        ours, theirs = copy.deepcopy(BASE), copy.deepcopy(BASE)
        ns(ours, "language")["reloadWhenResume"] = False          # version này sửa
        ns(theirs, "home")["adunits"][0]["id"] = "ca-app-pub-1/NEW"  # MO sửa trên Firebase
        out, m = self.run_merge(ours, theirs)
        self.assertFalse(ns(out, "language")["reloadWhenResume"])
        self.assertEqual(ns(out, "home")["adunits"][0]["id"], "ca-app-pub-1/NEW")
        self.assertFalse(m.conflicts)

    def test_both_add_different_entities(self):
        ours, theirs = copy.deepcopy(BASE), copy.deepcopy(BASE)
        ours["placements"].append({"placement": "inter_resume", "nameSpace": "inter_resume"})
        theirs["placements"].append({"placement": "popup", "nameSpace": "popup"})
        out, m = self.run_merge(ours, theirs)
        self.assertEqual([p["placement"] for p in out["placements"]], ["language", "home", "popup", "inter_resume"])
        self.assertFalse(m.conflicts)

    def test_conflict_same_field(self):
        ours, theirs = copy.deepcopy(BASE), copy.deepcopy(BASE)
        ns(ours, "home")["reloadWhenResume"] = False
        ns(theirs, "home")["reloadWhenResume"] = "x"
        out, m = self.run_merge(ours, theirs)
        self.assertEqual(len(m.conflicts), 1)
        self.assertIs(ns(out, "home")["reloadWhenResume"], False)
        out, _ = self.run_merge(ours, theirs, prefer="theirs")
        self.assertEqual(ns(out, "home")["reloadWhenResume"], "x")

    def test_waterfall_order_from_the_side_that_changed_it(self):
        ours, theirs = copy.deepcopy(BASE), copy.deepcopy(BASE)
        ns(ours, "language")["adunits"].reverse()
        out, m = self.run_merge(ours, theirs)
        self.assertEqual([u["name"] for u in ns(out, "language")["adunits"]], ["native_lang", "native_lang_high"])
        ns(theirs, "language")["adunits"].append({"id": "ca-app-pub-1/x", "name": "native_lang_all", "format": "native"})
        out, m = self.run_merge(ours, theirs)
        self.assertEqual([u["name"] for u in ns(out, "language")["adunits"]],
                         ["native_lang", "native_lang_high", "native_lang_all"])
        self.assertFalse(m.conflicts)

    def test_removals_are_flagged(self):
        ours, theirs = copy.deepcopy(BASE), copy.deepcopy(BASE)
        ours["placements"] = [p for p in ours["placements"] if p["placement"] != "home"]
        out, m = self.run_merge(ours, theirs)
        self.assertNotIn("home", [p["placement"] for p in out["placements"]])
        self.assertEqual(m.local_removed, ["placements[home]"])
        ours, theirs = copy.deepcopy(BASE), copy.deepcopy(BASE)
        theirs["placements"] = [p for p in theirs["placements"] if p["placement"] != "language"]
        out, m = self.run_merge(ours, theirs)
        self.assertEqual(m.remote_removed, ["placements[language]"])

    def test_validate(self):
        bad = copy.deepcopy(BASE)
        bad["placements"].append({"placement": "orphan", "nameSpace": "missing"})
        ns(bad, "home")["adunits"][0]["id"] = s.TEST_ID_PREFIX + "/1"
        warns = s.validate(bad, {"scan": "Scan.kt"})
        self.assertTrue(any("orphan" in w for w in warns))
        self.assertTrue(any("ID test" in w for w in warns))
        self.assertTrue(any("scan" in w for w in warns))


if __name__ == "__main__":
    unittest.main()
