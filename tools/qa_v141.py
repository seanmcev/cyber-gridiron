"""Run with python tools/qa_v141.py after installing Playwright and Chromium."""
from pathlib import Path
from shutil import which
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = "http://localhost/index.html"


def check(browser, touch):
    page = browser.new_page(has_touch=touch, viewport=dict(
        width=390 if touch else 1280, height=844 if touch else 800))
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("http://localhost/**", lambda route: route.fulfill(path=ROOT / route.request.url.removeprefix("http://localhost/")))
    page.goto(URL)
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
