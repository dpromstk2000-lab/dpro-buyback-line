from playwright.sync_api import sync_playwright
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from threading import Thread
from pathlib import Path
import os,json,fitz,subprocess,traceback
os.chdir(Path(__file__).resolve().parent); out=Path(os.environ.get('R13C_QA_OUT','/tmp/buyback-r13c-qa'));out.mkdir(parents=True,exist_ok=True)
server=ThreadingHTTPServer(('127.0.0.1',0),SimpleHTTPRequestHandler);Thread(target=server.serve_forever,daemon=True).start();base=f'http://127.0.0.1:{server.server_port}/'; log=[]; errors=[]; blocked=[]
def test(name,fn):
 try:fn();log.append([name,'PASS'])
 except Exception as e:log.append([name,'FAIL',traceback.format_exc(limit=5)[-2500:]])
 print(log[-1],flush=True)
with sync_playwright() as pw:
 b=pw.chromium.launch(args=['--no-sandbox']); ctx=b.new_context(viewport={'width':1440,'height':900});ctx.set_default_timeout(8000)
 def route(r):
  if r.request.url.startswith(base) and r.request.method=='GET':r.continue_()
  else:blocked.append([r.request.method,r.request.url.split('?')[0]]);r.abort()
 ctx.route('**/*',route);ctx.on('page',lambda p:p.on('pageerror',lambda e:errors.append(str(e))))
 pg=ctx.new_page()
 for w in [1440,768,390,320]:
  def demo():
   pg.set_viewport_size({'width':w,'height':780 if w<900 else 900});pg.goto(base+'owner-demo.html');pg.locator('#code').fill('1234');pg.locator('#loginForm button').click();
   if w<=850:pg.locator('#mobile').click()
   pg.locator('[data-r13-open]').click();d=pg.locator('#bb-r13-dialog');assert d.is_visible();assert d.locator('.r13card').count()==3;cols=d.locator('.r13grid').evaluate('(e)=>getComputedStyle(e).gridTemplateColumns.split(" ").length');assert cols==(1 if w<=650 else 3),cols
   pg.screenshot(path=str(out/f'popup-{w}.png'));pg.keyboard.press('Escape');assert not d.is_visible();pg.locator('[data-r13-open]').click()
   with ctx.expect_page() as pp:pg.locator('#bb-r13-guide').click()
   g=pp.value;g.wait_for_load_state();assert g.locator('#roles button[aria-pressed=true]').inner_text().startswith('管理者PC');g.locator('#close').click();assert g.is_closed()
   pg.locator('[data-r13-open]').click()
   with ctx.expect_page() as pp:pg.locator('#bb-r13-print').click()
   m=pp.value;m.wait_for_load_state();assert m.locator('#printsheet h2').inner_text().startswith('管理者PC');m.close()
   pg.locator('[data-r13-open]').click();pg.locator('#bb-r13-tour').click();assert pg.locator('#r13-tourbox').is_visible();
   for i in range(11):
    a=pg.locator('#r13-highlight').bounding_box();c=pg.locator('#r13-tourbox').bounding_box();assert c['x']>=0 and c['y']>=0 and c['x']+c['width']<=w+1 and c['y']+c['height']<=pg.viewport_size['height']+1,(i,c);assert a and (a['x']+a['width']<=c['x']+1 or c['x']+c['width']<=a['x']+1 or a['y']+a['height']<=c['y']+1 or c['y']+c['height']<=a['y']+1),(i,a,c)
    pg.locator('#r13-next').click()
   assert not pg.locator('#r13-tourbox').is_visible();assert pg.locator('#heading').inner_text()=='ダッシュボード'
  test(f'demo popup and 11 steps {w}',demo)
 for r,v,n in [('ipad','intake',4),('staff','staff',6),('customer','customer',2),('member','member',2)]:
  def role():
   pg.set_viewport_size({'width':390,'height':780});pg.goto(base+f'owner-demo.html?view={v}&r13tour={r}');pg.locator('#code').fill('1234');pg.locator('#loginForm button').click();assert pg.locator('#r13-tourbox').is_visible();
   for i in range(n):pg.locator('#r13-next').click()
   assert not pg.locator('#r13-tourbox').is_visible()
  test('tour role '+r,role)
 for r in ['owner','ipad','staff','customer','member']:
  def docs():
   pg.goto(base+'operation-guide.html?role='+r);pg.wait_for_selector('#article h2');n=pg.locator('#mobilepick option').count();assert n>3
   for i in range(n):pg.locator('#mobilepick').select_option(str(i));assert pg.locator('#article h2').inner_text()
   assert pg.locator('#print').count()==0
  test('guide '+r,docs)
  for mode in ['quick','detail']:
   def printing():
    pg.goto(base+'operation-manual.html?role='+r);pg.locator('#'+mode).click()
    assert pg.locator('#'+mode).get_attribute('aria-pressed')=='true', 'Selected print mode not active'
    assert pg.locator('#printsheet article').count()>0, 'No manual content'
    pg.evaluate('() => { window.__printed=0; window.print=() => { window.__printed+=1; }; }')
    assert pg.evaluate('() => window.__printed')==0, 'Print counter not reset'
    pg.locator('#print').click();assert pg.evaluate('() => window.__printed')==1, f"Print calls: {pg.evaluate('() => window.__printed')}"
    pg.evaluate('() => document.fonts.ready.then(() => true)')
    fp=out/f'{r}-{mode}.pdf';pg.pdf(path=str(fp),prefer_css_page_size=True,print_background=True)
    with fitz.open(fp) as pdf:
     assert (len(pdf)==1 if mode=='quick' else len(pdf)>=1), f'Unexpected page count: {len(pdf)}'
     assert all(abs(x.rect.width-595)<3 and abs(x.rect.height-842)<3 for x in pdf), f'Not A4: {[tuple(x.rect) for x in pdf]}'
     assert all(len(x.get_text().strip())>25 for x in pdf), f'Insufficient text: {[len(x.get_text().strip()) for x in pdf]}'
   test('print '+r+' '+mode,printing)
 # Real touch dispatch: separate from viewport-only checks; tour data remains in memory.
 for w in [320,390]:
  def touch():
   touchctx=b.new_context(viewport={'width':w,'height':780},has_touch=True,is_mobile=True);touchctx.route('**/*',route)
   try:
    t=touchctx.new_page();t.goto(base+'owner-demo.html?r13tour=owner');t.locator('#code').fill('1234');t.locator('#loginForm button').click();t.locator('#r13-tourbox').wait_for()
    card=t.locator('#r13-tourbox').bounding_box();target=t.locator('#r13-highlight').bounding_box();drag=t.locator('#r13-drag').bounding_box();x=drag['x']+drag['width']/2;y=drag['y']+drag['height']/2
    # Move within the non-overlapping vertical region, choosing a legal direction.
    dy=next((v for v in [30,-30,15,-15] if card['y']+v>=8 and card['y']+card['height']+v<=772 and (card['y']+card['height']+v<=target['y'] or card['y']+v>=target['y']+target['height'])),None);assert dy is not None,(card,target)
    cdp=touchctx.new_cdp_session(t);cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':x,'y':y}]});cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':x,'y':y+dy}]});cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]});assert abs(t.locator('#r13-tourbox').bounding_box()['y']-card['y'])>3
    cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':x,'y':y+dy}]});cdp.send('Input.dispatchTouchEvent',{'type':'touchCancel','touchPoints':[]});assert t.evaluate('r13Drag===null')
    t.locator('#r13-stop').tap();assert not t.locator('#r13-tourbox').is_visible()
   finally:touchctx.close()
  test('real touch '+str(w),touch)
 # Browser fixture: original HTML/CSS + new support script only; no authentication/API calls.
 # This is explicitly a UI fixture, never a claim of real role authentication.
 from bs4 import BeautifulSoup
 for filename,role,selector in [('owner.html','owner','aside.sidebar'),('owner-ipad.html','ipad','nav.bottom-nav'),('staff.html','staff','nav.navbar'),('index.html','customer','footer'),('member.html','member','#sidebar')]:
  for w in [1440,768,390,320]:
   def role_fixture():
    fx=b.new_context(viewport={'width':w,'height':780});fx.set_default_timeout(8000)
    soup=BeautifulSoup(Path(filename).read_text(),'html.parser')
    for script in soup.find_all('script'):
     if script.get('id')!='buyback-r13c-support':script.decompose()
    for n in soup.select('#app,#portalSection'):
     n.attrs.pop('hidden',None);n['class']=[c for c in n.get('class',[]) if c!='hidden']
    # The removed customer bootstrap normally hides #loadingScreen. Only hide it in the isolated fixture.
    for n in soup.select('#login,#loginScreen,#loginSection,#pageLoading,#accessSection,#loadingScreen'):
     n['hidden']='hidden';n['style']='display:none!important'
    def froute(r):
     if r.request.url==base+filename:r.fulfill(status=200,content_type='text/html; charset=utf-8',body=str(soup))
     elif r.request.url.startswith(base) and r.request.method=='GET':r.continue_()
     else:r.abort()
    fx.route('**/*',froute)
    try:
     t=fx.new_page();t.goto(base+filename);entries=t.locator('[data-r13-open]:visible');assert entries.count()==1,(filename,w,entries.count());entries.click();assert t.locator('#bb-r13-dialog').is_visible()
     with fx.expect_page() as pp:t.locator('#bb-r13-guide').click()
     g=pp.value;g.wait_for_load_state();assert ('role='+role) in g.url;assert g.locator('#roles button[aria-pressed=true]').count()==1;g.close()
     entries.click()
     with fx.expect_page() as pp:t.locator('#bb-r13-print').click()
     m=pp.value;m.wait_for_load_state();assert ('role='+role) in m.url;m.close()
     entries.click()
     with fx.expect_page() as pp:t.locator('#bb-r13-tour').click()
     z=pp.value;z.wait_for_load_state();assert ('r13tour='+role) in z.url;assert z.locator('#login').is_visible();z.close()
     assert not t.locator('#bb-r13-dialog').is_visible()
    finally:fx.close()
   test('role UI fixture '+filename+' '+str(w),role_fixture)
 # Static role entry validation (not an authenticated role test).
 from bs4 import BeautifulSoup
 for filename,n in [('owner.html',2),('owner-ipad.html',1),('staff.html',1),('index.html',1),('member.html',2),('owner-demo.html',1)]:
  def markup():
   soup=BeautifulSoup(Path(filename).read_text(),'html.parser');assert len(soup.select('[data-r13-open]'))==n;assert len(soup.select('#bb-r13-dialog .r13card'))==3;assert not soup.select('a[href="guide-center.html?from=owner"]');assert not soup.select('button[data-go="guide"]')
   if filename=='owner-demo.html':assert "connect-src 'none'" in soup.select_one('meta[http-equiv="Content-Security-Policy"]')['content']
  test('static role markup '+filename,markup)
 # syntax all scripts, no network needed
 b.close()
(out/'results.json').write_text(json.dumps({'results':log,'pageErrors':errors,'blocked':blocked},ensure_ascii=False,indent=2));print('TOTAL',len(log),sum(x[1]=='PASS' for x in log),'errors',errors[:10],flush=True)
if any(x[1]=='FAIL' for x in log) or errors or blocked:raise SystemExit(1)
