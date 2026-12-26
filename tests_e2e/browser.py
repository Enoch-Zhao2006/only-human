"""Run in three isolated Chrome contexts. Only --lan binds a real network interface."""
from io import BytesIO
from pathlib import Path
import argparse
import sys

from PIL import Image
from playwright.sync_api import sync_playwright
import zxingcpp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import choose_model
import transport


def shoot(page, path):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), path
    page.screenshot(path=str(path), full_page=True, animations='disabled')


def play(browser, home, output, *, invite=None, fan=None, external=False):
    output.mkdir(parents=True, exist_ok=True)
    clients=[]
    errors=[]

    def visit(url, mobile=False):
        context=browser.new_context(viewport={'width':375,'height':812} if mobile else
                                   {'width':1366,'height':850},is_mobile=mobile,has_touch=mobile)
        page=context.new_page()
        clients.append(page)
        page.set_default_timeout(30000 if external else 13000)
        page.on('pageerror',lambda e:errors.append(e.name))
        try:
            page.goto(url,wait_until='domcontentloaded')
        except Exception:
            raise RuntimeError('Browser could not open the test room') from None
        return page

    h=visit(home)
    h.wait_for_selector('#start')
    if not invite:
        shoot(h,output/'solo.png')
        h.click('#start')
        for n, words in enumerate(['我的闹钟只负责叫醒室友','下次我睡上铺']):
            h.locator('#words').fill(words)
            h.click('#send')
            h.wait_for_selector('#vote' if n else '#log')
        h.locator('[data-pick]:enabled').first.click()
        h.click('#vote')
        h.wait_for_selector('#again')
        assert h.locator('.voter').count()==6
        assert h.locator('.line').count()==12
        assert '规则模拟' in h.inner_text('.explain')
        print('solo complete, 12 lines + six ballots',flush=True)
        h.click('#leave')
        h.click('#yes')
        h.wait_for_selector('.description')
    else:
        assert h.inner_text('#url')==invite
        for selector,expected in (('#player',invite),('#fan',fan)):
            h.click(selector)
            h.click('#scan')
            h.wait_for_selector('dialog[open] #qr')
            raw=h.locator('#qr').screenshot()
            assert zxingcpp.read_barcode(Image.open(BytesIO(raw))).text==expected
            h.click('#close')
        print('both locally generated QR codes decoded',flush=True)
        p=visit(invite,True)
        a=visit(fan,True)
        p.wait_for_selector('#enter')
        shoot(p,output/'invite-mobile.png')
        if not external:
            # Commit the first join, then drop only its response. A refresh
            # before retrying must not consume a second player slot.
            def drop_reply(route):
                response=route.fetch()
                assert response.ok
                route.abort()
            p.route('**/api',drop_reply,times=1)
            p.click('#enter')
            p.wait_for_selector('#enter:has-text("重新确认入座")')
            p.reload()
            p.wait_for_selector('#enter')
        p.click('#enter')
        p.wait_for_selector('.seating')
        if not external:
            print('dropped join response + same-tab refresh recovered the seat',flush=True)
        a.click('#enter')
        a.wait_for_selector('.seating')
        h.click('#start')
        p.wait_for_selector('#words')
        a.wait_for_selector('.desk')
        identity=p.inner_text('.who b')
        assert identity!=h.inner_text('.who b')
        assert a.inner_text('.who b')=='围观竞猜'
        p.context.set_offline(True)
        p.wait_for_selector('#net:not(:empty)')
        p.context.set_offline(False)
        p.reload()
        p.wait_for_selector('#words')
        assert p.inner_text('.who b')==identity
        for n,(x,y) in enumerate([('这题我先抄室友的','等一下，我翻翻寝室群'),('行，我先去占座','那你帮我也留一个！')]):
            h.fill('#words',x)
            h.click('#send')
            h.wait_for_selector('.wait')
            p.wait_for_timeout(1450)
            assert x not in p.inner_text('body') and x not in a.inner_text('body')
            p.fill('#words',y)
            if n==0:
                p.set_viewport_size({'width':375,'height':440})
                p.focus('#words')
                p.wait_for_timeout(450)
                assert p.locator('#send').evaluate('(el)=>el.getBoundingClientRect().bottom<=visualViewport.height+visualViewport.offsetTop+1')
                p.set_viewport_size({'width':375,'height':812})
            p.click('#send')
            for page in clients:
                page.wait_for_selector('#vote' if n else '#log')
                assert page.locator('.line').count()==(n+1)*6
                assert x in page.inner_text('#log') and y in page.inner_text('#log')
            if not n:
                shoot(h,output/'table.png')
                shoot(p,output/'speak-mobile.png')
        shoot(p,output/'vote-mobile.png')
        shoot(a,output/'audience.png')
        for page in [h,p]:
            assert page.locator('[data-pick]:disabled').count()==1
            page.locator('[data-pick]:enabled').first.click()
            page.fill('#why','他居然还记得这事')
            page.click('#vote')
            page.wait_for_selector('.wait')
        p.reload()
        p.wait_for_selector('.wait')
        assert p.locator('#vote').count()==0
        assert '他居然还记得' not in a.inner_text('body')
        a.locator('[data-pick]').last.click()
        a.locator('[data-star]').first.click()
        a.click('#vote')
        for page in clients:
            page.wait_for_selector('.verdict')
            assert page.locator('.score.human').count()==2
            assert page.locator('.score.out').count()==1
            assert page.locator('.voter').count()==6
            assert page.locator('.quote').count()==6
            assert page.locator('.score').first.inner_text().count('1 颗演技星')==1
        shoot(h,output/'reveal.png')
        h.locator('summary').click()
        assert h.locator('.line:visible').count()==12
        h.click('#again')
        for page in clients:
            page.wait_for_selector('.seating')
        assert h.inner_text('#url')!=fan
        h.click('#start')
        p.wait_for_selector('#words')
        a.wait_for_selector('.desk')
        print('independent player + guest + fan: refresh/network loss, two rounds, votes, reveal, replay PASS',flush=True)
        h.click('#leave')
        h.click('#yes')
        h.wait_for_selector('.description')
    for page in clients:
        page.context.close()
    assert not errors, errors


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--lan',action='store_true')
    parser.add_argument('--out',type=Path,default=ROOT/'.qa'/'browser')
    options=parser.parse_args()
    choose_model.configure()
    with sync_playwright() as p:
        b=p.chromium.launch(channel='chrome',args=['--no-proxy-server','--disable-background-networking'])
        print('Chrome',b.version,flush=True)
        desk=transport.Desk(1)
        try:
            play(b,desk.host_url,options.out)
        finally:
            desk.close()
        desk=transport.Desk(2)
        try:
            if options.lan:
                name,ip=transport.interfaces()[0]
                desk.lan(ip)
                print('same computer on adapter',name,flush=True)
            else:
                desk._share('127.0.0.1',None)
            links=desk.links()
            play(b,desk.host_url,options.out,invite=links['play'],fan=links['watch'])
        finally:
            desk.close()
            b.close()
