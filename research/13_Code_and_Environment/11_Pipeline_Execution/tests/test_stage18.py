#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"stages"))
import numpy as np
import pandas as pd
from stage18 import check_and_select, cv_splits, independent_checks


def synthetic(n_psu_per_cycle=20, n_per_psu=12):
    r=[]
    for per in ("2011-2012","2013-2014"):
        for p in range(n_psu_per_cycle):
            for i in range(n_per_psu):
                r.append({"period":per,"participant_id":f"{per}-{p}-{i}","country":"US",
                          "role":"development", "Y": (i+p)%2, "strata":str(p//2),
                          "psu":str(p%2+1),"eval_weight":100+i,"common_I10_eligible":1})
    return pd.DataFrame(r)


class TestStage18(unittest.TestCase):
    def test_full_nested_split(self):
        d=check_and_select(synthetic())
        outer,inner=cv_splits(d,5,4,20261117)
        checks=independent_checks(d,outer,inner,5,4)
        self.assertTrue(all(checks.values()),checks)
        self.assertEqual(len(outer),len(d))
        self.assertEqual(len(inner),len(d)*4)

    def test_reproducible_assignment(self):
        d=check_and_select(synthetic())
        a,b=cv_splits(d,5,4,20261117)
        c,e=cv_splits(d,5,4,20261117)
        pd.testing.assert_frame_equal(a,c)
        pd.testing.assert_frame_equal(b,e)

    def test_reject_future_period(self):
        d=synthetic(); d.loc[0,"period"]="2015-2016"
        with self.assertRaises(RuntimeError): check_and_select(d)

    def test_reject_evaluation_role(self):
        d=synthetic(); d.loc[0,"role"]="evaluation"
        with self.assertRaises(RuntimeError): check_and_select(d)

    def test_reject_duplicate_subject(self):
        d=synthetic(); d.loc[1,"participant_id"]=d.loc[0,"participant_id"]
        with self.assertRaises(RuntimeError): check_and_select(d)

    def test_reject_invalid_y(self):
        d=synthetic();d["Y"]=d["Y"].astype(object);d.loc[0,"Y"]="NA"
        with self.assertRaises(RuntimeError): check_and_select(d)

    def test_reject_negative_weight(self):
        d=synthetic();d.loc[0,"eval_weight"]=-1
        with self.assertRaises(RuntimeError): check_and_select(d)

    def test_reject_missing_design_group(self):
        d=synthetic();d.loc[0,"psu"]=""
        with self.assertRaises(RuntimeError): check_and_select(d)

    def test_reject_unreviewed_fold_plan_is_explicit(self):
        # Formal mode relies on the external Korean Stage11/12 contract.
        import json
        template=Path(__file__).resolve().parents[1]/"config"/"fold_plan_TEMPLATE_NOT_APPROVED.json"
        plan=json.loads(template.read_text())
        self.assertNotEqual(plan["status"],"REVIEWED_FOR_STAGE18")

if __name__=="__main__": unittest.main()
