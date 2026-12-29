# SPDX-License-Identifier: GPL-3.0-only
"""Private experiment notebook. No shared dashboard or network access."""
from pathlib import Path
import sqlite3
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QApplication,QComboBox,QDialog,QFileDialog,QFormLayout,
    QHBoxLayout,QLabel,QLineEdit,QListWidget,QPlainTextEdit,QPushButton,
    QVBoxLayout)
from velvet_interface import experiment_memory as mem

STYLE = """
QDialog {background:#f7f4eb}
QLabel {color:#263348}
QLabel#title {font-size:19px;font-weight:bold;color:#762746}
QPushButton {background:#eae0d1;min-height:33px;padding:0 10px;border-radius:5px}
QPushButton#primary {background:#762746;color:white}
QPushButton:disabled {color:#817a73;background:#eee9df}
QPlainTextEdit,QLineEdit,QListWidget,QComboBox {background:white;border:1px solid #d5c7b9;
 padding:5px;selection-background-color:#225466;selection-color:white}
QListWidget::item {padding:9px 4px}
QPlainTextEdit#review {font-size:14px;background:#102939;color:#e6f1fa;padding:12px}
"""


def label(text,title=False):
    w=QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setText(text)
    if title:
        w.setObjectName("title")
    return w


def row(root):
    r=QHBoxLayout()
    root.addLayout(r)
    return r


def button(layout,name,action,primary=False):
    b=QPushButton(name)
    layout.addWidget(b)
    if primary:
        b.setObjectName("primary")
    b.clicked.connect(lambda: action())
    return b


def panel(text):
    p=QPlainTextEdit()
    p.setObjectName("review")
    p.setReadOnly(True)
    p.setPlainText(text)
    return p


class Edit(QDialog):
    def __init__(self,owner,d,name="",parent=None):
        super().__init__(owner)
        self.setWindowTitle("Eleanor • Record an experiment")
        self.resize(710,555)
        self.setStyleSheet(STYLE)
        self.owner=owner
        self.parent_key=parent
        self.source=d["report"]
        root=QVBoxLayout(self)
        root.addWidget(label("ELEANOR   /   "+("Simulation report" if self.source else "Owner observation"),True))
        form=QFormLayout()
        root.addLayout(form)
        self.name=QLineEdit(name)
        self.name.setReadOnly(bool(parent))
        self.name.setMaxLength(48)
        form.addRow("Title",self.name)
        self.domain=QComboBox()
        self.domain.addItems(mem.DOMAINS)
        self.domain.setCurrentText(d["domain"])
        self.domain.setEnabled(not self.source)
        form.addRow("Area",self.domain)
        self.fields={}
        for k,title in (("subject","Question"),("conditions","Setup and units"),
                        ("result","Observed result"),("lesson","Owner note"),("tags","Search tags")):
            f=QPlainTextEdit()
            f.setPlainText(d[k])
            if k in ("subject","tags"):
                f.setFixedHeight(47)
            f.setReadOnly(bool(self.source) and k not in ("lesson","tags"))
            form.addRow(title,f)
            self.fields[k]=f
        self.status=label("Only reviewed drafts enter active recall.")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        actions=row(root)
        button(actions,"Cancel",self.reject)
        button(actions,"Save draft",self.save,True)

    def save(self):
        try:
            values={k:f.toPlainText().strip() for k,f in self.fields.items()}
            doc=mem.record(self.domain.currentText(),source=self.source,**values)
            self.key=self.owner.store.stage(self.name.text().strip(),mem.encode(doc),self.parent_key)
            self.accept()
        except (ValueError,KeyError,OSError,RuntimeError,sqlite3.Error) as exc:
            self.status.setText(str(exc)[:180])


class Comparison(QDialog):
    def __init__(self,owner,first,second):
        super().__init__(owner)
        self.setStyleSheet(STYLE)
        self.setWindowTitle("Eleanor • Compare experiments")
        self.resize(996,548)
        root=QVBoxLayout(self)
        root.addWidget(label("ELEANOR   /   Compare experiments",True))
        cards=row(root)
        for title,d in (first,second):
            column=QVBoxLayout()
            cards.addLayout(column,1)
            column.addWidget(label(title,True))
            column.addWidget(panel(mem.describe(d)),1)
        self.diff=panel(mem.compare(first[1],second[1]))
        self.diff.setFixedHeight(107)
        root.addWidget(self.diff)
        button(root,"Back",self.accept)


class Notebook(QDialog):
    def __init__(self,owner):
        super().__init__(owner)
        self.setWindowTitle("Eleanor • Private experiment memory")
        self.resize(970,555)
        self.setStyleSheet(STYLE)
        self.store=mem.Memory(owner.store)
        self.pin=None
        root=QVBoxLayout(self)
        top=row(root)
        top.addWidget(label("ELEANOR   /   Experiment memory",True),1)
        self.action(top,"New observation",self.new,True)
        self.action(top,"Import JSON",self.load)
        button(top,"Back",self.reject)
        bar=row(root)
        self.query=QLineEdit()
        self.query.setPlaceholderText("Search titles, questions, conditions, results and notes")
        bar.addWidget(self.query,1)
        self.filter=QComboBox()
        self.filter.addItems(["Active","Drafts","History"])
        bar.addWidget(self.filter)
        self.action(bar,"Refresh",self.refresh)
        middle=row(root)
        self.listing=QListWidget()
        middle.addWidget(self.listing,2)
        self.details=panel("")
        middle.addWidget(self.details,3)
        self.status=label("")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        actions=row(root)
        self.publish=self.action(actions,"Review draft",self.review,True)
        self.revise=self.action(actions,"Revise",self.revision)
        self.replay=self.action(actions,"Replay",self.verify)
        self.pin_btn=self.action(actions,"Pin",self.pin_current)
        self.compare_btn=self.action(actions,"Compare",self.compare)
        self.export_btn=self.action(actions,"Export",self.export)
        self.query.textChanged.connect(lambda _:self.render())
        self.filter.currentIndexChanged.connect(lambda _:self.render())
        self.listing.currentRowChanged.connect(lambda _:self.show_current())
        self.data=[]
        self.visible=[]
        self.run(self.refresh)

    def action(self,bar,name,fn,primary=False):
        return button(bar,name,lambda:self.run(fn),primary)

    def run(self,fn):
        try:
            fn()
        except (OSError,KeyError,ValueError,RuntimeError,TypeError,OverflowError,sqlite3.Error) as exc:
            self.status.setText("Unable to complete. "+str(exc)[:150])

    def refresh(self):
        self.data=[]
        self.render()
        blocked=0
        for key,name,version,state in self.store.records():
            try:
                rec,raw=self.store.retrieve(key)
                self.data.append((key,name,version,state,mem.validate(raw)))
            except (ValueError,KeyError,OSError,TypeError,RuntimeError):
                blocked+=1
        self.render()
        if blocked:
            self.status.setText("%d unreadable records excluded."%blocked)

    def render(self):
        words=self.query.text().casefold().split()
        states=("active","draft","superseded")
        self.visible=[r for r in self.data if r[3]==states[self.filter.currentIndex()]
                      and all(w in (r[1]+" "+mem.describe(r[4])).casefold() for w in words)]
        self.listing.clear()
        for _,name,version,state,d in self.visible:
            self.listing.addItem(name+"   "+version+"\n"+d["domain"]+"   /   "+state)
        if self.visible:
            self.listing.setCurrentRow(0)
        self.show_current()

    def show_current(self):
        i=self.listing.currentRow()
        r=self.visible[i] if 0<=i<len(self.visible) else None
        self.publish.setEnabled(bool(r and r[3]=="draft"))
        self.revise.setEnabled(bool(r and r[3]=="active"))
        self.replay.setEnabled(bool(r and r[4]["report"]))
        self.pin_btn.setEnabled(bool(r and r[3]=="active"))
        self.compare_btn.setEnabled(bool(r and self.pin and self.pin[0]!=r[0] and r[3]=="active"))
        self.export_btn.setEnabled(bool(r))
        self.details.setPlainText(mem.describe(r[4]) if r else "No matching entries in this view.")
        self.status.setText(("Pinned   "+self.pin[1] if self.pin else "Pin an active entry, then select another to compare.")
                            +"     •     %d visible"%len(self.visible))

    def current(self):
        r=self.visible[self.listing.currentRow()]
        rec,raw=self.store.retrieve(r[0])
        mem.check(mem.validate(raw)==r[4],"Selection changed. Refresh first.")
        return r,rec,raw

    def focus(self,key,tab):
        self.pin=None
        self.query.clear()
        self.filter.setCurrentIndex(tab)
        self.refresh()
        for i,r in enumerate(self.visible):
            if r[0]==key:
                self.listing.setCurrentRow(i)
                break

    def edit(self,d,name="",parent=None):
        dlg=Edit(self,d,name,parent)
        if dlg.exec_():
            self.focus(dlg.key,1)

    def new(self):
        self.edit(mem.record("Mechanical assembly","","",""))

    def load(self):
        name,_=QFileDialog.getOpenFileName(self,"Choose a C68 report or C69 record","","JSON (*.json)")
        if name:
            raw=mem.read(Path(name))
            doc=mem.parse(raw)
            if doc.get("schema")==mem.SCHEMA:
                d=mem.validate(raw)
                self.edit(d)
                return
            d=mem.imported(doc)
            self.edit(d,"Governor %d rpm"%d["report"]["motion"]["governor"]["target"])

    def revision(self):
        r,_,_=self.current()
        self.edit(r[4],r[1],r[0])

    def review(self):
        r,rec,raw=self.current()
        dlg=QDialog(self)
        dlg.resize(700,480)
        dlg.setWindowTitle("Private owner review")
        root=QVBoxLayout(dlg)
        root.addWidget(label(r[1]+"   "+r[2],True))
        root.addWidget(panel(mem.describe(r[4])+"\n\nComplete record\n"+raw.decode()))
        root.addWidget(label("Publishing makes this revision active in the private catalog."))
        bar=row(root)
        button(bar,"Keep draft",dlg.reject)
        button(bar,"Publish privately",dlg.accept,True)
        if dlg.exec_():
            self.focus(self.store.publish(r[0],rec),0)

    def verify(self):
        r,_,_=self.current()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            bad=mem.replay(r[4]["report"])
        finally:
            QApplication.restoreOverrideCursor()
        self.status.setText("Replay mismatch   "+" / ".join(bad) if bad else
                            "Replay matched both simulated runs. No hardware measurements verified.")

    def pin_current(self):
        r,_,_=self.current()
        self.pin=r
        self.show_current()

    def compare(self):
        r,rec,_=self.current()
        saved,raw=self.store.retrieve(self.pin[0])
        mem.check(saved.lifecycle_state==rec.lifecycle_state=="active","Choose two active entries.")
        Comparison(self,(saved.title,mem.validate(raw)),(rec.title,r[4])).exec_()

    def export(self):
        r,_,raw=self.current()
        path,_=QFileDialog.getSaveFileName(self,"New private copy",r[1]+".json","JSON (*.json)")
        if path:
            with open(path,"xb") as file:
                file.write(raw)
            self.status.setText("Saved a separate copy including notes and source data.")
