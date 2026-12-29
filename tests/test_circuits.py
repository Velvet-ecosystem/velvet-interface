# SPDX-License-Identifier: GPL-3.0-only
import os
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from velvet_interface import circuits as c


class Wiring(unittest.TestCase):
    def test_examples(self):
        symbols=set()
        for d in (c.example(),c.indicator()):
            symbols.update(p["kind"] for p in d["parts"].values())
            self.assertEqual(c.decode(c.encode(d)),d)
            self.assertFalse(c.checks(d))
            for mode,n in (("BOM",len(d["parts"])),("Nets",len(c.nodes(d))),("Wires",len(d["wires"]))):
                table=c.table(d,mode).decode("utf-8-sig")
                self.assertEqual(len(list(csv.reader(io.StringIO(table)))),n+1)
        self.assertEqual(symbols,set(c.TYPES))

    def test_short(self):
        d=c.blank()
        d["parts"]=dict(V1=c.component("DC supply",100,100),S1=c.component("Switch",300,100))
        d["wires"]=[["V1.+","S1.1",[]],["S1.2","V1.-",[]]]
        self.assertFalse(c.checks(d))
        d["parts"]["S1"]["closed"]=True
        self.assertTrue(any("supply pins" in s for s in c.checks(d)))
        self.assertEqual(len(c.nets(d)),2)
        self.assertEqual(len(c.nets(d,True)),1)
        d["wires"].pop()
        self.assertEqual(len(c.checks(d)),2)

    def test_relay_isolation(self):
        d=c.blank()
        d["parts"]["K1"]=c.component("Relay",300,200,closed=True)
        self.assertEqual(len(c.nets(d,True)),3)
        self.assertIn(["K1.COM","K1.NO"],c.nets(d,True))
        self.assertIn(["K1.A1"],c.nets(d,True))

    def test_crossing(self):
        d=c.blank()
        d["parts"]=dict(R1=c.component("Resistor",200,100),R2=c.component("Resistor",200,300))
        d["wires"]=[["R1.1","R2.2",[[140,200],[260,200]]],
                    ["R1.2","R2.1",[[200,100],[200,300]]]]
        self.assertEqual(len(c.nets(d)),2)
        before=c.nets(d)
        d["parts"]["R1"].update(flip=True,x=400)
        self.assertEqual(c.nets(d),before)

    def test_invalid(self):
        for w in (["bad","S1.1",[]],["S1.1","S1.1",[]],["S1.1","F1.2",[]],
                  ["V1.+","K1.A1",[[99999,0]]]):
            d=c.example()
            d["wires"].append(w)
            with self.assertRaises(ValueError):
                c.encode(d)
        for raw in (b" "*131073,b'{"x":1,"x":2}',b'[]',b"bad"):
            with self.assertRaises(ValueError):
                c.decode(raw)
        d=c.example()
        d["parts"]["V1"]["value"]="=3+4"
        self.assertIn("'=3+4",c.table(d,"BOM").decode())

    def test_velour(self):
        try:
            import velours_library
        except ImportError:
            self.skipTest("Velour required")
        from velvet_interface.private_wearables import Collection
        from velvet_interface.engineering_projects import Projects,bundle,unpack
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()/"private"
            store=Projects(Collection(root))
            raw=bundle("PCB and electrical","Test",{c.FILE:c.encode(c.example())})
            draft=store.stage("Wiring",raw)
            key=store.publish(draft,store.retrieve(draft)[0])
            files=unpack(Projects(Collection(root)).retrieve(key)[1])[1]
            self.assertEqual(c.decode(files[c.FILE]),c.example())

    def test_editor(self):
        try:
            from PyQt5.QtWidgets import QApplication
            from PyQt5.QtTest import QTest
            from PyQt5.QtCore import QPoint,Qt
            from velvet_interface.surfaces.pyqt.circuit_view import CircuitDialog,png
        except ImportError:
            self.skipTest("Qt required")
        app=QApplication.instance() or QApplication([])
        dlg=CircuitDialog()
        dlg.resize(800,480)
        dlg.show()
        app.processEvents()
        self.assertLessEqual(dlg.width(),800)
        self.assertLessEqual(dlg.height(),480)
        def click(x,y):
            k,dx,dy=dlg.sheet.transform()
            QTest.mouseClick(dlg.sheet,Qt.LeftButton,pos=QPoint(round(x*k+dx),round(y*k+dy)))
        dlg.add()
        click(200,200)
        dlg.kind.setCurrentText("Switch")
        dlg.add()
        click(600,200)
        click(260,200)
        click(540,200)
        self.assertEqual(dlg.doc["wires"],[["V1.+","S1.1",[]]])
        click(600,200)
        dlg.modify("closed")
        dlg.remove()
        self.assertFalse(dlg.doc["wires"])
        dlg.undo()
        self.assertTrue(dlg.doc["parts"]["S1"]["closed"])
        self.assertTrue(png(dlg.doc).startswith(b"\x89PNG"))
        dlg.accept()
