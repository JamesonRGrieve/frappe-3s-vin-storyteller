// SPDX-License-Identifier: AGPL-3.0-or-later
frappe.query_reports["Stories Told"] = {
	filters: [{ fieldname: "search", label: __("Name or VIN"), fieldtype: "Data" }],
	// Frappe draws a text cell as HTML, and visitors typed these names.
	/** @type {FrappeReportFormatter} */
	formatter(value, row, column, data, default_formatter) {
		const shown = column.fieldtype === "Data" ? frappe.utils.escape_html(String(value || "")) : value;
		return default_formatter(shown, row, column, data);
	},
};
