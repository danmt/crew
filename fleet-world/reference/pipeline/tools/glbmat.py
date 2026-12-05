import json,struct,sys
for p in sys.argv[1:]:
    b=open(p,'rb').read(); n=struct.unpack('<I',b[12:16])[0]; j=json.loads(b[20:20+n])
    print("==",p, "images",[i.get('name',i.get('uri')) for i in j.get('images',[])])
    for m in j['materials']:
        print("  ",m['name'],m.get('emissiveFactor'),'emTex' if 'emissiveTexture' in m else '', m.get('extensions',{}).get('KHR_materials_emissive_strength'), m.get('pbrMetallicRoughness',{}).get('baseColorFactor'))
