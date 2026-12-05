# stage 15: a droid's lights are its own (a warm work light); the crew slot colour stays on its floor ring and name label
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)
R('if(m.userData.slotTint)m.emissive.set(sc);EM.push(', 'if(m.userData.slotTint)m.emissive.set(0xffd2a0);EM.push(')
open("index.html", "w").write(s)
print("stage15 ok")
# the sun's shadow had no bias: concentric acne arcs on the floor and faint striping on the droids
s = open("index.html").read()
a = 'sun.shadow.mapSize.set(2048,2048);'
assert s.count(a) == 1
s = s.replace(a, 'sun.shadow.mapSize.set(2048,2048);sun.shadow.normalBias=.03;sun.shadow.bias=-.0005;')
open("index.html", "w").write(s)
