"""World Live TV: consent-based, local browser-tab speech captioning only."""
from __future__ import annotations
import argparse, itertools, os, queue, sys, threading, time
from pathlib import Path

BASE=Path(__file__).resolve().parent
sys.path.insert(0, str(BASE/'caption'))
LANGS={'tr':'Turkish','tl':'Tagalog','ba':'Bashkort','tt':'Tatar (approximate)','ru':'Russian'}

def status(text):
    print('STATUS: '+text, flush=True)

def run(language, port=8781, threads=2, prepare=False):
    os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    if not prepare:
        os.environ['HF_HUB_OFFLINE']='1'; os.environ['TRANSFORMERS_OFFLINE']='1'
    else:
        os.environ.pop('HF_HUB_OFFLINE',None); os.environ.pop('TRANSFORMERS_OFFLINE',None)
    from engines import WhisperEngine, build_engines, load_models_config
    from judge import Judge, SingleJudge
    from textlid import load_lid
    from segmenter import Segmenter
    from translate import NllbTranslator, Background
    from tab_source import TabSource
    status('Loading speech models for '+LANGS[language])
    if language in ('tr','tl'):
        judge=SingleJudge(WhisperEngine(language,'small',threads=threads),language)
    else:
        # Existing Bashkort/Russian multi-engine approach; Tatar marked approximate.
        judge=Judge(build_engines(load_models_config(),threads=threads), load_lid(), prior={language:0.3})
    status('Loading offline English translation model')
    translator=NllbTranslator(threads=threads,local_only=not prepare)
    if prepare:
        status('Models prepared; ready to launch offline.');return
    tab=TabSource(port=port).start(); stop=threading.Event(); pieces=queue.Queue(maxsize=6); seq=itertools.count(1)
    background=Background(translator,lambda key,en:tab.add_translation(key,en) if en else None)
    def ingest():
        segmenter=Segmenter()
        try:
            for block in tab.blocks_iter():
                if stop.is_set():break
                for part in segmenter.feed(block):
                    if pieces.full():
                        try: pieces.get_nowait(); pieces.task_done()
                        except queue.Empty: pass
                    pieces.put(part)
        except Exception as e:tab.fail('Audio input interrupted: '+type(e).__name__)
    def think():
        while not stop.is_set():
            try: part=pieces.get(timeout=.5)
            except queue.Empty:continue
            try:
                c=judge.decide(part)
                if c:
                    key=str(next(seq));tab.add_caption(c.lang,c.lang.upper()+c.mark,c.text,key)
                    background.submit(key,c.lang,c.text)
            except Exception as e:
                tab.fail('Caption processing error: '+type(e).__name__)
            finally:pieces.task_done()
    threading.Thread(target=ingest,daemon=True).start();threading.Thread(target=think,daemon=True).start()
    status(f'Ready: http://127.0.0.1:{port}/ (choose a browser tab)')
    try:
        while not stop.wait(.5):pass
    except KeyboardInterrupt:pass
    finally:stop.set();tab.stop()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--language',choices=LANGS,required=True);p.add_argument('--port',type=int,default=8781);p.add_argument('--threads',type=int,default=2);p.add_argument('--prepare',action='store_true',help='Explicit one-time model downloads; no audio capture')
    a=p.parse_args()
    if not 1<=a.threads<=8:p.error('threads must be 1–8')
    try:run(a.language,a.port,a.threads,a.prepare)
    except Exception as e:status('Startup failed: '+type(e).__name__+'. Run the model preparation step and check dependencies.');raise
if __name__=='__main__':main()
