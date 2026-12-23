from frappe.model.document import Document


class GovIncrement(Document):
	"""One government increment on a Salary Structure Assignment: from a date, an amount.
	The assignment's Gov Increments Total adds the rows dated on or before its From Date (payroll/grade.py)."""
