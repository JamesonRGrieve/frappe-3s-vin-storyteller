// SPDX-License-Identifier: AGPL-3.0-or-later
// A VIN tag someone sent in: what to do with it in one line (vin_storyteller.home), that as the main button, and
// Reject while it is open. Once it is closed, the next one waiting.
(() => {
	/** @typedef {{ readonly say: string, readonly colour: string, readonly then: "" | "Read" | "Added" }} NextStep */

	/**
	 * @param {FrappeForm} frm
	 * @param {"Read" | "Added" | "Rejected"} status
	 * @param {string} [record]
	 */
	function mark(frm, status, record = "") {
		void frm.call("mark", { status, record }).then(() => frm.reload_doc());
	}

	/** @param {FrappeForm} frm */
	function ask_vin(frm) {
		frappe.prompt(
			{
				fieldname: "record",
				label: __("VIN on the Production Record"),
				fieldtype: "Data",
				reqd: 1,
				default: String(frm.doc.vin),
				description: __("Change it if the photo shows a different VIN."),
			},
			(values) => mark(frm, "Added", String(values.record)),
			__("Mark as Added"),
			__("Save"),
		);
	}

	frappe.ui.form.on("Lost VIN Report", {
		refresh(frm) {
			const next = /** @type {NextStep | undefined} */ (frm.doc.__onload?.next_step);
			if (frm.is_new() || !next) return;
			frm.dashboard.set_headline_alert(frappe.utils.escape_html(next.say), next.colour);
			const waiting = frm.doc.__onload?.next_report;
			if (waiting) {
				frm.add_custom_button(__("Open the Next VIN Tag"), () => frappe.set_route("Form", frm.doc.doctype, String(waiting))).addClass("btn-primary");
			}
			if (!next.then || !frm.has_perm("write")) return;
			if (next.then === "Read") frm.add_custom_button(__("I've Read the Tag"), () => mark(frm, "Read")).addClass("btn-primary");
			else frm.add_custom_button(__("Mark as Added"), () => ask_vin(frm)).addClass("btn-primary");
			frm.add_custom_button(__("Reject"), () => {
				frappe.confirm(__("Reject this VIN tag? Do this when the tag is unreadable or isn't one of our cars."), () => mark(frm, "Rejected"));
			});
		},
	});
})();
