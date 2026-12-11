"""T10 (review 2026-12, prolaz 3, mjerenje): RUBOVI lijepljenja.

Mjerenje mutacijama: 72 mutanta u lijepljenju prošla su cijeli suite. Ovdje
čuvamo ponašanje koje korisnik vidi:
- lijepljenje s kursorom UNUTAR linka ide iza linka (link se ne razreže);
- datoteke/mape iz upravitelja datoteka → linkovi s IMENOM (ne punom putanjom),
  jedan po redu, bez praznog reda na početku;
- naslovi h1–h6 s weba → obični redovi s veličinom naslova (zadana × omjer), bez
  oznake naslova i bez web razmaka iznad/ispod; veličine u pikselima → točke;
- blok koda (<pre>) zalijepljen u NEPRAZAN red ide u svoj red; u praznu
  bilješku bez praznih redova oko njega;
- desni klik: „Paste as plain text” odmah iza Paste, uključen samo kad u
  međuspremniku ima teksta i red nije zaključan ☑; na zaključanoj bilješci ga nema;
  klik na njega zalijepi čisti tekst.

Pravi ulazi: Ctrl+V (QTest) s pravim međuspremnikom, desni klik
(QContextMenuEvent; QMenu.exec glumljen da vrati izbornik bez čekanja).
"""
import sys, os, tempfile, atexit, shutil
_SB = tempfile.mkdtemp(prefix="sn_test_")
atexit.register(lambda: shutil.rmtree(_SB, ignore_errors=True))
os.environ["HOME"] = _SB
os.environ["XDG_CONFIG_HOME"] = os.path.join(_SB, ".config")
os.environ["XDG_DATA_HOME"]   = os.path.join(_SB, ".local", "share")
os.environ.setdefault("XDG_RUNTIME_DIR", _SB)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.pop("DISPLAY", None); os.environ.pop("WAYLAND_DISPLAY", None)
os.makedirs(os.path.join(_SB, ".local", "share", "sticky_notes"), exist_ok=True)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

fails = []
def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}   {name}{'   ' + str(detail) if detail and not cond else ''}", flush=True)
    if not cond: fails.append(name)

from PyQt6.QtWidgets import QMessageBox, QApplication, QMenu
from PyQt6.QtCore import Qt, QMimeData, QUrl, QPoint
from PyQt6.QtGui import QTextCursor, QContextMenuEvent, QTextFormat
from PyQt6.QtTest import QTest
QMessageBox.exec = lambda self, *a, **k: QMessageBox.StandardButton.Ok
QMessageBox.information = staticmethod(lambda *a, **k: None)
menus, click = [], [None]
def _menu_exec(self, *a, **k):
    acts = [x for x in self.actions() if not x.isSeparator()]
    menus.append([(x.text(), x.isEnabled(), x.shortcut().toString()) for x in acts])
    for x in acts:                      # „klik” dok izbornik još postoji
        if click[0] and x.text().startswith(click[0]):
            click[0] = None; x.trigger()
QMenu.exec = _menu_exec
from sticky_notes.app import StickyNotesApp
from sticky_notes.widgets import NoteTextEdit

app = StickyNotesApp(sys.argv[:1])
app._autosave_timer.stop()
K, M = Qt.Key, Qt.KeyboardModifier
CB = QApplication.clipboard()


def fresh(text=""):
    n = app.create_new_note(""); app._global_save_timer.stop()
    n.resize(340, 300); n.show(); QApplication.processEvents()
    te = n.text_edit; te.setFocus()
    if text:
        te.setPlainText(text)
    QApplication.processEvents()
    return n, te


def lines(te):
    d = te.document()
    return [d.findBlockByNumber(i).text() for i in range(d.blockCount())]


def ctrl_v(te, mime):
    CB.setMimeData(mime)
    QTest.keyClick(te, K.Key_V, M.ControlModifier); QApplication.processEvents()


def anchors(te):
    out = []; b = te.document().begin()
    while b.isValid():
        it = b.begin()
        while not it.atEnd():
            f = it.fragment(); cf = f.charFormat()
            if cf.isAnchor() and cf.anchorHref():
                out.append((f.text(), cf.anchorHref()))
            it += 1
        b = b.next()
    return out


def text_mime(t):
    m = QMimeData(); m.setText(t); return m


def html_mime(h, t="x"):
    m = QMimeData(); m.setHtml(h); m.setText(t); return m


# ── kursor unutar linka ───────────────────────────────────────────────────────
n, te = fresh()
ctrl_v(te, text_mime("https://example.com/abc"))
c = te.textCursor(); c.setPosition(10); te.setTextCursor(c)            # usred linka
ctrl_v(te, text_mime("ZZ"))
check("lijepljenje usred linka: link cijel, tekst iza njega",
      anchors(te) == [("https://example.com/abc", "https://example.com/abc")] and te.toPlainText() == "https://example.com/abcZZ",
      (anchors(te), te.toPlainText()))

# isto kroz desni klik → Paste (ne ide kroz tipke, pa samo _insert_mime pazi na link)
CB.setMimeData(text_mime("YY"))
c = te.textCursor(); c.setPosition(5); te.setTextCursor(c)
click[0] = "Paste"; menus.clear(); r = te.cursorRect()
QApplication.sendEvent(te.viewport(), QContextMenuEvent(QContextMenuEvent.Reason.Mouse, r.center(),
                                                        te.viewport().mapToGlobal(r.center())))
QApplication.processEvents()
check("desni klik → Paste usred linka: link cijel, tekst iza njega",
      anchors(te)[:1] == [("https://example.com/abc", "https://example.com/abc")] and te.toPlainText() == "https://example.com/abcYYZZ",
      (anchors(te), te.toPlainText()))

# ── datoteke i mape ───────────────────────────────────────────────────────────
f1 = os.path.join(_SB, "popis.txt"); open(f1, "w").write("x")
d1 = os.path.join(_SB, "Mapa"); os.makedirs(d1)
n, te = fresh()
m = QMimeData(); m.setUrls([QUrl.fromLocalFile(f1), QUrl.fromLocalFile(d1 + "/")])
ctrl_v(te, m)
check("datoteka + mapa: linkovi s imenom, svaki u svom redu, bez praznog reda",
      lines(te) == ["popis.txt", "Mapa"] and [t for t, _ in anchors(te)] == ["popis.txt", "Mapa"],
      (lines(te), anchors(te)))
check("…linkovi vode na pravu putanju", [NoteTextEdit.link_kind(h) for _, h in anchors(te)] == ["file", "folder"], anchors(te))

# ── naslovi i pikseli ─────────────────────────────────────────────────────────
n, te = fresh()
base = te.document().defaultFont().pointSizeF() or 13.0
ctrl_v(te, html_mime("".join(f"<h{i}>N{i}</h{i}>" for i in range(1, 7)) + '<p><span style="font-size:20px">px</span></p>'))
d = te.document()
want = {i: max(8, round(base * NoteTextEdit._HEADING_SCALE[i])) for i in range(1, 7)}
got = {}
for i in range(1, 7):
    b = next(b for b in (d.findBlockByNumber(k) for k in range(d.blockCount())) if b.text() == f"N{i}")
    c = QTextCursor(b); c.setPosition(b.position() + 1)
    got[i] = (c.charFormat().fontPointSize(), b.blockFormat().headingLevel(),
              b.blockFormat().hasProperty(QTextFormat.Property.BlockTopMargin))
check("h1–h6: veličina = zadana × omjer naslova", {i: g[0] for i, g in got.items()} == want, (got, want))
check("h1–h6: više nisu naslovi, bez web razmaka", all(g[1] == 0 and not g[2] for g in got.values()), got)
b = next(b for b in (d.findBlockByNumber(k) for k in range(d.blockCount())) if b.text() == "px")
c = QTextCursor(b); c.setPosition(b.position() + 1)
check("20 px → 15 pt (bez pikselne veličine)", c.charFormat().fontPointSize() == 15 and c.charFormat().font().pixelSize() <= 0,
      (c.charFormat().fontPointSize(), c.charFormat().font().pixelSize()))

# ── blok koda (kopiran iz bilješke: dva reda koda) ─────────────────────────────
src_n, src = fresh()
src_n._toggle_code_block(); QTest.keyClicks(src, "x = 1"); QTest.keyClick(src, K.Key_Return); QTest.keyClicks(src, "y = 2")
c = QTextCursor(src.document()); c.select(QTextCursor.SelectionType.Document); src.setTextCursor(c)
code_mime = src.createMimeDataFromSelection()
n, te = fresh("abc")
c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)
ctrl_v(te, code_mime)
d = te.document()
check("kod u neprazan red: kod u svojim redovima, red iznad netaknut i nije kod",
      lines(te) == ["abc", "x = 1", "y = 2"] and not te._is_code_block(d.findBlockByNumber(0))
      and te._is_code_block(d.findBlockByNumber(1)) and te._is_code_block(d.findBlockByNumber(2)), lines(te))
n, te = fresh()
ctrl_v(te, code_mime)
check("kod u praznu bilješku: samo redovi koda, bez praznih redova",
      lines(te) == ["x = 1", "y = 2"] and all(te._is_code_block(te.document().findBlockByNumber(i)) for i in (0, 1)),
      lines(te))

# ── desni klik: Paste as plain text ───────────────────────────────────────────
def right_click(te):
    menus.clear()
    r = te.cursorRect()
    QApplication.sendEvent(te.viewport(), QContextMenuEvent(QContextMenuEvent.Reason.Mouse, r.center(),
                                                            te.viewport().mapToGlobal(r.center())))
    QApplication.processEvents()
    return menus[-1] if menus else []


def names(menu):
    return [t.replace("&", "").split("\t")[0] for t, _, _ in menu]


n, te = fresh("tekst")
CB.setMimeData(html_mime("<b>debelo</b>", "debelo"))
menu = right_click(te)
nm = names(menu)
i = nm.index("Paste") if "Paste" in nm else -1
check("„Paste as plain text” odmah iza „Paste”", i >= 0 and i + 1 < len(nm) and nm[i + 1] == "Paste as plain text", nm)
plain = next(((e, sc) for t, e, sc in menu if t.startswith("Paste as plain text")), None)
check("…uključen kad je u međuspremniku tekst", plain is not None and plain[0])
check("…prikazuje prečac Ctrl+Shift+V", plain is not None and plain[1] == "Ctrl+Shift+V", plain)
c = te.textCursor(); c.movePosition(QTextCursor.MoveOperation.End); te.setTextCursor(c)
click[0] = "Paste as plain text"; right_click(te); QApplication.processEvents()
c = QTextCursor(te.document()); c.setPosition(len("tekst") + 2)
check("klik: zalijepljen čisti tekst (bez debljine)", te.toPlainText() == "tekstdebelo" and c.charFormat().fontWeight() < 600,
      (te.toPlainText(), c.charFormat().fontWeight()))
CB.clear(); QApplication.processEvents()
menu = right_click(te)
plain = next((e for t, e, _ in menu if t.startswith("Paste as plain text")), None)
check("prazan međuspremnik: „Paste as plain text” isključen", plain is False, plain)
CB.setText("nesto")
te.setPlainText("red")
c = te.textCursor(); c.setPosition(0); te.setTextCursor(c); te.toggle_checklist()
te.toggle_checkbox(te.document().begin().position())
c = te.textCursor(); c.setPosition(4); te.setTextCursor(c)
menu = right_click(te)
en = {t.replace("&", "").split("\t")[0]: e for t, e, _ in menu}
check("na ☑ (zaključanom) redu: Paste i Paste as plain text isključeni",
      en.get("Paste") is False and en.get("Paste as plain text") is False, en)
n.toggle_lock(True)
QApplication.processEvents()
menu = right_click(te)
check("zaključana bilješka: nema „Paste as plain text”", "Paste as plain text" not in names(menu), names(menu))

print(f"\n{len(fails)} FAIL" if fails else "\nALL PASS")
sys.exit(1 if fails else 0)
