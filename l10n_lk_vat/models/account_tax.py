from odoo import fields, models


class AccountTax(models.Model):
    _inherit = "account.tax"

    l10n_lk_is_sscl = fields.Boolean(
        string="Social Security Contribution Levy",
        help="This tax is the Sri Lanka Social Security Contribution Levy (SSCL). It is shown on its "
        "own line on tax invoices and reports, and kept out of the VAT figures.",
    )
