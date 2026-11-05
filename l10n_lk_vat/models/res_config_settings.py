from odoo import _, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    l10n_lk_vat_enabled = fields.Boolean(
        related="company_id.l10n_lk_vat_enabled",
        readonly=False,
        string="Enable Sri Lanka VAT Compliance",
    )
    l10n_lk_sscl_enabled = fields.Boolean(related="company_id.l10n_lk_sscl_enabled", readonly=False)
    l10n_lk_sscl_rate = fields.Float(related="company_id.l10n_lk_sscl_rate", readonly=False)
    l10n_lk_sscl_liable_percent = fields.Float(related="company_id.l10n_lk_sscl_liable_percent", readonly=False)
    l10n_lk_sscl_tax_id = fields.Many2one(related="company_id.l10n_lk_sscl_tax_id")

    def action_l10n_lk_sscl_apply_to_products(self):
        self.ensure_one()
        self.company_id._l10n_lk_sscl_setup()
        templates = self.company_id._l10n_lk_sscl_apply_to_products()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": _("SSCL added to the sales taxes of %s product(s).", len(templates)),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
