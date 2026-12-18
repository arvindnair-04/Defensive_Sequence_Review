import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from src.defensive_positioning import download_match

class Response(io.BytesIO):
    def __init__(self, data, length=None):
        super().__init__(data)
        self.headers = {'Content-Length': str(len(data) if length is None else length)}

class DownloadTests(unittest.TestCase):
    def test_complete_cache_requires_no_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'1'; folder.mkdir()
            for suffix in ['match.json','tracking_extrapolated.jsonl','phases_of_play.csv','dynamic_events.csv']:
                (folder/f'1_{suffix}').write_text('cached')
            with patch('src.defensive_positioning.urlopen', side_effect=AssertionError('network')):
                self.assertEqual(download_match(1,tmp),folder)

    def test_truncated_download_never_becomes_cached_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch('src.defensive_positioning.urlopen', side_effect=lambda *a,**k: Response(b'{}',20)), patch('src.defensive_positioning.time.sleep'):
                with self.assertRaisesRegex(OSError,'after 3 attempts'):
                    download_match(1,tmp)
            self.assertEqual(list((Path(tmp)/'1').iterdir()),[])

    def test_retry_recovers_and_completes_all_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            responses=[OSError('temporary'),*[Response(b'{}') for _ in range(4)]]
            with patch('src.defensive_positioning.urlopen',side_effect=responses) as request, patch('src.defensive_positioning.time.sleep'):
                folder=download_match(1,tmp)
            self.assertEqual(request.call_count,5)
            self.assertEqual(len(list(folder.iterdir())),4)

class ViewerIdentifierTests(unittest.TestCase):
    def test_export_preserves_id_after_dataframe_indexing(self):
        import json
        import re
        import pandas as pd
        from src.sequence_review import make_review_page
        with tempfile.TemporaryDirectory() as tmp:
            cards=pd.DataFrame([dict(pass_id='8_29',match_pass_id='1886347_8_29',context_start=0,context_end=2)])
            passes=pd.DataFrame([dict(pass_id='8_29',period=1,actual_next_player_id=None,arrival_frame=None)])
            vb={'raw':dict(match_id=1886347,pitch_length=105,pitch_width=68),'positions':lambda *a:pd.DataFrame()}
            result=dict(viewer_bundle=vb,passes=passes,review_sample=pd.DataFrame({'pass_id':['8_29']}),export_dir=tmp)
            page=make_review_page(result,cards)
            payload=json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',page.read_text(),re.S).group(1))
            self.assertEqual(payload['items'][0]['pass_id'],'8_29')

    def test_repair_preserves_frames_and_is_idempotent(self):
        import json
        from repair_viewer import repair_page, PATTERN
        with tempfile.TemporaryDirectory() as tmp:
            page=Path(tmp)/'Tracking_Review.html'
            frames=[{'frame':100,'players':[],'ball':None}]
            payload={'match_id':1886347,'items':[{'match_pass_id':'1886347_8_29','frames':frames}]}
            page.write_text('<script id="data" type="application/json">'+json.dumps(payload)+'</script>')
            self.assertEqual(repair_page(page),1)
            data=json.loads(PATTERN.search(page.read_text()).group(2))
            self.assertEqual(data['items'][0]['pass_id'],'8_29')
            self.assertEqual(data['items'][0]['frames'],frames)
            self.assertEqual(repair_page(page),0)
