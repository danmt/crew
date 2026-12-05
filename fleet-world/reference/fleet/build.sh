cd /home/claude/droids/fleet; for p in patch patch2 patch3 patch4 patch5 patch6 patch7 patch8 patch9 patch10 patch11 patch12 patch13 patch14 patch15 patch16 patch16b patch17 patch18 patch19 patch20 patch21 patch22 patch23 patch24 patch25 patch26 patch27 patch28 patch29; do python3 $p.py >/dev/null || echo FAIL $p; done; python3 mktest.py
python3 - <<'P'
import re,subprocess
s=open('/home/claude/droids/fleet/index.html').read()
for i,m in enumerate(re.finditer(r'<script>(.*?)</script>',s,re.S)):
  open('/tmp/sc%d.js'%i,'w').write(m.group(1)); r=subprocess.run(['node','--check','/tmp/sc%d.js'%i],capture_output=True,text=True); print('script',i,'ok' if r.returncode==0 else r.stderr[:400])
P
