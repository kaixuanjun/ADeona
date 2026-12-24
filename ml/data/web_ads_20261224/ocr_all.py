import sys, glob
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from rapidocr import RapidOCR
ocr = RapidOCR()
for f in sorted(glob.glob('ml/data/web_ads_20261224/images/*')):
    try:
        r = ocr(f)
        print('\n### ' + f.split('\\')[-1])
        print(' '.join(r.txts))
    except Exception as e:
        print('\n### ' + f + ' ERROR ' + str(e))
