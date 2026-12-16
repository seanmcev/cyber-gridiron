"""Run with python tools/qa_v141.py after installing Playwright and Chromium."""
from pathlib import Path
from shutil import which
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = "http://localhost/index.html"


def check_matchups(page):
    js = page.evaluate
    page.click("#btnSet")
    for i, name in enumerate(["EASY", "NORMAL", "HARD"]):
        page.click(f'[data-a="d{i}"]')
        assert js("DIFFW[SET.diff]") == [1.5, 1.2, 1][i]
        assert page.locator("#setBody .on").first.inner_text() == name
    page.click("#btnSetBack")
    page.reload()
    assert "HARD" in page.inner_text("#btnSet")
    page.click("#btnSet")
    page.click('[data-a="d1"]')
    page.click("#btnSetBack")
    page.wait_for_function("['human_blue','cyborg_blue','robot_red'].every(k=>SPR_IMG[k].ok)")
    # Track which team members actually draw a carrier frame during each phase.
    assert js("""() => {
      const original=drawSprite, carriers=[];
      drawSprite=(o,im)=>{if(o.ball)carriers.push(o.num);original(o,im)};
      function check(expected){
        carriers.length=0;render(now());
        return JSON.stringify(carriers)===JSON.stringify(expected);
      }
      try {
        newGame();setPhase('presnap');const f=T.f;
        if(!check([]))return false;
        snap();if(!check([f[0].num]))return false;
        choose('wr1');if(!check([f[0].num]))return false;
        doThrow(TH.hitT*1000);if(!check([]))return false;
        catchBall();if(!check([f[2].num]))return false;
        setPhase('presnap');snap();choose('hand');
        return check([f[1].num]);
      } finally {drawSprite=original}
    }""")
    # Fix the random draws and make a perfect first move, then slide.
    rows = js("""() => {
      const random=Math.random,rows={};
      try {
        Math.random=()=>.5;
        for(const call of CALLS){
          rows[call.id]={};
          for(const key of ['hand','scr','wr1','wr2']){
            newGame();setPhase('presnap');G.call=call;snap();
            const label=document.querySelector('[data-k='+key+'] span').textContent;
            choose(key);
            const window=TH?.g;
            if(TH){doThrow(TH.hitT*1000);catchBall()}
            const note=RUN.notes[0], count=RUN.notes.length;
            updateRun(1,now());resolveNote(note,note.move,0);
            const width=windows(RUN.carrier,note.wm).g;
            slide();
            rows[call.id][key]={label,count,width,window,yards:G.res.gain};
          }
        }
        return rows;
      } finally {Math.random=random}
    }""")
    for key, order in {
        'hand': ['ZONE', 'BLITZ', 'BOX'], 'scr': ['ZONE', 'BLITZ', 'BOX'],
        'wr1': ['BLITZ', 'ZONE', 'BOX'], 'wr2': ['BOX', 'ZONE', 'BLITZ']
    }.items():
        results = [rows[c][key] for c in order]
        print(key, [(c, r['label'], r['yards']) for c, r in zip(order, results)])
        assert results[0]['label'] == 'OPEN'
        for other in results[1:]:
            assert results[0]['yards'] > other['yards']
            assert results[0]['count'] < other['count']
            assert results[0]['width'] > other['width']
            if key.startswith('wr'):
                assert results[0]['window'] > other['window']
    page.reload()


def check_ground_yards(page):
    # Replay an identical handoff through every tackle and the breakaway.
    results = page.evaluate("""() => {
      const random=Math.random;
      Math.random=()=>.5;
      try {
        function run(stam,ratings={}){
          newGame();setPhase('presnap');G.call=CALLS.find(c=>c.id==='BLITZ');
          const p=Object.assign(T.f[1],ratings,{stam});
          const factor=groundFactor(p);
          snap();choose('hand');
          let t=RUN.notes[0].hitT-2;
          for(let i=0;i<1200 && G.phase==='run';i++){
            t+=1/60;
            const note=RUN.notes.find(n=>!n.done);
            if(note && t>=note.hitT)resolveNote(note,note.move,0);
            updateRun(1/60,t);
          }
          if(G.res?.kind!=='oob')throw Error('Expected full breakaway');
          return {factor,raw:RUN.gain,yards:G.res.gain};
        }
        const rows=[run(100),run(10),run(100,{agi:50,pwr:50}),
          run(100,{agi:90,pwr:90}),run(10,{sta:50,grit:50}),run(10,{sta:90,grit:90})];
        newGame();setPhase('presnap');T.f[2].stam=10;
        snap();choose('wr1');doThrow(TH.hitT*1000);catchBall();
        const air=RUN.air;slide();
        if(G.res.gain!==air)throw Error('Fatigue changed completed pass distance');
        return rows;
      } finally {Math.random=random}
    }""")
    fresh, tired, lower, higher, fragile, resilient = results
    assert 0 < fresh["yards"] - tired["yards"] <= 4
    assert 0 < higher["raw"] - lower["raw"] < 2
    assert fragile["raw"] < resilient["raw"] < fresh["raw"]
    assert all(.96 <= row["factor"] <= 1.04 for row in (fresh, lower, higher))
    print("Handoff yards (fresh, tired, lower/higher skills, lower/higher resilience)",
          [round(row["raw"], 2) for row in results])


def check(browser, touch):
    page = browser.new_page(has_touch=touch, viewport=dict(
        width=390 if touch else 1280, height=844 if touch else 800))
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("http://localhost/**", lambda route: route.fulfill(path=ROOT / route.request.url.removeprefix("http://localhost/")))
    page.goto(URL)
    check_matchups(page)
    check_ground_yards(page)
    page.reload()
    js = page.evaluate
    page.click("#btnPlay")
    page.click("#btnRosterDone")
    # Record the actual canvas labels, including transient result frames.
    js("""() => {
      window.labels=[];
      const paint=c.fillText.bind(c);
      c.fillText=(label,...args)=>{if(args[1]===66)labels.push(label);paint(label,...args)};
    }""")
    for down in range(1, 5):
        if touch:
            page.tap("#btnSnap")
            page.tap('[data-k="hand"]')
            page.tap("#slideBtn")
        else:
            for key in ("Space", "1", "x"):
                page.keyboard.press(key)
        assert js("G.phase==='result' && G.res.kind==='slide' && G.res.gain<=1")
        page.wait_for_function("G.phase!=='result'")
    assert js("G.phase==='drive' && G.st.yards<=4 && G.st.turnovers===1")
    assert js("labels.includes('TURNOVER') && !labels.some(x=>x.includes('undefined'))")
    page.click("#btnDrive")
    assert js("G.ball===35 && G.down===1 && G.ltg===45")
    js("showEnd('time')")
    assert "N/A" in page.inner_text("#endStats")
    assert js("document.querySelector('#btnAgain').getBoundingClientRect().bottom<=innerHeight")
    page.click("#btnAgain")
    assert js("G.st.turnovers===0 && G.st.yards===0 && G.clock===180")
    # Deterministic boundaries for cases that depend on random defenders and clock time.
    cases = {
        "delayed slides": """
          for(let i=0;i<4;i++){
            setPhase('presnap');snap();choose('hand');updateRun(1.7,now()+1.7);slide();
          }
          return G.ball===43 && G.res.over==='downs' && G.down===4""",
        "fourth down incomplete": """
          G.down=4;G.ltg=49;snap();choose('wr1');const random=Math.random;Math.random=()=>.9;
          failThrow('TOO LATE');Math.random=random;hud(now());
          return G.res.kind==='inc' && G.down===4 && G.st.turnovers===1 &&
            labels.includes('TURNOVER') && reportCard(G.st).accuracy==='0%'""",
        "earned yards and single spot": """
          snap();choose('hand');updateRun(1,now());const n=RUN.notes[0];
          resolveNote(n,n.move,0);slide();hud(now());
          return G.res.gain>2 && fieldPosition()===G.ball &&
            labels.includes('OWN '+G.ball+'  -  '+(100-G.ball)+' TO GO')""",
        "pass and slide": """
          snap();choose('wr1');doThrow(TH.hitT*1000+SET.off);catchBall();
          const air=RUN.gain;slide();
          return air>=9 && G.res.gain===air && reportCard(G.st).accuracy==='100%'""",
        "goal line": """
          G.ball=99;G.ltg=100;snap();choose('hand');slide();
          if(G.score.you!==0)return false;
          setPhase('presnap');snap();choose('scr');updateRun(1.5,now());hud(now());
          return G.score.you===7 && G.st.yards===1 && labels.includes('END ZONE')""",
        "grading": """
          const low=reportCard({...G.st,yards:43,turnovers:2});
          const win=reportCard({...G.st,yards:101,tds:1});
          const best=reportCard({...G.st,yards:101,tds:1,perfect:5});
          return low.grade==='C' && win.grade==='B' && best.score===100 && best.grade==='S'"""
    }
    for name, code in cases.items():
        assert js("() => {newGame();setPhase('presnap');labels=[];" + code + "}"), name
    assert not errors, errors
    page.close()
    print("PASS", "touch" if touch else "keyboard", "four slides, HUD, reset, N/A, replay,", ", ".join(cases))


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=which("chromium"))
    for touch in (False, True):
        check(browser, touch)
    browser.close()
