# SPDX-License-Identifier: GPL-3.0-only
"""Assembly workshop commands, read-only reports and exploded sheets."""
from PyQt5.QtCore import Qt, QRect, QBuffer, QIODevice
from PyQt5.QtGui import QColor,QImage,QPainter,QFont
from PyQt5.QtWidgets import (QMenu,QInputDialog,QDialog,QVBoxLayout,QLabel,QListWidget,
                              QPushButton,QFileDialog,QDoubleSpinBox,QFormLayout)
import numpy as np
from velvet_interface import mechanics as m, assembly as a
from .solid_view import raster


def choose(owner,title,options):
    a.require(options,"No available choices.")
    text,ok = QInputDialog.getItem(owner,"Assembly",title,options,0,False)
    return options.index(text) if ok else None


def align(w):
    i = w.index()
    a.require(i>0,"Select the later component as the child.")
    j = choose(w,"Parent",["%02d  %s"%(k+1,p["name"]) for k,p in enumerate(w.parts[:i])])
    if j is None:
        return
    holes = m.bores(w.parts[j],w.meshes[j])
    k = choose(w,"Alignment",["Centre XY"]+["Bore %d   Ø%g   X%.2f Y%.2f"%(b+1,d,x,y)
                                            for b,(x,y,d) in enumerate(holes)])
    if k is None:
        return
    dz = w.parts[i]["position"][2]-w.parts[j]["position"][2]
    if k and w.parts[i]["mode"]=="fastener":
        dz = 0
    value,ok = QInputDialog.getDouble(w,"Z offset","From parent base (pins use head seat)",dz,-5000,5000,3)
    if ok:
        w.replace(i,dict(w.parts[i],mate=[j,k-1,value]))


def detach(w):
    i = w.index()
    p = dict(w.parts[i])
    p.pop("mate",None)
    w.replace(i,p)


def pins(w):
    i = w.index()
    holes = m.bores(w.parts[i],w.meshes[i])
    a.require(holes,"Select a part with bores.")
    k = choose(w,"Starting bore",["%02d   Ø%g   X%.2f Y%.2f"%(b+1,d,x,y)
                                   for b,(x,y,d) in enumerate(holes)])
    if k is None:
        return
    d = holes[k][2]
    indices = [j for j,h in enumerate(holes) if abs(h[2]-d)<1e-6]
    if len(indices)>1:
        mode = choose(w,"Placement",["One pin","All %d matching bores"%len(indices)])
        if mode is None:
            return
        if not mode:
            indices = [k]
    dialog = QDialog(w)
    dialog.setWindowTitle("Smooth head and shank • mm")
    form = QFormLayout(dialog)
    fields = []
    for label,default in (("Shank Ø",d*.9),("Under-head length",w.meshes[i].size[2]),
                          ("Head Ø",d*1.6),("Head height",d*.5),("Density g/cm³",7.85)):
        field = QDoubleSpinBox()
        field.setDecimals(3)
        field.setRange(.01,2000)
        field.setValue(default)
        fields.append(field)
        form.addRow(label,field)
    apply = QPushButton("Place pins")
    apply.clicked.connect(dialog.accept)
    form.addRow(apply)
    if dialog.exec_():
        w.parts,w.meshes = m.add_fasteners(w.parts,w.meshes,i,indices,*[f.value() for f in fields])
        w.populate(len(w.parts)-1)
    dialog.deleteLater()


def report(w):
    w.index()
    result = m.checks(w.parts,w.meshes)
    dialog = QDialog(w)
    dialog.setWindowTitle("Pair checks • assembled positions")
    dialog.resize(660,440)
    root = QVBoxLayout(dialog)
    root.addWidget(QLabel("Mesh approximation in mm • Contact includes intended mating faces"))
    listing = QListWidget()
    root.addWidget(listing)
    for i,j,state,value in sorted(result,key=lambda t:["Interference","Unchecked","Contact","Gap"].index(t[2])):
        listing.addItem("%02d / %02d   %s   %s    %s + %s" %
                        (i+1,j+1,state,("%.5f"%value if value is not None else ""),
                         w.parts[i]["name"],w.parts[j]["name"]))
    root.addWidget(QLabel("Curved revolutions are unchecked. Gap is the closest distance between surfaces."))
    close = QPushButton("Close")
    close.clicked.connect(dialog.accept)
    root.addWidget(close)
    dialog.exec_()
    dialog.deleteLater()


def sheet(parts,meshes,gap):
    """Numbered assembly view plus keyed component schedule."""
    scene = a.compose(parts,meshes,gap)
    colors = [[170,202,225],[235,160,96],[132,210,183],[227,196,134],[188,166,226]]
    palette = [colors[j%len(colors)] if p["mode"]!="fastener" else [213,219,229]
               for j,p in enumerate(parts)]
    scene.palette = np.repeat(palette,[len(t.triangles) for t in meshes],axis=0)
    img = QImage(1540,1120,QImage.Format_RGB32)
    img.fill(QColor("#0d202f"))
    q = QPainter(img)
    q.setRenderHint(QPainter.Antialiasing)
    def text(x,y,label,size,color="#edf3fa"):
        f = QFont("DejaVu Sans")
        f.setPixelSize(size)
        q.setFont(f)
        q.setPen(QColor(color))
        q.drawText(x,y,label)
    pixels = raster(scene,920,950,-32,65,1,(203,207,221))
    q.drawImage(0,90,QImage(pixels.data,920,950,2760,QImage.Format_RGB888))
    text(44,55,"ELEANOR    /    EXPLODED ASSEMBLY",30)
    text(950,55,"%02d PARTS    •    %.2f g"%(len(parts),scene.grams),26,"#ffcc8c")
    # Use the same projection as the depth renderer for leader anchors.
    ya,ti = np.radians([-32,65])
    c,s,t,u = np.cos(ya),np.sin(ya),np.cos(ti),np.sin(ti)
    pts = (scene.triangles-scene.size/2)@np.array([[c,-s,0],[-s*t,-c*t,u]]).T
    k = .83*min(920/np.ptp(pts[:,:,0]),950/np.ptp(pts[:,:,1]))
    start=0
    for j,(part,mesh) in enumerate(zip(parts,meshes)):
        group = pts[start:start+len(mesh.triangles)].reshape(-1,2)
        start += len(mesh.triangles)
        x,y = group[np.argmax(group[:,1] if part["mode"]=="fastener" else group[:,0])]
        x,y = round(460+k*x),round(565-k*y)
        if part["mode"]!="fastener":
            q.setPen(QColor("#c1dbea"))
            q.drawLine(x,y,847,y)
            x=866
        q.setBrush(QColor("#183445"))
        q.setPen(QColor("#ebf3f8"))
        q.drawEllipse(x-17,y-17,34,34)
        text(x-11,y+6,"%02d"%(j+1),17)
        y=124+76*j
        q.fillRect(947,y-21,6,46,QColor(*palette[j]))
        text(972,y,"%02d   %s"%(j+1,part["name"][:29]),21)
        text(1020,y+27,"%.2f × %.2f × %.2f mm    /    %.2f g"%(*mesh.size,mesh.mass(part["density"])),16,"#aac7d8")
    text(44,1080,"Expanded view   /   Not to scale",20,"#aac7d8")
    text(950,1080,"Item numbers match the CSV bill of materials",18,"#aac7d8")
    q.end()
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    a.require(img.save(buf,"PNG"),"Image export failed.")
    return bytes(buf.data())


def export(w,image):
    w.index()
    name,_ = QFileDialog.getSaveFileName(w,"Export private copy","Exploded.png" if image else "Parts.csv")
    if name:
        raw = sheet(w.parts,w.meshes,w.gap.value()) if image else m.bom(w.parts,w.meshes)
        with open(name,"xb") as stream:
            stream.write(raw)


def install(w,button):
    from .motion_view import open_study, clear_study
    menu = QMenu(w)
    menu.setStyleSheet("QMenu::item{padding:9px 18px} QMenu::item:selected{background:#772846;color:white}")
    button.setMenu(menu)
    for label,fn in (("Motion study",open_study),("Clear motion setup",clear_study),("Rotate / place",lambda _:w.place()),("Align centre or bore",align),
                     ("Detach alignment",detach),("Place fasteners",pins),("Check pairs",report),
                     ("Bill of materials • CSV",lambda owner:export(owner,False)),
                     ("Exploded drawing • PNG",lambda owner:export(owner,True))):
        menu.addAction(label).triggered.connect(lambda checked=False,f=fn:w.run(lambda:f(w)))
