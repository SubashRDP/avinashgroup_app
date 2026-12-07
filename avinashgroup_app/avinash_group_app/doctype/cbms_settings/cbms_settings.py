"""CBMS Settings: switches for IRD reporting that apply to every company.

Per-company values (login, Send From Date, retry batch sizes) stay on CBMS Config.
send_on_submit is read by CBMS.sales_invoice_hooks.on_submit.
"""

from frappe.model.document import Document


class CBMSSettings(Document):
	pass
