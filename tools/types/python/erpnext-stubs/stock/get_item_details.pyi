# SPDX-License-Identifier: AGPL-3.0-or-later
# Partial stub of erpnext/stock/get_item_details.py (erpnext v16.62.0, GPL-3.0): get_item_details. The source's
# ItemDetails and ItemDetailsCtx are both `frappe._dict`, bare there; a frappe._dict of str keys to anything here.
from collections.abc import Mapping

from frappe.model.document import Document
from frappe.types import _dict

type ItemDetails = _dict[str, object]
type ItemDetailsCtx = _dict[str, object]

# L.88.
def get_item_details(
	ctx: ItemDetailsCtx,
	doc: Document | str | Mapping[str, object] | None = ...,
	for_validate: bool | None = ...,
	overwrite_warehouse: bool = ...,
) -> ItemDetails: ...

# L.1469 (v16.68). With the mandatory fields price_list and uom in pctx; each row has name, price_list_rate, uom,
# packing_unit, customer and supplier. A limit of None gives every price.
def get_item_price(
	pctx: ItemDetailsCtx | dict[str, object],
	item_code: str,
	ignore_party: bool = ...,
	force_batch_no: bool = ...,
	limit: int | None = ...,
) -> list[_dict[str, object]]: ...

# L.1601 (v16.68), without a return type there: None where no price fits.
def get_price_list_rate_for(ctx: ItemDetailsCtx, item_code: str) -> float | None: ...
