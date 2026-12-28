// SPDX-License-Identifier: AGPL-3.0-or-later
frappe.listview_settings["Lost VIN Report"] = {
	hide_name_column: true,
	add_fields: ["status"],
	filters: [["status", "in", ["New", "Read"]]],
	/** @param {FrappeDoc} doc */
	get_indicator(doc) {
		if (doc.status === "New") return [__("New"), "orange", "status,=,New"];
		if (doc.status === "Read") return [__("Waiting to be added"), "blue", "status,=,Read"];
		if (doc.status === "Added") return [__("Added"), "green", "status,=,Added"];
		return [__("Rejected"), "gray", "status,=,Rejected"];
	},
};
