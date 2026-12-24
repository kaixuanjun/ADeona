import re, glob
files=sorted(glob.glob(r'ml/data/web_ads_20261224/12321_aid_*.html'))
KEY='\u77ed\u4fe1'
for f in files:
    s=open(f, encoding='utf-8', errors='ignore').read()
    title=re.search(r'<title>(.*?)</title>', s, re.S)
    title=title.group(1).strip() if title else f
    text=re.sub(r'<script.*?</script>|<style.*?</style>', '', s, flags=re.S)
    text=re.sub(r'<[^>]+>', '\n', text)
    text=''.join([x.strip() for x in text.splitlines() if x.strip()])
    print('\n###', title)
    for m in re.findall('\u201c([^\u201d]{4,90})\u201d', text):
        print(' Q:', m)
    for sent in re.split('[\u3002\uff1b\uff01\uff1f\n]', text):
        if re.search(KEY+'|私信|话术|收到|声称', sent) and 8 <= len(sent) <= 120 and '12321' not in sent:
            print(' S:', sent.strip())
