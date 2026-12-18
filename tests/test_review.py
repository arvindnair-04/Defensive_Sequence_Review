import unittest
import tempfile
from pathlib import Path
import pandas as pd
import numpy as np
from src.defensive_positioning import contact_support,longest_run,assign_defensive_response_stage
from src.sequence_review import response_flags,metres
from src.reporting import metric_summary

class ContactTests(unittest.TestCase):
    def sample(self,**kwargs):
        row=dict(frame=100,distance_m=1.,ball_z=.2,detected_both=True,carrier_conflict=False);row.update(kwargs);return pd.DataFrame([row])
    def test_ground_support(self):self.assertTrue(contact_support(self.sample(),100))
    def test_high_ball_not_ground(self):self.assertFalse(contact_support(self.sample(ball_z=1.),100))
    def test_negative_height_not_ground(self):self.assertFalse(contact_support(self.sample(ball_z=-.1),100))
    def test_missing_height_unknown(self):self.assertFalse(contact_support(self.sample(ball_z=np.nan),100))
    def test_carrier_conflict(self):self.assertFalse(contact_support(self.sample(carrier_conflict=True),100))
    def test_extrapolation_not_direct_support(self):self.assertFalse(contact_support(self.sample(detected_both=False),100))
    def test_outside_window(self):self.assertFalse(contact_support(self.sample(frame=106),100))
    def test_expansion_is_explicit(self):
        q=self.sample(ball_z=1.);self.assertFalse(contact_support(q,100));self.assertTrue(contact_support(q,100,max_z=1.2))
    def test_persistence_needs_adjacent_frames(self):
        q=pd.concat([self.sample(frame=100),self.sample(frame=102)]);self.assertFalse(contact_support(q,100,consecutive=2));self.assertEqual(longest_run([100,101,103]),2)

class ReviewTests(unittest.TestCase):
    def row(self,**kw):
        r=dict(reception_supported=True,arrival_zone='Central pocket',response_eligible=True,pressure_then_loss_candidate=True,separation_gain_candidate=True,immediate_pressure_candidate=True);r.update(kw);return r
    def test_stage_preserves_all_flags(self):
        s=assign_defensive_response_stage(self.row());self.assertIn('Approach preceded loss',s);self.assertIn('Separation increased',s);self.assertIn('Approach-pressure',s)
    def test_pressure_does_not_claim_retention(self):
        s=assign_defensive_response_stage(self.row(pressure_then_loss_candidate=False,separation_gain_candidate=False));self.assertNotIn('retained',s.lower())
    def test_unknown_response_not_zero(self):self.assertEqual(assign_defensive_response_stage(self.row(response_eligible=False)),'Response measurements unavailable')
    def test_unsupported_reception_not_interpreted_as_response(self):self.assertEqual(assign_defensive_response_stage(self.row(reception_supported=False)),'Unverified reception')
    def test_card_response_overlap(self):self.assertEqual(len(response_flags(self.row())),3)
    def test_missing_measurement_text(self):self.assertEqual(metres(np.nan),'unavailable')
    def test_metric_denominators(self):
        d=pd.DataFrame({'match_id':[1,1,1],'value':[1.,np.nan,3.]});r=metric_summary(d,['match_id'],['value']).iloc[0];self.assertEqual(r.n_sequences,3);self.assertEqual(r.n_valid,2);self.assertEqual(r['median'],2.)

if __name__=='__main__':unittest.main()
