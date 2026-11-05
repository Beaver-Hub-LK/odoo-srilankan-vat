from odoo import models


class ResPartner(models.Model):
    _inherit = "res.partner"

    def write(self, vals):
        res = super().write(vals)
        if "vat" in vals:
            # Draft customer documents follow the customer's Tax ID: adding or removing the TIN
            # re-defaults "Print as Tax Invoice" on drafts. Posted documents are never touched.
            drafts = (
                self.env["account.move"]
                .sudo()
                .search(
                    [
                        ("commercial_partner_id", "in", self.commercial_partner_id.ids),
                        ("state", "=", "draft"),
                        ("move_type", "in", ("out_invoice", "out_refund")),
                    ]
                )
            )
            for move in drafts:
                has_vat = bool(move.commercial_partner_id.vat)
                if move.l10n_lk_print_as_tax_invoice != has_vat:
                    move.l10n_lk_print_as_tax_invoice = has_vat
        return res
