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
	function reject(frm) {
		frappe.confirm(__("Reject this VIN tag? Do this when the tag is unreadable or isn't one of our cars."), () => mark(frm, "Rejected"));
	}

	/**
	 * What the main button says and does: the next VIN tag once this one is closed, or this one's next step.
	 * @param {FrappeForm} frm
	 * @param {NextStep} next
	 * @returns {readonly [label: string, run: () => void]}
	 */
	function main_step(frm, next) {
		const waiting = frm.doc.__onload?.next_report;
		if (waiting) return [__("Open the Next VIN Tag"), () => frappe.set_route("Form", frm.doc.doctype, String(waiting))];
		if (!frm.has_perm("write") || !next.then) return ["", () => undefined];
		if (next.then === "Read") return [__("I've Read the Tag"), () => mark(frm, "Read")];
		return [__("Mark as Added"), () => ask_vin(frm)];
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

	/**
	 * The next step as a coloured sentence, with its button in the toolbar. Below Frappe's large breakpoint the toolbar
	 * hides custom buttons in the ... menu, so there the sentence carries the button itself.
	 * @param {FrappeForm} frm
	 * @param {string} say
	 * @param {string} colour
	 * @param {string} label nothing to press when empty
	 * @param {() => void} run
	 * @param {readonly [label: string, run: () => void]} [other] the decision's other answer, quieter
	 */
	function show_next(frm, say, colour, label, run, other) {
		const text = frappe.utils.escape_html(say);
		const second = other ? ` <button class="btn btn-default other-step">${other[0]}</button>` : "";
		const button = label ? `<div class="mt-2 hidden-xl"><button class="btn btn-primary next-step">${label}</button>${second}</div>` : "";
		frm.dashboard.set_headline(`<div>${text}${button}</div>`, colour, true);
		if (!label) return;
		frm.$wrapper.find(".next-step").on("click", run);
		frm.add_custom_button(label, run).addClass("btn-primary");
		if (!other) return;
		frm.$wrapper.find(".other-step").on("click", other[1]);
		frm.add_custom_button(...other);
	}

	frappe.ui.form.on("Lost VIN Report", {
		refresh(frm) {
			const next = /** @type {NextStep | undefined} */ (frm.doc.__onload?.next_step);
			if (frm.is_new() || !next) return;
			const [label, run] = main_step(frm, next);
			const open = Boolean(next.then) && frm.has_perm("write");
			show_next(frm, next.say, next.colour, label, run, open ? [__("Reject"), () => reject(frm)] : undefined);
		},
	});
})();
