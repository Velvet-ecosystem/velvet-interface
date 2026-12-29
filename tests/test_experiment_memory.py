# SPDX-License-Identifier: GPL-3.0-only
import os
import tempfile
import unittest
import json
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
try:
    import velours_library
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtCore import QTimer
    from velvet_interface.surfaces.pyqt.owner_workshop import Workshop
    from velvet_interface.surfaces.pyqt.experiment_view import Notebook, Edit, Comparison
    from velvet_interface import experiment_memory as m, timing, motion, governor, indicator, flywheel, dvalve, stephenson
    from velvet_interface.engineering_projects import Projects
except ImportError as exc:
    raise unittest.SkipTest(str(exc))


def example():
    return m.record("Jewellery","How repeatable is the mandrel reading?",
                    "Example only, 20 mm ring","Example reading 20.1 mm",
                    "Recheck after polishing","silver mandrel")


class Recall(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()/"private"
        self.collection=m.Collection(self.root)
        self.store=m.Memory(self.collection)

    def publish(self,name,d,parent=None):
        key=self.store.stage(name,m.encode(d),parent)
        return self.store.publish(key,self.store.retrieve(key)[0])

    def test_review_and_recall(self):
        key=self.store.stage("Band",m.encode(example()))
        self.assertFalse(list(self.store.recall()))
        self.assertEqual(len(list(self.store.recall(states=("draft",)))),1)
        self.store.publish(key,self.store.retrieve(key)[0])
        again=m.Memory(m.Collection(self.root))
        self.assertEqual(len(list(again.recall("SILVER band polishing"))),1)
        self.assertFalse(list(again.recall("silver fan")))
        self.assertFalse(self.collection.records())
        self.assertFalse(Projects(self.collection).records())

    def test_revisions(self):
        first=self.publish("Band",example())
        d=example()
        d["lesson"]="Second observation"
        self.publish("Band",d,first)
        self.assertEqual([row[2] for row in self.store.recall()],["v2"])
        self.assertEqual(len(list(self.store.recall("polishing",("superseded",)))),1)
        with self.assertRaises(ValueError):
            self.store.stage("Band",m.encode(d),first)

    def test_tamper(self):
        draft=self.store.stage("Band",m.encode(example()))
        rec,_=self.store.retrieve(draft)
        Path(rec.staged_path).write_bytes(m.encode(dict(example(),result="Changed")))
        with self.assertRaises(ValueError):
            self.store.publish(draft,rec)

    def test_invalid(self):
        for raw in (b'{"x":0,"x":1}',b'[]',b' '*65537,b'{"subject":"untrusted"}'):
            with self.assertRaises(ValueError):
                m.validate(raw)
        for d in (dict(example(),lesson="a"*2001),dict(example(),subject=""),
                  dict(example(),domain=""),dict(example(),report={"schema":"other"})):
            with self.assertRaises(ValueError):
                m.encode(d)

    def test_dialog(self):
        app=QApplication.instance() or QApplication([])
        self.publish("Ring",example())
        self.publish("Mandrel",dict(example(),lesson="Different tool"))
        owner=Workshop(self.collection)
        book=Notebook(owner)
        book.resize(800,480)
        book.show()
        app.processEvents()
        self.assertEqual(len(book.visible),2)
        book.pin_current()
        book.listing.setCurrentRow(1)
        self.assertTrue(book.compare_btn.isEnabled())
        self.assertFalse(book.replay.isEnabled())
        book.query.setText("Different")
        self.assertEqual(len(book.visible),1)
        QTimer.singleShot(0,lambda:app.activeModalWidget().save())
        book.edit(example(),"Bench")
        self.assertEqual(book.filter.currentText(),"Drafts")
        self.assertTrue(book.publish.isEnabled())
        self.assertFalse(book.compare_btn.isEnabled())
        book.close()


class Reports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cfg=motion.saved(timing.twin())
        cfg.update(link=stephenson.settings(),ports=dvalve.settings(),indicator=indicator.settings(),
                   flywheel=flywheel.settings(),governor=governor.settings())
        full=indicator.Study(cfg)
        c=governor.Comparison(cfg,full,flywheel.run(full,cfg["flywheel"]))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"test.json"
            c.report(path,cfg)
            cls.doc=m.parse(m.read(path))

    def test_replay(self):
        self.assertEqual(m.replay(self.doc),[])
        bad=dict(self.doc,full=dict(self.doc["full"],peak=1))
        self.assertEqual(m.replay(bad),["full / peak"])

    def test_comparison(self):
        a=m.imported(self.doc)
        b=json.loads(m.encode(a))
        b["report"]["motion"]["governor"]["target"]=32
        b=m.imported(b["report"])
        self.assertIn("Different targets",m.compare(a,b))
        self.assertIn("governor.target",m.compare(a,b))
        self.assertIn("Qualitative",m.compare(a,example()))
        self.assertIn("+0.000",m.compare(a,a))
        b["report"]["full"].update({m.MAE:None})
        self.assertIn("Incomplete",m.compare(a,b))

    def test_invalid_report(self):
        for bad in (dict(self.doc,hz=500),dict(self.doc,motion={}),
                    dict(self.doc,full=dict(self.doc["full"],peak=float("nan")))):
            with self.assertRaises(ValueError):
                m.imported(bad)
        with self.assertRaises(ValueError):
            m.encode(dict(m.imported(self.doc),result="Altered"))
