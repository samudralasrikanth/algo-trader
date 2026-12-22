"""Procedural 3D alien console short. Run with Blender 4.5 in background."""
import bpy
import math
import os
import random
import sys
import wave
from mathutils import Vector

random.seed(9)
args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
voice_dir, output_dir = args[:2]
preview = "--preview" in args
os.makedirs(output_dir, exist_ok=True)
FPS = 16
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
scene.render.engine = "CYCLES" if "--cycles" in args else "BLENDER_EEVEE_NEXT"
scene.render.resolution_x = 832
scene.render.resolution_y = 468
scene.render.resolution_percentage = 100
scene.render.fps = FPS
scene.eevee.taa_render_samples = 24
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
scene.world.use_nodes = True
scene.world.node_tree.nodes.get("Background").inputs["Color"].default_value=(.055,.12,.20,1)
scene.world.node_tree.nodes.get("Background").inputs["Strength"].default_value=.55
scene.render.film_transparent = False

def mat(name, color, metallic=0, rough=.4, emission=None, strength=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color,1)
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = (*color,1)
    p.inputs["Metallic"].default_value = metallic
    p.inputs["Roughness"].default_value = rough
    if emission:
        p.inputs["Emission Color"].default_value = (*emission,1)
        p.inputs["Emission Strength"].default_value = strength
    return m

metal=mat("Titanium",(.035,.065,.085),.8,.26)
edge=mat("Machined brass",(.32,.15,.045),.8,.27)
suit=mat("Midnight ceramic suit",(.025,.048,.075),.52,.32)
skin=mat("Alien jade",(.13,.31,.27),.16,.34)
ridge=mat("Alien crest",(.08,.19,.16),.35,.3)
eye=mat("Obsidian eyes",(.006,.012,.018),.55,.12)
cyan=mat("Hologram cyan",(.03,.43,.48),.3,.22,(.03,.65,.8),3)
amber=mat("Amber lights",(.7,.27,.04),.4,.25,(1,.31,.035),3)
mouthmat=mat("Mouth interior",(.025,.008,.018),0,.45)
human=mat("Human skin",(.43,.22,.13),0,.45)
cloth=mat("Explorer clothing",(.07,.12,.17),.1,.68)
hair=mat("Hair",(.025,.017,.018),.1,.65)
ground=mat("Earth soil",(.11,.17,.09),0,.9)
leaf=mat("Foliage",(.055,.20,.10),0,.8)
rock=mat("Rock",(.13,.17,.18),.1,.85)

def surface_detail(material, scale, strength, distance):
    nodes=material.node_tree.nodes; links=material.node_tree.links
    noise=nodes.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value=scale
    noise.inputs["Detail"].default_value=3
    bump=nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value=strength
    bump.inputs["Distance"].default_value=distance
    links.new(noise.outputs["Fac"],bump.inputs["Height"])
    links.new(bump.outputs["Normal"],nodes.get("Principled BSDF").inputs["Normal"])
for m,sc,st,di in [(skin,75,.22,.012),(suit,110,.20,.008),(metal,65,.13,.006),
                    (ground,32,.5,.055),(rock,14,.45,.045),(leaf,18,.4,.035)]:
    surface_detail(m,sc,st,di)

def finish(o,m,smooth=True):
    o.data.materials.append(m)
    if smooth and o.type == "MESH":
        for p in o.data.polygons: p.use_smooth=True
    return o

def uv(name, loc, scale, m, seg=32):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=max(12,seg//2), location=loc)
    o=bpy.context.object
    o.name=name
    o.scale=scale
    return finish(o,m)

def cube(name, loc, scale, m, bevel=.06):
    bpy.ops.mesh.primitive_cube_add(size=2,location=loc)
    o=bpy.context.object
    o.name=name
    o.scale=scale
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    o.data.materials.append(m)
    if bevel:
        b=o.modifiers.new("Rounded edges","BEVEL"); b.width=bevel; b.segments=3
        o.modifiers.new("Weighted normals","WEIGHTED_NORMAL")
    return o

def ring(name, loc, radius, tube, m, rot=(0,0,0)):
    bpy.ops.mesh.primitive_torus_add(major_radius=radius,minor_radius=tube,
        major_segments=64,minor_segments=12,location=loc,rotation=rot)
    o=bpy.context.object; o.name=name
    return finish(o,m)

def light(name,loc,color,power,size,target):
    d=bpy.data.lights.new(name,"AREA"); d.energy=power; d.color=color; d.shape="DISK"; d.size=size
    o=bpy.data.objects.new(name,d); bpy.context.collection.objects.link(o); o.location=loc
    o.rotation_euler=(Vector(target)-o.location).to_track_quat("-Z","Y").to_euler()
    return o

def cam(name,loc,target,lens):
    d=bpy.data.cameras.new(name); o=bpy.data.objects.new(name,d)
    bpy.context.collection.objects.link(o); o.location=loc
    o.rotation_euler=(Vector(target)-o.location).to_track_quat("-Z","Y").to_euler()
    d.lens=lens
    return o

# The chamber occupies the origin. The Earth set is 40 units away.
cube("Chamber floor",(0,0,-.12),(7,7,.12),metal)
for y in range(-5,6):
    cube("Floor inlay",(0,y,-.003),(6,.012,.008),edge,0)
cube("Rear wall",(0,4,2.5),(7,.18,3),metal)
for x in range(-6,7):
    cube("Wall rib",(x,3.73,2.5),(.055,.13,2.8),edge,.035)
    cube("Wall light",(x+.15,3.56,2.8),(.018,.025,1.6),cyan,.01)
# A viewport with a distant Earth.
cube("Viewport frame",(0,3.43,2.7),(2.8,.12,1.8),edge,.16)
cube("Viewport dark",(0,3.26,2.7),(2.65,.09,1.65),eye,.15)
planet=mat("Distant ocean and continents",(.03,.13,.24),.3,.34,(.01,.045,.08),.35)
pn=planet.node_tree.nodes; pl=planet.node_tree.links
noise=pn.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value=5.5
noise.inputs["Detail"].default_value=5
ramp=pn.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position=.46; ramp.color_ramp.elements[0].color=(.012,.08,.22,1)
ramp.color_ramp.elements[1].position=.60; ramp.color_ramp.elements[1].color=(.16,.32,.17,1)
pl.new(noise.outputs["Fac"],ramp.inputs[0])
pl.new(ramp.outputs["Color"],pn.get("Principled BSDF").inputs["Base Color"])
uv("Earth beyond viewport",(0,3.02,2.8),(1.36,.22,1.36),planet,64)

# Alien body and facial features.
uv("Pelvis",(0,.1,.87),(.36,.24,.25),suit)
uv("Torso",(0,.1,1.30),(.46,.25,.53),suit)
uv("Chest plate",(0,-.105,1.43),(.34,.11,.31),metal)
ring("Collar",(0,.08,1.70),.22,.048,edge)
uv("Neck",(0,.08,1.76),(.15,.15,.22),skin)
headroot=bpy.data.objects.new("Head animation",None)
bpy.context.collection.objects.link(headroot)
headroot.location=(0,.06,1.88)
def headpart(o):
    o.parent=headroot
    o.location-=headroot.location
    return o
headpart(uv("Cranium",(0,.05,2.12),(.35,.28,.43),skin,48))
headpart(uv("Crest",(0,.13,2.40),(.21,.24,.23),ridge))
for side in (-1,1):
    e=headpart(uv("Eye",(side*.19,-.19,2.16),(.145,.095,.18),eye))
    e.rotation_euler[1]=side*-.25
    headpart(uv("Iris",(side*.19,-.276,2.16),(.036,.018,.075),cyan))
    headpart(uv("Temple ridge",(side*.32,.035,2.08),(.09,.13,.22),ridge))
headpart(uv("Nose ridge",(0,-.21,2.10),(.06,.08,.10),ridge))
jaw=headpart(uv("Jaw",(0,-.10,1.93),(.22,.18,.13),skin))
mouth=headpart(uv("Speaking mouth",(0,-.329,1.95),(.105,.014,.031),mouthmat))
for z in (1.917,1.983):
    headpart(uv("Lip",(0,-.294,z),(.12,.019,.012),ridge))
# Shoulder and articulated arm segments use tracked endpoints.
def endpoint(name,loc):
    o=bpy.data.objects.new(name,None); bpy.context.collection.objects.link(o); o.location=loc
    return o

def segment(name,a,b,r,m):
    o=uv(name,(0,0,0),(r,r,1),m)
    mid=endpoint(name+" midpoint",(0,0,0))
    c2=mid.constraints.new("COPY_LOCATION"); c2.target=a
    c3=mid.constraints.new("COPY_LOCATION"); c3.target=b; c3.influence=.5
    c=o.constraints.new("COPY_LOCATION"); c.target=mid
    c=o.constraints.new("DAMPED_TRACK"); c.target=b; c.track_axis="TRACK_Z"
    driver=o.driver_add("scale",2).driver
    var=driver.variables.new(); var.name="distance"; var.type="LOC_DIFF"
    var.targets[0].id=a; var.targets[1].id=b
    driver.expression="distance / 2 + 0.025"
    return o

hands=[]
for side in (-1,1):
    shoulder=endpoint("Shoulder",(side*.40,.08,1.53))
    elbow=endpoint("Elbow",(side*.57,-.08,1.20))
    wrist=endpoint("Wrist",(side*.53,-.31,1.04))
    uv("Shoulder armor",(side*.41,.08,1.52),(.19,.23,.19),metal)
    segment("Upper arm",shoulder,elbow,.115,suit)
    segment("Forearm",elbow,wrist,.105,metal)
    hand=uv("Hand",(0,0,0),(.115,.16,.09),skin)
    bpy.ops.object.select_all(action="DESELECT")
    hand.select_set(True); bpy.context.view_layer.objects.active=hand
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    c=hand.constraints.new("COPY_LOCATION"); c.target=wrist
    for finger in range(4):
        f=uv("Finger",((finger-1.5)*.048,-.14,-.015),(.027,.105,.034),skin,16)
        f.parent=hand
    f=uv("Thumb",(-side*.11,-.045,-.015),(.045,.085,.045),skin,16); f.parent=hand
    hands.append(wrist)

# Console with illuminated controls and holographic avatar.
cube("Console pedestal",(0,-1.28,.58),(.72,.37,.58),metal,.16)
desk=cube("Console panel",(0,-1.20,1.17),(1.10,.59,.10),metal,.12)
desk.rotation_euler[0]=math.radians(12)
for i in range(7):
    uv("Control",(-.82+i*.27,-1.48,1.19),(.085,.085,.035),amber if i==3 else cyan)
ring("Projector",(0,-.97,1.32),.30,.035,edge)
ring("Projector light",(0,-.97,1.35),.24,.018,cyan)
def person(prefix, origin, scale, bodymat, facemat, hairmat=None):
    root=endpoint(prefix+" root",origin)
    def part(name,loc,sz,ma):
        o=uv(prefix+" "+name,tuple(origin[j]+loc[j]*scale for j in range(3)),
             tuple(v*scale for v in sz),ma,24)
        o.parent=root
        o.location-=root.location
        return o
    part("body",(0,0,1.10),(.24,.15,.37),bodymat)
    part("head",(0,-.015,1.57),(.15,.14,.19),facemat)
    if hairmat:
        part("hair",(0,.01,1.68),(.155,.14,.10),hairmat)
        part("nose",(0,-.15,1.55),(.035,.047,.045),facemat)
        for side in (-1,1):
            part("eye",(side*.058,-.137,1.59),(.026,.016,.019),hairmat)
            part("ear",(side*.15,0,1.55),(.028,.035,.049),facemat)
    for side in (-1,1):
        part("leg",(side*.12,0,.52),(.10,.11,.44),bodymat)
        part("boot",(side*.12,-.055,.12),(.105,.18,.10),metal if hairmat else bodymat)
        part("arm",(side*.29,0,1.06),(.09,.10,.34),bodymat)
    return root
holo=person("Selected avatar",(0,-.97,1.40),.43,cyan,cyan)
holo.scale=(.001,.001,.001)
holo.keyframe_insert(data_path="scale",frame=1)

# Lighting and cameras.
light("Soft key",(-3,-4,5),(.38,.70,1),650,4,(0,0,1.5))
light("Warm rim",(2,2,4),(1,.43,.13),850,3,(0,0,1.6))
light("Console bounce",(0,-1.4,2.2),(.08,.85,1),70,1,(0,0,1.8))
cam1=cam("01 Alien speaks",(2.6,-4.0,2.25),(0,-.32,1.75),47)
cam2=cam("02 Select avatar",(1.9,-3.15,2.45),(.20,-.78,1.70),42)

# Earth landing set.
cube("Earth terrain",(40,0,-.18),(7,7,.18),ground,.1)
for i in range(24):
    x=40+random.uniform(-6,6); y=random.uniform(-5,6)
    if abs(x-40)<1.3 and abs(y)<2: continue
    uv("Stone",(x,y,.05),(random.uniform(.10,.42),random.uniform(.12,.4),random.uniform(.08,.30)),rock,16)
for i in range(28):
    x=40+random.uniform(-6,6); y=random.uniform(1.5,6)
    uv("Tree trunk",(x,y,.3),(.05,.05,.35),edge,12)
    uv("Tree crown",(x,y,.70),(.30,.31,.48),leaf,16)
for i in range(10):
    uv("Distant hills",(34+i*1.4,5.8,-.2),(1.8,1.4,random.uniform(.8,2.1)),rock,20)
light("Sunrise",(37,-3,6),(1,.66,.33),1100,5,(40,0,0))
light("Sky fill",(42,1,5),(.27,.55,1),500,4,(40,0,1))
earthperson=person("Landed human",(40,0,0),1.1,cloth,human,hair)
earthperson.scale=(.001,.001,.001)
earthperson.keyframe_insert(data_path="scale",frame=1)
# A translucent projection made of animated light rings.
landingrings=[]
for k in range(4):
    landingrings.append(ring("Landing pulse",(40,0,.18+k*.5),.55,.018,cyan))
cam3=cam("03 Earth landing",(42.8,-4.5,2.0),(40,0,1.05),44)
cam4=cam("04 Alien closeup",(1.15,-2.5,2.12),(0,0,1.99),57)

# Dialogue determines shot lengths and mouth motion.
audio=[]
for i in range(1,4):
    with wave.open(os.path.join(voice_dir,f"{i:02d}.wav")) as w:
        rate=w.getframerate()
        import array
        samples=array.array("h",w.readframes(w.getnframes()))
        audio.append((rate,samples))
lengths=[len(s)/r for r,s in audio]
durations=[lengths[0]+.9,lengths[1]+1.0,3.5,lengths[2]+1.0]
starts=[1]
for d in durations: starts.append(starts[-1]+math.ceil(d*FPS))
scene.frame_start=1
scene.frame_end=starts[-1]-1
for f,c in zip(starts,(cam1,cam2,cam3,cam4)):
    marker=scene.timeline_markers.new(c.name,frame=f); marker.camera=c
scene.camera=cam1
# Move each camera gently through its shot.
for i,c in enumerate((cam1,cam2,cam3,cam4)):
    initial=c.location.copy()
    direction=c.rotation_euler.to_quaternion() @ Vector((0,0,-1))
    c.keyframe_insert(data_path="location",frame=starts[i])
    c.location=initial+direction*(.20 if i != 2 else .38)
    c.keyframe_insert(data_path="location",frame=starts[i+1]-1)

def key(obj,prop,val,frame):
    setattr(obj,prop,val); obj.keyframe_insert(data_path=prop,frame=frame)

# Hand reaches toward the selected control in shot one and two.
wrist=hands[1]
for f,loc in [(1,(.53,-.31,1.04)),(starts[1]-10,(.65,-.64,1.36)),
              (starts[1]+3,(.72,-1.40,1.42)),(starts[1]+12,(.72,-1.40,1.30)),
              (starts[2]-2,(.53,-.31,1.04))]:
    key(wrist,"location",loc,f)
for f,sc in [(1,(.001,)*3),(starts[1],(.001,)*3),(starts[1]+9,(1,)*3),
             (starts[2]-5,(1,)*3),(starts[2],(.001,)*3)]:
    key(holo,"scale",sc,f)
for f,sc in [(1,(.001,)*3),(starts[2],(.001,)*3),(starts[2]+18,(1,)*3)]:
    key(earthperson,"scale",sc,f)
for k,o in enumerate(landingrings):
    for f,s in [(1,.001),(starts[2],.001),(starts[2]+4+k*3,.5),
                (starts[2]+18+k*2,1.9),(starts[3]-1,.001)]:
        key(o,"scale",(s,s,s),f)
# Mouth opens to the voice energy envelope. Head turns while speaking.
base_mouth=mouth.scale.copy()
for ai,shot in enumerate((0,1,3)):
    rate,samples=audio[ai]; begin=starts[shot]+round(.35*FPS)
    for n in range(math.ceil(lengths[ai]*FPS)+1):
        lo=int(n*rate/FPS); hi=min(len(samples),int((n+1)*rate/FPS))
        chunk=samples[lo:hi]
        rms=math.sqrt(sum(float(v)**2 for v in chunk)/max(1,len(chunk)))/32768
        opening=min(1,max(0,(rms-.008)*14))
        key(mouth,"scale",(base_mouth.x,base_mouth.y,base_mouth.z*(.25+2.5*opening)),begin+n)
        key(headroot,"rotation_euler",(0, .035*math.sin(n*.19), .11*math.sin(n*.06)),begin+n)
    key(mouth,"scale",(base_mouth.x,base_mouth.y,base_mouth.z*.25),begin+math.ceil(lengths[ai]*FPS)+1)
# Keep the alien's head still between dialogue shots.
for f in (1,starts[2],starts[3]):
    key(headroot,"rotation_euler",(0,0,0),f)

scene.render.filepath=os.path.join(output_dir,"frame_")
if preview:
    for f in (1,starts[1]+12,starts[2]+23,starts[3]+12):
        scene.frame_set(f)
        scene.render.filepath=os.path.join(output_dir,f"preview_{f:04d}.png")
        bpy.ops.render.render(write_still=True)
else:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(output_dir,"alien_scene.blend"))
    bpy.ops.render.render(animation=True)
with open(os.path.join(output_dir,"timing.txt"),"w") as f:
    f.write(str(starts)+"\n"+str(durations)+"\n")
