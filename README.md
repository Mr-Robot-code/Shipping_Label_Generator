LABEL PROCESSOR
===============
Sorts, crops and merges Meesho, Snapdeal and Flipkart shipping labels.
Runs only on your own computer - nothing is uploaded anywhere.

HOW TO START
------------
Windows : double-click  start_windows.bat
Mac/Linux: open Terminal in this folder and run  ./start_mac_linux.sh
          (or double-click it if your system allows)

The first start installs what it needs (needs internet, about a minute, needs Python 3.9+
from python.org). After that it starts in seconds. Your browser opens by itself; if not, go to
http://127.0.0.1:5055 . Keep the black window open while you work; close it to stop the tool.

HOW TO USE
----------
1. Click the box (or drag & drop) and select your label PDFs - as many as you like, any mix.
2. Pick the output size: 4x4, 4x6 or 3x5 inch.
3. Click "Start processing". A progress bar shows how far it is
   (roughly 3 minutes per 1,000 Meesho labels).
4. Download the merged PDF and the summary Excel. A copy is also kept in the "output" folder here
   (runs older than 14 days are deleted automatically).

WHAT IT DOES
------------
* Groups each label by SKU, ignoring the numeric part and the size
  (Full_Pop_Black_53, FULL_POP20_BLACK, FULL_POP_BLACK_1 -> full_pop_black),
  sorts groups A-Z, then sizes XXS, XS, S, M, L, XL, XXL, XXXL.
* Meesho   : label AND invoice are kept, white space cropped.
* Snapdeal : invoice pages are removed, label cropped. A label holding several items is sorted by its first SKU
             (the other items are listed in the Excel).
* Flipkart : only the shipping label is kept (invoice removed).
* Each cropped label is scaled to fit the page size you chose (never stretched), centred.

THE EXCEL FILE
--------------
Sheet "Summary"   : counts per platform and a group x size table (same order as the PDF), plus anything to check.
Sheet "Labels"    : one row per PDF page - platform, group, size, SKU, order no., source file and page.
Sheet "Group map" : which SKUs ended up in which group - use it to spot a wrongly grouped SKU.

YOUR OWN GROUPS (optional)
--------------------------
Under step 2 open "Optional: use my own SKU -> Group Excel file" and choose an .xlsx with
column A = SKU and column B = Group. Those SKUs use your group; everything else is grouped automatically.

GOOD TO KNOW
------------
* Scanned / picture-only PDFs (no selectable text) and unknown layouts cannot be read. Those pages are
  put at the END of the PDF and listed under "Things to check" in the Excel.
* Files that are really text (names ending in .pdf.txt) are not PDFs and cannot be used - download the PDF again.
* Amazon labels that are image-only are not supported (they need OCR).
* If port 5055 is busy the tool picks the next free one and prints it in the black window.
