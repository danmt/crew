# stage 26: the call overlays never collide, the triage droid's face stays clear of its hand.
s = open("index.html").read()
def R(a, b, n=1):
    global s
    c = s.count(a)
    assert c == n, (c, a[:90])
    s = s.replace(a, b)
# the state pill goes top-right under the signal bars; the name chip gets the whole bottom line, with an ellipsis
R('#pcall .pst{position:absolute;right:5px;bottom:5px;', '#pcall .pst{position:absolute;right:5px;top:19px;')
R('#pcall .pnm{position:absolute;left:5px;bottom:5px;max-width:calc(100% - 56px);', '#pcall .pnm{position:absolute;left:5px;bottom:5px;max-width:calc(100% - 10px);box-sizing:border-box;')
# triage: its working clip bows the head (the dreadlocks fall over the face), so the camera sits a little below eye level
# and to the side, looking up into the face
R('f={ly:0,fw:0,d:2.1*hu,cy:(st==="silent"?1.1:.12)*hu,fov:28};', 'f={ly:0,fw:0,d:2.1*hu,cy:(st==="silent"?1.1:role==="triage"?-.22:.12)*hu,fov:28,sx:role==="triage"&&st!=="silent"?.3*hu:0};if(role==="triage"&&st!=="silent")PL.y-=.12*hu;')
R('PC.set(PL.x+ux*f.d,PL.y+f.cy,PL.z+uz*f.d);', 'PC.set(PL.x+ux*f.d-uz*(f.sx||0),PL.y+f.cy,PL.z+uz*f.d+ux*(f.sx||0));')
open("index.html", "w").write(s)
print("stage26 ok")
