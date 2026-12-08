# Copyright (c) 2026, Raindrop and contributors
# For license information, please see license.txt

"""A big black DRAFT across every printed draft document.

Without it a draft Payment Entry, Journal Entry, Purchase Invoice and so on
prints exactly like a submitted one, so a paper copy of an unfinished
document can be handed out as if it were final. Frappe's standard print
format shows a small DRAFT heading, but custom print formats show nothing.

Wiring (hooks.py):
    pdf_body_html = "avinashgroup_app.custom_code.printing.draft_mark.pdf_body_html"

Every document print goes through that hook (frappe/www/printview.py,
get_rendered_template): print preview, the Print button, PDF download,
email attachments and chrome_pdf.py. So no print format is edited.

Deliberately narrow:
  * Never on Sales Invoice (its formats are the IRD bill). Cheque formats
    do get it, so a draft cheque is not printed as a real one.
  * The NG cheque formats put their text in <div id="cheque">, turned 90
    degrees and sized to the cheque leaf. A page-centred mark can land off
    the leaf, so there DRAFT goes inside that box, behind the cheque text.
  * Only drafts of submittable doctypes. Cancelled documents get nothing.

Landmine: pdf_body_html is a last-wins hook. If another app ever sets it,
only one of the two runs. This wrapper calls Frappe's own function, so the
print itself is unchanged.
"""

import frappe
from frappe.utils.pdf import pdf_body_html as frappe_pdf_body_html

# Doctypes that never get the mark.
SKIP_DOCTYPES = {"Sales Invoice"}

# position: fixed repeats the mark on every printed page.
DRAFT_MARK_HTML = """
<style>
.ag-draft-mark {
	position: fixed;
	top: 50%;
	left: 50%;
	z-index: 9999;
	white-space: nowrap;
	font-family: Arial, Helvetica, sans-serif;
	font-size: 110px;
	font-weight: 400;
	letter-spacing: 0.06em;
	color: #000;
	opacity: 0.18;
	/* centred on the page, bottom-left to top-right */
	-webkit-transform: translate(-50%, -50%) rotate(-55deg);
	transform: translate(-50%, -50%) rotate(-55deg);
	pointer-events: none;
}
</style>
<div class="ag-draft-mark" aria-hidden="true">DRAFT</div>
"""


# Opening of the cheque box in the NG cheque formats (NG Cheque Print,
# NG Cheque Print Canon, NG Cheque Print Brother).
CHEQUE_BOX_START = '<div id="cheque"'

# Inside the cheque box, behind the text: centred on the area the payee,
# amount in words, figures and date are printed in (those formats print
# from about 29mm to 188mm across and 10mm to 45mm down the cheque).
# It is the box's first child, so the cheque text paints over it.
CHEQUE_DRAFT_MARK_HTML = """
<div aria-hidden="true" style="position: absolute; left: 108mm; top: 28mm;
	font-family: Arial, Helvetica, sans-serif; font-size: 60pt; font-weight: 400;
	letter-spacing: 0.08em; color: #000; opacity: 0.18; white-space: nowrap;
	-webkit-transform: translate(-50%, -50%) rotate(-15deg);
	transform: translate(-50%, -50%) rotate(-15deg);">DRAFT</div>
"""


def pdf_body_html(template, args, **kwargs):
	"""Frappe's print body, with the DRAFT mark added when it applies."""
	html = frappe_pdf_body_html(template=template, args=args, **kwargs)
	if not needs_draft_mark(args.get("doc"), kwargs.get("print_format")):
		return html

	if CHEQUE_BOX_START in html:
		return add_mark_inside_cheque(html)
	return DRAFT_MARK_HTML + html


def add_mark_inside_cheque(html):
	"""Put the cheque DRAFT mark as the first child of the cheque box."""
	start = html.index(CHEQUE_BOX_START)
	box_open_end = html.index(">", start) + 1
	return html[:box_open_end] + CHEQUE_DRAFT_MARK_HTML + html[box_open_end:]


def needs_draft_mark(doc, print_format=None):
	"""True for a draft of a submittable doctype that is not skipped."""
	if not doc or doc.get("docstatus") != 0:
		return False
	if doc.get("doctype") in SKIP_DOCTYPES:
		return False
	# A doctype that is never submitted (Supplier, ToDo) is always docstatus 0.
	return bool(frappe.get_meta(doc.get("doctype")).is_submittable)
