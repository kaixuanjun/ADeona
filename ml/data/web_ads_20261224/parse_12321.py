import re, glob, pathlib, json
files=sorted(glob.glob(r'ml/data/web_ads_20261224/12321_aid_*.html'))
out=[]
for f in files:
    s=open(f, encoding='utf-8').read()
    title=re.search(r'<title>(.*?)</title>', s, re.S)
    title=title.group(1).strip() if title else pathlib.stem(f)
    if '关于12321' in s:
        body=s.split('防骗预警 - 正文')[1].split('关于12321')[0]
    else:
        body=s
    body=re.sub(r'<script.*?</script>|<style.*?</style>', '', body, flags=re.S)
    text=re.sub(r'<[^>]+>', '\n', body)
    text=re.sub(r'&[a-zA-Z]+;', ' ', text)
    text=''.join([x.strip() for x in text.splitlines() if x.strip()])
    out.append((title, text))
    print('\n###', title)
    for m in re.findall(r'“([^”]{4,90})”', text):
        print(' Q:', m)
    for sent in re.split(r'[。；！？\n]', text):
        if re.search(r'短信|私信|话术|收到|声称|内容为|内容称|信息称', sent) and 8 <= len(sent) <= 120 and '12321' not in sent:
            print(' S:', sent.strip())

