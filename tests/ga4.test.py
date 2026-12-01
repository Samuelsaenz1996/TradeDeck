import asyncio, re
from playwright.async_api import async_playwright

SRC_PATH = '/home/claude/tradedeck/index.html'
src = open(SRC_PATH, encoding='utf-8').read()

# Pull just the tracking block out of the page, same way the conversion
# suite does, so both tests stay anchored to the same marker comment.
i = src.index('// Fill these in from the Google Ads conversion actions')
block = src[i:src.index('</script>', i)]


def page(ads_id, ga_id):
    """Swap both IDs to test values and prove the swap landed.

    Matching on the shape of the line rather than its current contents is
    deliberate: the last time this suite matched on literal values, the IDs
    were filled in later and the neutralising silently stopped working.
    """
    b = re.sub(r"const ADS_ID = '[^']*';", f"const ADS_ID = '{ads_id}';", block)
    assert f"const ADS_ID = '{ads_id}';" in b, 'ADS_ID line no longer matches'
    b = re.sub(r"const GA_ID(\s*)= '[^']*';",
               lambda m: f"const GA_ID{m.group(1)}= '{ga_id}';", b)
    assert f"= '{ga_id}';" in b, 'GA_ID line no longer matches'
    return f"""<!doctype html><html><head><meta charset=utf-8></head><body>
<script>{b}</script></body></html>"""


async def configs_and_requests(br, ads_id, ga_id):
    """Load the block, capture gtag script requests and every config call."""
    pg = await br.new_page()
    reqs, errs = [], []
    pg.on('request', lambda r: reqs.append(r.url))
    pg.on('pageerror', lambda e: errs.append(str(e)))
    await pg.route('**/googletagmanager.com/**', lambda route: route.fulfill(
        status=200, content_type='application/javascript',
        body='window.__gtagLoaded=true;'))
    await pg.set_content(page(ads_id, ga_id))
    await pg.wait_for_timeout(500)
    sent = await pg.evaluate("""() => {
      const dl = window.dataLayer || [];
      return Array.from(dl).map(a => Array.from(a));
    }""")
    await pg.close()
    gtm = [u for u in reqs if 'googletagmanager' in u]
    configs = [a[1] for a in sent if a and a[0] == 'config']
    return gtm, configs, errs


async def main():
    async with async_playwright() as p:
        br = await p.chromium.launch(executable_path='/usr/bin/google-chrome')
        results = []

        # --- The ID actually shipped in index.html -------------------------
        m = re.search(r"const GA_ID\s*= '([^']*)';", block)
        results.append(('page declares a GA_ID constant', m is not None))
        shipped = m.group(1) if m else ''
        results.append(('shipped GA_ID looks like a GA4 measurement ID',
                        bool(re.fullmatch(r'G-[A-Z0-9]{6,12}', shipped))))

        # --- Both IDs set: one script, two configs ------------------------
        gtm, configs, errs = await configs_and_requests(
            br, 'AW-1234567890', 'G-TESTID1234')
        results.append(('both set: gtag script requested exactly once',
                        len(gtm) == 1))
        results.append(('both set: Ads config fires',
                        'AW-1234567890' in configs))
        results.append(('both set: GA4 config fires',
                        'G-TESTID1234' in configs))
        results.append(('both set: no page errors', errs == []))

        # --- GA only: gtag must still load, keyed on the GA id ------------
        gtm, configs, errs = await configs_and_requests(br, '', 'G-TESTID1234')
        results.append(('GA only: gtag script still requested', len(gtm) == 1))
        results.append(('GA only: script keyed on the GA id',
                        bool(gtm) and 'G-TESTID1234' in gtm[0]))
        results.append(('GA only: GA4 config fires',
                        configs == ['G-TESTID1234']))
        results.append(('GA only: no page errors', errs == []))

        # --- Ads only: unchanged from before this feature -----------------
        gtm, configs, errs = await configs_and_requests(br, 'AW-1234567890', '')
        results.append(('Ads only: gtag script requested once', len(gtm) == 1))
        results.append(('Ads only: Ads config fires, GA does not',
                        configs == ['AW-1234567890']))

        # --- Neither set: no third-party script at all --------------------
        gtm, configs, errs = await configs_and_requests(br, '', '')
        results.append(('neither set: no gtag script requested', len(gtm) == 0))
        results.append(('neither set: no config calls', configs == []))
        results.append(('neither set: no page errors', errs == []))

        # --- GA4 on must not break Ads conversions ------------------------
        pg = await br.new_page()
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.route('**/googletagmanager.com/**', lambda route: route.fulfill(
            status=200, content_type='application/javascript',
            body='window.__gtagLoaded=true;'))
        body = page('AW-1234567890', 'G-TESTID1234').replace(
            "signup:          'AW-18557167080/tJnTCLqDg78dEOjL35BF'",
            "signup:          'AW-1234567890/AbC-D_efGh'")
        await pg.set_content(body)
        await pg.wait_for_timeout(400)
        ev = await pg.evaluate("""() => {
          window.trackConversion('signup');
          return (window.dataLayer || []).filter(a => a && a[0] === 'event')
                 .map(a => a[2] && a[2].send_to);
        }""")
        await pg.close()
        results.append(('GA4 on: Ads conversion still fires',
                        any(str(s).endswith('AbC-D_efGh') for s in ev)))
        results.append(('GA4 on: conversion raises no errors', errs == []))

        # --- Only one gtag <script> ends up in the real page --------------
        tags = re.findall(r'googletagmanager\.com/gtag/js', src)
        results.append(('index.html references the gtag loader exactly once',
                        len(tags) == 1))

        await br.close()
        ok = sum(1 for _, v in results if v)
        for name, v in results:
            print(f"{'PASS' if v else 'FAIL'}  {name}")
        print(f"\n{ok}/{len(results)} passed")
        return 0 if ok == len(results) else 1

raise SystemExit(asyncio.run(main()))
