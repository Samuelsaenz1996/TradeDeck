from playwright.sync_api import sync_playwright
exec(open('/home/claude/pricetest/tips.py').read().split('def main()')[0])
serve()
ok=[]
def chk(n,c,d=''):
    ok.append(c); print(('PASS  ' if c else 'FAIL  ')+n+(('  -> '+str(d)) if d and not c else ''))
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome')
    for lang, want_m, want_a in [('', '$19 / month', '$190 / year'), ('?lang=es', '$19 / mes', '$190 / año')]:
        tag = lang or 'en'
        pg = open_app(b, lang=lang)
        pg.evaluate("() => { if (typeof openUpgradeModal==='function') openUpgradeModal(); else switchView('profile'); }")
        pg.wait_for_timeout(600)
        txt = pg.evaluate("() => document.body.innerText")
        bad = [l for l in txt.split('\n') if '$49' in l][:2]
        chk(tag + ': no $49 on screen', '$49' not in txt, bad)
        chk(tag + ': no $490 on screen', '$490' not in txt)
        m = pg.evaluate("() => t('upgrade.priceMonthly')")
        a = pg.evaluate("() => t('upgrade.priceAnnual')")
        s = pg.evaluate("() => t('sidebar.upgradeSub')")
        chk(tag + ': monthly reads ' + want_m, m == want_m, m)
        chk(tag + ': annual starts ' + want_a, a.startswith(want_a), a)
        chk(tag + ': sidebar shows $19', '$19' in s, s)
        faq = pg.evaluate("() => t('help.faq.freeTierCap.a')")
        chk(tag + ': FAQ says $19 not $49', '$19' in faq and '$49' not in faq, faq[:120])
        chk(tag + ': annual saving arithmetic (19x12-190=38)', '38' in a, a)
    b.close()
print('\n' + str(sum(ok)) + '/' + str(len(ok)) + ' passed')
