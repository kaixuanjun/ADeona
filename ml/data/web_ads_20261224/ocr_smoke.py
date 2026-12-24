import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from rapidocr import RapidOCR
ocr = RapidOCR()
res = ocr('ml/data/web_ads_20261224/images/12321_12161_0.png')
print('===TYPE', type(res))
print('===ATTRS', [x for x in dir(res) if not x.startswith('_')])
print('===STR')
print(str(res))
print('===TXTS', getattr(res, 'txts', None))
