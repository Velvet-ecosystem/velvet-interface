# SPDX-License-Identifier: GPL-3.0-only
"""Offline, presentation-only C50 references for Eleanor's C51 workbench."""
import os
from pathlib import Path
from velvet_interface.wearable_shelf import read_shelf
from base64 import b64decode
from zlib import decompress

from PyQt5.QtCore import QByteArray, Qt
from PyQt5.QtWidgets import (
    QHBoxLayout, QLabel, QListWidget, QStackedWidget, QPushButton, QSizePolicy, QTextBrowser, QVBoxLayout, QWidget,
)

try:
    from PyQt5.QtSvg import QSvgWidget
except ImportError:
    QSvgWidget = None


class WearableStudies(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        if QSvgWidget is None:
            self.drawing = QLabel("Drawing unavailable — Qt SVG missing")
            self.drawing.setWordWrap(True)
        else:
            self.drawing = QSvgWidget()
        self.drawing.setStyleSheet("background:#0b1b2a;color:white")
        self.drawing.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.left = QStackedWidget()
        self.left.addWidget(self.drawing)
        self.records = QListWidget()
        self.records.setStyleSheet(
            "QListWidget{background:#fff9eb;color:#302217}"
            "QListWidget::item{min-height:44px;padding:2px}"
            "QListWidget::item:selected{background:#792942;color:white}"
        )
        self.records.currentRowChanged.connect(self.review)
        self.left.addWidget(self.records)
        layout.addWidget(self.left, 4)
        side = QVBoxLayout()
        layout.addLayout(side, 5)
        tabs = QHBoxLayout()
        side.addLayout(tabs)
        self.buttons = []
        for i, name in enumerate(("Ring", "Wristband", "Velour")):
            button = QPushButton(name)
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setMinimumHeight(44)
            button.setStyleSheet("QPushButton:checked {background:#792942;color:white}")
            button.clicked.connect(lambda checked, index=i: self.select(index))
            tabs.addWidget(button)
            self.buttons.append(button)
        self.facts = QTextBrowser()
        self.facts.setStyleSheet("background:#fff9eb;color:#302217;font-size:15px")
        side.addWidget(self.facts, 1)
        notice = QLabel("Draft • Read only • Physical execution disabled")
        notice.setWordWrap(True)
        notice.setStyleSheet("background:#fff9eb;color:#792942;padding:4px")
        side.addWidget(notice)
        self.select(0)

    def select(self, index: int) -> None:
        self.buttons[index].setChecked(True)
        if index == 2:
            self.open_library()
            return
        self.left.setCurrentIndex(0)
        name, details, drawing = STUDIES[index]
        self.facts.setHtml(details)
        self.drawing.setAccessibleName(name + " wrapped and flat board layout")
        if QSvgWidget is not None:
            self.drawing.load(QByteArray(decompress(b64decode(drawing))))
            renderer = self.drawing.renderer()
            if hasattr(renderer, "setAspectRatioMode"):
                renderer.setAspectRatioMode(Qt.KeepAspectRatio)


    def open_library(self):
        self.left.setCurrentIndex(1)
        self.records.clear()
        self.rows = []
        path = os.environ.get("VELVET_VELOUR_WEARABLE_SHELF")
        if not path:
            self.facts.setPlainText("No Velour shelf configured. Ring and Wristband are built-in examples.")
            return
        try:
            doc = read_shelf(Path(path))
        except (OSError, ValueError, TypeError, RecursionError, OverflowError):
            self.facts.setPlainText("Velour shelf unavailable or invalid. Check the export and retry.")
            return
        self.exported = doc["exported"]
        self.rows = doc["records"]
        for row in self.rows:
            self.records.addItem("{} · {}\n{}".format(row["title"], row["version"], row["state"]))
        if self.rows:
            self.records.setCurrentRow(0)
        else:
            self.facts.setPlainText("Velour shelf empty.")

    def review(self, index):
        if index < 0:
            return
        row = self.rows[index]
        plan = row["plan"]
        form = plan["form"]
        lines = [row["title"] + " · " + row["version"], row["state"] + " at " + self.exported,
                 form["type"].upper() + " · mm"]
        for group in (form["mm"], plan["board"]):
            lines.append("  /  ".join("{} {}".format(k, v) for k, v in group.items()))
        for part in plan["parts"]:
            lines.append("{name} @ {position}% · {length} × {width} × {height} mm".format(**part))
        lines.extend(["Velour ID " + row["id"], "Previous " + (row["parent"] or "none"),
                      "SHA-256 " + row["hash"]])
        self.facts.setPlainText("\n".join(lines))


# Embedded at build time from the reviewed C50 JSON and SVG pairs.
# Never read drawings or HTML from the active project.
STUDIES = (
    ( 'ring',
        '<b>Ring · 20 mm bore</b>'
        '<br>Flex 5 × 0.15 mm · Gap 3 mm'
        '<br>Required bend radius ≥ 6 mm'
        '<br>1 · Sensor\u30003 × 2 × 0.6 mm'
        '<br>2 · Controller\u30004 × 4 × 0.8 mm'
        '<br>3 · Connector\u30004 × 2 × 1 mm'
        '<br>Verify actual fit and material limits.',
        b"eJy1mN1uHMcRhV9lsL5JAGrY/z8ByYskdmCAMQLLNpLLJXdJMVnuEuTakvIieZTcJy+W7/TMzlASLcuRpI"
        b"ulaqanurrq1KmqPnn46bp7dbvZPpwuXuz3d787Pn758mX/0ve7++tjZ4w5ZsWi++lm/fL3u1enC9OZLnjT"
        b"xZQW3f1usz5d3NxeL85O9jf7zfrsq836VXe3WV6ub9fbffew/3H1+uR4eHdyv77cd9Kx6F6335c3q/2L0w"
        b"X6Ft2L9c31i/3pYlA8rLq62WxOF1+YC3vhlgu03e/+wYbb3Xa9OD47ue7298vtw9Xu/vZ00f67We7Xv4md"
        b"N79dvGc792i7YMuwnXW/uN96s7m5e1h3lyx3FiWX6LXRHRRI0+vxP6MqXzjP6gM+tqUvMdvgDr+jrieej6"
        b"ptcVfBf4BqY/o3NORR9RPPf6XV1faPPud30PzE4zc9i+K75f5Ftzpd/Nlb33tXjmyKfcrx3FvX1yy59NbY"
        b"JsdsjmzGXJubbE1GZp0LyLaPJSHH3tvaZGO1Pve5fW96L33F9Cbx3tQ+Vd4Xh5UOufQ1oK+EPsfSZBv1Pv"
        b"dG9pjcu6rvK3o8cup9dUeWU6aIfhP74D2y76tJyAG9Fjn11ms/zhfRX0vvA/Yb17vgjpzc7/Teah9k16cS"
        b"z12tRLwgh75Yh1z6WC1y6qs1yNiTE3KRn5Ajz9HXzq3vQx8N6/GrsXrPX+1nQ1+LZPzl0W9T85/jXLVUZJ"
        b"DmPDJ2VvQ7M9hTEn7hvSMO2r/E3hSDHPCL3ut8ep/YxyKjH385h/8D73Ptc83ItQ+G/YlL1fk89rqMzHcF"
        b"ez3nN+yfQ28T6z1/vb7HX1brwYdDPzjg/8jEJyGDk+F96UPkPAm/J+zx2rciB/QjB/aTvcniN8mOeODfiL"
        b"8D+wffx8D5YgaHATlw/oRMfAv+C7HPRet9j07khL/QF3UOj5yJF+tDEY6Ohr/Yw7qQ9T24Aw/S284XDc/Z"
        b"D7uK4oMe1p7L7lBrk2vCP5zTyr6Ifzz+wS+5fY8dQTLn0HmQc8W/TvEkPlHxQR9xiPIHcvbocxF92Me5LP"
        b"hXXLOtTQ4Re4g7MW1ydsg2j/aBM+1vybOK/6PixnmUryE3mZxB5lzCD7JTfMGpCcN6J/yQL3H8vsWX/Bjs"
        b"QZ/iT15kE9p+xfpz5Q0xbTKshMxzP7wnlufKu2CH81ZjkE1fm37ysPC+KH+G94b8tODZCp/4K+SA7NmnNP"
        b"8W7LfgN0TfZPnXgl/b7AHXgfXgNSuexC9X9gOvocVbfnfn4iXb8MF38BFY7IvyFzyQ48jgK5iGF4c/xXvB"
        b"+oYn+ccmr78Nb9ZjL3g13jc8Gr2P5KniA36LvsdvOdmG76Tzcc6keAd4D36xwo3JLR+Mwf4o2s8tf5JHH3"
        b"ZF4cWzv2E9diQ75F8mP2zLA+UTdkkf+7Z8Jn9T1vf4W/jw4tdyDueBK/EH+QifWPbxii/8kIm3VR5b7AWH"
        b"LR7orZZ4OfSDTwuenc7jWhVBhofgY2crdhJP8G10fnCZKusbvsV34DWjTzxUQuO/An4tPJUUT/ixyH7tQz"
        b"3hrH3R/uxTxSfwfI7Sz36yF5ymhL3sG2SvET/wPTwJ9yFjn9F7eKhQH+DtFk/bcIzMc51XvKv6VcOAZ+yq"
        b"qj/VDXgWTyfVE/JO51F9w9/CrTGSbe+TZOwhvy35lcCjcMvzc6tzVMmNh5pMrKl/Bfs5D/knvAm3cHeTTV"
        b"X9xD9VMn5s9ZLzVN9kauWRcAvPI8Nzqrfwaoq5yQE8g/GW35LhoCPhtOUDsvG8h1dV7yx+JK+OhNOWn5IN"
        b"+pWf8rdR3LTecd5H78mf5u/D9+SLNY/0hxbXef/ghvw52Cf+z362v+Hw0fnAdxU+DucHd1H+PvgH3FkTZ/"
        b"+pntk4+xf8ev/I/059S57jIxx5O8cP3Hjl/yG+4LVWP8efv9k8wgffBR9m/LCP+HXCl/qB9Ah/ptWFCZ+W"
        b"fiLWGb9q98IjfKsdETxH+NOtuDBnB2AFsFPygFXwMeUWULWCxph6pe04ZSYE63WQMXHpq4J4cMzronbOTW"
        b"lPV5aTn1gB0FbtO5IGvYLTGUdOocWLcvFIOSC4ejcxEsTrG6ENhEWfkGXzyGfA2dHeHegOFs7VTmwIuL3I"
        b"bCRLsF3rzKVQcpKqkWoTG8nIkYkBvpXjR6IG97XOPK5FKUw0H/OQJWMVaBrzVCRUc5XjYw1h+yLKG0uMKp"
        b"gtUwWKfgD8WKAwPcQ01S/KVVa6juUN0Yp9xuqnY7s0FUfVLp1orJ1KPYVsLK2qZK2yDpVXjY2APxZmROH0"
        b"ULcRWxswlnWyttY8VX01SSlOTUEYvHHoGSRmP7UUraOaOw6psnZqSNjIqD8a+xWV12KmdkZhbt3M0O0gFj"
        b"XLYzPEiRyoO/RKiJg+tVI4R5X60Gmp0Me5EYvK5zz1aaIttUVjG4c4dH1Dl0eMojdTE0gEvXrWsUdUC6OW"
        b"b2whWwcVpg4TqDDUTA1obH3u1J+KXm2Y2teEB5OZutuk4aRMzS+IrSZOvbGo28ytM9CMMmPsrFlU1aiOjT"
        b"eLcMrUlwupiuDYtlM1vOI7dvUayhTBsennm1jdNBOoBMV5ZGjf1Gmi0DdmHjiEY2FjnEf0jcabcVzhGya8"
        b"aZppw1qahh0WmTY7DbOQYK3WfRyVYLPaJq1hkuKpcfOgpbqtfcc5rIp2yzSmMZI2Ow5jnDVqI+085qltiH"
        b"4eA40Q/2hMBOqGVJvGSKsxpM5jJnSfXJ7H0DamxXlMhc7Zdx5j4e8Isqcx14kU7TwGQ9kcZR6TactSsfMY"
        b"rTEMz01jNrwcip/HcIi5tO/HMZ0xy7vpFqJdjUwXJV9kt1peXBwePBsvXGhUp0ebm+36cnl3urjf/bhdvf"
        b"H477ub7eH58dnJfv2qXd+0awfdOoS66PTw2XJ7+WJ3f7q4vVmtNmx/tdvun10tb282LLvdbXcPd8vLw/OH"
        b"m3+udWUxii/He5+L3WY1XUvUy/XVqizOgHry3e3tybH2ecKElD/CBPs+E9aXV/FqvTh7/t23X//lsP/hBs"
        b"uFtr3XxdLoU5/do0us8T4mzJdDNVxF825k2q3ZarlfPnvYL/c3u60uxs5O7nab19e7bXdHCPYPbKjLlNb0"
        b"k2bFd2Ko0oYSsqGmTsNU0qVDVBV3naNuWw05XnWsTmZcxYtVqo/MoFYH794IL5SRKgxh6FI8NTG1s4rIaO"
        b"McddfTLlF6P8Lz/n2eH208s297HWqj+EPssfLLbDMEgeYjTWEgO7E02lQMvyX5OEeFd4e7xV/jEGhw3Ml+"
        b"DODdrzrz8fW7wLBPAKN1x6K9ojoXO9FfCnSzKnChdLSRXs0otdq71KnpzGq2Ye/k/bQ/aFxdrN/rBnWRsV"
        b"B4U04p83bIQGoUdaZQRmJmJFIWfB5YjCaeubdhoYs/tq4MJRQiWThES/3thAtYOTF90hYbfkN5BAsINr0N"
        b"iw/wh+4HY/rcwHjn1E8Bwz3FGOp/1MOoDJlO3YJ3VW02FafxQ1QXqjsI6AK0GJrh0K5YZg70y3S1fL8XUF"
        b"gZMpjWDfOCcc0hQf15DtRVymhuFPJ5QDFaeObfBgUlEYA/AkV8gizeA4qnuOID3OG9+so6//vsAHnHAwLI"
        b"FJ2xTlX71vZA537/CXa/uLpcr4CneaJI+8Ph39l9rUbjk+39S01CMJ+tSTiY8P325f3y7m696v7z7wFc3f"
        b"rV8vp6fb/cr1dPRsYOgHT+I2wLH9JD/fDl+Q9fftd1x1337dff/Kn956vzL//aPf/u+z/+7W2n2aHUhfS2"
        b"XZ8aMee73V13e7Ptvu10sSIAyXnP9/c3d13s/vuvztBvPxHWg4Ul/P8WvjeoUy3unq+3D7t7mWV1Fzia6G"
        b"WcGyxMP2NdfIfyPpV1U0Ho/sCa+91ms24Weo3oo4VBxoXBwvJzFqp3/SwWTowkCxku9oMLNSbHxwY2F9p3"
        b"s3ZIjBg/hjI/KGu/2YG/5abbLF/vftx3u+3mtYz7ZtddLS/uby5bdW2ldsrgh5+uz/4HPNICug=="
    ),
    ( 'band',
        '<b>Wristband · 68 × 54 mm inside</b>'
        '<br>Flex 9 × 0.15 mm · Gap 6 mm'
        '<br>Required bend radius ≥ 15 mm'
        '<br>1 · Sensor\u30003 × 2 × 0.6 mm'
        '<br>2 · Controller\u30004 × 4 × 0.8 mm'
        '<br>3 · Connector\u30004 × 2 × 1 mm'
        '<br>Verify actual fit and material limits.',
        b"eJy1mNtuHNcRRX+lMXlJAKl57peAJBDHNhCAMQLLNpLHIWdIMRnOEOTYlPIj+ZS8Jz+WtU9fhpJoSY4sPR"
        b"Cq6e46ddm1q+oc3/901b262WzvTxYv9/vb3x8dPTw89A++391dHTljzBFvLLqfrtcPX+xenSxMZ7rgTRdT"
        b"WnR3u836ZHF9c7U4Pd5f7zfr068361fd7WZ5sb5Zb/fd/f7H1evjo+HZ8d36Yt9Jx6J73f4+XK/2L08W6F"
        b"t0L9fXVy/3J4tB8fDW5fVmc7L4jTm35265QNvd7h8cuN1t14uj0+Orbn+33N5f7u5uThbtv5vlfv3b2Hnz"
        b"u8V7jnOPjgu2DMdZ98Hz1pvN9e39urvgdWdRcoFeG92kQJr0i0m9DcmH6U+YNfuCe6uP0eX75KpLZfwTJt"
        b"W2zzkmU8c/eVZti7sM/iNUW9NHm032459Bcyl9emSy97/c5ifcbppD/9gTl9+OM5pvl/uX3epk8WeP4ybU"
        b"ZzbZHiVn3rk+G4vscXyQXfbIHFYKMgFJGbn0sZom2xKe4VtPeJDx1kVkjz6e29rnir4ce6xBLn1t75cesD"
        b"fZGt4vBqs9cu5tRH9xfYwZWU4a5CA9yLE3MSGnvtaA7Ptq9H7tsRnZ9anyvFr0Ya+1fXCcV7GnyaY3FX9q"
        b"7EPifFPwV89zHwr2m9y7hL219iHrecTf8MwBhGATMtG1ERl9DnsM59mMHBUHZMXBIWf8S2cOPa4YZM5Bv+"
        b"OcGPheqOB7V2OLp8NuZwMy/pAPh18Ff8gf9qLPyt6CbHpsRUa/q2cOHLn2PfkInEdcsOmZIw/G8j5xwwdk"
        b"7G/PlU/eJ6/F6TlxtwU5ED+ekxfr9f0QH5eT9CAn4sT75LVk7HO5r9YhgwfFw9XegBeXKn6h32On/E259/"
        b"rek48omfwVPXeKCzJ2eMlecUcmLvLHB/l55mIZ4uf5Dryhg/jmJlePPZHCjZKxL2BPBMfOIxNngxyKcIlc"
        b"5CdyIl+hyQU8uUA+g0WW3egPti/SF4xweabfKa8mp4A96DUR/3nPBj0P+r3JyaBPfsn/QN4s+SMuxZgm+8"
        b"Jz4ubT8Bw6OFPcqytNrvKPvIBDZOLhJZNHX5ocHO+T91gGOUofuLA+NTlV/BX+i2tyVv7A2WCPH/AHLnOe"
        b"nhMPcNvyI1n2gOeShvOTAY/gOdhBDrGcqU5qGvSR6zPVUVS8kbHzTHVmqO/mH/i14DXFwf9AvKzw6uwQH+"
        b"oFjIzxIX7gwRbqqqQmg4kz8UIttsVf+RVvxBYf/AKPFnxSqy1/ydsz8U5xocnGog98guOWbw/+LfiEkRs+"
        b"kuyF13L2DT+l6HnAT9tk4c2CTxtCw5uLyJF8xtDw6akXuEp5aPgNPiMTTzfgOyT8BZ/iG+E/BM6LhnNMqw"
        b"+v88BnUj5d4wnkJBwiU4fUN2f3Xvil/qonXsTNCZ/UZ6qSwanyBY6C4X0vPlX9cm6WjB+ptPrP4Nlit2nv"
        b"E78iWfwSGn8UR3xVt3HgF7j1jCbLeanxj/BkscM3PgqNby3n0q4af0V9r/4h/8BdUTw416i+DXGXffQD32"
        b"T0K/6ck4pv/Bkd/sD3JqfGrynpOfptbfyrfmThRWNd4+cifMDvkXoULgv8om5rybdw2c6Hdwv4Fi4z/cdy"
        b"bvSh9YdUsIcm6qWP/hHln3g8Ssa+qu/D2G/Iv9Fzznep9Sd4Htm1eAqnWfHCTqt+CU6DI7/Uj5c+4ZTnmJ"
        b"3M0B5zDmcVdvJ6qu7SRO95CkgNzsknG1vvTYPoKV1B1Nkq0Zihc6szVoAswwCoj16i6tJGcEMfQgzAwkbB"
        b"O0j06nLRtS48PQ21NZHp25CFjVlzaFQ3nyskmjpbRcFlCGmy2Teemz0CdnUQm7+gLoL+KRpeJPUoWJBkKf"
        b"kQTMAeidYcbMDt2vMxGQIZzWxOlsBsHiUTUCXjD8kGVCGYAxgAL4PCASy2NcUDmPi9gX0CW5u84gGMRsWQ"
        b"Z7DKTqfiHcHc/PJuBjtRCDnNtUB8U3JzqdTQOtNUSQD3caGB25DLXIeljmU2lKnYVY6NVcwwkBSnscjBsN"
        b"W3IwdAtbTumSI0GdQ4M4iIlwFlIpgMNGTVyD/A25s001MGE2LDkb0Y9oqKdSS3zOzmzMx9YJ8WPFNj1qTn"
        b"ZuakFKKPM7FmzQN+5t0kmg8zLTOFZrHyyNpJQ4mZSR3R6qCR85NA7+aWwCSSKIWpY6BCDXhqKEn8Xud+o3"
        b"GY9jq1I0Snbjh2q6Rml+dmhujl79jrKNDK6Di1wiQQxblTJjW6PDdS5p8qI8c+i8jOMLdhTUeacsYujehr"
        b"mpt4GmboqcdL9G4eASSS7mlCkBjMPEBIlea7cb5IOq/O44fOzX6eTmRVNvPwggvqtdNsI4/qYfRBTFI1Tk"
        b"aKRsnz4KRY1TrPVRoH42HsIs4is2kqQyxAdBralHXNkONMR0LVYqaRD1GMP02EZD/Uw8AINpTBaZ4ESCa5"
        b"edxEFJCmaTTJEz8Pq1lJqfMsqxFYo+M46oLnrMlwnIQFL4V9HJSzQlbnOVrjdSnzmE0dOU1x4xQu8ClH45"
        b"CeVexhnuGL2NHNI37bmMK8AQDNKvfHBQFoivin/UHrk8b1cb3gpSiojNuHXgKT03IC5+SS5t2FlwKjxbTa"
        b"8JJwNW0+dVzMxsWoilIPe5OoMPHxtFeJKmPbm8a9i/eif7SXQbVR2qe9zQwhmfc6fk/GHfY+q7naHfZCKF"
        b"kEOe+NdtjL5r0SDlYXm/fOtif5w17qhrl43lvh3WFvHfdaiJdnh70X5k3p0V7s1aLiYW9mjgzWHPZqr37p"
        b"Dnu35lrwMe/l8G2KdVrh283IfE/ym+xWy/Pz6Yfn430LIJ1/2lxv1xfL25PF3e7H7eqNn/++u95Ovx+dHu"
        b"/Xr9rtTbto0D1D4FT9+Hy5vXi5uztZ3FyvVhuOv9xt988vlzfXG1672W1397fLi+n3++t/rnVJMYoP47XP"
        b"+W6zmu8h6sX6clUWpxrqvOlubo6PdNATNqT8CTbY99mwvriMl+vF6Yvvvv3TX6bzpxssF9rxXjdMY1CZcR"
        b"5dYo1XMIeLJlvDZTTvpqbdmq2W++Xz+/1yf73b6mLs9Ph2t3l9tdt2t+Rgf8+BopS2lleIp3ZiGtfWVmgi"
        b"ZGTgkGxbQ6Jkdck0rBWQ62zGZTxfpfrIDPATvHsjv/BTSuxKMbGQMD4NvjpmPzpjCZCkiTF/UuT9+yI/2n"
        b"hq3466hggIBZoKxtKi0pAEjRiP/80pUSh8NZUa1lVazocE1Tc/8dOV2S8JlNh2sMB+SiW4XxSLo6t3AWOf"
        b"AAy0So9s127QZFfFZhrvYaPqOxiaZbqJxSLGBi4NPvDZfDgQXZ2v3xuDojHL5+oV4kyXGspSiqyFl3Oi4y"
        b"pRnwcqo4Wn7m2oWLWVFAzbQ2GNo2sMmdItwKN/ecaKtjl2ugKqGHHqI6jY8sYnqV2jvoGVj4iTBjLWx8M/"
        b"/7mR805onkKOe4pqWAFrbMMx3R9mocGCJFJao8Tc+q420Jg6dgoyXdo0XNOBPP0yXS7fHxEtrTkAG6YBOC"
        b"e3gAiQhVG3MCnESOY+F3JGC0/928iBCxhmDsj5AMf8PG4+SDEfESTP6sUodfiXPjds3omLYDPnbKwiReWN"
        b"4wHU3f5XOP388mK9ArRP9Xw/Of/O6WsNLr/a2R8cOoL5bEPHZMP324e75e3tetX9598D0rr1q+XV1fpuuV"
        b"+vnkyNJiq1af8JtoWPGcp++Orsh6++67qjrvviD9982f7z9dlXf+1efPf9l397O2h2aJHsap8ZMme73W13"
        b"c73tvu00kkcSqOC92N9d33a1+++/Ol15PJHWycIS/n8L35vUuYd3L9bb+92dzNKFlhlN9DLODRamn7Eumr"
        b"d76K9l3dwnuj/yzt1us1k3C3Xp5EYLg4wLg4Xl5yzULPxZLJwpSRayreyHELZL0PrYwhZD+27ZDpUR46eQ"
        b"5keV7Tc7ALjcdJvl692P+2633byWcd/susvl+d31Reu6rQXPJXz/09Xp/wBE6xIG"
    ),
)
