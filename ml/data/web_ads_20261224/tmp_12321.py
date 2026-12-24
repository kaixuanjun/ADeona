import re, urllib.request as req, pathlib, json
base='http://www.12321.cn'
html=req.urlread(base+'/warn', decode='utf-8')
ids=re.findall(r'[?&]aid=(\d+)', html)
print('ids', len(ids), sorted(set(ids), key=int, reverse=True)[:40])
