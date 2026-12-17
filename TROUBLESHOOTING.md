# Drawing Translator — when a drawing misbehaves

Symptom first. Each entry says what you are looking at, why it happens, and what to do.
Most of these are not faults in the app. They are things drafters do that the app has to
cope with, and knowing which is which saves a lot of time.

Read section A before asking for help. It answers most questions on its own.

---

## A. Three facts that explain most surprises

**1. A drawing is not just what you see in model space.**
Text can be stored inside blocks, which are reusable stamps placed on the sheet. On one
job, 3,068 of the 3,242 pieces of text were inside blocks and only 174 were loose on the
sheet. This is normal. It is why the app reports far more text than you might expect from
looking at the drawing.

**2. A table keeps two copies of itself.**
A CAD table holds its cell values, and it also holds a drawn copy of itself. The drawn
copy is the one that prints. If a table looks untranslated in the output while the review
table shows it was translated, the app translated the values and not the drawn copy. The
fix for this shipped on 29 September. Use **Re-read drawing** on any job older than that,
then re-translate.

**3. A text box is often much wider than the cell it sits in.**
Text in CAD can carry a box that tells it where to wrap. Drafters copy one piece of text
across a whole row of narrow cells, and the box keeps the width of the entire row. The
original language is short enough never to reach that width, so nobody notices. A longer
translation wraps at the box instead of at the cell, and runs straight through the cell
wall into the column beside it. On one title block, a third of the boxed text had a box
wider than its cell. The app now measures the cell and holds the box to it.

---

## B. Something is wrong with the output

### Text runs into the next column, or sits on top of other text

In order, the app does three things to make a translation fit: shortens the wording,
narrows the letters by up to 40 per cent, and wraps onto the next line down. It only does
this where it can measure the space. It measures by looking for the nearest thing to the
right: another piece of text, or a cell wall.

Check first whether the original was already overflowing. Open the Before preview at the
same spot. Drafters routinely let text run slightly past its own cell wall, and on one
Russian set the original did this in 226 places. Where the original overlapped, the
translation will too, and that is not something the app introduced.

If the original was clean and the English is not, use **Report a problem**. That is a real
fault and it needs measuring, not guessing.

A single word that ran through a cell wall at full width, typically a short Japanese or
Russian category heading such as 移設 becoming "Relocation", was a bug fixed on 16 December
2026: the app cannot break one word, and counted it as fitting. It now narrows it. On a job
translated before the fix, press **Re-patch**. There is no need to translate again.

### Before and After show different parts of the drawing

They should always show the same region, so this looks alarming. Until 6 October
2026 it could happen for a dull reason: pictures were filed under the word
"overview" rather than under the part of the drawing they showed, so after a
**Re-read drawing** one side could still be serving the picture drawn for the
previous reading. Nothing was wrong with the drawing or the output.

It is fixed. On a job that still shows it, drag a rectangle over the same area in
both views: that path was never affected and the two will agree.

**Geometry is checked separately and does not depend on the pictures at all.** If
stage 5 says `geometry unchanged`, nothing was moved, resized or deleted,
whatever the previews happen to show.

### A sheet comes back blank, or nearly blank

Almost always the sheet is blank in the source as well. Sheets have windows onto the
drawing, and a window can be switched off. On one job, 41 of the 46 sheets had every
window switched off. They were blank before translation and blank after.

This is usually produced by the DWG to DXF export, not by the drafter. Ask whoever sent
the file to re-export from DWG, and to check the sheets look right in the DXF before
sending it. Opening their DWG in the free Autodesk viewer tells you in a minute whether
the content is there.

### Japanese comes out as empty boxes, or a solid black bar

The translation is fine. The font cannot draw it.

A drafter can name a font inside a piece of text, and that beats the style the text
sits in. Russian drawings do this constantly, usually Times New Roman around a heading,
a table or a title block. Times New Roman has no Japanese characters, so each one is
drawn as an empty box. A whole heading of them at title size is a solid black bar, which
is what it looks like before you zoom in.

Fixed on 30 October 2026, in two places: the drawing that goes out now names a Japanese
font, and the preview ignores a named font on any text that has Japanese in it, so the
picture shows what the drawing will show.

**A drawing translated before that date is not wrong, only unreadable.** Press
**Re-patch**. Nothing is re-translated and nothing is charged. The words were already
right; they come back in a font that can draw them.

The patch line and the report say how many were re-pointed: "Fonts named inside the
text, re-pointed at a Japanese face".

### The drawing comes back untranslated, and nothing says why

Check the source language in the line under the drawing name: it reads `ja -> en`.

If the source is set to a language the drawing does not contain, every stage still
succeeds. Read finds the text. Prepare finds nothing to do, because nothing is in the
language it was told to look for. Translate translates nothing, patch writes nothing, and
verify says geometry unchanged, because it is. The drawing comes back untouched and no
stage has failed, which looks exactly like the app being broken.

The Read chip is the tell. It says `1023 pieces of text, 0 Japanese`. A zero there means
the source is wrong.

Since 30 October 2026 the job says so in a yellow bar, naming what the drawing actually
holds. Make a new job with the right source language. Nothing was charged for the wrong
one: no translation was ever requested.

### Lots of the original language is still showing

Three different causes, and they look identical on screen.

- **It is a picture, not text.** Scanned or traced drawings hold no text at all, only an
  image of text. There is nothing for the app to read. Check the inventory count: a
  drawing with almost no text is a scan. These cannot be translated by this tool.
- **It came from a linked file.** Drawings often pull parts of themselves from other
  files. If those files were not sent with the drawing, the app cannot read or translate
  them. The job page lists which links it found.

  **A link that sits beside the drawing is nothing to chase.** The picture never left the
  folder the drawing came from, so it is blank here and comes back by itself once the
  translated drawing is put back in that folder, which is how the drawing is returned as
  DWG anyway. Only a path on another machine — `C:\Users\...`, `\\server\...` — is worth
  a look, and usually only to confirm it has been dead for years. On one job, 28 of 34
  links were that kind.
- **The job predates a fix.** Use **Re-read drawing**, then re-translate. Nothing is lost.

### Callouts on leader lines are still in the original language

The arrow-and-text notes pointing at equipment — a line from a duct to a label like
"Вытяжка CleanUp, 60см" — are **multileaders**, which AutoCAD stores as one object
rather than as loose text.

**Jobs run before 7 November 2026 skipped every one of them.** The app looked for the
name `MLEADER`; AutoCAD writes `MULTILEADER`. Nothing matched, so the callouts were
never read, never translated, and written back untouched. On one Honmachi sheet that
was 589 callouts and 17,768 characters, about one Russian string in seven.

Four of the 19 drawings in the Honmachi delivery are affected, 770 callouts in all:

| Drawing | Callouts |
|---|---|
| `HAVC/20_ДУ2020-ИОС5.4.1.dxf` | 589 |
| `Electrical/03 Планы.dxf` | 149 |
| `Electrical/00 - Обложка и титул.dxf` | 16 |
| `Telephone/00 - Обложка и титул.dxf` | 16 |

**Fix an old job with Re-read drawing, then re-translate and re-patch.** Nothing is
lost and nothing is charged twice for text already in memory.

A detail worth knowing if a callout still looks wrong: a multileader carries a cached
picture of itself that AutoCAD keeps for software that cannot draw the object. The app
now throws that picture away on any callout it edits, because the picture shows the old
words and the preview draws it in preference to the real text. The number dropped is in
the report as "Callouts whose cached picture was dropped".

### A DWG was refused on upload

The message says the ODA File Converter is not installed on this server. DWG is not a
format any Python library reads, so the app converts it with a separate program from the
Open Design Alliance, installed on the server alongside the app. If that program is
missing, DWG cannot be taken at all.

Open https://cworks-drawing-translator.onrender.com/healthz. If it says `"dwg": false`,
that is the cause and it is confirmed.

**What to do now:** open the drawing in AutoCAD, `SAVEAS` → **AutoCAD 2018 DXF**, and
upload that. You get a translated DXF, which saves back to DWG from AutoCAD in a few
seconds. Tell Allan either way, because every later DWG will be refused too until the
server is fixed.

### The translation finished but the DWG could not be written

The job page says so in red and the report says it at the top. The drawing itself is
**finished and verified** — only the last step, converting it back from DXF to DWG, failed.

**Press Download DXF.** That is the file the app wrote and checked. Open it in AutoCAD and
`SAVEAS` → DWG. The result is the same drawing; nothing was lost and nothing needs
translating again.

Then use **Help → Report a problem**, because this should not happen and the message in red
says which part gave way.

### The DWG we sent back does not look like the DWG the client sent

Compare against **Download DXF**, not against the original. The app reads, translates and
verifies a DXF; the DWG is made from that DXF at the very end. So there are two different
questions, and the DXF tells you which one you have:

- **The DXF is right and the DWG is wrong** — the converter did it, on the way out. Report
  it; the DXF is correct and can be saved as DWG by hand in the meantime.
- **The DXF is wrong in the same way** — then it was already wrong before the translation
  started, on the way in. **Download the original** gives the client's DWG back
  byte-for-byte; open that in AutoCAD and compare. A drawing holding objects from a
  vertical application (a Tekla or Revit export, say) can lose them in conversion, and the
  job page says so under "we could not reach these" when it does.

The drawing goes back out at the same AutoCAD release it arrived as — a 2010 DWG comes back
as a 2010 DWG — so it should open wherever the original did.

### A table or title block is still in the original language, and it is Word or Excel

Open the drawing in AutoCAD and double-click the block. If Word or Excel opens, the text
belongs to that program: the drawing holds the file whole, as a sealed object plus a
picture of it. No drawing tool can rewrite that text, and this app does not pretend to.

The job page says so up front, naming how many there are and which sheets they sit on.
Everything else on the sheet is translated as usual.

To translate one: double-click it in AutoCAD, translate inside the program that opens,
close it. The drawing keeps the result.

The same applies to an object from a vertical application — a plumbing or electrical
add-on nobody here has installed. It is listed the same way.

### A small box of text sits in the bottom right of every page

That is a stamp block placed outside the sheet frame. It is in the original too. Check the
Before preview at the same spot to confirm, then ignore it.

### The same term is translated differently on different sheets

Each sheet is translated on its own, so wording can drift. Fix it once: correct the term in
the review table, approve it, then press **Store in memory**. Every later sheet on that
project reuses the stored wording. Do this at the end of the first sheet of a set and the
rest of the set comes back consistent.

### A sheet preview shows only the border, the title block and the notes

The middle of the sheet is blank in **both** Before and After. Everything else on
the page is there: the frame, the stamp, the numbered notes. It reads as though
the translation emptied the drawing.

It did not, and nothing is wrong with the file you download. This is the picture,
not the drawing.

A paper sheet is mostly a window onto the building, which lives in model space.
Each window is a viewport, and a viewport carries a field saying whether it is on.
Until 9 November 2026 the app believed that field. Plenty of drawings write every
viewport as off and AutoCAD draws them regardless — on one Russian HVAC set that
was 26 of its 27 sheets, including the one sheet whose viewports were numbered
properly and so had always looked right. ezdxf's own source calls that field
"very unreliable".

Now, when no viewport on a sheet claims to be on, the app stops believing the
field and draws them all. Where a drafter has genuinely switched one viewport off
and left others on, that is still respected.

If you see this on a sheet today, it is a drawing worth sending in — say which
sheet, and use **Report a problem** so the job comes with it.

### Characters show as hollow boxes

The viewer has no font for them. Check in AutoCAD before judging the output. This is a
viewer limitation, not a translation fault.

---

## C. Something is wrong with the app

### An upload fails with "Internal Server Error"

The progress bar fills, then a box says the file did not upload and names an Internal
Server Error. The drawing is fine. The server has run out of disk.

Every upload is written twice before any work starts: once to a temporary file, then
copied into the job folder. A 183 MB drawing therefore needs about 370 MB free just to be
accepted. With no room, the copy fails and the app has nothing better to say than 500,
because it does not measure the disk. That is a gap, not a mystery, and it is why this
entry exists.

**What to do.** Delete finished jobs you no longer need, then upload again.

**What deleting actually does.** A delete does not free space. It moves the job to a bin
on the same disk, where it stays for 14 days so a misplaced click can be undone. What does
free space is a side effect: every delete also clears bin entries older than a fortnight.
So the room you get back is somebody's deletions from two weeks ago, not today's. If the
disk is full and the bin holds nothing old, deleting will not help and the disk has to grow.

**Checking it.** Render dashboard, the service `cworks-drawing-translator`, Disk. Or the
Web Shell:

    df -h /data
    du -sh /data/jobs/* | sort -h | tail -15

### What a job costs on disk

Measured on 11 December 2026, because the disk filled and the guesses were all wrong.

A finished job is about twice the size of the drawing that went in. For the 190 MB sets
being translated that week, **350 MB each, kept forever**. Nothing expires.

    407M  20261211-095019        350M  20261210-170619
    355M  20261211-114006        350M  20261210-165201
    350M  20261211-100122        349M  20261210-141332

Fifteen drawings over two days came to 4.9 GB. At that pace a 10 GB disk holds under two
days of work, which is exactly what happened.

Two things that look like the cause and are not. The bin held 3.2 MB. Every preview image
on the whole disk came to 7.4 MB. Neither is worth chasing: the space is the jobs
themselves, in `input.dxf`, `output.dxf` and `inventory.json`.

The disk was raised from 10 GB to 50 GB on 11 December 2026. Resizing did not restart the
service and no running translation was lost.

### A drawing sits there doing nothing, with every step grey

Reading starts by itself on upload, so a drawing still showing no steps was
interrupted. Almost always that means the server restarted underneath it — a
deploy does that, and it stops whatever was running. The job is left looking
idle, because the "I am working" state lives in memory and is gone with the
restart.

Press **Re-read drawing**. Nothing has been lost and nothing has been charged.
The app now says so on the job rather than leaving you to guess.

### A stage has said "working" for a long time

**Look at the size the app shows while it works.** A 179 MB drawing takes twenty to forty
minutes *a stage*, and there are three long ones: reading, translating, and writing. Over an
hour in total is normal for a drawing that size, and stopping it half way achieves nothing
except starting again.

Large sheets take several minutes to translate. Drawing a preview of a big drawing takes a
minute or two per sheet. The progress bar reports the stage it is on, and the Help dialog
can read the job's own diagnostics, including how long the stage has actually been
running. Check that before deciding anything is stuck.

If a stage is genuinely hung, press **Unstick**. It clears the stage without losing any
work, and you can run it again.

### The same drawing took ten minutes yesterday and an hour today

Not the drawing. The server ran short of memory.

Writing a 142 MB drawing needs about **1.1 GB** at its peak. The server has **2 GB in
total**, shared with the app itself, your sign-in, and any previews it has drawn. When it
fits, the stage takes minutes. When it does not, the machine starts using the disk as
memory and the identical work takes roughly **twenty times longer**. Nothing is broken and
nothing is lost — it is slow because it has run out of room.

This is why the same file can be quick one day and crawl the next: what matters is how much
was already in use when you pressed the button, not how big the drawing is. A *larger*
drawing on a fresh server beats a smaller one on a busy one.

**What to do:** let it finish. Stopping and restarting makes it worse, because reading the
drawing again is itself one of the expensive steps.

**What to avoid:** do not open previews of a big drawing while another one is translating,
and do not run two large drawings at once. Both are the memory this stage needs.

**How to tell this is what happened:** open **Help** on the job and ask how long each stage
took. Every stage now records its own time and the most memory the app had taken. A stage
that took far longer than usual with a peak near the machine's limit is this, not a fault.

If it keeps happening, the answer is a bigger server, not a change to the drawing. Tell the
founder, with the stage times from the Help dialog.

### An upload seemed not to happen

The upload has its own progress bar. If it filled and nothing appeared, the file is
probably still being read. Wait rather than uploading again. Repeated uploads of the same
drawing create duplicate jobs, which is the commonest cause of confusion on a busy day.

### Read fails with "surrogates not allowed"

The red box ends `UnicodeEncodeError: 'utf-8' codec can't encode character '\udc90'`, and
a yellow bar says the drawing "has not been read yet". Pressing Re-read drawing fails
the same way. Nothing was translated and nothing was charged.

The drawing is an old AutoCAD file (R12 to R2004, `AC1009` to `AC1018`) whose layer or text
names are in Shift-JIS, and which does not say so. Newer files, and older ones saved with
an encoding, carry a `$DWGCODEPAGE` line in the header. This one has none, so the reader
assumed Western European text and could not read bytes such as `0x90`.

Fixed on 16 December 2026: with no `$DWGCODEPAGE`, a file older than R2007 that is not
valid UTF-8 but reads cleanly as Shift-JIS with real Japanese in it is read as Shift-JIS.
The downloaded DXF says so in its header and keeps the layer names byte for byte. Found on
`A-00_図面リスト$1.dxf` (Menshkin 1216).

If it still happens on a drawing from a Russian or Chinese office, the file is probably in
another old encoding (Windows-1251 or GBK). Send the file: only the file shows which.

### A stage shows a red error

Read it. Most are network or API hiccups. Press the stage again. Nothing is lost, because
every stage is a saved file in the job folder.

### I deleted a job by mistake

Deleted jobs go to the trash and stay there for 14 days. Restore it from the trash. If you
deleted it and immediately regret it, the undo notice at the bottom of the screen brings it
straight back.

### I want the app to translate a term our way

Put it in the project's memory, as described above. Do not fix the same term sheet by
sheet.

### AutoCAD will not open the translated DXF

Seen when a layer name holds a character AutoCAD forbids, usually a trailing `?`. The app
now changes that character to `_` when it writes the file, and the report lists each
renamed layer. For a file downloaded before this fix, press **Patch & verify** again and
download it again. There is no new translation cost.

### Read fails with `Invalid value ... for attribute "layer"`

A layer name in the drawing holds a character CAD software does not allow, most often a
trailing `?`. The app now reads it and keeps the name as it is. On a job that failed
before this fix, press **Re-read drawing**.

---

## D. What to do before asking for help

1. Open the **Before** preview at the same place as the problem and look at the original.
   This separates "the app did this" from "the drawing was always like this", and it
   settles most questions.
2. Ask the **Help** dialog on the job. It can see the job's real numbers: stage, elapsed
   time, text counts, sheets found, links reached, how many strings overflowed.
3. If it is a fault in the tool, press **Report a problem**. It packages the diagnostics
   for the developer. A screenshot plus the drawing file is worth more than a description,
   and the file is what makes a fix possible.

## E. What the app will not do

It does not move, resize or delete any geometry. It only changes text, and it checks the
geometry is untouched after every patch. If the check reports a change, that is reported
on the job and should be sent on.

It does not translate pictures of text, and it cannot recover text from a file that was
never sent.

### A PDF page comes back with text smeared across it and most cells empty

CAD plotters sometimes write a whole column of table text as one instruction
in the PDF, placing each character by hand. Read literally, that is one long
string made of unrelated cells, and writing a translation back put it in one
place and blanked the rest. Fixed on 5 October 2026: the app now reads a PDF
by where each character actually sits.

If you see this on a job started before that date, use **Re-read PDF**, then
re-translate, approve, and patch again. There is no need to upload again.

### A PDF looks like it only has one page

It does not. Above the preview is **Page ‹ [1 of 34] ›**. Use the arrows or
pick from the list. Every page of the PDF is translated, whichever one you
happen to be looking at.

### The words on the stage strip

- **pieces of text** — one label, one table cell, one note. What the app found.
- **different** — how many of those are not repeats. The same words appear over and over
  on a drawing, so they are translated once and written back everywhere they occur. This
  is why a drawing with 1,600 pieces of text can cost a quarter of what you would expect.
- **places** — how many spots in the file were written to, which is larger than the number
  of different pieces for the same reason.
- **geometry unchanged** — nothing was moved, resized or deleted. Only text differs from
  the original. This is counted and checked, not assumed.

### Which pages still need a look

Three places say so, and they agree with each other:

- **The review table** has a **Where** column. Click the page number and the
  preview opens there.
- **The page list** above the preview marks them: *"12 of 34 — 1 to check"*,
  with a count of how many pages are marked.
- **The report** ends with **Pages to look at**, naming each page and what to
  expect on it. That is the page to send to whoever does the DWG edits.

### Flagging something yourself

The app marks what it can measure. It cannot see a label sitting over a door
swing, a note that reads oddly in English, or a line of text running off into
empty space. When you spot one, press **⚑ Flag this page** above the preview
and type what to look at. The button says page, sheet or drawing depending on
what you are looking at, and a drawing with no sheets of its own can still be
flagged as a whole. The page is
then marked in the page list like any other, and the report says:

> **page 19** — flagged by the reviewer: room name sits over the door swing

That is how something you noticed reaches whoever does the editing. Press the
button again and clear the note to remove the flag.

### "Too long" and "squeezed to fit"

English is usually longer than Japanese or Russian, so the app measures the
room each piece of text has and makes it fit: it wraps onto the lines
available, then narrows the letters, never past the point where they stop
being readable.

A row says one of two things, or nothing at all:

- **too long** — it still does not fit, even narrowed as far as is allowed.
  This is the only one that wants you. Click the translation and write it
  shorter. The **Too long** filter shows just these.
- **squeezed to fit** — it fits, but the letters were narrowed to get there.
  Nothing to do. Worth knowing when you look at the sheet.
- **nothing** — it fits.

Both are written into the drawing either way. Neither is an error.

### Getting the notes to the engineers

The engineers get the PDF, not the app. So the notes go into the PDF.

**Download PDF with notes** gives you the same translated drawing with:

- a yellow sticky note in the corner of every page worth a look, holding the
  note you wrote and anything the app flagged
- a bookmark for each of those pages, so they can be stepped through
- a summary sheet at the end listing every one

Any PDF reader shows these. In Acrobat or Preview the comments panel lists
them all and clicking one jumps to that page, which is the quickest way for
someone to work through them.

**Download PDF** stays exactly as it was: the clean, verified drawing with no
notes on it. Send that one to the client. Send the one with notes to whoever
is doing the editing. Page numbers are the same in both, because the summary
sheet is added at the end rather than the front.

### What the report is for

Press **Report** and read the top. It answers one question: is this ready to
send? Then it lists the pages worth a glance and what to expect on each. That
top half is the part to forward. The rest is detail for chasing a fault.

A page is marked when something on it is still too long for its space, was
not approved, the model was unsure of it, or you flagged it. Everything is written into the
drawing either way. These are places worth a glance before it goes out, not
errors.

On a DXF, text held in a block is named as a block rather than a sheet,
because a block can sit on several sheets and naming one would be a guess.
