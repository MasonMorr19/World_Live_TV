import ast,json,sys,threading,unittest,urllib.request,urllib.error
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'caption'))
from world_live_tv import Controller, Server, quest_devices
from tab_source import TabSource
from translate import Background, FakeTranslator

def req(url,body=None,headers=None):
    q=urllib.request.Request(url,data=body,headers=headers or {})
    try:
        with urllib.request.urlopen(q,timeout=3) as s:return s.status,s.read()
    except urllib.error.HTTPError as e:return e.code,e.read()

class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.c=Controller(caption_port=9999); self.s=Server(0,self.c);threading.Thread(target=self.s.serve_forever,daemon=True).start();self.url=f'http://127.0.0.1:{self.s.server_address[1]}';self.headers={'Origin':self.url,'Content-Type':'application/json','X-World-TV-Token':self.c.token}
    def tearDown(self):self.s.shutdown();self.s.server_close();self.c.stop()
    def test_catalog_and_app(self):
        code,body=req(self.url+'/');self.assertEqual(code,200);self.assertIn(b'World Live TV',body);self.assertIn(b'Start captions',body);self.assertIn(self.c.token.encode(),body)
        data=json.loads(req(self.url+'/channels')[1]);self.assertEqual(len(data),19);self.assertEqual(len({c['id'] for c in data}),19);self.assertTrue(all(c['url'].startswith('https://') for c in data))
    def test_csrf_and_host(self):
        self.assertEqual(req(self.url+'/stop',b'{}',{'Origin':'https://untrusted.example','Content-Type':'application/json','X-World-TV-Token':self.c.token})[0],403)
        self.assertEqual(req(self.url+'/',headers={'Host':'not-local.example'})[0],403)
        self.assertEqual(req(self.url+'/stop',b'{}',{'Origin':self.url,'Content-Type':'application/json'})[0],403)
    def test_invalid_language_and_stop(self):
        self.assertEqual(req(self.url+'/start',b'{"language":"../../invalid"}',self.headers)[0],400)
        code,data=req(self.url+'/stop',b'{}',self.headers);self.assertEqual(code,200);self.assertFalse(json.loads(data)['running'])
    def test_quest_only(self):
        found=quest_devices('List of devices attached\nquesttest device product:hollywood model:Quest_2\n10.0.0.2:5555 device model:AFTT\nother unauthorized model:Quest_3\n10.0.0.3:5555 device model:Quest_2\nphone device model:Generic\n');self.assertEqual(found,['questtest'])

class CaptionTest(unittest.TestCase):
    def setUp(self): self.s=TabSource(port=0).start()
    def tearDown(self):self.s.stop()
    def test_audio_and_read_only(self):
        data=np.zeros(16000,dtype='<f4').tobytes(); self.assertEqual(req(self.s.url+'audio',data)[0],403); self.assertEqual(req(self.s.url+'audio',data,{'Origin':'https://untrusted.example'})[0],403);self.assertEqual(req(self.s.url+'audio',data,{'Origin':self.s.url.rstrip('/')})[0],204); self.assertEqual(self.s.blocks.get_nowait().size,16000)
        code,body=req(self.s.url+'view');self.assertEqual(code,200);self.assertNotIn(b'getDisplayMedia',body);self.assertIn(b'length > 24',body);self.assertEqual(req(self.s.url+'view',headers={'Host':'untrusted.example'})[0],403)
    def test_translation_and_bounded_history(self):
        self.s.add_caption('tr','TR','Merhaba',key='1');bg=Background(FakeTranslator({'Merhaba':'Hello'}),self.s.add_translation);bg.submit('1','tr','Merhaba');bg.drain(3)
        events=json.loads(req(self.s.url+'captions?since=0')[1])['captions'];self.assertEqual(events[1]['text'],'Hello');self.assertEqual(events[0]['key'],events[1]['key'])
        for i in range(300):self.s.add_caption('tr','TR','synthetic',key=str(i+2))
        payload=json.loads(req(self.s.url+'captions?since=0')[1]);self.assertEqual(len(payload['captions']),256);self.assertEqual(payload['next'],302);self.assertEqual(len(json.loads(req(self.s.url+'captions?since=302')[1])['captions']),0)
        self.assertEqual(json.loads(req(self.s.url+'health')[1])['events'],302)
    def test_model_cache_policy(self):
        text=(ROOT/'caption_worker.py').read_text(encoding='utf-8');ast.parse(text);self.assertIn("HF_HUB_OFFLINE']='1'",text);self.assertNotIn('yt_dlp',text);self.assertNotIn('GoogleTranslator',text)
if __name__=='__main__':unittest.main()
