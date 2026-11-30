# drawing_make_views: layout that checks itself (round 6)

Evidence: UAT round 4, H14 and H7 (`uat/judgments_r4/`). Dimension texts printed on top of each other (the ordinate `17.46`
over the overall width `34.92`) while `data.layout_warnings` was empty; the title ran over the part-number cell; `0` and
stray ordinates cluttered the sheet; `dimensions=overall` dropped the hole callouts; the ordinate datum was the bounding box of
the body and its fitted pins, and nothing said so.

## Root causes

1. **The width of a text was a guess.** `text_em` assumed 0.62 text heights per character. Arial's capitals and digits are
   0.70 to 0.81 (a DXF text height is the height of a capital, 0.716 em). Titles, callouts and ordinate texts were 10 to 30 percent
   wider than the layout thought. `textmetrics.py` now holds Arial's advances (the Helvetica widths, thousandths of an em), so the
   estimate is the width a viewer draws and does not depend on the fonts of the machine.
2. **The old overlap check looked at one thing.** It compared neighbouring ordinates of one view and nothing else. An ordinate
   leader and its text sit 8 mm from the view and run on for `3.5 mm x characters` (the DXF renderer assumes one text height per
   character); the overall dimension lay 16 mm away, with its text above the line, so a leader at the middle of the body went through
   the text of the overall width.

## What the layout does now

* **Frames.** `sheet.frames(drawing)` turns every text (dimension, ordinate, callout, title block, note) into a box and every
  dimension line and ordinate leader into a thin box. `sheet.find_overlaps` reports each pair of text and text, text and line, and dimension
  text and view. `compose` puts the sentences in `drawing.warnings` (`data.layout_warnings`).
* **A second check from the DXF.** `dxf.dimension_texts` reads where the renderer really put each dimension text (the geometry block of
  every `DIMENSION`), and `tools._checked_against_dxf` repeats the check with those centres. The renderer moves a text that is longer than
  its dimension line out by 1.5 mm (`sheet.WIDE_SHIFT`); the DXF check would catch any other rule that the prediction misses.
* **Moving apart.**
  * Ordinates whose texts would touch go to farther rows, at most 3 per side (`_layout_ordinates`). The x ordinates are placed from left
    to right (a text lies left of its leader), the y ordinates from top to bottom, so a text never lies on a leader placed earlier.
  * The first overall dimension of a side with ordinates starts behind them (`_rows`): a horizontal one 6.5 mm behind the longest
    leader (the text lies above its line), a vertical one behind the outermost text. Without ordinates the rows are as before: 8 mm each.
  * The room a side needs is the depth of its ordinates plus 1 mm, so the next view does not start inside it.
* **Cut titles.** `sheet.clip_text`: a text that does not fit its cell at 2 mm high and 0.4 of the character width is cut to the
  longest start that fits, followed by `...`, and a layout warning says so. With the Arial table no title of the 80 characters the tool
  accepts needs it; the cut is the guard for every cell and note.
* **No datum ordinate.** `callouts._ordinates` no longer adds a `0` for the datum (and a hole on the datum edge has distance 0, which
  is not drawn). The datum is the lower left corner of the visible geometry of the view over all solids; `data.assumptions` says so, and
  names the number of solids when the model has more than one.
* **`dimensions="callouts_only"`.** Hole callouts only: no overall size, no ordinate. The hole centres stay in
  `data.callouts[].entry_points_mm`.

## Not done

* A choice of datum (the body without its fitted pins) and dropping a solid from the views: it needs a per-solid projection in `brep`.
  Until then the assumption is written down and `callouts_only` avoids printing a combined length.
* The decimal separator of the dimension style prints a comma in dimension texts (`17,46`) and a point in callouts; unchanged.

## Tests

`tests/test_drawing_layout.py` measures every text with the real Arial font through ezdxf, reads positions from the DXF, and checks
pairwise that the boxes are disjoint for the H14-like heatsink (the same model with the old code reports `layout_warnings == []`
while `34.92` overlaps `17.46` and `12.7` overlaps `6.35`). `tests/test_drawing_sheet.py` holds the hand calculations of the rows,
the stagger (holes 2 mm apart go to 8, 16 and 24 mm) and the widths.
