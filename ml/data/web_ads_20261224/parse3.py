import sys, re, glob
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
for f in sorted(glob.glob(r'ml/data/web_ads_20261224/12321_aid_*.html')):
    s=open(f, encoding='utf-8', errors='ignore').read()
    t=re.search(r'<title>(.*?)</title>', s, re.S); title=t.group(1).strip() if t else f
    text=re.sub(r'<script.*?</script>|<style.*?</style>', '', s, flags=re.S)
    text=re.sub(r'<[^>]+>', '\n', text)
    text=''.join([x.strip() for x in text.splitlines() if x.strip()])
    qs=re.findall('\u201c([^\u201d]{6,80})\u201d', text)
    print('\n###', title)
    for q in qs[:25]: print(' Q:', q)

