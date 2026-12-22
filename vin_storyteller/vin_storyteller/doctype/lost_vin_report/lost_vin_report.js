// SPDX-License-Identifier: AGPL-3.0-or-later
// A VIN tag someone sent in: what to do with it in one line (vin_storyteller.home), that as the main button, and
// Reject while it is open. A tag nobody can read is asked for again by email. Once it is closed, the next one waiting.
(() => {
	/** @typedef {{ readonly say: string, readonly colour: string, readonly then: "" | "Read" | "Added" }} NextStep */
	/** @typedef {readonly [label: string, run: () => void]} Press */
	/**
	 * The part of Frappe's desk the shared types don't cover.
	 * @typedef {object} Desk
	 * @property {{ CommunicationComposer: new (options: Readonly<Record<string, unknown>>) => unknown }} views
	 */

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
	 * Asking the sender for a better photo. The dialog only opens: nothing goes out until a person presses Send. It
	 * carries these words and nothing of the report. Only an editor sees the sender's address.
	 * @param {FrappeForm} frm
	 * @returns {readonly Press[]}
	 */
	function ways_to_ask(frm) {
		const recipients = frm.doc.email;
		if (!recipients || !frm.has_perm("email")) return [];
		const { views } = /** @type {Desk} */ (/** @type {unknown} */ (frappe));
		const subject = __("Your VIN tag photo");
		const words = __("Thank you for sending us a VIN tag. We can't read the photo well enough. Please reply with a sharper one, taken straight on in good light.");
		return [[__("Email the Sender"), () => void new views.CommunicationComposer({ doc: frm.doc, frm, recipients, subject, message: `<p>${words}</p>` })]];
	}

	/**
	 * The buttons, the main one first: the next VIN tag once this one is closed, or this one's next step.
	 * @param {FrappeForm} frm
	 * @param {NextStep} next
	 * @returns {readonly Press[]}
	 */
	function presses(frm, next) {
		const waiting = frm.doc.__onload?.next_report;
		if (waiting) return [[__("Open the Next VIN Tag"), () => void frappe.set_route("Form", frm.doc.doctype, String(waiting))]];
		if (!frm.has_perm("write") || !next.then) return [];
		/** @type {Press} */
		const refuse = [__("Reject"), () => reject(frm)];
		if (next.then === "Read") return [[__("I've Read the Tag"), () => mark(frm, "Read")], ...ways_to_ask(frm), refuse];
		return [[__("Mark as Added"), () => ask_vin(frm)], refuse];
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
	 * The next step as a coloured sentence, with its buttons in the toolbar. Below Frappe's large breakpoint the toolbar
	 * hides custom buttons in the ... menu, so there the sentence carries them itself.
	 * @param {FrappeForm} frm
	 * @param {NextStep} next
	 * @param {readonly Press[]} buttons
	 */
	function show_next(frm, next, buttons) {
		const text = frappe.utils.escape_html(next.say);
		const row = buttons.map(([label], i) => `<button class="btn btn-${i ? "default" : "primary"} mb-2 step-${i}">${label}</button>`).join(" ");
		frm.dashboard.set_headline(`<div>${text}${row && `<div class="mt-2 hidden-xl">${row}</div>`}</div>`, next.colour, true);
		buttons.forEach(([label, run], i) => {
			frm.$wrapper.find(`.step-${i}`).on("click", run);
			const button = frm.add_custom_button(label, run);
			if (!i) button.addClass("btn-primary");
		});
	}

	frappe.ui.form.on("Lost VIN Report", {
		refresh(frm) {
			const next = /** @type {NextStep | undefined} */ (frm.doc.__onload?.next_step);
			if (!frm.is_new() && next) show_next(frm, next, presses(frm, next));
		},
	});
})();
